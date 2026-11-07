#!/usr/bin/env python3
"""Autonomous Test Runner for Case 2: Crossing Pedestrian (Người đi bộ cắt ngang).

Enforces strict acceptance gates:
- crossing_yield['pass'] == True (yield detected, recovery_sim_s <= 3.0 s)
- Min conservative footprint clearance >= 0.245 m (target 0.25 m, contract floor 0.10 m)
- Zero robot contacts (robot_contact_samples == 0)
- Speed audit pass (speed_pass == True, zero unexempt crawl, straight cruise window >= 3.0 s)
- Goal accuracy < 10.0 cm (Phòng Phó Trưởng Khoa B)
- Home accuracy < 10.0 cm (Trạm xuất phát Homing)
- Bit-exact preservation of 9 Contract v1.1 SHA-256 hashes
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
CRITERIA_PATH = WORKSPACE / 'outputs/crossing_acceptance_20261103/criteria.json'


def wall_now():
    return datetime.datetime.now(ZoneInfo('Asia/Ho_Chi_Minh')).isoformat(timespec='milliseconds')


def get_file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


def verify_contract_hashes():
    if not CONTRACT_PATH.exists():
        raise FileNotFoundError(f"Contract file missing: {CONTRACT_PATH}")
    contract = json.loads(CONTRACT_PATH.read_text())
    mismatches = []
    for rel_path, expected_hash in contract['config_sha256'].items():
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
        'source /opt/ros/jazzy/setup.bash && '
        f'source {WORKSPACE}/install/setup.bash && '
        'env'
    )
    res = subprocess.run(['bash', '-c', cmd], capture_output=True, text=True, check=True)
    env = dict(line.split('=', 1) for line in res.stdout.splitlines() if '=' in line)

    env['ROS_DOMAIN_ID'] = str(domain_id)
    env['FASTDDS_BUILTIN_TRANSPORTS'] = 'UDPv4'
    env['ROS_AUTOMATIC_DISCOVERY_RANGE'] = 'LOCALHOST'
    env['GZ_PARTITION'] = partition
    env['DISPLAY'] = ':1'

    gz_res = f"{WORKSPACE}/install/adam_bringup/share:{WORKSPACE}/install/adam_description/share"
    if 'GZ_SIM_RESOURCE_PATH' in env:
        env['GZ_SIM_RESOURCE_PATH'] = f"{gz_res}:{env['GZ_SIM_RESOURCE_PATH']}"
    else:
        env['GZ_SIM_RESOURCE_PATH'] = gz_res

    env['__NV_PRIME_RENDER_OFFLOAD'] = '1'
    env['__GLX_VENDOR_LIBRARY_NAME'] = 'nvidia'
    env['QT_XCB_GL_INTEGRATION'] = 'xcb_glx'
    return env


def kill_partition_procs(partition: str):
    """Clean up any remaining Gazebo / ROS processes for this partition."""
    try:
        for proc in Path('/proc').iterdir():
            if not proc.name.isdigit():
                continue
            try:
                cmd = (proc / 'cmdline').read_bytes().replace(b'\0', b' ').decode(errors='ignore').strip()
                env = (proc / 'environ').read_bytes().split(b'\0')
                if f'GZ_PARTITION={partition}'.encode() in env:
                    os.kill(int(proc.name), signal.SIGKILL)
            except (OSError, ValueError):
                pass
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


def run_single_crossing_trial(run_dir: Path, domain_id: int, headless: bool = False, rviz: bool = True):
    run_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    partition = f'adam_crossing_{ts}'
    env = get_ros_env(domain_id, partition)
    launch_log_path = run_dir / 'launch.log'
    bag_dir = run_dir / 'bag'

    print(f"\n=======================================================")
    print(f" TRIAL RUN: Case 2 - Crossing Pedestrian")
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
        print(f"[Step 2] Recording rosbag to {bag_dir}...")
        bag_topics = [
            '/scan', '/tf', '/tf_static', '/odom', '/plan', '/cmd_vel', '/cmd_vel_nav',
            '/dynamic_obstacle_tracks', '/dynamic_obstacle_bodies',
            '/dynamic_speed_guard/state', '/speed_limit', '/collision_monitor_state'
        ]
        bag_cmd = ['ros2', 'bag', 'record', '-s', 'mcap', '-o', str(bag_dir)] + bag_topics
        bag_proc = subprocess.Popen(bag_cmd, start_new_session=True, env=env)
        time.sleep(1.0)

        # Step 3: Run test_dynamic_navigation.py for crossing
        print("[Step 3] Executing test_dynamic_navigation.py (case: crossing, model: person, goal: pho_truong_khoa_b)...")
        test_cmd = [
            sys.executable, '-u', str(WORKSPACE / 'scripts/test_dynamic_navigation.py'),
            '--run',
            '--cases', 'crossing',
            '--person',
            '--north-destination', 'pho_truong_khoa_b',
            '--output-dir', str(run_dir / 'nav_output'),
        ]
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
    result_json_path = run_dir / 'nav_output/crossing/result.json'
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
    crossing_yield = metrics.get('crossing_yield', {})

    clearance = metrics.get('min_conservative_footprint_clearance_m')
    contacts = metrics.get('robot_contact_samples', 999)
    stationary = metrics.get('stationary_near_obstacle_sim_s', 0.0)
    goal_xy_err = goal_res.get('xy_cm', 999.0)
    home_xy_err = home_res.get('xy_cm', 999.0)

    # Yield verification
    yield_pass = bool(crossing_yield.get('pass', False))
    recovery_s = crossing_yield.get('recovery_sim_s')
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
    avoidance_pass = bool(res_data.get('avoidance_pass', False))
    status_pass = (res_data.get('status') == 'PASS')

    # Audit Homing phase from nav_output/sessions/*/trajectory.jsonl
    homing_y_min, homing_y_max = None, None
    sessions_dir = run_dir / 'nav_output/sessions'
    if sessions_dir.exists():
        jsonl_files = list(sessions_dir.glob('*/trajectory.jsonl'))
        if jsonl_files:
            try:
                homing_rows = []
                for line in jsonl_files[0].read_text().splitlines():
                    if line.strip():
                        obj = json.loads(line)
                        homing_rows.append(obj)
                if homing_rows:
                    y_vals = [r['y'] for r in homing_rows if 'y' in r and isinstance(r['y'], (int, float))]
                    if y_vals:
                        homing_y_min = min(y_vals)
                        homing_y_max = max(y_vals)
            except Exception as e:
                print(f"[WARN] Failed to parse homing trajectory: {e}")

    # Count Start occupied in launch.log
    start_occupied_count = 0
    if launch_log_path.exists():
        start_occupied_count = launch_log_path.read_text().count("Start occupied")

    # Contract hash verification
    post_run_mismatches = verify_contract_hashes()
    contract_hashes_pass = len(post_run_mismatches) == 0

    overall_pass = (
        yield_pass and recovery_pass and
        clearance_pass and contact_pass and
        goal_acc_pass and home_acc_pass and
        speed_pass and avoidance_pass and status_pass and
        contract_hashes_pass and exec_error is None and
        start_occupied_count == 0
    )

    verdict = {
        'overall_pass': overall_pass,
        'avoidance_pass': avoidance_pass,
        'script_status': res_data.get('status'),
        'crossing_yield': {
            'pass': yield_pass,
            'recovery_sim_s': recovery_s,
            'recovery_pass_le_3s': recovery_pass,
            'entry_sim_s': crossing_yield.get('entry_sim_s'),
            'clear_sim_s': crossing_yield.get('clear_sim_s'),
            'resume_sim_s': crossing_yield.get('resume_sim_s'),
            'yield_interval': crossing_yield.get('yield_interval')
        },
        'clearance_m': clearance,
        'clearance_pass_ge_025': clearance_pass,
        'clearance_floor_pass_ge_010': clearance_floor_pass,
        'contact_samples': contacts,
        'contact_pass_zero': contact_pass,
        'stationary_near_obstacle_s': stationary,
        'speed_pass': speed_pass,
        'straight_longest_s': straight_longest_s,
        'speed_failures': speed_info.get('failures', []),
        'goal_status': goal_res.get('nav2_status'),
        'goal_xy_error_cm': goal_xy_err,
        'goal_accuracy_pass_lt_10cm': goal_acc_pass,
        'home_status': home_res.get('nav2_status'),
        'home_xy_error_cm': home_xy_err,
        'home_accuracy_pass_lt_10cm': home_acc_pass,
        'homing_trajectory_audit': {
            'y_min': homing_y_min,
            'y_max': homing_y_max,
            'corridor_bounds_ok': homing_y_min is not None and 10.4 <= homing_y_min <= 11.2 and 10.4 <= homing_y_max <= 11.2
        },
        'start_occupied_count': start_occupied_count,
        'contract_hashes_pass': contract_hashes_pass,
        'contract_mismatches': post_run_mismatches,
        'exec_error': exec_error,
        'run_dir': str(run_dir)
    }

    (run_dir / 'verdict.json').write_text(json.dumps(verdict, indent=2))
    return verdict


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--domain', type=int, default=83, help='ROS_DOMAIN_ID (default: 83)')
    parser.add_argument('--headless', action='store_true', default=False, help='Run Gazebo headless')
    parser.add_argument('--rviz', action='store_true', default=True, help='Launch RViz')
    parser.add_argument('--repeat', type=int, default=1, help='Number of trials (default: 1 for diagnostic)')
    parser.add_argument('--label', type=str, default=None, help='Output directory name under outputs/crossing_acceptance_20261103')
    args = parser.parse_args()

    print("=== [PRE-FLIGHT] Verifying 9 Locked SHA-256 Hashes ===")
    mismatches = verify_contract_hashes()
    if mismatches:
        print("[FAIL] SHA-256 hash mismatches detected!")
        for rel_path, exp, act in mismatches:
            print(f"  {rel_path}: expected {exp}, got {act}")
        sys.exit(1)
    print("[PASS] All 9 contract hashes verified bit-exact.")

    base_dir = WORKSPACE / 'outputs/crossing_acceptance_20261103'
    base_dir.mkdir(parents=True, exist_ok=True)

    if args.label:
        runs = [base_dir / args.label]
    elif args.repeat == 1:
        runs = [base_dir / 'diagnostic_run']
    else:
        runs = [base_dir / f'acceptance_v19_run{i+1}' for i in range(args.repeat)]

    overall_results = []
    for r_dir in runs:
        verdict = run_single_crossing_trial(
            r_dir,
            domain_id=args.domain,
            headless=args.headless,
            rviz=args.rviz
        )
        overall_results.append(verdict)
        print(f"\n--- Run Result ({r_dir.name}) ---")
        print(f"  Overall Pass:    {verdict.get('overall_pass')}")
        print(f"  Crossing Yield:  {verdict.get('crossing_yield', {}).get('pass')} (recovery: {verdict.get('crossing_yield', {}).get('recovery_sim_s')} s)")
        print(f"  Clearance:       {verdict.get('clearance_m')} m (Pass >= 0.25m: {verdict.get('clearance_pass_ge_025')})")
        print(f"  Contacts:        {verdict.get('contact_samples')} (Pass: {verdict.get('contact_pass_zero')})")
        print(f"  Speed Pass:      {verdict.get('speed_pass')} (Failures: {verdict.get('speed_failures')})")
        print(f"  Goal XY Error:   {verdict.get('goal_xy_error_cm')} cm (Pass < 10cm: {verdict.get('goal_accuracy_pass_lt_10cm')})")
        print(f"  Home XY Error:   {verdict.get('home_xy_error_cm')} cm (Pass < 10cm: {verdict.get('home_accuracy_pass_lt_10cm')})")
        print(f"  Homing Trajectory: y in [{verdict.get('homing_trajectory_audit', {}).get('y_min')}, {verdict.get('homing_trajectory_audit', {}).get('y_max')}] (Bounds OK: {verdict.get('homing_trajectory_audit', {}).get('corridor_bounds_ok')})")
        print(f"  Start Occupied:  {verdict.get('start_occupied_count')}")

    summary_file = base_dir / 'summary.json'
    summary_file.write_text(json.dumps(overall_results, indent=2))
    print(f"\nSaved overall summary to {summary_file}")

    all_passed = all(v.get('overall_pass', False) for v in overall_results)
    sys.exit(0 if all_passed else 1)


if __name__ == '__main__':
    main()
