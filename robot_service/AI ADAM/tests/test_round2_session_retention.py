import time

from src.conversation.session_manager import SessionManager


def test_transcript_retains_all_50_pairs_in_same_session():
    manager = SessionManager(max_turns=6, idle_timeout=45.0)
    session_id = manager.start_session().session_id
    for i in range(50):
        manager.add_message("user", f"user-{i}")
        manager.add_message("assistant", f"assistant-{i}")
    transcript = manager.get_transcript()
    assert len(transcript) == 100
    assert transcript[0]["content"] == "user-0"
    assert transcript[-1]["content"] == "assistant-49"
    contents = [e["content"] for e in transcript]
    assert contents == [
        content
        for i in range(50)
        for content in (f"user-{i}", f"assistant-{i}")
    ]
    assert manager.get_state().session_id == session_id


def test_recent_view_bounded_but_transcript_unbounded():
    manager = SessionManager(max_turns=2, idle_timeout=45.0)
    manager.start_session()
    for i in range(50):
        manager.add_message("user", f"u{i}")
        manager.add_message("assistant", f"a{i}")
    state = manager.get_state()
    assert len(state.message_history) == manager.max_messages == 4
    assert state.message_history[-1]["content"] == "a49"
    assert len(state.session_transcript) == 100
    assert state.session_transcript[0]["content"] == "u0"
    assert state.session_transcript[-1]["content"] == "a49"


def test_first_and_last_content_retained():
    manager = SessionManager(max_turns=6)
    manager.start_session()
    for i in range(60):
        manager.add_message("user", f"q{i}")
        manager.add_message("assistant", f"r{i}")
    transcript = manager.get_transcript()
    assert transcript[0]["content"] == "q0"
    assert transcript[-1]["content"] == "r59"


def test_recent_history_metadata_annotation_present_on_shared_entry():
    manager = SessionManager(max_turns=6)
    manager.start_session()
    manager.add_message("user", "hello")
    shared = manager.get_state().session_transcript[-1]
    recent = manager.get_state().message_history[-1]
    shared["metadata"] = {"source": "voice"}
    assert recent.get("metadata") == {"source": "voice"}
    assert manager.get_state().session_transcript[-1]["metadata"] == {"source": "voice"}


def test_get_transcript_returns_deepcopy_snapshot():
    manager = SessionManager(max_turns=6)
    manager.start_session()
    manager.add_message("user", "alpha")
    snapshot = manager.get_transcript()
    snapshot[0]["content"] = "mutated"
    snapshot.append({"role": "user", "content": "injected"})
    fresh = manager.get_transcript()
    assert fresh[0]["content"] == "alpha"
    assert len(fresh) == 1


def test_get_transcript_inactive_returns_empty_without_creating_session():
    manager = SessionManager(max_turns=6)
    assert manager.get_state() is None
    assert manager.get_transcript() == []
    assert manager.get_state() is None


def test_end_session_clears_transcript_and_pending():
    manager = SessionManager(max_turns=6)
    manager.start_session()
    manager.add_message("user", "secret")
    state = manager.get_state()
    state.pending_clarification = {"prompt": "which room?"}
    manager.end_session("ended")
    assert manager.get_state() is None
    assert manager.get_transcript() == []
    assert len(state.session_transcript) == 0
    assert state.pending_clarification is None


def test_replacement_clears_transcript_and_pending():
    manager = SessionManager(max_turns=6)
    manager.start_session()
    manager.add_message("user", "old-secret")
    old = manager.get_state()
    old.pending_clarification = {"prompt": "clarify"}
    manager.start_session(force_new=True)
    new_state = manager.get_state()
    assert new_state is not old
    assert len(new_state.session_transcript) == 0
    assert new_state.pending_clarification is None
    assert len(old.session_transcript) == 0
    assert old.pending_clarification is None


def test_getter_does_not_create_session():
    manager = SessionManager(max_turns=6)
    for _ in range(3):
        assert manager.get_transcript() == []
        assert manager.get_state() is None


def test_max_messages_contract_unchanged():
    manager = SessionManager(max_turns=5)
    assert manager.max_messages == 10
    manager2 = SessionManager(max_turns=1)
    assert manager2.max_messages == 2


def test_transcript_survives_long_session_with_metadata_retention():
    manager = SessionManager(max_turns=3)
    manager.start_session()
    for i in range(50):
        manager.add_message("user", f"u{i}")
        manager.add_message("assistant", f"a{i}")
    transcript = manager.get_transcript()
    assert len(transcript) == 100
    assert transcript[0]["role"] == "user"
    assert transcript[-1]["role"] == "assistant"
    assert all("timestamp" in e and "role" in e and "content" in e for e in transcript)


def test_refusals_and_clarifications_are_stored():
    manager = SessionManager(max_turns=6)
    manager.start_session()
    manager.add_message("user", "hãy mở cửa")
    manager.add_message("assistant", "Xin lỗi, tôi không có quyền đó.")
    manager.add_message("user", "phòng nào?")
    manager.add_message("assistant", "Bạn muốn phòng nào?")
    transcript = manager.get_transcript()
    assert len(transcript) == 4
    assert "không có quyền" in transcript[1]["content"]
    assert "phòng nào" in transcript[3]["content"]
