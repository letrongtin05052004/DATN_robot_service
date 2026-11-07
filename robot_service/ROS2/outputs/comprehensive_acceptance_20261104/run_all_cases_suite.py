#!/usr/bin/env python3
"""Autonomous Comprehensive Test Runner for Cases 1-4 (Opposing, Crossing, Following, Balcony).

Supports:
- Multi-case sequential execution in one session (Opposing -> Crossing -> Following -> Balcony)
- Full desktop screen recording (ffmpeg on DISPLAY :1.0 with RViz2 & Gazebo)
- Rosbag recording
- Strict acceptance metrics extraction and verification across all cases
- Repeatable multi-round execution (3 consecutive rounds)
"""

import argparse
import datetime
import hashlib
import json
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path
from zoneinfo import ZoneInfo

WORKSPACE = Path('/home/tinle/DATN/robot_service/ROS2')
MANIFEST_PATH = WORKSPACE / 'outputs/comprehensive_acceptance_20261104/ACCEPTANCE_MANIFEST_ALL_CASES.json'
FFMPEG_BIN = '/home/tinle/.local/bin/ffmpeg'


def get_file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


def verify_manifest_hashes(manifest_path: Path):
    if not manifest_path.exists():
        raise FileNotFoundError(f"Manifest missing: {manifest_path}")
    data = json.loads(manifest_path.read_text())
    mismatches = []
    hash_dict = data.get('sha256') or data.get('config_sha256', {})
    for rel_path, expected_hash in hash_dict.items():
        full_path = WORKSPACE / rel_path
        if not full_path.exists():
            mismatches.append((rel_path, expected_hash, 'FILE_NOT_FOUND'))
            continue
        actual_hash = get_file_sha256(full_path)
        if actual_hash != expected_hash:
            mismatches.append((rel_path, expected_hash, actual_hash))
    return mismatches


def get_ros_env(domain_id: int, partition: str) -> dict:
    cmd = (
        f"source /opt/ros/jazzy/setup.bash && "
        f"source {WORKSPACE}/install/setup.bash && "
        f"export ROS_DOMAIN_ID={domain_id} && "
        f"export GZ_PARTITION={partition} && "
        f"export ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST && "
        f"env"
    )
    res = subprocess.run(['bash', '-c', cmd], capture_output=True, text=True, check=True)
    env = {}
    for line in res.stdout.splitlines():
        if '=' in line:
            k, v = line.split('=', 1)
            env[k] = v
    env['DISPLAY'] = os.environ.get('DISPLAY', ':1')
    return env


def kill_partition_procs():
    patterns = ['centered_navigation', 'nav2_', 'gz sim', 'test_dynamic_navigation', 'rosbag2_recorder', 'ffmpeg']
    for pat in patterns:
        subprocess.run(['pkill', '-9', '-f', pat], capture_output=True)


def wait_for_nav_ready(launch_log_path: Path, timeout_s: float = 120.0) -> bool:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            if launch_log_path.exists():
                content = launch_log_path.read_text(errors='ignore')
                if "Navigation active after simulation clock/TF readiness" in content:
                    time.sleep(2.0)
                    return True
        except Exception:
            pass
        time.sleep(1.0)
    return False


def start_screen_recorder(video_path: Path, display: str = ":1.0", fps: int = 15):
    video_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        FFMPEG_BIN,
        "-f", "x11grab",
        "-video_size", "1920x1080",
        "-framerate", str(fps),
        "-i", display,
        "-c:v", "libx264",
        "-preset", "ultrafast",
        "-crf", "23",
        "-pix_fmt", "yuv420p",
        "-movflags", "+frag_keyframe+empty_moov+default_base_moof",
        "-y", str(video_path)
    ]
    return subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, start_new_session=True)


def stop_process(proc, timeout_s: float = 5.0):
    if proc and proc.poll() is None:
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGINT)
            proc.wait(timeout=timeout_s)
        except Exception:
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
            except Exception:
                pass


def run_round(round_idx: int, cases: list, out_dir: Path, video_dir: Path, domain_id: int = 83, headless: bool = False,
              spawn_x: float = None, spawn_y: float = None, spawn_yaw: float = None,
              amcl_x: float = None, amcl_y: float = None, amcl_yaw: float = None):
    out_dir.mkdir(parents=True, exist_ok=True)
    video_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    partition = f'adam_round_{round_idx}_{ts}'
    env = get_ros_env(domain_id, partition)
    
    video_path = video_dir / f"round_{round_idx}_{ts}.mp4"
    launch_log_path = out_dir / 'launch.log'
    runner_log_path = out_dir / 'runner.log'
    bag_dir = out_dir / 'bag'

    print(f"\n=======================================================")
    print(f" ROUND {round_idx}: Cases {cases}")
    print(f" Time:      {ts}")
    print(f" Video:     {video_path}")
    print(f" Output:    {out_dir}")
    print(f"=======================================================\n")

    launch_proc = None
    bag_proc = None
    video_proc = None
    test_proc = None
    exec_error = None
    start_wall = time.monotonic()

    try:
        # Step 1: Start simulation & navigation
        print("[Step 1] Starting centered_navigation.launch.py...")
        with open(launch_log_path, 'w') as launch_out:
            launch_cmd = [
                'ros2', 'launch', 'adam_bringup', 'centered_navigation.launch.py',
                f"headless:={'true' if headless else 'false'}",
                f"rviz:=true",
            ]
            if spawn_x is not None:
                launch_cmd.append(f"spawn_x:={spawn_x}")
            if spawn_y is not None:
                launch_cmd.append(f"spawn_y:={spawn_y}")
            if spawn_yaw is not None:
                launch_cmd.append(f"spawn_yaw:={spawn_yaw}")
            if amcl_x is not None:
                launch_cmd.append(f"amcl_x:={amcl_x}")
            if amcl_y is not None:
                launch_cmd.append(f"amcl_y:={amcl_y}")
            if amcl_yaw is not None:
                launch_cmd.append(f"amcl_yaw:={amcl_yaw}")
            launch_proc = subprocess.Popen(launch_cmd, stdout=launch_out, stderr=subprocess.STDOUT, start_new_session=True, env=env)

        print("  Waiting for simulator topics and Nav2 lifecycle activation...")
        if not wait_for_nav_ready(launch_log_path, timeout_s=120.0):
            raise TimeoutError("Simulator failed to reach active lifecycle state within 120s")
        print("  Simulator topics and Nav2 lifecycle confirmed active.")

        # Step 2: Start screen recording
        if not headless:
            print(f"[Step 2] Starting Screen Recording (ffmpeg) on {env.get('DISPLAY', ':1.0')} -> {video_path.name}...")
            video_proc = start_screen_recorder(video_path, display=f"{env.get('DISPLAY', ':1')}.0", fps=15)
            time.sleep(1.0)
            if video_proc.poll() is not None:
                print(f"[WARN] ffmpeg exited immediately: {video_proc.stderr.read().decode('utf-8', errors='ignore')}")

        # Step 3: Start rosbag recording
        print(f"[Step 3] Recording rosbag to {bag_dir}...")
        if bag_dir.exists():
            shutil.rmtree(bag_dir, ignore_errors=True)
        bag_topics = [
            '/scan', '/tf', '/tf_static', '/odom', '/plan', '/cmd_vel', '/cmd_vel_nav',
            '/dynamic_obstacle_tracks', '/dynamic_obstacle_bodies',
            '/dynamic_speed_guard/state', '/speed_limit', '/collision_monitor_state'
        ]
        bag_cmd = ['ros2', 'bag', 'record', '-s', 'mcap', '-o', str(bag_dir)] + bag_topics
        bag_proc = subprocess.Popen(bag_cmd, start_new_session=True, env=env)
        time.sleep(1.0)

        # Step 4: Execute test_dynamic_navigation.py
        print(f"[Step 4] Executing test_dynamic_navigation.py with cases {cases}...")
        test_cmd = [
            sys.executable, '-u', str(WORKSPACE / 'scripts/test_dynamic_navigation.py'),
            '--run',
            '--cases', *cases,
            '--person',
            '--north-destination', 'pho_truong_khoa_b',
            '--output-dir', str(out_dir / 'nav_output'),
        ]
        with open(runner_log_path, 'w') as runner_out:
            test_proc = subprocess.Popen(test_cmd, stdout=runner_out, stderr=subprocess.STDOUT, env=env)
            # Timeout: generous budget for GUI rendering and long floor transit
            total_timeout = max(900.0, len(cases) * 450.0)
            ret = test_proc.wait(timeout=total_timeout)
        print(f"  test_dynamic_navigation exited with returncode {ret}")

    except Exception as exc:
        exec_error = str(exc)
        print(f"[ERROR] Exception during execution: {exc}")

    finally:
        print("[Cleanup] Stopping screen recording, rosbag, and simulation...")
        stop_process(video_proc, timeout_s=8.0)
        stop_process(bag_proc, timeout_s=5.0)
        stop_process(launch_proc, timeout_s=10.0)
        kill_partition_procs()
        time.sleep(2.0)

    elapsed_wall_s = time.monotonic() - start_wall

    # Step 5: Process and extract results
    round_summary = {
        'round': round_idx,
        'timestamp': ts,
        'elapsed_wall_s': elapsed_wall_s,
        'video_file': str(video_path) if video_path.exists() else None,
        'video_size_mb': round(video_path.stat().st_size / (1024*1024), 2) if video_path.exists() else 0.0,
        'exec_error': exec_error,
        'cases': {},
        'round_pass': True
    }

    nav_out = out_dir / 'nav_output'
    for c in cases:
        c_res_path = nav_out / c / 'result.json'
        if not c_res_path.exists():
            round_summary['cases'][c] = {'status': 'MISSING_RESULT', 'pass': False}
            round_summary['round_pass'] = False
            continue
        try:
            c_data = json.loads(c_res_path.read_text())
            c_metrics = c_data.get('metrics', {})
            c_goal = c_data.get('goal', {})
            c_home = c_data.get('home', {})
            
            clearance = c_metrics.get('min_conservative_footprint_clearance_m')
            contacts = c_metrics.get('robot_contact_samples', 999)
            goal_err = c_goal.get('xy_cm', 999.0)
            home_err = c_home.get('xy_cm', 999.0)
            status = c_data.get('status', 'FAIL')

            case_pass = (status == 'PASS' and contacts == 0 and c_data.get('accuracy_pass', False) and (clearance is not None and clearance >= 0.10))
            if not case_pass:
                round_summary['round_pass'] = False

            round_summary['cases'][c] = {
                'status': status,
                'pass': case_pass,
                'clearance_m': clearance,
                'contacts': contacts,
                'goal_status': c_goal.get('nav2_status'),
                'goal_xy_cm': goal_err,
                'home_status': c_home.get('nav2_status'),
                'home_xy_cm': home_err,
                'speed_pass': c_metrics.get('speed_pass'),
                'yield_data': c_metrics.get('crossing_yield') or c_metrics.get('following_yield') or c_metrics.get('balcony_yield')
            }
        except Exception as e:
            round_summary['cases'][c] = {'status': 'PARSE_ERROR', 'error': str(e), 'pass': False}
            round_summary['round_pass'] = False

    (out_dir / 'round_summary.json').write_text(json.dumps(round_summary, indent=2))
    print(f"\n--- ROUND {round_idx} RESULT: {'PASS' if round_summary['round_pass'] else 'FAIL'} ---")
    print(json.dumps(round_summary, indent=2))
    return round_summary


def main():
    parser = argparse.ArgumentParser(description="Comprehensive Dynamic Cases Test Runner (Cases 1-4)")
    parser.add_argument('--pilot', action='store_true', help="Run single Case 4 Pilot test")
    parser.add_argument('--repeat', type=int, default=1, help="Number of full rounds to execute")
    parser.add_argument('--round-prefix', type=str, default='round', help="Prefix for round output directory")
    parser.add_argument('--headless', action='store_true', help="Run without GUI (no screen recording)")
    parser.add_argument('--domain-id', type=int, default=83, help="ROS_DOMAIN_ID")
    parser.add_argument('--cases', nargs='+', default=['opposing', 'crossing', 'following', 'balcony'], help="Cases to run")
    parser.add_argument('--spawn-x', type=float, default=None, help="Initial spawn X position")
    parser.add_argument('--spawn-y', type=float, default=None, help="Initial spawn Y position")
    parser.add_argument('--spawn-yaw', type=float, default=None, help="Initial spawn Yaw orientation")
    parser.add_argument('--amcl-x', type=float, default=None, help="Initial AMCL X position")
    parser.add_argument('--amcl-y', type=float, default=None, help="Initial AMCL Y position")
    parser.add_argument('--amcl-yaw', type=float, default=None, help="Initial AMCL Yaw orientation")
    args = parser.parse_args()

    base_dir = WORKSPACE / 'outputs/comprehensive_acceptance_20261104'
    video_dir = base_dir / 'videos'
    base_dir.mkdir(parents=True, exist_ok=True)
    video_dir.mkdir(parents=True, exist_ok=True)

    if args.pilot:
        print("\n>>> EXECUTING PILOT TEST: CASE 4 (BALCONY) <<<")
        pilot_out = base_dir / 'pilot_balcony'
        summary = run_round(
            round_idx=0,
            cases=['balcony'],
            out_dir=pilot_out,
            video_dir=video_dir,
            domain_id=args.domain_id,
            headless=args.headless,
            spawn_x=args.spawn_x,
            spawn_y=args.spawn_y,
            spawn_yaw=args.spawn_yaw,
            amcl_x=args.amcl_x,
            amcl_y=args.amcl_y,
            amcl_yaw=args.amcl_yaw
        )
        sys.exit(0 if summary.get('round_pass') else 1)

    print(f"\n>>> EXECUTING {args.repeat} FULL ROUNDS OF ALL CASES: {args.cases} <<<")
    suite_summary = []
    consecutive_clean = 0

    for r in range(1, args.repeat + 1):
        round_out = base_dir / f"{args.round_prefix}_{r}"
        res = run_round(
            round_idx=r,
            cases=args.cases,
            out_dir=round_out,
            video_dir=video_dir,
            domain_id=args.domain_id,
            headless=args.headless,
            spawn_x=args.spawn_x,
            spawn_y=args.spawn_y,
            spawn_yaw=args.spawn_yaw,
            amcl_x=args.amcl_x,
            amcl_y=args.amcl_y,
            amcl_yaw=args.amcl_yaw
        )
        suite_summary.append(res)
        if res.get('round_pass'):
            consecutive_clean += 1
            print(f"\n>>> ROUND {r}/{args.repeat} PASSED! Consecutive clean rounds: {consecutive_clean} <<<\n")
        else:
            consecutive_clean = 0
            print(f"\n>>> ROUND {r}/{args.repeat} FAILED! Consecutive clean streak reset to 0 <<<\n")

    summary_file = base_dir / 'suite_summary.json'
    summary_file.write_text(json.dumps(suite_summary, indent=2))
    print(f"\n=======================================================")
    print(f" SUITE FINISHED: {consecutive_clean}/{args.repeat} ROUNDS CLEAN PASS")
    print(f" Summary: {summary_file}")
    print(f"=======================================================\n")
    sys.exit(0 if consecutive_clean == args.repeat else 1)


if __name__ == '__main__':
    main()
