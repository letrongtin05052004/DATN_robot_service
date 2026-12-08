"""Mock robot backend for Phase 1 development, UI verification, and pytest."""

from __future__ import annotations

from collections import deque
import csv
from datetime import datetime, timedelta
import hashlib
import io
import math
import re
import struct
import time
import unicodedata
from typing import Any
from zoneinfo import ZoneInfo
import zlib

from .audit import AuditLogger
from .state import StateStore
from .waypoints import WAYPOINT_NAME_RE, load_static_map_png, load_waypoints_yaml

TZ_VN = ZoneInfo("Asia/Ho_Chi_Minh")

# Matches AI ADAM/src/llm_router.py COMPLEX_PATTERNS
COMPLEX_PATTERNS = (
    "so sanh",
    "phan biet",
    "phan tich",
    "danh gia",
    "tong hop",
    "giai thich chi tiet",
    "tai sao",
    "uu nhuoc diem",
    "khac nhau",
    "nen chon",
    "lo trinh",
    "ke hoach",
    "tu van",
)
PRICE_HIT_PER_M = 0.028
PRICE_MISS_PER_M = 0.28
PRICE_OUT_PER_M = 0.42
USD_VND_RATE = 25_400

ROOM_W = 7.0
ROOM_H = 5.0
OBSTACLES = [
    (0.0, 4.4, 0.9, 5.0, "kệ"),
    (2.0, 3.2, 3.4, 4.0, "bàn"),
    (1.0, 1.0, 1.6, 1.5, "thùng"),
    (4.4, 2.0, 4.9, 2.5, "cột"),
    (5.6, 0.0, 7.0, 0.65, "tủ"),
]


def _strip_accents(text: str) -> str:
    s = unicodedata.normalize("NFD", text.lower())
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    return s.replace("đ", "d")


def _make_grayscale_png(width: int, height: int, pixels: bytes) -> bytes:
    """Encode an 8-bit grayscale PNG using stdlib zlib/struct."""
    def chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    raw = bytearray()
    for y in range(height):
        raw.append(0)
        raw.extend(pixels[y * width : (y + 1) * width])
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(bytes(raw), 6))
        + chunk(b"IEND", b"")
    )


class MockRobotBackend:
    """Simulates ADAM kinematics, LiDAR, Nav2, Vision, Audio, AI Router & DeepSeek Cost."""

    def __init__(self, state: StateStore, audit: AuditLogger) -> None:
        self.state = state
        self.audit = audit
        loaded_wps = load_waypoints_yaml()
        self.map_id: str = loaded_wps.get("map_id") or "floor_x3_map"
        if loaded_wps.get("waypoints"):
            self.waypoints: dict[str, dict[str, Any]] = dict(loaded_wps["waypoints"])
        else:
            self.waypoints = {
                "home": {"name": "Trạm sạc (Home)", "pose": [0.80, 2.50, 0.0], "clearance_m": 0.45},
                "diem_1": {"name": "Phòng thí nghiệm AIoT", "pose": [5.80, 4.00, 1.57], "clearance_m": 0.50},
                "diem_2": {"name": "Khu trưng bày CĐT", "pose": [6.00, 1.40, -1.57], "clearance_m": 0.48},
            }
        home_wp = self.waypoints.get("home")
        if home_wp and len(home_wp.get("pose", [])) == 3:
            hp = home_wp["pose"]
            self.state.pose["x"] = float(hp[0])
            self.state.pose["y"] = float(hp[1])
            self.state.pose["yaw"] = float(hp[2])
        self._cmd_vx = 0.0
        self._cmd_wz = 0.0
        self._goal: dict[str, Any] | None = None
        self._paused_goal: dict[str, Any] | None = None
        self._nav_t0: float = 0.0
        self.nav_history: list[dict[str, Any]] = []
        self.logs: deque[dict[str, Any]] = deque(maxlen=2000)
        self._pending_logs: list[dict[str, Any]] = []
        self.camera_stream_enabled: bool = True
        self.fault: str = "none"

        # AI & DeepSeek cost state
        self.routing_mode: str = "local_first"
        self.balance_usd: float = 4.82
        self.balance_at: str = datetime.now(TZ_VN).isoformat(timespec="seconds")
        self.daily_budget_usd: float = 0.045
        self.auto_fallback_local_only: bool = True
        self.today_usd: float = 0.0421
        self.month_usd: float = 0.618
        self.ds_calls_today: int = 38
        self.local_turns_today: int = 114
        self.tokens_today: dict[str, int] = {"hit": 52400, "miss": 134100, "out": 10000}
        self.days7: list[dict[str, Any]] = self._init_days7()
        self.turns: list[dict[str, Any]] = self._init_turns()
        self.ledger: list[dict[str, Any]] = self._init_ledger()
        self._next_turn_id = len(self.turns) + 1
        self._person_t = 0.0

        static_map = load_static_map_png()
        if static_map is not None:
            self._map_png, self._map_meta = static_map
            self._map_sha = self._map_meta["sha256"]
            ox, oy = float(self._map_meta["origin"][0]), float(self._map_meta["origin"][1])
            res = float(self._map_meta["resolution"])
            ww = self._map_meta["width"] * res
            wh = self._map_meta["height"] * res
            self._map_bounds = (ox + 0.25, ox + ww - 0.25, oy + 0.25, oy + wh - 0.25)
        else:
            self._map_png, self._map_sha = self._build_map_png()
            self._map_meta = {
                "image": "/api/nav/map.png",
                "resolution": 0.025,
                "origin": [0.0, 0.0, 0.0],
                "width": 280,
                "height": 200,
                "sha256": self._map_sha,
            }
            self._map_bounds = (0.25, ROOM_W - 0.25, 0.25, ROOM_H - 0.25)
        self._mark_all_fresh()
        self.push_log("SYS", "INFO", f"cdt14-gateway mock backend initialized ({self.map_id}, {len(self.waypoints)} rooms)")

    def _init_days7(self) -> list[dict[str, Any]]:
        today = datetime.now(TZ_VN).date()
        vals = [0.021, 0.034, 0.018, 0.029, 0.039, 0.031, self.today_usd]
        return [
            {"date": (today - timedelta(days=6 - i)).isoformat(), "usd": vals[i]}
            for i in range(7)
        ]

    def _init_turns(self) -> list[dict[str, Any]]:
        now = datetime.now(TZ_VN).isoformat(timespec="seconds")
        return [
            {
                "id": 1,
                "ts": now,
                "text": "Xin chào ADAM, khoa Cơ khí ở đâu?",
                "stt": {"engine": "google", "conf": 0.96, "ms": 340},
                "intent": "ask_location",
                "entity": "khoa_co_khi",
                "rag": [{"doc": "iuh_fme_guide.md", "via": "FTS5+Chroma", "score": 0.89}],
                "route": {"mode": "local_first", "provider": "qwen", "reason": "local_default", "fallback": False, "blocked": False},
                "llm": {"model": "qwen2.5:3b", "ms": 840},
                "tts": {"engine": "azure", "ms": 290},
                "usage": None,
                "cost_usd": 0.0,
                "reply": "Khoa Công nghệ Cơ khí nằm tại dãy nhà X, lầu 3 cơ sở chính IUH.",
            },
            {
                "id": 2,
                "ts": now,
                "text": "So sánh ngành Cơ điện tử và Tự động hóa tại IUH?",
                "stt": {"engine": "google", "conf": 0.94, "ms": 380},
                "intent": "ask_analysis",
                "entity": "cdt_vs_tdh",
                "rag": [{"doc": "fme_programs.md", "via": "FTS5+Chroma", "score": 0.86}],
                "route": {"mode": "local_first", "provider": "deepseek", "reason": "complex_pattern:so sanh", "fallback": False, "blocked": False},
                "llm": {"model": "deepseek-flash", "ms": 1240},
                "tts": {"engine": "azure", "ms": 310},
                "usage": {"hit": 640, "miss": 1720, "out": 180, "source": "api"},
                "cost_usd": 0.000575,
                "reply": "Hai ngành chung nền tảng mạch và lập trình; Cơ điện tử mạnh về cơ khí–điều khiển tích hợp còn Tự động hóa chuyên sâu PLC/SCADA.",
            },
        ]

    def _init_ledger(self) -> list[dict[str, Any]]:
        return [
            {
                "timestamp": self.turns[1]["ts"],
                "turn_id": 2,
                "model": "deepseek-flash",
                "route_mode": "local_first",
                "reason": "complex_pattern:so sanh",
                "prompt_cache_hit_tokens": 640,
                "prompt_cache_miss_tokens": 1720,
                "completion_tokens": 180,
                "usage_source": "api",
                "cost_usd": 0.000575,
                "cost_vnd": round(0.000575 * USD_VND_RATE),
            }
        ]

    def _build_map_png(self) -> tuple[bytes, str]:
        w, h = 280, 200
        res = ROOM_W / w
        buf = bytearray(b"\xfa" * (w * h))
        for y in range(h):
            wy = ROOM_H - (y + 0.5) * res
            for x in range(w):
                wx = (x + 0.5) * res
                if x < 2 or y < 2 or x >= w - 2 or y >= h - 2:
                    buf[y * w + x] = 30
                    continue
                for ox1, oy1, ox2, oy2, _ in OBSTACLES:
                    if ox1 <= wx <= ox2 and oy1 <= wy <= oy2:
                        buf[y * w + x] = 40
                        break
        png = _make_grayscale_png(w, h, bytes(buf))
        sha = hashlib.sha256(png).hexdigest()[:16]
        return png, sha

    def map_metadata(self) -> dict[str, Any]:
        return dict(self._map_meta)

    def map_png_bytes(self) -> bytes:
        return self._map_png

    def push_log(self, src: str, lv: str, msg: str) -> dict[str, Any]:
        item = {
            "ts": datetime.now(TZ_VN).strftime("%H:%M:%S.%f")[:-3],
            "src": src,
            "lv": lv,
            "msg": msg,
        }
        self.logs.append(item)
        self._pending_logs.append(item)
        return item

    def drain_pending_logs(self, limit: int = 50) -> list[dict[str, Any]]:
        out = self._pending_logs[:limit]
        self._pending_logs = self._pending_logs[limit:]
        return out

    def _mark_all_fresh(self) -> None:
        for src in ("esp32", "odom", "scan", "tf", "amcl", "battery", "vision", "audio", "ai"):
            self.state.mark_rx(src)

    def publish_twist(self, vx: float, wz: float) -> None:
        self._cmd_vx = float(vx)
        self._cmd_wz = float(wz)

    async def robot_estop(self) -> bool:
        self._cmd_vx = 0.0
        self._cmd_wz = 0.0
        self.push_log("ESP32", "WARN", "E-STOP acknowledged by mock adam_spine")
        return True

    async def robot_reset_estop(self) -> tuple[bool, str]:
        self.push_log("ESP32", "INFO", "E-STOP reset acknowledged (LiDAR clear)")
        return True, "OK"

    async def cancel_nav(self, reason: str) -> None:
        if self._goal is not None:
            name = self._goal["name"]
            if reason == "estop":
                self._paused_goal = dict(self._goal)
                self.state.nav["state"] = "PAUSED_ESTOP"
            else:
                self._paused_goal = None
                self.state.nav["state"] = "CANCELED"
                self.state.nav["path"] = []
                self.nav_history.insert(0, {
                    "goal": name,
                    "result": "CANCELED",
                    "t": round(time.monotonic() - self._nav_t0, 1),
                    "traveled_m": round(float(self.state.nav.get("traveled_m") or 0.0), 2),
                    "err_cm": None,
                })
            self._goal = None
            self.push_log("ROS2", "WARN", f"navigate_to_pose: {name} {self.state.nav['state']} ({reason})")

    async def cancel_final(self) -> None:
        return None

    async def goto(self, name: str | None = None, pose: list[float] | None = None) -> dict[str, Any]:
        if name is not None:
            if name not in self.waypoints:
                raise KeyError(f"Không tìm thấy teachpoint '{name}'")
            target_pose = list(self.waypoints[name]["pose"])
            goal_name = name
        elif pose is not None and len(pose) == 3:
            target_pose = [float(p) for p in pose]
            goal_name = "pose_goal"
        else:
            raise ValueError("Cần name hoặc pose [x, y, yaw]")

        self._goal = {"name": goal_name, "x": target_pose[0], "y": target_pose[1], "yaw": target_pose[2]}
        self._paused_goal = None
        self._nav_t0 = time.monotonic()
        self.state.nav["state"] = "NAVIGATING"
        self.state.nav["goal"] = goal_name
        self.state.nav["traveled_m"] = 0.0
        self.state.nav["elapsed_s"] = 0.0
        self.state.nav["recoveries"] = 0
        self.state.nav["path"] = [
            [self.state.pose["x"], self.state.pose["y"]],
            [target_pose[0], target_pose[1]],
        ]
        self.push_log("ROS2", "INFO", f"navigate_to_pose: dispatched goal {goal_name}")
        return {"goal_id": f"G-{int(time.time() * 1000) % 100000}", "state": "PLANNING"}

    async def resume_nav(self) -> dict[str, Any]:
        if self._paused_goal is None:
            raise ValueError("Không có goal nào đang tạm dừng do E-STOP")
        g = self._paused_goal
        return await self.goto(pose=[g["x"], g["y"], g["yaw"]])

    def save_teachpoint(self, name: str) -> dict[str, Any]:
        clean = str(name or "").strip()
        if not WAYPOINT_NAME_RE.match(clean):
            raise ValueError("Tên teachpoint phải theo chuẩn ^[A-Za-z][A-Za-z0-9_.]{1,23}$")
        if abs(self.state.vel["v_meas"]) > 0.02 or abs(self.state.vel["w_meas"]) > 0.05:
            raise ValueError("Robot phải đứng yên khi lưu teachpoint")
        pose = [round(self.state.pose["x"], 3), round(self.state.pose["y"], 3), round(self.state.pose["yaw"], 3)]
        self.waypoints[clean] = {"name": f"Teachpoint {clean}", "pose": pose, "clearance_m": 0.45}
        self.push_log("ROS2", "INFO", f"Saved teachpoint {clean} at {pose}")
        return {"name": clean, "pose": pose}

    def step_physics(self, dt: float = 0.1) -> None:
        """Advance mock robot kinematics, LiDAR, battery, and vision by dt seconds."""
        self._person_t += dt
        if self.fault != "esp":
            self.state.mark_rx("esp32")
            self.state.mark_rx("odom")
        if self.fault != "mqtt":
            self.state.mark_rx("battery")
            self.state.mark_rx("vision")
            self.state.mark_rx("audio")
        self.state.mark_rx("scan")
        self.state.mark_rx("tf")
        self.state.mark_rx("amcl")
        self.state.mark_rx("ai")
        self.state.mark_rx("pi5")

        vx, wz = self._cmd_vx, self._cmd_wz
        if self._goal is not None and self.state.nav["state"] == "NAVIGATING":
            dx = self._goal["x"] - self.state.pose["x"]
            dy = self._goal["y"] - self.state.pose["y"]
            dist = math.hypot(dx, dy)
            self.state.nav["remaining_m"] = dist
            self.state.nav["elapsed_s"] = time.monotonic() - self._nav_t0
            if dist <= 0.08:
                self.state.pose["x"] = self._goal["x"]
                self.state.pose["y"] = self._goal["y"]
                self.state.pose["yaw"] = self._goal["yaw"]
                name = self._goal["name"]
                self._goal = None
                self.state.nav["state"] = "SUCCEEDED"
                self.state.nav["remaining_m"] = 0.0
                self.state.nav["path"] = []
                self.nav_history.insert(0, {
                    "goal": name,
                    "result": "SUCCEEDED",
                    "t": round(self.state.nav["elapsed_s"], 1),
                    "traveled_m": round(float(self.state.nav.get("traveled_m") or 0.0), 2),
                    "err_cm": 3.8,
                })
                self.push_log("ROS2", "INFO", f"navigate_to_pose: {name} SUCCEEDED")
                vx, wz = 0.0, 0.0
            else:
                desired = math.atan2(dy, dx)
                err = math.atan2(math.sin(desired - self.state.pose["yaw"]), math.cos(desired - self._yaw()))
                if abs(err) > 0.25:
                    vx, wz = 0.05, max(-0.6, min(0.6, err * 1.4))
                else:
                    vx, wz = min(0.26, dist * 0.9), max(-0.4, min(0.4, err * 1.2))
                self.state.nav["traveled_m"] += abs(vx) * dt

        xmin, xmax, ymin, ymax = self._map_bounds
        x = max(xmin, min(xmax, self.state.pose["x"] + vx * math.cos(self.state.pose["yaw"]) * dt))
        y = max(ymin, min(ymax, self.state.pose["y"] + vx * math.sin(self.state.pose["yaw"]) * dt))
        yaw = math.atan2(math.sin(self.state.pose["yaw"] + wz * dt), math.cos(self.state.pose["yaw"] + wz * dt))
        self.state.pose["x"] = x
        self.state.pose["y"] = y
        self.state.pose["yaw"] = yaw

        self.state.vel["v_cmd"] = vx
        self.state.vel["w_cmd"] = wz
        self.state.vel["v_meas"] = vx
        self.state.vel["w_meas"] = wz
        self.state.vel["v_l_mmps"] = int(round((vx - wz * 0.16) * 1000))
        self.state.vel["v_r_mmps"] = int(round((vx + wz * 0.16) * 1000))

        # Simple 180-ray room box distance in cm
        r_cm: list[int] = []
        front_min = 8.0
        for i in range(180):
            ang = yaw - math.pi + i * (2 * math.pi / 180.0)
            ca, sa = math.cos(ang), math.sin(ang)
            d = 8.0
            if ca > 1e-4:
                d = min(d, (ROOM_W - x) / ca)
            elif ca < -1e-4:
                d = min(d, (0.0 - x) / ca)
            if sa > 1e-4:
                d = min(d, (ROOM_H - y) / sa)
            elif sa < -1e-4:
                d = min(d, (0.0 - y) / sa)
            d = max(0.15, min(8.0, d))
            if abs(i - 90) <= 15:
                front_min = min(front_min, d)
            r_cm.append(int(round(d * 100)))
        self.state.scan["r_cm"] = r_cm
        self.state.scan["front_min_m"] = front_min
        self.state.collision["state"] = "stop" if front_min < 0.34 else ("slowdown" if front_min < 0.60 else "none")

        # Simulated vision person
        px = 0.50 + 0.15 * math.sin(self._person_t * 0.4)
        self.state.vision["persons"] = [{"id": "A", "bbox": [round(px - 0.1, 3), 0.22, 0.20, 0.62], "score": 0.92}]
        self.state.vision["faces"] = [{
            "bbox": [round(px - 0.045, 3), 0.25, 0.09, 0.12],
            "identity": "Tín",
            "id_score": 0.91,
            "emotion": "happy",
            "emo_score": 0.78,
            "gaze": "robot",
        }]
        self.state.vision["frame_ts"] = datetime.now(TZ_VN).isoformat(timespec="milliseconds")
        self.state.cost = self._cost_brief()

    def _yaw(self) -> float:
        return float(self.state.pose["yaw"])

    # ---- AI & DeepSeek Cost ----
    def is_cost_locked(self) -> bool:
        return bool(self.auto_fallback_local_only and self.today_usd >= self.daily_budget_usd)

    def _cost_brief(self) -> dict[str, Any]:
        pct = self.today_usd / self.daily_budget_usd if self.daily_budget_usd > 0 else 0.0
        return {
            "today_usd": round(self.today_usd, 6),
            "cap_usd": round(self.daily_budget_usd, 4),
            "pct": round(pct, 3),
            "locked": self.is_cost_locked(),
            "mode": self.routing_mode,
        }

    def cost_summary(self) -> dict[str, Any]:
        self.days7[-1]["usd"] = round(self.today_usd, 6)
        return {
            "balance_usd": round(self.balance_usd, 4),
            "balance_at": self.balance_at,
            "today_usd": round(self.today_usd, 6),
            "today_vnd": round(self.today_usd * USD_VND_RATE),
            "month_usd": round(self.month_usd, 4),
            "cap_usd": round(self.daily_budget_usd, 4),
            "auto_fallback": self.auto_fallback_local_only,
            "locked": self.is_cost_locked(),
            "mode": self.routing_mode,
            "tokens": dict(self.tokens_today),
            "ds_calls_today": self.ds_calls_today,
            "local_turns_today": self.local_turns_today,
            "days7": list(self.days7),
            "ledger": list(self.ledger[:50]),
            "prices": {
                "hit_per_m": PRICE_HIT_PER_M,
                "miss_per_m": PRICE_MISS_PER_M,
                "out_per_m": PRICE_OUT_PER_M,
                "usd_vnd_rate": USD_VND_RATE,
            },
        }

    def set_routing_mode(self, mode: str) -> dict[str, Any]:
        if mode not in ("local_first", "local_only", "cloud_first"):
            raise ValueError("Chế độ routing không hợp lệ")
        self.routing_mode = mode
        self.state.cost = self._cost_brief()
        self.push_log("AI", "INFO", f"LLM routing mode -> {mode}")
        return {"mode": self.routing_mode, "locked": self.is_cost_locked()}

    def set_budget(self, daily_budget_usd: float, auto_fallback_local_only: bool) -> dict[str, Any]:
        if not (0.005 <= daily_budget_usd <= 50.0):
            raise ValueError("daily_budget_usd phải trong [0.005, 50.0]")
        self.daily_budget_usd = float(daily_budget_usd)
        self.auto_fallback_local_only = bool(auto_fallback_local_only)
        self.state.cost = self._cost_brief()
        return self.cost_summary()

    def reset_day_cost(self) -> dict[str, Any]:
        self.today_usd = 0.0
        self.ds_calls_today = 0
        self.tokens_today = {"hit": 0, "miss": 0, "out": 0}
        self.days7[-1]["usd"] = 0.0
        self.state.cost = self._cost_brief()
        self.push_log("AI", "INFO", "Daily DeepSeek cost counters reset")
        return self.cost_summary()

    def refresh_balance(self) -> dict[str, Any]:
        self.balance_at = datetime.now(TZ_VN).isoformat(timespec="seconds")
        self.push_log("AI", "INFO", f"GET /user/balance -> {self.balance_usd:.4f} USD")
        return {"balance_usd": round(self.balance_usd, 4), "balance_at": self.balance_at}

    def inject_ai_text(self, text: str) -> dict[str, Any]:
        norm = _strip_accents(text)
        matched = next((p for p in COMPLEX_PATTERNS if p in norm), None)
        wants_cloud = (self.routing_mode == "cloud_first") or (self.routing_mode == "local_first" and matched is not None)
        blocked = False
        reason = f"complex_pattern:{matched}" if matched else ("cloud_first" if self.routing_mode == "cloud_first" else "local_default")

        if self.routing_mode == "local_only":
            if matched:
                blocked = True
                reason = "blocked:local_only"
            wants_cloud = False
        elif wants_cloud and self.is_cost_locked():
            wants_cloud = False
            blocked = True
            reason = "blocked:daily_budget_cap"
            self.push_log("AI", "WARN", "[Cost Guard] cloud blocked: daily_budget_cap")

        now_iso = datetime.now(TZ_VN).isoformat(timespec="seconds")
        tid = self._next_turn_id
        self._next_turn_id += 1

        if wants_cloud:
            hit, miss, out = 620, 1780, 165
            cost = (hit * PRICE_HIT_PER_M + miss * PRICE_MISS_PER_M + out * PRICE_OUT_PER_M) / 1_000_000.0
            self.today_usd += cost
            self.month_usd += cost
            self.balance_usd = max(0.0, self.balance_usd - cost)
            self.ds_calls_today += 1
            self.tokens_today["hit"] += hit
            self.tokens_today["miss"] += miss
            self.tokens_today["out"] += out
            self.days7[-1]["usd"] = round(self.today_usd, 6)
            self.state.cost = self._cost_brief()
            usage = {"hit": hit, "miss": miss, "out": out, "source": "api"}
            provider, model, llm_ms = "deepseek", "deepseek-flash", 1280
            self.ledger.insert(0, {
                "timestamp": now_iso,
                "turn_id": tid,
                "model": model,
                "route_mode": self.routing_mode,
                "reason": reason,
                "prompt_cache_hit_tokens": hit,
                "prompt_cache_miss_tokens": miss,
                "completion_tokens": out,
                "usage_source": "api",
                "cost_usd": round(cost, 6),
                "cost_vnd": round(cost * USD_VND_RATE),
            })
        else:
            cost = 0.0
            self.local_turns_today += 1
            usage = None
            provider, model, llm_ms = "qwen", "qwen2.5:3b", 860

        turn = {
            "id": tid,
            "ts": now_iso,
            "text": text,
            "stt": {"engine": "dashboard_inject", "conf": 1.0, "ms": 0},
            "intent": "ask_analysis" if matched else "ask_general",
            "entity": "iuh_general",
            "rag": [{"doc": "iuh_kb.md", "via": "FTS5+Chroma", "score": 0.85}],
            "route": {"mode": self.routing_mode, "provider": provider, "reason": reason, "fallback": False, "blocked": blocked},
            "llm": {"model": model, "ms": llm_ms},
            "tts": {"engine": "azure", "ms": 280},
            "usage": usage,
            "cost_usd": round(cost, 6),
            "reply": f"[{model}] Đã xử lý yêu cầu: {text[:80]}",
        }
        self.turns.insert(0, turn)
        self.turns = self.turns[:200]
        return turn

    def export_cost_csv(self) -> str:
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
            "cost_vnd",
        ])
        for row in self.ledger:
            writer.writerow([
                row["timestamp"],
                row["turn_id"],
                row["model"],
                row["route_mode"],
                row["reason"],
                row["prompt_cache_hit_tokens"],
                row["prompt_cache_miss_tokens"],
                row["completion_tokens"],
                row["usage_source"],
                f"{row['cost_usd']:.6f}",
                row["cost_vnd"],
            ])
        return buf.getvalue()
