"""Tier-2 Record–Replay Benchmark Runner with Microsecond Telemetry for ADAM Robot.

Simulates camera input via deterministic video playback through the exact production
pipeline (IMX500 Gating -> MediaPipe -> SFace -> FER -> Fusion -> Gaze -> Gesture)
and records nanosecond latency breakdown, jitter percentiles, FPS 1% Low, and
Raspberry Pi 5 hardware telemetry (CPU per-core, RAM RSS, SoC temperature, throttled status).
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import sys
import threading
import time
from typing import Optional

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

import cv2
import numpy as np

import emotion_detection as runtime
from frame_source import ReplayFrameSource
from gaze_tracking import GazeSignalProcessor
from gesture_detector import GestureDetector
from imx500_gating import IMX500GatingController
from vision_telemetry import VisionTelemetryRecorder, get_hardware_telemetry


class VoiceWorkloadSimulator(threading.Thread):
    """Simulates concurrent Voice pipeline (Whisper STT / Piper TTS) CPU bursts."""

    def __init__(self, burst_duration_s: float = 0.08, interval_s: float = 0.4):
        super().__init__(daemon=True)
        self.burst_duration_s = burst_duration_s
        self.interval_s = interval_s
        self.running = threading.Event()

    def run(self):
        self.running.set()
        while self.running.is_set():
            t_start = time.perf_counter()
            # Do matrix math to simulate STT tensor audio decode
            a = np.random.randn(256, 256)
            while (time.perf_counter() - t_start) < self.burst_duration_s and self.running.is_set():
                _ = np.dot(a, a)
            time.sleep(self.interval_s)

    def stop(self):
        self.running.clear()


def execute_cv_replay_benchmark(
    video_path: str | Path,
    metadata_path: Optional[str | Path] = None,
    scenario: str = "vision_only",
    duration_s: Optional[float] = None,
    max_frames: Optional[int] = None,
    realtime_mode: bool = False,
    out_dir: Optional[str | Path] = None,
    show_window: bool = False,
) -> dict:
    """Execute repeatable CV benchmark using ReplayFrameSource and output telemetry metrics."""
    video_p = Path(video_path)
    if not video_p.exists():
        raise FileNotFoundError(f"Video file not found: {video_p}")

    out_path = Path(out_dir) if out_dir else Path.cwd() / "benchmark_results"
    out_path.mkdir(parents=True, exist_ok=True)

    source = ReplayFrameSource(
        video_path=video_p,
        metadata_path=metadata_path,
        realtime_mode=realtime_mode,
        loop=True,
    )

    # Initialize components
    gating = IMX500GatingController(
        frame_size=(source.width, source.height),
        min_confidence=runtime.VISION_GATING_MIN_CONF,
        min_box_ratio=runtime.VISION_GATING_MIN_BOX_RATIO,
        min_dwell_seconds=runtime.VISION_GATING_DWELL_SECONDS,
        hold_seconds=runtime.VISION_GATING_HOLD_SECONDS,
        npu_active=source.npu_active,
    )

    fer_detector = runtime.FER(
        cascade_file=str(runtime.BASE_DIR / "haarcascade_frontalface_default.xml"),
        mtcnn=False,
        min_neighbors=9,
        min_face_size=80,
    )

    fusion = None
    if runtime.ENABLE_PERSONAL_FUSION and runtime.BLENDSHAPE_FUSION_MODEL.exists():
        try:
            fusion = runtime.BlendshapeFusion(runtime.BLENDSHAPE_FUSION_MODEL)
        except Exception:
            fusion = None

    tracker = runtime.MediaPipeFaceTracker(
        runtime.MEDIAPIPE_MODEL, output_face_blendshapes=True
    )
    smoother = runtime.EmotionSmoother()
    gaze_processor = GazeSignalProcessor(
        alpha=runtime.GAZE_EMA_ALPHA,
        dead_zone=runtime.GAZE_DEAD_ZONE,
        max_amplitude=runtime.GAZE_MAX_AMPLITUDE,
        send_hz=runtime.GAZE_SEND_HZ,
    )
    gesture_detector = GestureDetector()
    state = runtime.VisionRuntimeState()
    recorder = VisionTelemetryRecorder()

    # Voice workload co-runner
    voice_sim: Optional[VoiceWorkloadSimulator] = None
    if scenario == "voice_co_run":
        voice_sim = VoiceWorkloadSimulator()
        voice_sim.start()

    benchmark_start_mono = time.monotonic()
    last_frame_mono = benchmark_start_mono
    last_hw_sample_mono = benchmark_start_mono

    # Record initial hardware status
    recorder.record_hardware()

    processed_frames = 0
    try:
        while True:
            now_mono = time.monotonic()

            # Check duration limit
            if duration_s is not None and (now_mono - benchmark_start_mono) >= duration_s:
                break

            # Check max frames
            if max_frames is not None and processed_frames >= max_frames:
                break

            ok, frame, metadata = source.read_with_metadata()
            if not ok or frame is None:
                break

            frame_duration_s = max(0.0, now_mono - last_frame_mono)
            last_frame_mono = now_mono

            step = runtime.process_vision_step(
                frame=frame,
                metadata=metadata,
                now=now_mono,
                gating=gating,
                tracker=tracker,
                fer_detector=fer_detector,
                fusion=fusion,
                smoother=smoother,
                gaze_processor=gaze_processor,
                gesture_detector=gesture_detector,
                state=state,
                idle_mqtt_interval=runtime.VISION_IDLE_MQTT_INTERVAL,
                person_box_max_hz=runtime.VISION_PERSON_BOX_MAX_HZ,
                telemetry_recorder=recorder,
                frame_index=processed_frames,
                frame_duration_s=frame_duration_s,
            )

            processed_frames += 1

            # Sample hardware once every 1.0 second
            if (now_mono - last_hw_sample_mono) >= 1.0:
                recorder.record_hardware()
                last_hw_sample_mono = now_mono

            if show_window and frame is not None:
                cv2.imshow("ADAM CV Benchmark Replay", frame)
                if cv2.waitKey(1) & 0xFF == 27:
                    break
    finally:
        if voice_sim is not None:
            voice_sim.stop()
        source.release()
        tracker.close()
        if show_window:
            cv2.destroyAllWindows()

    summary = recorder.get_summary()
    summary["scenario"] = scenario
    summary["benchmark_duration_seconds"] = round(time.monotonic() - benchmark_start_mono, 2)
    summary["source_video"] = str(video_p)

    # Export output artifacts
    recorder.export_json(out_path / "summary.json")
    recorder.export_csv(out_path / "per_frame.csv")

    if recorder.hardware_samples:
        hw_csv = out_path / "hardware_timeline.csv"
        keys = list(recorder.hardware_samples[0].keys())
        with open(hw_csv, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=keys)
            writer.writeheader()
            for sample in recorder.hardware_samples:
                writer.writerow(sample)

    return summary


def main():
    parser = argparse.ArgumentParser(description="ADAM Robot CV Replay Benchmark Runner")
    parser.add_argument("--video", type=str, required=True, help="Path to input video file")
    parser.add_argument("--metadata", type=str, default=None, help="Path to IMX500 JSONL metadata")
    parser.add_argument(
        "--scenario",
        type=str,
        default="vision_only",
        choices=["vision_only", "voice_co_run", "thermal_stress"],
        help="Benchmark scenario",
    )
    parser.add_argument("--duration", type=float, default=None, help="Max duration in seconds")
    parser.add_argument("--max-frames", type=int, default=None, help="Max frames to process")
    parser.add_argument("--realtime", action="store_true", help="Throttle playback to 30 FPS")
    parser.add_argument("--out-dir", type=str, default="benchmark_results", help="Directory for results")
    parser.add_argument("--show", action="store_true", help="Show GUI window")

    args = parser.parse_args()

    # If thermal_stress scenario and no duration specified, default to 15 minutes (900s)
    duration = args.duration
    if args.scenario == "thermal_stress" and duration is None:
        duration = 900.0

    print(f"===========================================================")
    print(f" ADAM ROBOT TIER-2 CV BENCHMARK: SCENARIO = {args.scenario}")
    print(f" Source Video: {args.video}")
    print(f" Pacing: {'30 FPS Realtime' if args.realtime else 'Max Throughput'}")
    print(f" Duration Cap: {duration}s | Max Frames: {args.max_frames}")
    print(f"===========================================================")

    summary = execute_cv_replay_benchmark(
        video_path=args.video,
        metadata_path=args.metadata,
        scenario=args.scenario,
        duration_s=duration,
        max_frames=args.max_frames,
        realtime_mode=args.realtime,
        out_dir=args.out_dir,
        show_window=args.show,
    )

    print("\nBENCHMARK COMPLETED SUCCESSFULLY!")
    print(f"Total Frames Processed: {summary['total_frames']}")
    print(f"Mean Throughput: {summary['mean_fps']} FPS")
    print(f"1% Low Throughput: {summary['fps_1_percent_low']} FPS")
    stages = summary.get("stages", {})
    if "total" in stages:
        tot = stages["total"]
        print(f"Total Pipeline Latency: Median (P50)={tot['median_p50_us']} us | P99={tot['p99_us']} us | Jitter={tot['std_jitter_us']} us")
    hw = summary.get("hardware", {})
    if hw:
        print(f"Hardware: CPU Mean={hw.get('cpu_mean_pct')}% | RAM Max={hw.get('ram_rss_mb_max')} MB | Temp Max={hw.get('temp_c_max')}'C")
    print(f"Results exported to: {args.out_dir}/\n")


if __name__ == "__main__":
    main()
