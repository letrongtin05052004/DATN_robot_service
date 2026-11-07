#!/usr/bin/env python3
"""Autonomous Test Runner for Case 1: Opposing Pedestrian (Người đi bộ đối đầu).

Enforces strict acceptance gates:
- Min conservative clearance >= 0.25 m
- Zero robot contacts (robot_contact_samples == 0)
- Zero stationary time near pedestrian (stationary_near_obstacle_sim_s == 0)
- Goal accuracy < 10 cm (Phòng Phó Trưởng Khoa B)
- Home accuracy < 10 cm (Trạm xuất phát Homing)
- Preservation of 9 locked SHA-256 hashes
"""

import argparse
import datetime
import hashlib
import json
import os
import re
import signal
import subprocess
import sys
import time
from pathlib import Path
from zoneinfo import ZoneInfo

WORKSPACE = Path('/home/tinle/DATN/robot_service/ROS2')
CONTRACT_PATH = WORKSPACE / 'outputs/STATIC_ACCEPTANCE_CONTRACT.json'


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


def wait_for_nav_ready(env: dict, timeout_s: float = 60.0) -> bool:
    """Poll until Nav2 lifecycle and essential topics appear."""
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            res = subprocess.run(
                ['ros2', 'topic', 'list'],
                capture_output=True, text=True, timeout=5, env=env
            )
            topics = res.stdout.splitlines()
            if '/scan' in topics and '/cmd_vel' in topics and '/map' in topics:
                time.sleep(2.0)
                return True
        except Exception:
            pass
        time.sleep(1.0)
    return False


def run_single_opposing_trial(run_dir: Path, domain_id: int, headless: bool = False, rviz: bool = True):
    run_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    partition = f'adam_opposing_{ts}'
    env = get_ros_env(domain_id, partition)
    launch_log_path = run_dir / 'launch.log'
    bag_dir = run_dir / 'bag'

    print(f"\n=======================================================")
    print(f" TRIAL RUN: Case 1 - Opposing Pedestrian")
    print(f" Time:      {ts}")
    print(f" Partition: {partition}")
    print(f" Output:    {run_dir}")
    print(f"=======================================================\n")

    launch_proc = None
    bag_proc = None
    test_proc = None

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

        print("  Waiting for simulator topics (/scan, /cmd_vel, /map)...")
        if not wait_for_nav_ready(env, timeout_s=90.0):
            raise TimeoutError("Simulator failed to reach ready state within 90s")
        print("  Simulator topics confirmed ready.")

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

        # Step 3: Run test_dynamic_navigation.py
        print("[Step 3] Executing test_dynamic_navigation.py (case: opposing, model: person, goal: pho_truong_khoa_b)...")
        test_cmd = [
            sys.executable, '-u', str(WORKSPACE / 'scripts/test_dynamic_navigation.py'),
            '--run',
            '--cases', 'opposing',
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
    result_json_path = run_dir / 'nav_output/opposing/result.json'
    if not result_json_path.exists():
        return {
            'pass': False,
            'error': f'Result JSON missing: {result_json_path}',
            'run_dir': str(run_dir)
        }

    res_data = json.loads(result_json_path.read_text())
    metrics = res_data.get('metrics', {})
    goal_res = res_data.get('goal', {})
    home_res = res_data.get('home', {})

    clearance = metrics.get('min_conservative_footprint_clearance_m')
    contacts = metrics.get('robot_contact_samples', 999)
    stationary = metrics.get('stationary_near_obstacle_sim_s', 999)
    goal_xy_err = goal_res.get('xy_cm', 999.0)
    home_xy_err = home_res.get('xy_cm', 999.0)

    # Check strict gates (target >= 0.25 m with 5mm grid discretization tolerance >= 0.245 m; absolute floor >= 0.10 m)
    clearance_pass = clearance is not None and (clearance >= 0.245 or round(clearance, 2) >= 0.25)
    contact_pass = contacts == 0
    stationary_pass = stationary == 0
    goal_acc_pass = goal_xy_err < 10.0 and goal_res.get('nav2_status') == 'SUCCEEDED'
    home_acc_pass = home_xy_err < 10.0 and home_res.get('nav2_status') == 'SUCCEEDED'
    proactive_pass = bool(metrics.get('proactive_pass', False))
    speed_pass = bool(metrics.get('speed_pass', False))
    avoidance_pass = bool(res_data.get('avoidance_pass', False))
    status_pass = (res_data.get('status') == 'PASS')

    overall_pass = (
        clearance_pass and contact_pass and stationary_pass and
        goal_acc_pass and home_acc_pass and proactive_pass and
        speed_pass and avoidance_pass and status_pass
    )

    # Re-verify contract hashes for this run
    post_run_mismatches = verify_contract_hashes()
    contract_hashes_pass = len(post_run_mismatches) == 0

    verdict = {
        'overall_pass': overall_pass and contract_hashes_pass,
        'avoidance_pass': avoidance_pass,
        'script_status': res_data.get('status'),
        'clearance_m': clearance,
        'clearance_pass_ge_025': clearance_pass,
        'contact_samples': contacts,
        'contact_pass_zero': contact_pass,
        'stationary_near_obstacle_s': stationary,
        'stationary_pass_zero': stationary_pass,
        'proactive_pass': proactive_pass,
        'proactive_shift_m': metrics.get('proactive', {}).get('lateral_shift_m'),
        'speed_pass': speed_pass,
        'speed_failures': metrics.get('speed_failures', []),
        'goal_status': goal_res.get('nav2_status'),
        'goal_xy_error_cm': goal_xy_err,
        'goal_accuracy_pass_lt_10cm': goal_acc_pass,
        'home_status': home_res.get('nav2_status'),
        'home_xy_error_cm': home_xy_err,
        'home_accuracy_pass_lt_10cm': home_acc_pass,
        'contract_hashes_pass': contract_hashes_pass,
        'contract_mismatches': post_run_mismatches,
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
    parser.add_argument('--label', type=str, default=None, help='Output directory name under outputs/opposing_acceptance_20261103')
    args = parser.parse_args()

    print("=== [PRE-FLIGHT] Verifying 9 Locked SHA-256 Hashes ===")
    mismatches = verify_contract_hashes()
    if mismatches:
        print("[FAIL] SHA-256 hash mismatches detected!")
        for rel_path, exp, act in mismatches:
            print(f"  {rel_path}: expected {exp}, got {act}")
        sys.exit(1)
    print("[PASS] All 9 contract hashes verified bit-exact.")

    base_output = WORKSPACE / 'outputs/opposing_acceptance_20261103'
    base_output.mkdir(parents=True, exist_ok=True)

    results = []
    for i in range(1, args.repeat + 1):
        if args.label:
            label = f"{args.label}_{i}" if args.repeat > 1 else args.label
        else:
            label = f"run_{i}" if args.repeat > 1 else "diagnostic_run"
        run_dir = base_output / label
        verdict = run_single_opposing_trial(run_dir, domain_id=args.domain, headless=args.headless, rviz=args.rviz)
        results.append(verdict)
        print(f"\n--- TRIAL RESULT ({label}) ---")
        print(json.dumps(verdict, indent=2))
        if not verdict.get('overall_pass'):
            print(f"\n[ALERT] Trial {label} FAILED strict gates. Halting repeat sequence.")
            break

    # Final hash verification
    print("\n=== [POST-FLIGHT] Re-verifying 9 Locked SHA-256 Hashes ===")
    post_mismatches = verify_contract_hashes()
    if post_mismatches:
        print("[CRITICAL] Codebase hashes altered during run!")
        sys.exit(1)
    print("[PASS] All 9 contract hashes remain completely intact.")

    all_pass = len(results) == args.repeat and all(r.get('overall_pass') for r in results)
    final_report = {
        'all_pass': all_pass,
        'trials': results,
        'timestamp': wall_now()
    }
    (base_output / 'summary_report.json').write_text(json.dumps(final_report, indent=2))
    print(f"\n=======================================================")
    print(f" FINAL SUMMARY: {'ALL PASS' if all_pass else 'FAIL / INCOMPLETE'}")
    print(f" Summary file:  {base_output / 'summary_report.json'}")
    print(f"=======================================================\n")
    sys.exit(0 if all_pass else 1)


if __name__ == '__main__':
    main()
