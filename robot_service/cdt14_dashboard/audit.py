"""Append-only daily-rotated JSONL audit logger for CDT14 Dashboard."""

from __future__ import annotations

from datetime import datetime, timedelta
import json
from pathlib import Path
import threading
from typing import Any
from zoneinfo import ZoneInfo

TZ_VN = ZoneInfo("Asia/Ho_Chi_Minh")


class AuditLogger:
    """Thread-safe JSONL audit logger storing files in var/audit-YYYYMMDD.jsonl."""

    def __init__(self, var_dir: Path, retention_days: int = 30, max_bytes: int = 10_000_000) -> None:
        self.var_dir = Path(var_dir)
        self.retention_days = retention_days
        self.max_bytes = max(1024, int(max_bytes))
        self._lock = threading.Lock()
        self._recent: list[dict[str, Any]] = []
        self._recent_max = 500
        self.var_dir.mkdir(parents=True, exist_ok=True)

    def _rotate_if_oversized(self, path: Path) -> None:
        """Rotate active daily audit file if it exceeds max_bytes (audit-YYYYMMDD.1.jsonl ...)."""
        try:
            if not path.exists() or path.stat().st_size < self.max_bytes:
                return
            stem = path.stem  # audit-YYYYMMDD
            idx = 1
            while (self.var_dir / f"{stem}.{idx}.jsonl").exists():
                idx += 1
            path.rename(self.var_dir / f"{stem}.{idx}.jsonl")
        except OSError:
            pass

    def _now(self) -> datetime:
        return datetime.now(TZ_VN)

    def _file_for(self, dt: datetime) -> Path:
        return self.var_dir / f"audit-{dt.strftime('%Y%m%d')}.jsonl"

    def record(
        self,
        *,
        user: str,
        role: str,
        ip: str,
        action: str,
        args: dict[str, Any] | None = None,
        result: str = "ok",
        lease: str | None = None,
    ) -> dict[str, Any]:
        now = self._now()
        entry: dict[str, Any] = {
            "ts": now.isoformat(timespec="milliseconds"),
            "user": user,
            "role": role,
            "ip": ip,
            "action": action,
            "args": args if args is not None else {},
            "result": result,
            "lease": lease,
        }
        line = json.dumps(entry, ensure_ascii=False, separators=(",", ":"))
        path = self._file_for(now)
        with self._lock:
            self._rotate_if_oversized(path)
            with path.open("a", encoding="utf-8") as fh:
                fh.write(line + "\n")
            self._recent.append(entry)
            if len(self._recent) > self._recent_max:
                self._recent = self._recent[-self._recent_max :]
        return entry

    def recent(self, limit: int = 100) -> list[dict[str, Any]]:
        with self._lock:
            return list(self._recent[-limit:])

    def prune_old_files(self) -> int:
        """Delete audit files older than retention_days. Returns number deleted."""
        cutoff = (self._now() - timedelta(days=self.retention_days)).strftime("%Y%m%d")
        removed = 0
        with self._lock:
            for p in self.var_dir.glob("audit-*.jsonl"):
                day_part = p.stem.removeprefix("audit-").split(".", 1)[0]
                if len(day_part) == 8 and day_part.isdigit() and day_part < cutoff:
                    p.unlink(missing_ok=True)
                    removed += 1
        return removed
