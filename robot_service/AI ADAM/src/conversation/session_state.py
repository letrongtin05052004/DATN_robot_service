"""Kiểu dữ liệu của một phiên hội thoại chỉ tồn tại trong RAM."""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional
import time


@dataclass
class SessionState:
    session_id: str
    started_at: float = field(default_factory=time.time)
    started_at_mono: float = field(default_factory=time.monotonic)
    last_activity_at: float = field(default_factory=time.time)
    last_face_seen_at: Optional[float] = None
    vision_epoch: Optional[str] = None
    owner_face_id: Optional[str] = None
    owner_bound: bool = False
    epoch_retired: bool = False
    owner_present: bool = False
    owner_missing_since_mono: Optional[float] = None
    ownerless_idle_since_mono: Optional[float] = None
    busy_count: int = 0
    last_captured_at_ms: Optional[int] = None
    last_vision_packet_mono: Optional[float] = None
    message_history: List[Dict[str, Any]] = field(default_factory=list)
    session_transcript: List[Dict[str, Any]] = field(default_factory=list)
    pending_clarification: Optional[Dict[str, Any]] = None
    conversation_summary: str = ""
    active_person: Optional[Dict[str, Any]] = None
    active_department: Optional[Dict[str, Any]] = None
    active_major: Optional[Dict[str, Any]] = None
    active_room: Optional[Dict[str, Any]] = None
    last_intent: str = ""
    last_intent_group: str = ""
    last_topic: str = ""
    last_query: str = ""
    last_resolved_query: str = ""
    last_retrieved_documents: List[str] = field(default_factory=list)
    domain_history: List[Dict[str, Any]] = field(default_factory=list)
    conversation_active: bool = True

    def touch(self, timestamp: Optional[float] = None) -> None:
        self.last_activity_at = timestamp if timestamp is not None else time.time()

    def clear_sensitive_memory(self) -> None:
        """Xóa toàn bộ dữ liệu có thể mang ngữ cảnh sang người dùng kế tiếp."""
        self.message_history.clear()
        self.session_transcript.clear()
        self.pending_clarification = None
        self.conversation_summary = ""
        self.active_person = None
        self.active_department = None
        self.active_major = None
        self.active_room = None
        self.last_intent = ""
        self.last_intent_group = ""
        self.last_topic = ""
        self.last_query = ""
        self.last_resolved_query = ""
        self.last_retrieved_documents.clear()
        self.domain_history.clear()
        self.conversation_active = False
        self.vision_epoch = None
        self.owner_face_id = None
        self.owner_bound = False
        self.epoch_retired = False
        self.owner_present = False
        self.owner_missing_since_mono = None
        self.ownerless_idle_since_mono = None
        self.busy_count = 0
        self.last_captured_at_ms = None
        self.last_vision_packet_mono = None
