"""Pytest configuration for AI ADAM backend tests.

Ensures that a real Azure Speech key/region present in the developer's
``.env`` (loaded via ``load_dotenv(override=False)``) cannot leak into
Edge-mocked tests and trigger live Azure network calls. The autouse
fixture below blanks ``AZURE_SPEECH_KEY`` and ``AZURE_SPEECH_REGION`` for
every test; tests that explicitly exercise Azure monkeypatch their own
fake key/region on top of this baseline.
"""

from __future__ import annotations

from datetime import datetime

import pytest

from src import time_context


DEFAULT_TEST_NOW = datetime(2026, 12, 7, 9, 30, tzinfo=time_context.VN_TZ)


@pytest.fixture(autouse=True)
def _pin_default_test_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ghim đồng hồ mặc định về Thứ Hai 07/12/2026 09:30 (ICT) để suite ổn định mọi khung giờ."""
    monkeypatch.setattr(time_context, "_clock", lambda: DEFAULT_TEST_NOW)


@pytest.fixture(autouse=True)
def _isolate_azure_speech_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Blank Azure Speech credentials for every test.

    ``load_dotenv(override=False)`` will not overwrite already-set
    environment variables, so setting these to empty strings here
    prevents a real key/region from ``.env`` being used by Edge-mocked
    tests. Explicit Azure tests still monkeypatch their own fake
    key/region inside the test body.
    """
    monkeypatch.setenv("AZURE_SPEECH_KEY", "")
    monkeypatch.setenv("AZURE_SPEECH_REGION", "")
