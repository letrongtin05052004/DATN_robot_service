"""Lifecycle tests for thread-safe voice query publish/claim API."""

import os
import sys
import threading

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import camera_server  # noqa: E402


@pytest.fixture(autouse=True)
def isolated_state(monkeypatch):
    """Reset STATE and mock publish_audio_status for each test."""
    with camera_server.STATE_LOCK:
        camera_server.STATE["voice_query"] = ""
        camera_server.STATE["thinking"] = False
        camera_server.STATE["speaking"] = False
    published = []
    monkeypatch.setattr(
        camera_server, "publish_audio_status", lambda status: published.append(status)
    )
    yield published
    with camera_server.STATE_LOCK:
        camera_server.STATE["voice_query"] = ""
        camera_server.STATE["thinking"] = False
        camera_server.STATE["speaking"] = False


def test_publish_accepts_when_idle():
    assert camera_server.publish_voice_query("  xin chao  ") is True
    with camera_server.STATE_LOCK:
        assert camera_server.STATE["voice_query"] == "xin chao"


def test_publish_rejects_empty_and_non_string():
    assert camera_server.publish_voice_query("") is False
    assert camera_server.publish_voice_query("   ") is False
    assert camera_server.publish_voice_query(None) is False
    assert camera_server.publish_voice_query(123) is False
    with camera_server.STATE_LOCK:
        assert camera_server.STATE["voice_query"] == ""


def test_pending_query_not_overwritten():
    assert camera_server.publish_voice_query("first") is True
    assert camera_server.publish_voice_query("second") is False
    with camera_server.STATE_LOCK:
        assert camera_server.STATE["voice_query"] == "first"


def test_publish_rejected_while_thinking():
    with camera_server.STATE_LOCK:
        camera_server.STATE["thinking"] = True
    assert camera_server.publish_voice_query("hello") is False
    with camera_server.STATE_LOCK:
        assert camera_server.STATE["voice_query"] == ""


def test_publish_rejected_while_speaking():
    with camera_server.STATE_LOCK:
        camera_server.STATE["speaking"] = True
    assert camera_server.publish_voice_query("hello") is False
    with camera_server.STATE_LOCK:
        assert camera_server.STATE["voice_query"] == ""


def test_claim_clears_and_sets_thinking_atomically(isolated_state):
    assert camera_server.publish_voice_query("cau hoi") is True
    claimed = camera_server.claim_voice_query()
    assert claimed == "cau hoi"
    with camera_server.STATE_LOCK:
        assert camera_server.STATE["voice_query"] == ""
        assert camera_server.STATE["thinking"] is True
    assert isolated_state == ["thinking"]


def test_claim_returns_empty_when_no_pending(isolated_state):
    assert camera_server.claim_voice_query() == ""
    with camera_server.STATE_LOCK:
        assert camera_server.STATE["thinking"] is False
    assert isolated_state == []


def test_same_query_allowed_again_after_idle():
    assert camera_server.publish_voice_query("lap lai") is True
    assert camera_server.claim_voice_query() == "lap lai"
    camera_server.set_thinking(False)
    assert camera_server.publish_voice_query("lap lai") is True
    with camera_server.STATE_LOCK:
        assert camera_server.STATE["voice_query"] == "lap lai"


def test_claim_is_atomic_under_concurrency():
    assert camera_server.publish_voice_query("only once") is True
    results = []
    barrier = threading.Barrier(4)

    def worker():
        barrier.wait()
        results.append(camera_server.claim_voice_query())

    threads = [threading.Thread(target=worker) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert results.count("only once") == 1
    assert results.count("") == 3
    with camera_server.STATE_LOCK:
        assert camera_server.STATE["voice_query"] == ""
        assert camera_server.STATE["thinking"] is True
