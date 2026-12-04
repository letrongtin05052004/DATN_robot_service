from __future__ import annotations

from cdt14_dashboard.supervisor.announcer import Announcer
from cdt14_dashboard.supervisor.messages_vi import FAULT_MESSAGES_VI, get_fault_messages


class FakeClock:
    def __init__(self, t: float = 100.0) -> None:
        self.t = t

    def __call__(self) -> float:
        return self.t

    def advance(self, dt: float) -> None:
        self.t += dt


def test_all_vietnamese_guest_tts_messages_within_200_chars():
    for key in FAULT_MESSAGES_VI:
        guest, tech = get_fault_messages(key)
        assert 10 <= len(guest) <= 200, f"{key} guest TTS too long: {len(guest)}"
        assert len(tech) > 10


def test_announcer_silent_soft_and_per_code_plus_global_rate_limits():
    clk = FakeClock(100.0)
    sent: list[str] = []
    ann = Announcer(lambda txt: (sent.append(txt) or True), clock=clk, enabled=True)

    # SOFT auto-recovered is strictly silent
    assert ann.notify("esp:WATCHDOG", "SOFT") == (False, "SILENT_SOFT")
    assert sent == []

    # HARD fires immediately (t=0)
    assert ann.notify("esp:BOTH_PULSES_LOST", "HARD") == (True, "SENT")
    assert len(sent) == 1

    # Different key blocked within global 20s cap
    clk.advance(10.0)
    assert ann.notify("batt:low", "HARD") == (False, "RATE_LIMITED_GLOBAL")

    # Same key blocked before +60s
    clk.advance(30.0)  # t=+40s
    assert ann.notify("esp:BOTH_PULSES_LOST", "HARD") == (False, "RATE_LIMITED_KEY")

    # Same key allowed at +60s
    clk.advance(21.0)  # t=+61s
    assert ann.notify("esp:BOTH_PULSES_LOST", "HARD") == (True, "SENT")
    assert len(sent) == 2

    # Same key blocked until +180s from first
    clk.advance(60.0)  # t=+121s
    assert ann.notify("esp:BOTH_PULSES_LOST", "HARD") == (False, "RATE_LIMITED_KEY")
    clk.advance(60.0)  # t=+181s
    assert ann.notify("esp:BOTH_PULSES_LOST", "HARD") == (True, "SENT")
    assert len(sent) == 3

    # After 3rd alert, repeats max once per 600s
    clk.advance(300.0)
    assert ann.notify("esp:BOTH_PULSES_LOST", "HARD") == (False, "RATE_LIMITED_KEY")
    clk.advance(301.0)
    assert ann.notify("esp:BOTH_PULSES_LOST", "HARD") == (True, "SENT")


def test_announcer_defers_while_speaking_unless_hard_while_moving_and_fails_soft():
    clk = FakeClock(100.0)
    ann = Announcer(lambda _txt: True, clock=clk, enabled=True)

    assert ann.notify("LOCALIZATION_LOST", "NEEDS_HUMAN", moving=False, audio_speaking=True) == (
        False,
        "DEFERRED_SPEAKING",
    )
    assert ann.notify("esp:STALL1", "HARD", moving=True, audio_speaking=True) == (True, "SENT")

    # Fail-soft when cloud TTS / internet is offline
    clk.advance(30.0)
    ann_err = Announcer(lambda _txt: (_ for _ in ()).throw(ConnectionError("offline")), clock=clk, enabled=True)
    assert ann_err.notify("batt:low", "HARD") == (False, "TTS_SEND_FAILED")
