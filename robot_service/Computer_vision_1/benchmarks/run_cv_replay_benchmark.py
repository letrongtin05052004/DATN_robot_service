"""Tier-2 Record–Replay Benchmark Runner with Microsecond Telemetry for ADAM Robot.

Simulates camera input via deterministic video playback through the exact production
pipeline (IMX500 Gating -> MediaPipe -> SFace -> FER -> Fusion -> Gaze -> Gesture)
and records nanosecond latency breakdown, jitter percentiles, FPS 1% Low, and
Raspberry Pi 5 hardware telemetry (CPU per-core, process RSS, SoC temperature, throttled status).
"""

from __future__ import annotations

import argparse
import csv
import json
import multiprocessing
import os
from pathlib import Path
import subprocess
import sys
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
from vision_telemetry import HardwareSamplerThread, VisionTelemetryRecorder


def _synthetic_cpu_worker(stop_event, burst_s: float = 0.08, interval_s: float = 0.25):
    """Worker function executing in a separate OS process to simulate STT/TTS background load without GIL contention."""
    while not stop_event.is_set():
        t0 = time.perf_counter()
        a = np.random.randn(256, 256)
        while (time.perf_counter() - t0) < burst_s and not stop_event.is_set():
            _ = np.dot(a, a)
        time.sleep(interval_s)


class SyntheticCpuLoadProcess:
    """Manages multi-core external OS processes simulating background voice/audio CPU load (~15-20% total system)."""

    def __init__(self, burst_s: float = 0.08, interval_s: float = 0.25):
        self.stop_event = multiprocessing.Event()
        # Spawn 2 worker processes across cores to generate meaningful multi-core load on Pi 5
        cpu_count = os.cpu_count() or 4
        worker_count = max(1, min(2, cpu_count // 2))
        self.procs = [
            multiprocessing.Process(
                target=_synthetic_cpu_worker,
                args=(self.stop_event, burst_s, interval_s),
                daemon=True,
            )
            for _ in range(worker_count)
        ]

    def start(self):
        for p in self.procs:
            p.start()

    def stop(self):
        self.stop_event.set()
        for p in self.procs:
            p.join(timeout=1.0)
            if p.is_alive():
                p.terminate()


def execute_cv_replay_benchmark(
    video_path: str | Path,
    metadata_path: Optional[str | Path] = None,
    scenario: str = "vision_only",
    duration_s: Optional[float] = None,
    max_frames: Optional[int] = None,
    realtime_mode: bool = False,
    loop: bool = False,
    out_dir: Optional[str | Path] = None,
    show_window: bool = False,
) -> dict:
    """Execute repeatable CV benchmark using ReplayFrameSource and output telemetry metrics.

    Uses deterministic virtual timestamps from the video for pipeline state machines (gating dwell/hold,
    gaze EMA, gesture cooldowns) while measuring exact real-world wall-clock latency in microseconds.
    """
    video_p = Path(video_path)
    if not video_p.exists():
        raise FileNotFoundError(f"Video file not found: {video_p}")

    if scenario == "thermal_stress" and duration_s is None and max_frames is None:
        duration_s = 900.0

    if loop and duration_s is None and max_frames is None:
        raise ValueError("When --loop is enabled, you must specify --duration or --max-frames to prevent infinite loop execution.")

    out_path = Path(out_dir) if out_dir else Path.cwd() / "benchmark_results"
    out_path.mkdir(parents=True, exist_ok=True)

    # Start synthetic load processes first before sampler thread to avoid fork-after-thread risks
    cpu_load_proc: Optional[SyntheticCpuLoadProcess] = None
    if scenario == "voice_co_run":
        cpu_load_proc = SyntheticCpuLoadProcess()
        cpu_load_proc.start()

    source = ReplayFrameSource(
        video_path=video_p,
        metadata_path=metadata_path,
        realtime_mode=realtime_mode,
        loop=loop,
    )

    # Initialize components with exact camera resolution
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

    # Hardware sampler runs in background to prevent polling overhead from injecting 1% low spikes
    hw_sampler = HardwareSamplerThread(interval_s=1.0)
    hw_sampler.start()

    benchmark_start_mono = time.monotonic()
    last_frame_mono = benchmark_start_mono
    processed_frames = 0
    skipped_null_timestamp_frames = 0

    has_metadata_stream = metadata_path is not None and Path(metadata_path).exists()

    # Calculate precise cycle duration from actual metadata timestamps to prevent clock drift/rollback across loops
    if has_metadata_stream and getattr(source, "metadata_records", None):
        timestamps = [
            float(r["timestamp"]) for r in source.metadata_records
            if isinstance(r, dict) and "timestamp" in r and r["timestamp"] is not None
        ]
        if len(timestamps) >= 2:
            dts = np.diff(timestamps)
            median_dt = float(np.median(dts)) if len(dts) > 0 else (1.0 / max(1.0, source.fps))
            cycle_duration_s = (timestamps[-1] - timestamps[0]) + median_dt
        else:
            cycle_duration_s = max(1.0, source.total_frames / max(1.0, source.fps))
    else:
        cycle_duration_s = max(1.0, source.total_frames / max(1.0, source.fps))

    prev_virtual_now: Optional[float] = None

    try:
        while True:
            wall_now_mono = time.monotonic()

            # Check duration limit
            if duration_s is not None and (wall_now_mono - benchmark_start_mono) >= duration_s:
                break

            # Check max frames
            if max_frames is not None and processed_frames >= max_frames:
                break

            ok, frame, metadata = source.read_with_metadata()
            if not ok or frame is None:
                break

            frame_duration_s = max(0.0, wall_now_mono - last_frame_mono)
            last_frame_mono = wall_now_mono

            # Compute strictly monotonic virtual timestamp
            loop_idx = getattr(source, "loop_count", 0)
            loop_time_offset = loop_idx * cycle_duration_s

            if has_metadata_stream:
                if not isinstance(metadata, dict) or "timestamp" not in metadata:
                    raise ValueError(
                        f"Metadata stream ended prematurely at frame {processed_frames} while video is still running. "
                        "Cannot mix virtual metadata clocks with synthetic fallback without corrupting time continuity."
                    )
                if metadata["timestamp"] is None:
                    # Missing sensor timestamp on this frame; skip frame to prevent corrupting monotonic timeline
                    skipped_null_timestamp_frames += 1
                    continue
                virtual_now = float(metadata["timestamp"]) + loop_time_offset
            else:
                virtual_now = (processed_frames * (1.0 / max(1.0, source.fps)))

            if prev_virtual_now is not None and virtual_now <= prev_virtual_now:
                raise RuntimeError(
                    f"Virtual clock violation: non-monotonic timestamp at frame {processed_frames} "
                    f"({virtual_now:.4f} <= {prev_virtual_now:.4f}, loop={loop_idx})."
                )
            prev_virtual_now = virtual_now

            step = runtime.process_vision_step(
                frame=frame,
                metadata=metadata,
                now=virtual_now,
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

            if show_window and frame is not None:
                cv2.imshow("ADAM CV Benchmark Replay", frame)
                if cv2.waitKey(1) & 0xFF == 27:
                    break
    finally:
        if cpu_load_proc is not None:
            cpu_load_proc.stop()
        hw_samples = hw_sampler.stop()
        recorder.attach_hardware_samples(hw_samples)
        source.release()
        tracker.close()
        if show_window:
            cv2.destroyAllWindows()

    total_duration = round(time.monotonic() - benchmark_start_mono, 2)

    try:
        git_sha = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    except Exception:
        git_sha = "unknown"

    context_meta = {
        "git_sha": git_sha,
        "scenario": scenario,
        "co_run_type": "synthetic_multiprocess_cpu_load" if scenario == "voice_co_run" else "none",
        "benchmark_duration_seconds": total_duration,
        "source_video": str(video_p),
        "source_resolution": f"{source.width}x{source.height}",
        "target_fps": source.fps,
        "realtime_mode": realtime_mode,
        "loop_mode": loop,
        "total_loops": getattr(source, "loop_count", 0),
        "total_frames_processed": processed_frames,
        "skipped_null_timestamp_frames": skipped_null_timestamp_frames,
    }

    # Export output artifacts
    recorder.export_json(out_path / "summary.json", extra_metadata=context_meta)
    recorder.export_csv(out_path / "per_frame.csv")

    if recorder.hardware_samples:
        hw_csv = out_path / "hardware_timeline.csv"
        keys = list(recorder.hardware_samples[0].keys())
        with open(hw_csv, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=keys)
            writer.writeheader()
            for sample in recorder.hardware_samples:
                writer.writerow(sample)

    summary = recorder.get_summary()
    summary["benchmark_context"] = context_meta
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
        help="Benchmark scenario: vision_only (baseline), voice_co_run (with synthetic STT load), thermal_stress (continuous 15 min)",
    )
    parser.add_argument("--duration", type=float, default=None, help="Max duration in seconds")
    parser.add_argument("--max-frames", type=int, default=None, help="Max frames to process")
    parser.add_argument("--realtime", action="store_true", help="Throttle playback to 30 FPS pace")
    parser.add_argument("--loop", action="store_true", help="Loop playback")
    parser.add_argument("--out-dir", type=str, default="benchmark_results", help="Directory for output reports")
    parser.add_argument("--show", "--show-window", action="store_true", dest="show_window", help="Render OpenCV display window")
    args = parser.parse_args()

    # Default 15 minutes continuous duration for thermal stress scenario
    if args.scenario == "thermal_stress" and args.duration is None and args.max_frames is None:
        args.duration = 900.0

    # Safety guard: prevent infinite loop execution when --loop is enabled
    if args.loop and args.duration is None and args.max_frames is None:
        raise ValueError("When --loop is enabled, you must specify --duration or --max-frames to prevent infinite loop execution.")

    print("===========================================================")
    print(" ADAM ROBOT TIER-2 RECORD-REPLAY BENCHMARK RUNNER")
    print("===========================================================")
    print(f"Video Source: {args.video}")
    print(f"Scenario: {args.scenario}")
    print(f"Realtime Mode: {args.realtime} | Loop Mode: {args.loop}")

    summary = execute_cv_replay_benchmark(
        video_path=args.video,
        metadata_path=args.metadata,
        scenario=args.scenario,
        duration_s=args.duration,
        max_frames=args.max_frames,
        realtime_mode=args.realtime,
        loop=args.loop,
        out_dir=args.out_dir,
        show_window=args.show_window,
    )

    print("\nBenchmark Execution Completed:")
    print(f"  - Total Frames: {summary['total_frames']} (Active: {summary['active_frames']}, Idle: {summary['idle_frames']})")
    print(f"  - Mean FPS: {summary['mean_fps']}")
    print(f"  - FPS 1% Low: {summary['fps_1_percent_low']}")
    print(f"  - FPS 0.1% Low: {summary['fps_0_1_percent_low']}")
    if "total_active" in summary["stages"]:
        print(f"  - Total Active Pipeline P50: {summary['stages']['total_active']['median_p50_us']} us")
        print(f"  - Total Active Pipeline P99: {summary['stages']['total_active']['p99_us']} us")
    if "total_idle" in summary["stages"]:
        print(f"  - Total Idle Pipeline P50: {summary['stages']['total_idle']['median_p50_us']} us")
    print(f"\nArtifacts saved in: {args.out_dir}/")


if __name__ == "__main__":
    main()
