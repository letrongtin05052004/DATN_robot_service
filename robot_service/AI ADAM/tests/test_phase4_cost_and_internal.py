"""Phase 4 Gate G4 tests for AI ADAM: cost_ledger, D7(b) budget guard, usage callback, skipped_muted ACK."""

from __future__ import annotations

import io
import json
from pathlib import Path
from types import SimpleNamespace
import urllib.error

import pytest

from src.cost_ledger import CostLedger, compute_call_cost_usd
from src.llm_router import DeepSeekClient, ModelRouter


def test_cost_ledger_exact_sum_and_budget_guard_and_csv(tmp_path: Path) -> None:
    ledger = CostLedger(db_path=tmp_path / "cost.sqlite3")
    ledger.set_budget(0.010, auto_fallback_local_only=True)
    assert ledger.is_cloud_locked() is False

    c1 = ledger.record_call(
        model="deepseek-chat",
        route_mode="local_first",
        reason="so sanh",
        usage={"prompt_cache_hit_tokens": 1000, "prompt_cache_miss_tokens": 20000, "completion_tokens": 5000},
        turn_id=1,
        usage_source="api",
    )
    expected_1 = (1000 * 0.028 + 20000 * 0.28 + 5000 * 0.42) / 1_000_000.0
    assert abs(c1["cost_usd"] - expected_1) <= 1e-9

    c2 = ledger.record_call(
        model="deepseek-chat",
        route_mode="cloud_first",
        reason="phan tich",
        usage={"prompt_cache_hit_tokens": 0, "prompt_cache_miss_tokens": 10000, "completion_tokens": 5000},
        turn_id=2,
        usage_source="estimated",
    )
    expected_2 = (10000 * 0.28 + 5000 * 0.42) / 1_000_000.0
    assert abs(c2["cost_usd"] - expected_2) <= 1e-9

    # Total matches sum(usage * price) within <= 1e-9 USD (Gate G4)
    assert abs(ledger.today_usd() - (expected_1 + expected_2)) <= 1e-9

    # Exceeded 0.010 USD cap with auto_fallback=True -> locked
    assert ledger.today_usd() >= 0.010
    assert ledger.is_cloud_locked() is True

    # Disable auto_fallback -> unlocked
    ledger.set_budget(0.010, auto_fallback_local_only=False)
    assert ledger.is_cloud_locked() is False

    # Re-enable auto_fallback & reset_day -> unlocked
    ledger.set_budget(0.010, auto_fallback_local_only=True)
    assert ledger.is_cloud_locked() is True
    ledger.reset_day()
    assert ledger.today_usd() == 0.0
    assert ledger.is_cloud_locked() is False

    # CSV export starts with UTF-8 BOM and has all columns
    csv_txt = ledger.export_csv()
    assert csv_txt.startswith("\ufefftimestamp,turn_id,model,route_mode,reason,prompt_cache_hit_tokens")


def test_balance_refresh_parses_usd_and_never_leaks_api_key(tmp_path: Path) -> None:
    ledger = CostLedger(db_path=tmp_path / "cost.sqlite3")
    secret_key = "sk-SUPERSECRET-DO-NOT-LEAK-99999"

    class _FakeResp:
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False
        def read(self):
            return json.dumps({
                "is_available": True,
                "balance_infos": [{"currency": "USD", "total_balance": "4.5678"}],
            }).encode("utf-8")

    res = ledger.refresh_balance(secret_key, "https://api.deepseek.com", force=True, opener=lambda req, timeout=5.0: _FakeResp())
    assert res["balance_usd"] == 4.5678
    assert secret_key not in json.dumps(res)

    # Error path must NEVER leak api_key
    def _fail_open(req, timeout=5.0):
        raise urllib.error.HTTPError(req.full_url, 401, f"Unauthorized {secret_key}", {}, None)

    with pytest.raises(RuntimeError) as exc_info:
        ledger.refresh_balance(secret_key, "https://api.deepseek.com", force=True, opener=_fail_open)
    assert secret_key not in str(exc_info.value)


def test_deepseek_client_usage_api_and_estimated_and_router_set_mode() -> None:
    recorded: list[tuple[dict, str]] = []
    client = DeepSeekClient(
        api_key="sk-test",
        base_url="https://api.deepseek.com",
        model="deepseek-chat",
        enabled=True,
        on_usage=lambda u, m: recorded.append((u, m)),
    )

    # Stream WITH usage chunk -> usage_source == 'api'
    sse_with_usage = [
        b'data: {"choices":[{"delta":{"content":"Xin chao"}}]}\n',
        b'data: {"choices":[],"usage":{"prompt_tokens":100,"prompt_cache_hit_tokens":40,"prompt_cache_miss_tokens":60,"completion_tokens":12}}\n',
        b"data: [DONE]\n",
    ]

    class _FakeStreamResp:
        def __init__(self, lines):
            self._lines = lines
        def __enter__(self):
            return iter(self._lines)
        def __exit__(self, *a):
            return False

    client._open = lambda _req: _FakeStreamResp(sse_with_usage)  # type: ignore[method-assign]
    out = "".join(client.stream([{"role": "user", "content": "Hello"}]))
    assert out == "Xin chao"
    assert len(recorded) == 1
    assert recorded[0][0]["usage_source"] == "api"
    assert recorded[0][0]["completion_tokens"] == 12

    # Stream WITHOUT usage chunk -> usage_source == 'estimated'
    sse_no_usage = [
        b'data: {"choices":[{"delta":{"content":"Tra loi mau"}}]}\n',
        b"data: [DONE]\n",
    ]
    client._open = lambda _req: _FakeStreamResp(sse_no_usage)  # type: ignore[method-assign]
    out2 = "".join(client.stream([{"role": "user", "content": "Cau hoi test"}]))
    assert out2 == "Tra loi mau"
    assert len(recorded) == 2
    assert recorded[1][0]["usage_source"] == "estimated"

    # ModelRouter.set_mode validation & local_only blocks cloud
    router = ModelRouter(client, mode="local_first")
    assert router.set_mode("local_only") == "local_only"
    assert router.decide("so sanh dong co dien va dong co dot trong").provider == "local"
    assert router.decide("so sanh", force_provider="deepseek").provider == "local"
    with pytest.raises(ValueError):
        router.set_mode("invalid_mode")


def test_d7b_invariant_and_budget_guard_on_is_cloud_allowed(tmp_path: Path) -> None:
    """Gate G4: D7(b) internal entities ALWAYS blocked; budget cap strictly ANDs on top."""
    from src.assistant import AdmissionAssistant

    asst = AdmissionAssistant.__new__(AdmissionAssistant)
    asst.cost_ledger = CostLedger(db_path=tmp_path / "cost.sqlite3")
    asst.cost_ledger.set_budget(0.005, auto_fallback_local_only=True)
    asst.scope_guard = SimpleNamespace(
        classify=lambda _q: SimpleNamespace(allowed=True, matched_domain="co_dien_tu", reason="academic")
    )
    asst._get_db_rooms = lambda: {"phong x03.01", "x03.01"}  # type: ignore[method-assign]
    asst._get_db_staff = lambda: {"nguyen van a"}  # type: ignore[method-assign]
    asst._get_db_majors = lambda: {"cong nghe ky thuat co dien tu"}  # type: ignore[method-assign]
    asst._is_standalone_or_domain_followup_technical = lambda _q: True  # type: ignore[method-assign]
    asst._requires_verified_internal_source = lambda _q: False  # type: ignore[method-assign]

    # 1) Pure academic technical question allowed while under budget
    assert asst.is_cloud_allowed("So sanh dong co buoc va dong co servo") is True

    # 2) Internal room entity ALWAYS blocked even when under budget (D7(b) invariant)
    assert asst.is_cloud_allowed("Phong x03.01 co thiet bi gi?") is False

    # 3) Exceed daily budget -> even pure academic question is blocked!
    asst.cost_ledger.record_call(
        model="deepseek-chat",
        route_mode="local_first",
        reason="test",
        usage={"prompt_cache_hit_tokens": 0, "prompt_cache_miss_tokens": 30000, "completion_tokens": 0},
    )
    assert asst.is_cloud_allowed("So sanh dong co buoc va dong co servo") is False

    # 4) Turn off auto_fallback -> pure academic allowed again, internal entity STILL blocked!
    asst.cost_ledger.set_budget(0.005, auto_fallback_local_only=False)
    assert asst.is_cloud_allowed("So sanh dong co buoc va dong co servo") is True
    assert asst.is_cloud_allowed("Phong x03.01 co thiet bi gi?") is False


def test_camera_server_skipped_muted_ack_does_not_hang() -> None:
    """Spec §6.2: speaker=false sends skipped_muted ACK and wait_for_audio_playback returns True."""
    from src import camera_server as cs

    msg_id = "test_muted_msg_001"
    with cs._ACK_LOCK:
        cs._ACK_RESULTS[msg_id] = {"message_id": msg_id, "status": "skipped_muted"}
    assert cs.wait_for_audio_playback(msg_id, timeout=0.5) is True
