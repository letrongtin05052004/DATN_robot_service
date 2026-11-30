"""Unit tests for Task 5: StateStore STALE thresholds & MockRobotBackend."""

from __future__ import annotations

import json
from pathlib import Path
import pytest

from cdt14_dashboard.audit import AuditLogger
from cdt14_dashboard.mock import MockRobotBackend
from cdt14_dashboard.state import StateStore


class FakeClock:
    def __init__(self, t: float = 100.0) -> None:
        self.t = t

    def __call__(self) -> float:
        return self.t

    def advance(self, dt: float) -> None:
        self.t += dt


def test_stale_thresholds_match_spec_4_7():
    clock = FakeClock()
    st = StateStore(clock=clock)
    for src in ("esp32", "odom", "scan", "tf", "battery", "vision", "audio", "ai"):
        st.mark_rx(src)
        assert st.is_stale(src) is False

    clock.advance(0.65)
    assert st.is_stale("esp32") is True  # > 0.60s (5Hz /adam/telemetry errata)
    assert st.is_stale("odom") is True   # > 0.50s
    assert st.is_stale("tf") is True     # > 0.50s
    assert st.is_stale("scan") is False  # <= 1.00s

    clock.advance(0.45)  # 1.10s total
    assert st.is_stale("scan") is True

    clock.advance(2.00)  # 3.10s total
    assert st.is_stale("vision") is True
    assert st.is_stale("ai") is True
    assert st.is_stale("battery") is False  # <= 5.00s

    clock.advance(2.10)  # 5.20s total
    assert st.is_stale("battery") is True
    assert st.is_stale("audio") is False  # <= 15.00s

    clock.advance(10.0)  # 15.20s total
    assert st.is_stale("audio") is True


def test_telemetry_frame_schema_and_size_under_3kb(tmp_path: Path):
    st = StateStore()
    mock = MockRobotBackend(st, AuditLogger(tmp_path))
    mock.step_physics(0.1)
    # Inject NaN to ensure sanitization works
    st.pose["x"] = float("nan")
    frame = st.build_telemetry_frame(
        seq=1,
        state_meta={"mode": "MANUAL", "estop": False, "lease": {"holder": "CDT14", "lease_id": "L-1234"}, "backup_8899": False},
    )
    raw = json.dumps(frame, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    assert len(raw) <= 3072
    assert frame["pose"]["x"] == 0.0
    assert len(frame["scan"]["r_cm"]) == 180
    for key in ("t", "seq", "ts", "state", "pose", "vel", "scan", "collision", "battery", "nav", "health", "vision", "audio", "cost"):
        assert key in frame


@pytest.mark.asyncio
async def test_mock_backend_nav_goto_cancel_and_cost_guardrail(tmp_path: Path):
    st = StateStore()
    mock = MockRobotBackend(st, AuditLogger(tmp_path))
    res = await mock.goto(name="X03.01A")
    assert res["state"] == "PLANNING"
    assert st.nav["state"] == "NAVIGATING"

    await mock.cancel_nav("operator")
    assert st.nav["state"] == "CANCELED"

    # local_only blocks DeepSeek even on complex query
    mock.set_routing_mode("local_only")
    t1 = mock.inject_ai_text("So sánh ngành Cơ điện tử và Tự động hóa")
    assert t1["route"]["provider"] == "qwen"
    assert t1["route"]["blocked"] is True
    assert t1["cost_usd"] == 0.0

    # Budget exceeded + auto_fallback blocks DeepSeek in local_first
    mock.set_routing_mode("local_first")
    mock.set_budget(daily_budget_usd=0.01, auto_fallback_local_only=True)
    t2 = mock.inject_ai_text("So sánh phòng lab và thư viện")
    assert t2["route"]["provider"] == "qwen"
    assert t2["route"]["blocked"] is True
    assert t2["cost_usd"] == 0.0

    # Disabling auto_fallback allows DeepSeek
    mock.set_budget(daily_budget_usd=0.01, auto_fallback_local_only=False)
    t3 = mock.inject_ai_text("So sánh phòng lab và thư viện")
    assert t3["route"]["provider"] == "deepseek"
    assert t3["cost_usd"] > 0.0
