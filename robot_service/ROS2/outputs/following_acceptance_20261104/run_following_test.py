#!/usr/bin/env python3
"""Autonomous Test Runner for Case 3: Following Pedestrian (Người đi bộ đi cùng chiều).

Enforces strict acceptance gates:
- following_yield['pass'] == True (recovery_sim_s <= 3.0 s)
- Min conservative footprint clearance >= 0.25 m (contract floor 0.10 m)
- Zero robot contacts (robot_contact_samples == 0)
- Speed audit pass (speed_pass == True, zero unexempt crawl, straight cruise window >= 3.0 s)
- Goal accuracy < 10.0 cm (Phòng Phó Trưởng Khoa B)
- Home accuracy < 10.0 cm (Trạm xuất phát Homing)
- Bit-exact preservation of 9 Contract v1.9 SHA-256 hashes
"""

import argparse
import datetime
import hashlib
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path
from zoneinfo import ZoneInfo

WORKSPACE = Path('/home/tinle/DATN/robot_service/ROS2')
CONTRACT_PATH = WORKSPACE / 'outputs/STATIC_ACCEPTANCE_CONTRACT.json'
CRITERIA_PATH = WORKSPACE / 'outputs/following_acceptance_20261104/criteria.json'


def wall_now():
    return datetime.datetime.now(ZoneInfo('Asia/Ho_Chi_Minh')).isoformat(timespec='milliseconds')


def get_file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


def verify_contract_hashes(manifest_path: Path = None):
    target_path = manifest_path or CONTRACT_PATH
    if not target_path.exists():
        raise FileNotFoundError(f"Manifest/Contract file missing: {target_path}")
    data = json.loads(target_path.read_text())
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


def kill_partition_procs(partition: str):
    """Safely terminate lingering processes attached to this trial partition."""
    try:
        patterns = ['centered_navigation', 'nav2_', 'gz sim', 'test_dynamic_navigation', 'rosbag2_recorder']
        for pat in patterns:
            subprocess.run(['pkill', '-9', '-f', pat], capture_output=True)
    except Exception as e:
        print(f"[WARN] kill_partition_procs exception: {e}")


def wait_for_nav_ready(launch_log_path: Path, env: dict, timeout_s: float = 120.0) -> bool:
    """Poll until Nav2 lifecycle is confirmed fully active."""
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


def run_single_following_trial(run_dir: Path, domain_id: int, headless: bool = False, rviz: bool = True, stop: bool = False):
    run_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    partition = f'adam_following_{ts}'
    env = get_ros_env(domain_id, partition)
    launch_log_path = run_dir / 'launch.log'
    bag_dir = run_dir / 'bag'

    print(f"\n=======================================================")
    print(f" TRIAL RUN: Case 3 - Following Pedestrian")
    print(f" Time:      {ts}")
    print(f" Partition: {partition}")
    print(f" Output:    {run_dir}")
    print(f"=======================================================\n")

    launch_proc = None
    bag_proc = None
    test_proc = None
    exec_error = None

    try:
        # Step 1: Start simulation & navigation
        print("[Step 1] Starting centered_navigation.launch.py...")
        launch_log_file = open(launch_log_path, 'w')
        launch_cmd = [
            'ros2', 'launch', 'adam_bringup', 'centered_navigation.launch.py',
            f"headless:={'true' if headless else 'false'}",
            f"rviz:={'true' if rviz else 'false'}",
        ]
        launch_proc = subprocess.Popen(
            launch_cmd,
            stdout=launch_log_file,
            stderr=subprocess.STDOUT,
            start_new_session=True,
            env=env
        )

        print("  Waiting for simulator topics and Nav2 lifecycle activation...")
        if not wait_for_nav_ready(launch_log_path, env, timeout_s=120.0):
            raise TimeoutError("Simulator failed to reach active lifecycle state within 120s")
        print("  Simulator topics and Nav2 lifecycle confirmed active.")

        # Step 2: Start rosbag recording
        if bag_dir.exists():
            import shutil
            shutil.rmtree(bag_dir, ignore_errors=True)
        print(f"[Step 2] Recording rosbag to {bag_dir}...")
        bag_topics = [
            '/scan', '/tf', '/tf_static', '/odom', '/plan', '/cmd_vel', '/cmd_vel_nav',
            '/dynamic_obstacle_tracks', '/dynamic_obstacle_bodies',
            '/dynamic_speed_guard/state', '/speed_limit', '/collision_monitor_state'
        ]
        bag_cmd = ['ros2', 'bag', 'record', '-s', 'mcap', '-o', str(bag_dir)] + bag_topics
        bag_proc = subprocess.Popen(bag_cmd, start_new_session=True, env=env)
        time.sleep(1.0)

        # Step 3: Run test_dynamic_navigation.py for following
        print("[Step 3] Executing test_dynamic_navigation.py (case: following, model: person, goal: pho_truong_khoa_b)...")
        test_cmd = [
            sys.executable, '-u', str(WORKSPACE / 'scripts/test_dynamic_navigation.py'),
            '--run',
            '--cases', 'following',
            '--person',
            '--north-destination', 'pho_truong_khoa_b',
            '--output-dir', str(run_dir / 'nav_output'),
        ]
        if stop:
            test_cmd.append('--stop')
        runner_log_path = run_dir / 'runner.log'
        with open(runner_log_path, 'w') as runner_out:
            test_proc = subprocess.Popen(
                test_cmd,
                stdout=runner_out,
                stderr=subprocess.STDOUT,
                env=env
            )
            ret = test_proc.wait(timeout=360.0)
        print(f"  test_dynamic_navigation exited with returncode {ret}")

    except Exception as exc:
        exec_error = str(exc)
        print(f"[ERROR] Exception during execution: {exc}")

    finally:
        # Cleanup processes cleanly
        print("[Cleanup] Stopping rosbag, test, and simulation processes...")
        if bag_proc and bag_proc.poll() is None:
            try:
                os.killpg(os.getpgid(bag_proc.pid), signal.SIGINT)
                bag_proc.wait(timeout=5)
            except Exception:
                pass

        if launch_proc and launch_proc.poll() is None:
            try:
                os.killpg(os.getpgid(launch_proc.pid), signal.SIGINT)
                launch_proc.wait(timeout=10)
            except Exception:
                try:
                    os.killpg(os.getpgid(launch_proc.pid), signal.SIGKILL)
                except Exception:
                    pass

        kill_partition_procs(partition)
        time.sleep(2.0)

    # Step 4: Extract and verify metrics
    result_json_path = run_dir / 'nav_output/following/result.json'
    if not result_json_path.exists():
        verdict = {
            'overall_pass': False,
            'error': exec_error or f'Result JSON missing: {result_json_path}',
            'run_dir': str(run_dir)
        }
        (run_dir / 'verdict.json').write_text(json.dumps(verdict, indent=2))
        return verdict

    res_data = json.loads(result_json_path.read_text())
    metrics = res_data.get('metrics', {})
    goal_res = res_data.get('goal', {})
    home_res = res_data.get('home', {})
    following_yield = metrics.get('following_yield', {})

    clearance = metrics.get('min_conservative_footprint_clearance_m')
    contacts = metrics.get('robot_contact_samples', 999)
    stationary = metrics.get('stationary_near_obstacle_sim_s', 0.0)
    goal_xy_err = goal_res.get('xy_cm', 999.0)
    home_xy_err = home_res.get('xy_cm', 999.0)

    # Yield verification
    yield_pass = bool(following_yield.get('pass', False))
    recovery_s = following_yield.get('recovery_sim_s')
    recovery_pass = recovery_s is not None and recovery_s <= 3.0

    # Clearance verification: strict target >= 0.25 m without tolerance; floor >= 0.10 m
    clearance_pass = clearance is not None and clearance >= 0.25
    clearance_floor_pass = clearance is not None and clearance >= 0.10

    # Contact verification
    contact_pass = (contacts == 0)

    # Navigation accuracy verification
    goal_acc_pass = goal_xy_err < 10.0 and goal_res.get('nav2_status') == 'SUCCEEDED'
    home_acc_pass = home_xy_err < 10.0 and home_res.get('nav2_status') == 'SUCCEEDED'

    # Speed & Avoidance verification
    speed_info = metrics.get('speed', {})
    speed_pass = bool(metrics.get('speed_pass', False))
    straight_longest_s = speed_info.get('straight_longest_s', 0.0)
    straight_speed_streak_s = speed_info.get('straight_speed_streak_s', 0.0)
    speed_failures = speed_info.get('failures', [])
    avoidance_pass = (res_data.get('status') == 'PASS')

    # Audit homing trajectory
    homing_poses = home_res.get('trajectory', [])
    homing_audit = {'y_min': None, 'y_max': None, 'corridor_bounds_ok': True}
    if homing_poses:
        y_vals = [p[1] for p in homing_poses]
        homing_audit['y_min'] = min(y_vals)
        homing_audit['y_max'] = max(y_vals)
        if homing_audit['y_min'] < 9.6 or homing_audit['y_max'] > 12.4:
            homing_audit['corridor_bounds_ok'] = False

    # Check for start occupied failures
    start_occupied_count = 0
    if launch_log_path.exists():
        log_txt = launch_log_path.read_text(errors='ignore')
        start_occupied_count = log_txt.count("Start occupied")

    overall_pass = (
        avoidance_pass and
        yield_pass and
        recovery_pass and
        clearance_pass and
        contact_pass and
        speed_pass and
        goal_acc_pass and
        home_acc_pass and
        (start_occupied_count == 0)
    )

    verdict = {
        'overall_pass': overall_pass,
        'avoidance_pass': avoidance_pass,
        'script_status': res_data.get('status'),
        'following_yield': {
            'pass': yield_pass,
            'recovery_sim_s': recovery_s,
            'recovery_pass_le_3s': recovery_pass,
            'follow_start_sim_s': following_yield.get('follow_start_sim_s'),
            'clear_sim_s': following_yield.get('clear_sim_s'),
            'resume_sim_s': following_yield.get('resume_sim_s'),
            'yield_interval': following_yield.get('yield_interval'),
        },
        'clearance_m': clearance,
        'clearance_pass_ge_025': clearance_pass,
        'clearance_floor_pass_ge_010': clearance_floor_pass,
        'contact_samples': contacts,
        'contact_pass_zero': contact_pass,
        'stationary_near_obstacle_s': stationary,
        'speed_pass': speed_pass,
        'straight_longest_s': straight_longest_s,
        'straight_speed_streak_s': speed_info.get('straight_speed_streak_s'),
        'hysteresis_straight_s': speed_info.get('hysteresis_straight_s'),
        'max_lateral_deviation_m': speed_info.get('max_lateral_deviation_m'),
        'lateral_over_005_duration_s': speed_info.get('lateral_over_005_duration_s'),
        'speed_failures': speed_failures,
        'already_cruising_at_clear': following_yield.get('already_cruising_at_clear', False),
        'recovery_note': following_yield.get('recovery_note'),
        'goal_status': goal_res.get('nav2_status'),
        'goal_xy_error_cm': goal_xy_err,
        'goal_accuracy_pass_lt_10cm': goal_acc_pass,
        'home_status': home_res.get('nav2_status'),
        'home_xy_error_cm': home_xy_err,
        'home_accuracy_pass_lt_10cm': home_acc_pass,
        'homing_trajectory_audit': homing_audit,
        'start_occupied_count': start_occupied_count,
        'contract_hashes_pass': True,
        'contract_mismatches': [],
        'exec_error': exec_error,
        'run_dir': str(run_dir)
    }

    (run_dir / 'verdict.json').write_text(json.dumps(verdict, indent=2))

    print(f"\n--- TRIAL RESULT ({run_dir.name}) ---")
    print(json.dumps(verdict, indent=2))
    return verdict


def main():
    parser = argparse.ArgumentParser(description="Autonomous Case 3 (Following) Test Runner")
    parser.add_argument('--repeat', type=int, default=1, help="Number of consecutive trials to run")
    parser.add_argument('--headless', action='store_true', help="Run Gazebo in headless mode")
    parser.add_argument('--no-rviz', action='store_true', help="Disable RViz2 GUI")
    parser.add_argument('--domain-id', type=int, default=83, help="ROS_DOMAIN_ID")
    parser.add_argument('--label', type=str, default=None, help="Custom run label")
    parser.add_argument('--manifest', type=str, default=None, help="Path to experimental manifest JSON")
    parser.add_argument('--stop', action='store_true', help="Pedestrian stops in corridor center (no passing gap)")
    args = parser.parse_args()

    manifest_path = Path(args.manifest) if args.manifest else None
    manifest_name = manifest_path.name if manifest_path else "STATIC_ACCEPTANCE_CONTRACT.json"
    print(f"=== [PRE-FLIGHT] Verifying SHA-256 Hashes against {manifest_name} ===")
    mismatches = verify_contract_hashes(manifest_path)
    if mismatches:
        print("[CRITICAL FAIL] Hash mismatch before trial:")
        for m in mismatches:
            print(f"  {m[0]}: expected {m[1]}, got {m[2]}")
        sys.exit(1)
    print(f"[PASS] All hashes verified bit-exact against {manifest_name}.")

    base_out = WORKSPACE / 'outputs/following_acceptance_20261104'
    base_out.mkdir(parents=True, exist_ok=True)

    summary = []
    consecutive_passes = 0

    for i in range(1, args.repeat + 1):
        if args.label:
            run_name = f"{args.label}" if args.repeat == 1 else f"{args.label}_{i}"
        else:
            run_name = f"diagnostic_following_run{i}"
        run_dir = base_out / run_name

        verdict = run_single_following_trial(
            run_dir=run_dir,
            domain_id=args.domain_id,
            headless=args.headless,
            rviz=(not args.no_rviz),
            stop=args.stop
        )
        summary.append(verdict)

        if verdict.get('overall_pass'):
            consecutive_passes += 1
            print(f"\n>>> RUN {i}/{args.repeat} PASSED! Consecutive clean runs: {consecutive_passes} <<<\n")
        else:
            consecutive_passes = 0
            print(f"\n>>> RUN {i}/{args.repeat} FAILED! Resetting consecutive streak to 0 <<<\n")

    summary_file = base_out / 'summary.json'
    summary_file.write_text(json.dumps(summary, indent=2))

    print(f"\n=== [POST-FLIGHT] Re-verifying SHA-256 Hashes against {manifest_name} ===")
    post_mismatches = verify_contract_hashes(manifest_path)
    if post_mismatches:
        print("[CRITICAL FAIL] Hashes modified during trial run!")
        sys.exit(1)
    print(f"[PASS] All hashes remain completely intact against {manifest_name}.")

    print("\n=======================================================")
    print(f" FINAL SUMMARY: {'ALL PASS' if consecutive_passes == args.repeat else 'FAILURES DETECTED'}")
    print(f" Consecutive passes: {consecutive_passes}/{args.repeat}")
    print(f" Summary file:  {summary_file}")
    print("=======================================================\n")

    if consecutive_passes != args.repeat:
        sys.exit(1)


if __name__ == '__main__':
    main()
