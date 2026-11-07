"""Tablet WebSocket Navigation Adapter.

Broadcasts real-time `navigation_state` payloads (mode, active destination,
remaining distance/ETA, and 5-item queue preview) to the Android Tablet UI and
shows non-intrusive subtitle updates when items are added to the queue.
"""

from __future__ import annotations

from typing import Any, Optional


class TabletNavAdapter:
    """Safe wrapper around `RobotWebSocketServer` for navigation telemetry & subtitles."""

    def __init__(self, ws_server: Any) -> None:
        self.ws_server = ws_server

    def broadcast_navigation_state(
        self,
        *,
        mode: str,
        session_id: Optional[str],
        destination_id: str = "",
        destination_name: str = "",
        distance_remaining_m: Optional[float] = None,
        eta_s: Optional[float] = None,
        queue_preview: Optional[list[dict[str, Any]]] = None,
        awaiting_confirmation: bool = False,
        degraded: bool = False,
    ) -> None:
        if self.ws_server is None:
            return
        payload = {
            "type": "navigation_state",
            "mode": mode,
            "session_id": session_id,
            "destination_id": destination_id,
            "destination_name": destination_name,
            "distance_remaining_m": distance_remaining_m,
            "eta_s": eta_s,
            "queue_size": len(queue_preview or []),
            "queue_max": 5,
            "queue": list(queue_preview or []),
            "awaiting_confirmation": bool(awaiting_confirmation),
            "degraded": bool(degraded),
        }
        send_nav = getattr(self.ws_server, "send_navigation_state", None)
        if callable(send_nav):
            try:
                send_nav(payload)
                return
            except Exception:
                pass
        broadcast = getattr(self.ws_server, "broadcast_sync", None)
        if callable(broadcast):
            try:
                broadcast(payload)
            except Exception:
                pass

    def show_subtitle(self, text: str, color: str = "#00F3FF") -> None:
        if self.ws_server is None or not text:
            return
        send_sub = getattr(self.ws_server, "send_subtitle", None)
        if callable(send_sub):
            try:
                send_sub(text, color=color, typing=False)
            except TypeError:
                try:
                    send_sub(text)
                except Exception:
                    pass
            except Exception:
                pass
