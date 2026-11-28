"""DeepSeek API usage ledger, daily budget guard, balance sync, and AI turn history.

Strictly additive module for CDT14 Dashboard Phase 4 (Spec §6.3).
Never logs or returns DEEPSEEK_API_KEY in any response, log line, or exception.
"""

from __future__ import annotations

from collections import deque
from datetime import datetime, timedelta
import csv
import io
import json
import os
from pathlib import Path
import sqlite3
import threading
import time
from typing import Any, Callable
import urllib.error
import urllib.request
from zoneinfo import ZoneInfo

TZ_VN = ZoneInfo("Asia/Ho_Chi_Minh")

DEFAULT_PRICE_HIT_PER_M = 0.028
DEFAULT_PRICE_MISS_PER_M = 0.28
DEFAULT_PRICE_OUT_PER_M = 0.42
DEFAULT_USD_VND_RATE = 25_400
DEFAULT_DAILY_BUDGET_USD = 0.50
BALANCE_CACHE_TTL_S = 60.0


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        return float(raw.strip())
    except ValueError:
        return default


def get_pricing_config() -> dict[str, float]:
    return {
        "hit_per_m": _env_float("DEEPSEEK_PRICE_HIT_PER_M", DEFAULT_PRICE_HIT_PER_M),
        "miss_per_m": _env_float("DEEPSEEK_PRICE_MISS_PER_M", DEFAULT_PRICE_MISS_PER_M),
        "out_per_m": _env_float("DEEPSEEK_PRICE_OUT_PER_M", DEFAULT_PRICE_OUT_PER_M),
        "usd_vnd_rate": _env_float("USD_VND_RATE", DEFAULT_USD_VND_RATE),
    }


def compute_call_cost_usd(hit: int, miss: int, out: int, prices: dict[str, float] | None = None) -> float:
    p = prices or get_pricing_config()
    return (
        max(0, int(hit)) * p["hit_per_m"]
        + max(0, int(miss)) * p["miss_per_m"]
        + max(0, int(out)) * p["out_per_m"]
    ) / 1_000_000.0


class CostLedger:
    """Thread-safe SQLite ledger for DeepSeek API calls and daily budget guardrails."""

    def __init__(
        self,
        db_path: str | Path | None = None,
        *,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        if db_path is None:
            base = Path(__file__).resolve().parent.parent / "data"
            db_path = base / "deepseek_cost.sqlite3"
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._clock = clock or (lambda: datetime.now(TZ_VN))
        self._lock = threading.RLock()
        self._local_turns_date: str = ""
        self._local_turns_today: int = 0
        self._balance_fetched_mono: float = -1e9
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=5.0)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS calls (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts TEXT NOT NULL,
                    turn_id INTEGER NOT NULL DEFAULT 0,
                    model TEXT NOT NULL,
                    route_mode TEXT NOT NULL,
                    reason TEXT NOT NULL DEFAULT '',
                    hit INTEGER NOT NULL DEFAULT 0,
                    miss INTEGER NOT NULL DEFAULT 0,
                    out INTEGER NOT NULL DEFAULT 0,
                    usage_source TEXT NOT NULL DEFAULT 'api',
                    cost_usd REAL NOT NULL DEFAULT 0.0
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
                """
            )
            defaults = {
                "daily_budget_usd": str(_env_float("DEEPSEEK_DAILY_BUDGET_USD", DEFAULT_DAILY_BUDGET_USD)),
                "auto_fallback_local_only": "true",
                "routing_mode": os.getenv("LLM_ROUTING_MODE", "local_first").strip().lower() or "local_first",
                "day_reset_at": "",
                "day_reset_after_id": "0",
                "balance_usd": "",
                "balance_at": "",
            }
            for k, v in defaults.items():
                conn.execute("INSERT OR IGNORE INTO settings(key, value) VALUES (?, ?)", (k, v))
            conn.commit()

    def _get_setting(self, conn: sqlite3.Connection, key: str, default: str = "") -> str:
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return str(row["value"]) if row is not None else default

    def _set_setting(self, conn: sqlite3.Connection, key: str, value: str) -> None:
        conn.execute(
            "INSERT INTO settings(key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )

    def _today_cutoff(self, conn: sqlite3.Connection, now: datetime) -> tuple[str, int]:
        day_start = now.replace(hour=0, minute=0, second=0, microsecond=0).isoformat(timespec="seconds")
        reset_at = self._get_setting(conn, "day_reset_at", "")
        if reset_at and reset_at >= day_start:
            after_id = int(self._get_setting(conn, "day_reset_after_id", "0") or "0")
            return reset_at, after_id
        return day_start, 0

    def record_local_turn(self) -> None:
        with self._lock:
            today = self._clock().strftime("%Y-%m-%d")
            if self._local_turns_date != today:
                self._local_turns_date = today
                self._local_turns_today = 0
            self._local_turns_today += 1

    def record_call(
        self,
        *,
        model: str,
        route_mode: str,
        reason: str,
        usage: dict[str, Any],
        turn_id: int = 0,
        usage_source: str = "api",
    ) -> dict[str, Any]:
        hit = int(usage.get("prompt_cache_hit_tokens") or 0)
        if "prompt_cache_miss_tokens" in usage and usage.get("prompt_cache_miss_tokens") is not None:
            miss = int(usage.get("prompt_cache_miss_tokens") or 0)
        else:
            prompt_total = int(usage.get("prompt_tokens") or 0)
            miss = max(0, prompt_total - hit)
        out = int(usage.get("completion_tokens") or 0)
        cost_usd = compute_call_cost_usd(hit, miss, out)
        ts = self._clock().isoformat(timespec="seconds")

        with self._lock, self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO calls(ts, turn_id, model, route_mode, reason, hit, miss, out, usage_source, cost_usd)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (ts, int(turn_id), str(model), str(route_mode), str(reason), hit, miss, out, str(usage_source), cost_usd),
            )
            call_id = int(cur.lastrowid or 0)
            conn.commit()
        return {
            "id": call_id,
            "ts": ts,
            "turn_id": int(turn_id),
            "model": str(model),
            "route_mode": str(route_mode),
            "reason": str(reason),
            "prompt_cache_hit_tokens": hit,
            "prompt_cache_miss_tokens": miss,
            "completion_tokens": out,
            "usage_source": str(usage_source),
            "cost_usd": cost_usd,
        }

    def get_budget_settings(self) -> tuple[float, bool]:
        with self._lock, self._connect() as conn:
            cap = float(self._get_setting(conn, "daily_budget_usd", str(DEFAULT_DAILY_BUDGET_USD)))
            auto_fb = self._get_setting(conn, "auto_fallback_local_only", "true").lower() in ("true", "1", "yes")
            return cap, auto_fb

    def set_budget(self, daily_budget_usd: float, auto_fallback_local_only: bool) -> dict[str, Any]:
        cap = max(0.005, min(50.0, float(daily_budget_usd)))
        with self._lock, self._connect() as conn:
            self._set_setting(conn, "daily_budget_usd", f"{cap:.6f}")
            self._set_setting(conn, "auto_fallback_local_only", "true" if auto_fallback_local_only else "false")
            conn.commit()
        return self.summary()

    def get_routing_mode(self) -> str:
        with self._lock, self._connect() as conn:
            m = self._get_setting(conn, "routing_mode", "local_first")
            return m if m in ("local_first", "local_only", "cloud_first") else "local_first"

    def set_routing_mode(self, mode: str) -> str:
        if mode not in ("local_first", "local_only", "cloud_first"):
            raise ValueError(f"Unsupported routing mode: {mode}")
        with self._lock, self._connect() as conn:
            self._set_setting(conn, "routing_mode", mode)
            conn.commit()
        return mode

    def reset_day(self) -> dict[str, Any]:
        now = self._clock()
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT COALESCE(MAX(id), 0) AS m FROM calls").fetchone()
            max_id = int(row["m"]) if row is not None else 0
            self._set_setting(conn, "day_reset_at", now.isoformat(timespec="seconds"))
            self._set_setting(conn, "day_reset_after_id", str(max_id))
            self._local_turns_date = now.strftime("%Y-%m-%d")
            self._local_turns_today = 0
            conn.commit()
        return self.summary()

    def today_usd(self) -> float:
        now = self._clock()
        with self._lock, self._connect() as conn:
            cutoff, after_id = self._today_cutoff(conn, now)
            row = conn.execute(
                "SELECT COALESCE(SUM(cost_usd), 0.0) AS s FROM calls WHERE ts >= ? AND id > ?",
                (cutoff, after_id),
            ).fetchone()
            return float(row["s"]) if row is not None else 0.0

    def is_cloud_locked(self) -> bool:
        cap, auto_fb = self.get_budget_settings()
        if not auto_fb:
            return False
        return self.today_usd() >= cap

    def refresh_balance(
        self,
        api_key: str,
        base_url: str = "https://api.deepseek.com",
        *,
        force: bool = False,
        opener: Callable[..., Any] | None = None,
    ) -> dict[str, Any]:
        """Fetch GET {base_url}/user/balance (60 s cache, 5 s timeout). Never leaks api_key."""
        key = (api_key or "").strip()
        if not key:
            raise RuntimeError("DEEPSEEK_API_KEY chưa được cấu hình")

        now_mono = time.monotonic()
        if not force and (now_mono - self._balance_fetched_mono) < BALANCE_CACHE_TTL_S:
            with self._lock, self._connect() as conn:
                b_raw = self._get_setting(conn, "balance_usd", "")
                b_at = self._get_setting(conn, "balance_at", "")
            if b_raw:
                return {"balance_usd": float(b_raw), "balance_at": b_at, "cached": True}

        url = f"{base_url.rstrip('/')}/user/balance"
        req = urllib.request.Request(
            url=url,
            headers={"Authorization": f"Bearer {key}", "Accept": "application/json", "User-Agent": "ADAM-Robot/2.0"},
            method="GET",
        )
        open_fn = opener or urllib.request.urlopen
        try:
            with open_fn(req, timeout=5.0) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            raise RuntimeError(f"DeepSeek /user/balance HTTP {exc.code}") from None
        except Exception:
            raise RuntimeError("Không thể kết nối DeepSeek /user/balance") from None

        bal_usd: float | None = None
        for info in payload.get("balance_infos") or []:
            if str(info.get("currency", "")).upper() == "USD":
                bal_usd = float(info.get("total_balance", 0.0))
                break
        if bal_usd is None:
            infos = payload.get("balance_infos") or []
            if infos:
                bal_usd = float(infos[0].get("total_balance", 0.0))
            else:
                bal_usd = 0.0

        now_iso = self._clock().isoformat(timespec="seconds")
        with self._lock, self._connect() as conn:
            self._set_setting(conn, "balance_usd", f"{bal_usd:.6f}")
            self._set_setting(conn, "balance_at", now_iso)
            conn.commit()
        self._balance_fetched_mono = now_mono
        return {"balance_usd": round(bal_usd, 4), "balance_at": now_iso, "cached": False}

    def summary(self) -> dict[str, Any]:
        now = self._clock()
        today_str = now.strftime("%Y-%m-%d")
        month_prefix = now.strftime("%Y-%m")
        prices = get_pricing_config()

        with self._lock, self._connect() as conn:
            cutoff, after_id = self._today_cutoff(conn, now)
            cap = float(self._get_setting(conn, "daily_budget_usd", str(DEFAULT_DAILY_BUDGET_USD)))
            auto_fb = self._get_setting(conn, "auto_fallback_local_only", "true").lower() in ("true", "1", "yes")
            mode = self._get_setting(conn, "routing_mode", "local_first")
            b_raw = self._get_setting(conn, "balance_usd", "")
            b_at = self._get_setting(conn, "balance_at", "")
            bal_usd = round(float(b_raw), 4) if b_raw else None

            row_today = conn.execute(
                """
                SELECT COALESCE(SUM(cost_usd), 0.0) AS usd,
                       COALESCE(SUM(hit), 0) AS hit,
                       COALESCE(SUM(miss), 0) AS miss,
                       COALESCE(SUM(out), 0) AS out,
                       COUNT(*) AS cnt
                FROM calls WHERE ts >= ? AND id > ?
                """,
                (cutoff, after_id),
            ).fetchone()
            t_usd = float(row_today["usd"]) if row_today else 0.0
            tokens = {
                "hit": int(row_today["hit"]) if row_today else 0,
                "miss": int(row_today["miss"]) if row_today else 0,
                "out": int(row_today["out"]) if row_today else 0,
            }
            ds_calls_today = int(row_today["cnt"]) if row_today else 0

            row_month = conn.execute(
                "SELECT COALESCE(SUM(cost_usd), 0.0) AS usd FROM calls WHERE substr(ts, 1, 7) = ?",
                (month_prefix,),
            ).fetchone()
            m_usd = float(row_month["usd"]) if row_month else 0.0

            days7: list[dict[str, Any]] = []
            for d_off in range(6, -1, -1):
                day_d = (now - timedelta(days=d_off)).strftime("%Y-%m-%d")
                r_d = conn.execute(
                    "SELECT COALESCE(SUM(cost_usd), 0.0) AS usd FROM calls WHERE substr(ts, 1, 10) = ?",
                    (day_d,),
                ).fetchone()
                days7.append({"date": day_d, "usd": round(float(r_d["usd"]) if r_d else 0.0, 6)})

            ledger_rows = conn.execute(
                """
                SELECT id, ts, turn_id, model, route_mode, reason, hit, miss, out, usage_source, cost_usd
                FROM calls ORDER BY id DESC LIMIT 100
                """
            ).fetchall()
            ledger = [
                {
                    "id": int(r["id"]),
                    "timestamp": str(r["ts"]),
                    "turn_id": int(r["turn_id"]),
                    "model": str(r["model"]),
                    "route_mode": str(r["route_mode"]),
                    "reason": str(r["reason"]),
                    "prompt_cache_hit_tokens": int(r["hit"]),
                    "prompt_cache_miss_tokens": int(r["miss"]),
                    "completion_tokens": int(r["out"]),
                    "usage_source": str(r["usage_source"]),
                    "cost_usd": float(r["cost_usd"]),
                }
                for r in ledger_rows
            ]

            local_turns = self._local_turns_today if self._local_turns_date == today_str else 0

        locked = auto_fb and (t_usd >= cap)
        return {
            "balance_usd": bal_usd,
            "balance_at": b_at,
            "today_usd": round(t_usd, 6),
            "month_usd": round(m_usd, 6),
            "cap_usd": round(cap, 4),
            "auto_fallback": auto_fb,
            "locked": locked,
            "mode": mode,
            "tokens": tokens,
            "ds_calls_today": ds_calls_today,
            "local_turns_today": local_turns,
            "days7": days7,
            "prices": prices,
            "ledger": ledger,
        }

    def export_csv(self) -> str:
        """Export full ledger as UTF-8 BOM CSV."""
        buf = io.StringIO()
        buf.write("\ufeff")
        writer = csv.writer(buf)
        writer.writerow([
            "timestamp",
            "turn_id",
            "model",
            "route_mode",
            "reason",
            "prompt_cache_hit_tokens",
            "prompt_cache_miss_tokens",
            "completion_tokens",
            "usage_source",
            "cost_usd",
        ])
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT ts, turn_id, model, route_mode, reason, hit, miss, out, usage_source, cost_usd FROM calls ORDER BY id DESC"
            ).fetchall()
            for r in rows:
                writer.writerow([
                    r["ts"],
                    r["turn_id"],
                    r["model"],
                    r["route_mode"],
                    r["reason"],
                    r["hit"],
                    r["miss"],
                    r["out"],
                    r["usage_source"],
                    f"{float(r['cost_usd']):.6f}",
                ])
        return buf.getvalue()


class TurnHistoryBuffer:
    """Thread-safe ring buffer (200 turns) for GET /internal/ai/turns?since_id=."""

    def __init__(self, maxlen: int = 200) -> None:
        self._lock = threading.Lock()
        self._next_id = 1
        self._turns: deque[dict[str, Any]] = deque(maxlen=maxlen)

    def reserve_id(self) -> int:
        with self._lock:
            tid = self._next_id
            self._next_id += 1
            return tid

    def append(self, turn: dict[str, Any], *, turn_id: int | None = None) -> dict[str, Any]:
        with self._lock:
            item = dict(turn)
            if turn_id is not None:
                item["id"] = int(turn_id)
                if int(turn_id) >= self._next_id:
                    self._next_id = int(turn_id) + 1
            else:
                item["id"] = self._next_id
                self._next_id += 1
            if "ts" not in item:
                item["ts"] = datetime.now(TZ_VN).isoformat(timespec="seconds")
            self._turns.appendleft(item)
            return item

    def list_since(self, since_id: int = 0) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(t) for t in self._turns if int(t.get("id", 0)) > since_id]


_LEDGER_LOCK = threading.Lock()
_DEFAULT_LEDGER: CostLedger | None = None
_TURN_HISTORY = TurnHistoryBuffer(maxlen=200)


def get_cost_ledger() -> CostLedger:
    global _DEFAULT_LEDGER
    with _LEDGER_LOCK:
        if _DEFAULT_LEDGER is None:
            _DEFAULT_LEDGER = CostLedger()
        return _DEFAULT_LEDGER


def get_turn_history() -> TurnHistoryBuffer:
    return _TURN_HISTORY
