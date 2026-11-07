"""Interactive, local-only Vietnamese FER/blendshape data collector.

Controls: 1-7 select emotion, SPACE toggles recording, N starts a new session,
Q or ESC exits. Only aligned grayscale face crops and numeric metadata are
stored; full camera frames are never written.
"""

from __future__ import annotations

import json
import time
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np

from emotion_detection import (
    FACE_QUALITY_THRESHOLD,
    FRAME_HEIGHT,
    FRAME_WIDTH,
    MEDIAPIPE_MODEL,
    MediaPipeFaceTracker,
    PiCameraStream,
)


BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "dataset_vietnamese"
LABEL_KEYS = {
    ord("1"): "neutral",
    ord("2"): "happy",
    ord("3"): "sad",
    ord("4"): "angry",
    ord("5"): "surprise",
    ord("6"): "fear",
    ord("7"): "disgust",
}
FACE_OVAL = (
    10, 338, 297, 332, 284, 251, 389, 356, 454, 323, 361, 288, 397, 365,
    379, 378, 400, 377, 152, 148, 176, 149, 150, 136, 172, 58, 132, 93,
    234, 127, 162, 21, 54, 103, 67, 109,
)
SAMPLE_INTERVAL = 1.0 / 3.0


def new_session():
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = DATA_DIR / f"session_{stamp}"
    path.mkdir(parents=True, exist_ok=False)
    return path


def draw_status(frame, label, recording, quality, counts, session_name):
    color = (0, 255, 0) if recording else (0, 200, 255)
    cv2.rectangle(frame, (0, 0), (FRAME_WIDTH, 115), (20, 20, 20), -1)
    cv2.putText(frame, f"LABEL: {label.upper()} | {'RECORDING' if recording else 'PAUSED'}",
                (15, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.72, color, 2)
    cv2.putText(frame, f"Face quality: {quality:.2f} (need {FACE_QUALITY_THRESHOLD:.2f})",
                (15, 58), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1)
    cv2.putText(frame, "1 neutral  2 happy  3 sad  4 angry  5 surprise  6 fear  7 disgust",
                (15, 82), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (220, 220, 220), 1)
    cv2.putText(frame, "SPACE record/pause | N new session | Q quit",
                (15, 104), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (220, 220, 220), 1)
    cv2.putText(frame, f"{session_name} | saved {sum(counts.values())}",
                (15, FRAME_HEIGHT - 15), cv2.FONT_HERSHEY_SIMPLEX, 0.48, color, 1)


def save_sample(session, label, aligned_frame, aligned_box, quality, quality_metrics, extras, index):
    x, y, width, height = aligned_box
    crop = aligned_frame[max(0, y):max(0, y) + height, max(0, x):max(0, x) + width]
    if crop.size == 0:
        return False
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    gray = cv2.resize(gray, (64, 64), interpolation=cv2.INTER_AREA)
    label_dir = session / label
    label_dir.mkdir(exist_ok=True)
    filename = f"{label}_{index:05d}.png"
    relative_path = Path(label) / filename
    if not cv2.imwrite(str(session / relative_path), gray):
        return False
    metadata = {
        "image": relative_path.as_posix(),
        "label": label,
        "captured_at": datetime.now().isoformat(timespec="milliseconds"),
        "face_quality": round(float(quality), 4),
        "quality_metrics": quality_metrics,
        "blendshapes": {key: round(value, 6) for key, value in extras["blendshapes"].items()},
    }
    with (session / "metadata.jsonl").open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(metadata, ensure_ascii=False) + "\n")
    return True


def main():
    camera = PiCameraStream(FRAME_WIDTH, FRAME_HEIGHT)
    tracker = MediaPipeFaceTracker(MEDIAPIPE_MODEL, output_face_blendshapes=True)
    session = new_session()
    label = "neutral"
    recording = False
    last_saved_at = 0.0
    counts = {name: 0 for name in LABEL_KEYS.values()}
    window = "ADAM Vietnamese FER Collector"
    cv2.namedWindow(window, cv2.WINDOW_NORMAL)
    cv2.resizeWindow(window, FRAME_WIDTH, FRAME_HEIGHT)
    print(f"[Collector] Session: {session}")
    print("[Collector] 1-7 label, SPACE record/pause, N new session, Q/ESC quit")

    try:
        while True:
            ok, frame = camera.read()
            if not ok or frame is None:
                break
            now = time.monotonic()
            tracked = tracker.track(frame, int(now * 1000))
            quality = 0.0
            if tracked:
                box, aligned, aligned_box, quality, quality_metrics, extras = tracked
                points = extras["landmarks"]
                oval = np.array([points[index] for index in FACE_OVAL], dtype=np.int32)
                cv2.polylines(frame, [oval], True, (0, 255, 255), 2, cv2.LINE_AA)
                x, y, width, height = box
                cv2.rectangle(frame, (x, y), (x + width, y + height), (0, 180, 0), 1)
                if recording and quality >= FACE_QUALITY_THRESHOLD and now - last_saved_at >= SAMPLE_INTERVAL:
                    index = sum(counts.values()) + 1
                    if save_sample(
                        session, label, aligned, aligned_box, quality, quality_metrics, extras, index
                    ):
                        counts[label] += 1
                        last_saved_at = now

            draw_status(frame, label, recording, quality, counts, session.name)
            cv2.imshow(window, frame)
            key = cv2.waitKey(1) & 0xFF
            if key in (27, ord("q"), ord("Q")):
                break
            if key in LABEL_KEYS:
                label = LABEL_KEYS[key]
                recording = False
                print(f"[Collector] Label: {label}; press SPACE to record")
            elif key == ord(" "):
                recording = not recording
                print(f"[Collector] {'Recording' if recording else 'Paused'}: {label}")
            elif key in (ord("n"), ord("N")):
                recording = False
                session = new_session()
                counts = {name: 0 for name in LABEL_KEYS.values()}
                print(f"[Collector] New session: {session}")
    finally:
        camera.release()
        tracker.close()
        cv2.destroyAllWindows()
        print(f"[Collector] Saved locally in: {session}")


if __name__ == "__main__":
    main()
