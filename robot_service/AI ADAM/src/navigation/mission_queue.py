"""Unified FIFO Mission Queue for In-Motion Utterances (`MAX_QUEUE_SIZE = 5`).

Stores waiting `QA` questions and `NAV` room goals spoken while ADAM is guiding
a user. Enforces locked user policy:
- Maximum `5` waiting items (excluding the currently active navigation goal).
- Reject-new-when-full (never silently evicts earlier requests).
- Duplicate destination/text suppression.
- Arrival drain policy: drain all queued `QA` items in FIFO order first, then
  surface the next queued `NAV` item for owner confirmation.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import threading
import time
import uuid
from typing import Any, Optional

from .room_registry import fold_tokens


class QueueItemKind(str, Enum):
    QA = "QA"
    NAV = "NAV"


@dataclass(frozen=True)
class QueuedItem:
    item_id: str
    kind: QueueItemKind
    session_id: str
    enqueued_at_mono: float
    raw_query: Any = ""
    text: str = ""
    destination_id: str = ""
    destination_name: str = ""

    def to_preview_dict(self) -> dict[str, Any]:
        return {
            "item_id": self.item_id,
            "kind": self.kind.value,
            "label": self.destination_name if self.kind == QueueItemKind.NAV else self.text,
            "destination_id": self.destination_id,
        }


@dataclass(frozen=True)
class EnqueueOutcome:
    accepted: bool
    reason: str  # "enqueued" | "duplicate" | "queue_full" | "replaced"
    item: Optional[QueuedItem] = None
    queue_size: int = 0


class MissionQueue:
    """Thread-safe bounded mission queue (`max_size = 5`)."""

    DEFAULT_MAX_SIZE = 5

    def __init__(self, max_size: int = DEFAULT_MAX_SIZE) -> None:
        self.max_size = max(1, int(max_size))
        self._lock = threading.RLock()
        self._items: list[QueuedItem] = []

    def __len__(self) -> int:
        with self._lock:
            return len(self._items)

    def clear(self) -> int:
        with self._lock:
            count = len(self._items)
            self._items.clear()
            return count

    def snapshot_preview(self) -> list[dict[str, Any]]:
        with self._lock:
            return [item.to_preview_dict() for item in self._items]

    def enqueue_qa(
        self,
        *,
        session_id: str,
        raw_query: Any,
        text: str,
        now_mono: Optional[float] = None,
    ) -> EnqueueOutcome:
        mono = float(time.monotonic() if now_mono is None else now_mono)
        norm_text = fold_tokens(text)
        with self._lock:
            for existing in self._items:
                if existing.kind == QueueItemKind.QA and fold_tokens(existing.text) == norm_text:
                    return EnqueueOutcome(
                        accepted=True,
                        reason="duplicate",
                        item=existing,
                        queue_size=len(self._items),
                    )
            if len(self._items) >= self.max_size:
                return EnqueueOutcome(
                    accepted=False,
                    reason="queue_full",
                    queue_size=len(self._items),
                )
            item = QueuedItem(
                item_id=f"q_qa_{uuid.uuid4().hex[:8]}",
                kind=QueueItemKind.QA,
                session_id=session_id,
                enqueued_at_mono=mono,
                raw_query=raw_query,
                text=text.strip(),
            )
            self._items.append(item)
            return EnqueueOutcome(
                accepted=True,
                reason="enqueued",
                item=item,
                queue_size=len(self._items),
            )

    def enqueue_nav(
        self,
        *,
        session_id: str,
        destination_id: str,
        destination_name: str,
        raw_text: str = "",
        active_destination_id: str = "",
        now_mono: Optional[float] = None,
    ) -> EnqueueOutcome:
        mono = float(time.monotonic() if now_mono is None else now_mono)
        with self._lock:
            if active_destination_id and destination_id == active_destination_id:
                return EnqueueOutcome(
                    accepted=True,
                    reason="duplicate",
                    queue_size=len(self._items),
                )
            for existing in self._items:
                if existing.kind == QueueItemKind.NAV and existing.destination_id == destination_id:
                    return EnqueueOutcome(
                        accepted=True,
                        reason="duplicate",
                        item=existing,
                        queue_size=len(self._items),
                    )
            if len(self._items) >= self.max_size:
                return EnqueueOutcome(
                    accepted=False,
                    reason="queue_full",
                    queue_size=len(self._items),
                )
            item = QueuedItem(
                item_id=f"q_nav_{uuid.uuid4().hex[:8]}",
                kind=QueueItemKind.NAV,
                session_id=session_id,
                enqueued_at_mono=mono,
                raw_query=raw_text,
                text=raw_text.strip(),
                destination_id=destination_id,
                destination_name=destination_name,
            )
            self._items.append(item)
            return EnqueueOutcome(
                accepted=True,
                reason="enqueued",
                item=item,
                queue_size=len(self._items),
            )

    def pop_next_qa(self) -> Optional[QueuedItem]:
        """Pop the earliest queued `QA` item in FIFO order (leaving `NAV` items intact)."""
        with self._lock:
            for idx, item in enumerate(self._items):
                if item.kind == QueueItemKind.QA:
                    return self._items.pop(idx)
            return None

    def has_pending_qa(self) -> bool:
        with self._lock:
            return any(item.kind == QueueItemKind.QA for item in self._items)

    def peek_next_nav(self) -> Optional[QueuedItem]:
        """Return the earliest queued `NAV` item without removing it until confirmed."""
        with self._lock:
            for item in self._items:
                if item.kind == QueueItemKind.NAV:
                    return item
            return None

    def pop_next_nav(self) -> Optional[QueuedItem]:
        """Remove and return the earliest queued `NAV` item."""
        with self._lock:
            for idx, item in enumerate(self._items):
                if item.kind == QueueItemKind.NAV:
                    return self._items.pop(idx)
            return None
