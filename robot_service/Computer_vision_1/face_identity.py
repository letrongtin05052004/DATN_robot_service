"""Ephemeral SFace verification; descriptors never leave this process."""

import hashlib
import json
import math
import threading
import time
import uuid
from pathlib import Path
from typing import Optional

import cv2
import numpy as np


MODEL_NAME = "face_recognition_sface_2021dec.onnx"
MODEL_SHA256 = "0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79"
DEFAULT_PIN_LEASE_SECONDS = 120.0
MAX_PIN_LEASE_SECONDS = 600.0
TEMPLATE_TTL_SECONDS = 60.0
MAX_TEMPLATES = 16


class FaceIdentity:
    def __init__(self, model_path=None):
        self.epoch = uuid.uuid4().hex
        self.recognizer = None
        self.templates = {}
        self._lock = threading.RLock()
        self._pinned_face_id: Optional[str] = None
        self._pinned_session_id: Optional[str] = None
        self._pinned_until_mono: Optional[float] = None
        model_path = Path(model_path or Path(__file__).with_name(MODEL_NAME))
        try:
            if hashlib.sha256(model_path.read_bytes()).hexdigest() != MODEL_SHA256:
                raise ValueError("SFace model checksum mismatch")
            self.recognizer = cv2.FaceRecognizerSF_create(str(model_path), "")
        except (OSError, ValueError, cv2.error) as exc:
            print(f"[Vision Identity] Unavailable; owner verification disabled: {exc}")

    def _ensure_pin_state(self) -> threading.RLock:
        lock = getattr(self, "_lock", None)
        if lock is None:
            lock = threading.RLock()
            self._lock = lock
        if not hasattr(self, "_pinned_face_id"):
            self._pinned_face_id = None
        if not hasattr(self, "_pinned_session_id"):
            self._pinned_session_id = None
        if not hasattr(self, "_pinned_until_mono"):
            self._pinned_until_mono = None
        if not hasattr(self, "epoch"):
            self.epoch = uuid.uuid4().hex
        if not hasattr(self, "templates"):
            self.templates = {}
        return lock

    def _expire_pin_unlocked(self, now: float) -> None:
        if self._pinned_until_mono is not None and now >= self._pinned_until_mono:
            self._pinned_face_id = None
            self._pinned_session_id = None
            self._pinned_until_mono = None

    def get_pinned_face_id(self, now: Optional[float] = None) -> Optional[str]:
        mono = float(time.monotonic() if now is None else now)
        with self._ensure_pin_state():
            self._expire_pin_unlocked(mono)
            return self._pinned_face_id

    def handle_pin_command(
        self, payload: dict | str | bytes, now: Optional[float] = None
    ) -> dict:
        """Handle pin/renew/unpin lease commands for the active session owner."""
        mono = float(time.monotonic() if now is None else now)
        lock = self._ensure_pin_state()
        if isinstance(payload, bytes):
            try:
                data = json.loads(payload.decode("utf-8", errors="strict"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                return {
                    "request_id": "",
                    "face_id": "",
                    "vision_epoch": self.epoch,
                    "state": "REJECTED",
                    "reason": "invalid_json",
                }
        elif isinstance(payload, str):
            try:
                data = json.loads(payload)
            except json.JSONDecodeError:
                return {
                    "request_id": "",
                    "face_id": "",
                    "vision_epoch": self.epoch,
                    "state": "REJECTED",
                    "reason": "invalid_json",
                }
        elif isinstance(payload, dict):
            data = payload
        else:
            return {
                "request_id": "",
                "face_id": "",
                "vision_epoch": self.epoch,
                "state": "REJECTED",
                "reason": "invalid_payload",
            }

        req_id = str(data.get("request_id") or "").strip()
        face_id = str(data.get("face_id") or "").strip()
        req_epoch = str(data.get("vision_epoch") or "").strip()
        session_id = str(data.get("session_id") or "").strip()
        action = str(data.get("action") or "").strip().lower()
        purge = bool(data.get("purge", False))

        raw_lease = data.get("lease_s", DEFAULT_PIN_LEASE_SECONDS)
        if (
            isinstance(raw_lease, (int, float))
            and not isinstance(raw_lease, bool)
            and math.isfinite(float(raw_lease))
            and float(raw_lease) > 0.0
        ):
            lease_s = min(float(raw_lease), MAX_PIN_LEASE_SECONDS)
        else:
            lease_s = DEFAULT_PIN_LEASE_SECONDS

        if not req_id or action not in {"pin", "renew", "unpin"}:
            return {
                "request_id": req_id,
                "face_id": face_id,
                "vision_epoch": self.epoch,
                "state": "REJECTED",
                "reason": "invalid_fields",
            }

        with lock:
            self._expire_pin_unlocked(mono)

            if action == "unpin":
                if req_epoch and req_epoch != self.epoch:
                    return {
                        "request_id": req_id,
                        "face_id": face_id,
                        "vision_epoch": self.epoch,
                        "state": "REJECTED",
                        "reason": "epoch_mismatch",
                    }
                target_id = face_id or self._pinned_face_id or ""
                if self._pinned_face_id and (not face_id or face_id == self._pinned_face_id):
                    if purge:
                        self.templates.pop(self._pinned_face_id, None)
                    elif self._pinned_face_id in self.templates:
                        tpl, _ = self.templates[self._pinned_face_id]
                        self.templates[self._pinned_face_id] = (tpl, mono)
                    self._pinned_face_id = None
                    self._pinned_session_id = None
                    self._pinned_until_mono = None
                elif purge and face_id:
                    self.templates.pop(face_id, None)
                return {
                    "request_id": req_id,
                    "face_id": target_id,
                    "vision_epoch": self.epoch,
                    "state": "UNPINNED",
                }

            if req_epoch != self.epoch:
                return {
                    "request_id": req_id,
                    "face_id": face_id,
                    "vision_epoch": self.epoch,
                    "state": "REJECTED",
                    "reason": "epoch_mismatch",
                }

            if not face_id:
                return {
                    "request_id": req_id,
                    "face_id": "",
                    "vision_epoch": self.epoch,
                    "state": "REJECTED",
                    "reason": "missing_face_id",
                }

            # Clean stale unpinned templates before checking presence
            self.templates = {
                key: item
                for key, item in self.templates.items()
                if (mono - item[1] < TEMPLATE_TTL_SECONDS) or (key == self._pinned_face_id)
            }

            if action == "pin":
                if face_id not in self.templates:
                    return {
                        "request_id": req_id,
                        "face_id": face_id,
                        "vision_epoch": self.epoch,
                        "state": "REJECTED",
                        "reason": "face_id_not_found",
                    }
                tpl, _ = self.templates[face_id]
                self.templates[face_id] = (tpl, mono)
                self._pinned_face_id = face_id
                self._pinned_session_id = session_id or None
                self._pinned_until_mono = mono + lease_s
                return {
                    "request_id": req_id,
                    "face_id": face_id,
                    "vision_epoch": self.epoch,
                    "state": "PINNED",
                    "lease_s": lease_s,
                }

            # action == "renew"
            if self._pinned_face_id != face_id or face_id not in self.templates:
                return {
                    "request_id": req_id,
                    "face_id": face_id,
                    "vision_epoch": self.epoch,
                    "state": "REJECTED",
                    "reason": "not_currently_pinned",
                }
            if session_id and self._pinned_session_id and session_id != self._pinned_session_id:
                return {
                    "request_id": req_id,
                    "face_id": face_id,
                    "vision_epoch": self.epoch,
                    "state": "REJECTED",
                    "reason": "session_mismatch",
                }
            self._pinned_until_mono = mono + lease_s
            return {
                "request_id": req_id,
                "face_id": face_id,
                "vision_epoch": self.epoch,
                "state": "RENEWED",
                "lease_s": lease_s,
            }

    def feature(self, frame, landmarks, box, quality):
        if self.recognizer is None or quality < 0.60:
            return None
        height, width = frame.shape[:2]

        def point(indices):
            return np.mean([(landmarks[i].x * width, landmarks[i].y * height)
                            for i in indices], axis=0)

        eyes = sorted([point((33, 133)), point((362, 263))], key=lambda p: p[0])
        mouth = sorted([point((61,)), point((291,))], key=lambda p: p[0])
        face = np.asarray([*box, *eyes[0], *eyes[1], *point((1,)),
                           *mouth[0], *mouth[1], 1.0], dtype=np.float32)
        try:
            return self.recognizer.feature(self.recognizer.alignCrop(frame, face)).ravel()
        except cv2.error:
            return None

    def identify(self, features, now):
        # ponytail: 16 RAM-only templates, 60s TTL; pinned active session owner
        # stays exempt from TTL/eviction until its lease expires or is unpinned.
        with self._ensure_pin_state():
            self._expire_pin_unlocked(now)
            pinned_id = self._pinned_face_id
            self.templates = {
                key: item
                for key, item in self.templates.items()
                if (now - item[1] < TEMPLATE_TTL_SECONDS) or (key == pinned_id)
            }
            if self.recognizer is None:
                return "unavailable", []
            staged = dict(self.templates)
            ids = []
            for feature in features:
                if feature is None:
                    return "ambiguous", []
                vector = np.asarray(feature, dtype=np.float64).ravel()
                norm = np.linalg.norm(vector)
                if vector.size != 128 or not np.isfinite(vector).all() or not np.isfinite(norm) or norm < 1e-9:
                    return "ambiguous", []
                vector = vector / norm
                scores = sorted(((float(vector @ item[0]), key)
                                 for key, item in staged.items()), reverse=True)
                if scores and scores[0][0] >= 0.363:
                    if len(scores) > 1 and scores[0][0] - scores[1][0] < 0.05:
                        return "ambiguous", []
                    face_id = scores[0][1]
                    template = staged[face_id][0]
                elif scores and scores[0][0] >= 0.313:
                    return "ambiguous", []
                else:
                    if len(staged) >= MAX_TEMPLATES:
                        if pinned_id and pinned_id in staged:
                            unpinned_keys = [k for k in staged if k != pinned_id and k not in ids]
                            if unpinned_keys:
                                oldest_key = min(unpinned_keys, key=lambda k: staged[k][1])
                                del staged[oldest_key]
                            else:
                                return "ambiguous", []
                        else:
                            return "ambiguous", []
                    face_id, template = uuid.uuid4().hex, vector.copy()
                if face_id in ids:
                    return "ambiguous", []
                staged[face_id] = (template, now)
                ids.append(face_id)
            self.templates = staged
            return "ok", ids
