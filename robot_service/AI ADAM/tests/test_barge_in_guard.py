"""Unit tests for AI ADAM/src/barge_in_guard.py (echo guard + input envelope parser)."""

import base64
import json
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.barge_in_guard import (
    POST_ECHO_RECOVERY_PROMPT,
    SelfEchoGuard,
    parse_audio_input_payload,
)


class FakeClock:
    def __init__(self, start: float = 50.0) -> None:
        self.t = start

    def __call__(self) -> float:
        return self.t

    def advance(self, dt: float) -> None:
        self.t += dt


def test_user_repeating_phrase_with_new_intent_is_accepted():
    clk = FakeClock()
    guard = SelfEchoGuard(ttl_s=4.0, clock=clk)
    guard.record_playing_segment(
        "seg_1",
        "Phòng Trưởng Khoa Công nghệ Cơ khí nằm ở lầu ba dãy nhà X, phòng X03.01B bên tay phải cầu thang.",
        turn_id="turn_1",
    )

    is_echo, _reason = guard.is_self_echo("Phòng Trưởng Khoa dẫn mình qua đó đi")
    assert is_echo is False

    is_echo2, _reason2 = guard.is_self_echo("phòng X03.02 ở đâu vậy")
    assert is_echo2 is False


def test_stop_command_whitelist_always_accepted():
    clk = FakeClock()
    guard = SelfEchoGuard(ttl_s=4.0, clock=clk)
    guard.record_playing_segment(
        "seg_2",
        "Nếu anh chị muốn dừng lại thì cứ nói dừng lại hoặc thôi đủ rồi nhé.",
        turn_id="turn_2",
    )

    for cmd in ("Dừng lại", "thôi", "im", "khoan đã", "thôi đủ rồi"):
        is_echo, reason = guard.is_self_echo(cmd)
        assert is_echo is False, f"Stop command {cmd!r} must never be rejected"
        assert reason == "stop_command_whitelist"


def test_verbatim_substring_of_playing_tts_rejected_with_accent_folding_and_recovery():
    clk = FakeClock()
    guard = SelfEchoGuard(ttl_s=4.0, clock=clk)
    guard.record_playing_segment(
        "seg_3",
        "Khoa Công nghệ Cơ khí Trường Đại học Công nghiệp Thành phố Hồ Chí Minh đào tạo ngành Cơ điện tử.",
        turn_id="turn_3",
    )

    # Verbatim echo with different accents / casing
    res = guard.post_echo_action("truong dai hoc cong nghiep thanh pho ho chi minh")
    assert res["action"] == "echo_recover"
    assert res["recovery_prompt"] == POST_ECHO_RECOVERY_PROMPT

    # After 4 s TTL expires, the same text is no longer treated as echo
    clk.advance(4.5)
    res_expired = guard.post_echo_action("truong dai hoc cong nghiep thanh pho ho chi minh")
    assert res_expired["action"] == "accept"


def test_parse_audio_input_payload_envelope_and_legacy_raw_wav():
    raw_wav = b"RIFF\x24\x00\x00\x00WAVEfmt " + b"\x00" * 32
    out_raw, meta_raw = parse_audio_input_payload(raw_wav)
    assert out_raw == raw_wav
    assert meta_raw is None

    env = json.dumps({
        "v": 1,
        "wav_b64": base64.b64encode(raw_wav).decode("ascii"),
        "turn_id": "turn_88",
        "barge_in": {"message_id": "seg_88_0", "ts_ms": 1700000},
    }).encode("utf-8")
    out_env, meta_env = parse_audio_input_payload(env)
    assert out_env == raw_wav
    assert meta_env is not None
    assert meta_env["turn_id"] == "turn_88"
    assert meta_env["barge_in"]["message_id"] == "seg_88_0"
