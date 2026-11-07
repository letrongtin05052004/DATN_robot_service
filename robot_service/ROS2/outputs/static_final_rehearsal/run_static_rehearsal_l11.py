#!/usr/bin/env python3
"""Autonomous runner for Static Final Rehearsal L1.1.

Coordinates Gazebo, Nav2, manual_room_test CLI backend, rehearsal obstacles,
rosbag recording, and automated audit across 4 legs:
1. bo_mon_co_dien_tu
2. ptn_do_luong
3. truong_khoa
4. home

Enforces zero false bodies/tracks, positive obstacle clearance, speed in [0.3, 0.6] m/s,
0 recoveries, and arrival accuracy < 10 cm.
"""

import argparse
import csv
import datetime
import hashlib
import json
import os
import queue
import re
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path
from zoneinfo import ZoneInfo

WORKSPACE = Path('/home/tinle/DATN/robot_service/ROS2')
OBSTACLES_SCRIPT = WORKSPACE / 'outputs/static_final_rehearsal/rehearsal_obstacles.py'
AUDIT_SCRIPT = WORKSPACE / 'outputs/static_final_rehearsal/audit_rehearsal.py'


def wall_now():
    return datetime.datetime.now(ZoneInfo('Asia/Ho_Chi_Minh')).isoformat(timespec='milliseconds')


def get_file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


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
    env['ROS_AUTOMATIC_DISCOVERY_RANGE'] = 'SUBNET'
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


def kill_partition_gazebo(partition: str):
    """Clean up any detached Gazebo instances belonging to this partition."""
    try:
        for proc in Path('/proc').iterdir():
            if not proc.name.isdigit():
                continue
            try:
                cmd = (proc / 'cmdline').read_bytes().replace(b'\0', b' ').decode(errors='ignore').strip()
                env = (proc / 'environ').read_bytes().split(b'\0')
                if ('gz sim' in cmd or 'ruby' in cmd) and (f'GZ_PARTITION={partition}'.encode() in env):
                    os.kill(int(proc.name), signal.SIGKILL)
            except (OSError, ValueError):
                pass
    except Exception as e:
        print(f"[WARN] kill_partition_gazebo exception: {e}")


def audit_rosbag(bag_path: Path):
    """Audit rosbag for false tracks/bodies and speed limit events."""
    import rosbag2_py
    from rclpy.serialization import deserialize_message
    from rosidl_runtime_py.utilities import get_message

    reader = rosbag2_py.SequentialReader()
    storage_options = rosbag2_py.StorageOptions(uri=str(bag_path), storage_id='mcap')
    converter_options = rosbag2_py.ConverterOptions(input_serialization_format='cdr', output_serialization_format='cdr')
    reader.open(storage_options, converter_options)
    topic_types = {t.name: get_message(t.type) for t in reader.get_all_topics_and_types()}

    bodies_nonempty = 0
    tracks_was_moving_count = 0
    speed_limit_violations = 0
    static_vetoed_total = 0
    state_messages = 0

    while reader.has_next():
        topic, data, t = reader.read_next()
        if topic == '/dynamic_obstacle_bodies':
            msg = deserialize_message(data, topic_types[topic])
            if len(msg.cells) > 0:
                bodies_nonempty += 1
        elif topic == '/dynamic_obstacle_tracks':
            msg = deserialize_message(data, topic_types[topic])
            # data has [t, x, y, vx, vy, age, ...] - if len > 1, there is a was_moving track
            if len(msg.data) > 1:
                tracks_was_moving_count += 1
        elif topic == '/dynamic_speed_guard/state':
            msg = deserialize_message(data, topic_types[topic])
            st = json.loads(msg.data)
            state_messages += 1
            static_vetoed_total += st.get('static_vetoed', 0)
        elif topic == '/speed_limit':
            msg = deserialize_message(data, topic_types[topic])
            # Default unconstrained is speed_limit == 0.0. If speed_limit > 0.0, an advisory cap was triggered
            if msg.percentage is False and msg.speed_limit > 0.0:
                speed_limit_violations += 1

    return {
        'bodies_nonempty': bodies_nonempty,
        'tracks_was_moving_count': tracks_was_moving_count,
        'speed_limit_violations': speed_limit_violations,
        'static_vetoed_total': static_vetoed_total,
        'state_messages': state_messages,
    }


def audit_launch_log(log_path: Path):
    """Check launch log for warnings/failures."""
    text = log_path.read_text(errors='ignore')
    return {
        'predict_active_count': len(re.findall(r'predict\s+active', text, re.IGNORECASE)),
        'optimizer_fail_count': len(re.findall(r'Optimizer\s+fail', text, re.IGNORECASE)),
        'start_occupied_count': len(re.findall(r'Start\s+occupied', text, re.IGNORECASE)),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--domain', type=int, default=83, help='Isolated ROS_DOMAIN_ID (default: 83)')
    parser.add_argument('--headless', action='store_true', default=False, help='Run Gazebo headless (default: False)')
    parser.add_argument('--rviz', action='store_true', default=True, help='Launch RViz (default: True)')
    parser.add_argument('--timeout-ready', type=float, default=240.0, help='Max seconds to wait for sim/Nav2 ready')
    parser.add_argument('--timeout-leg', type=float, default=300.0, help='Max seconds per navigation leg')
    args = parser.parse_args()

    ts = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    run_dir = WORKSPACE / f'outputs/static_final_rehearsal/runs/rehearsal_l11_{ts}'
    run_dir.mkdir(parents=True, exist_ok=True)
    bag_dir = run_dir / 'bag'
    launch_log_path = run_dir / 'launch.log'
    run_json_path = run_dir / 'run.json'
    verdict_json_path = run_dir / 'verdict.json'

    partition = f'adam_static_l11_{ts}'
    print(f"=== Starting Static Rehearsal L1.1 ===")
    print(f"Timestamp:  {ts}")
    print(f"Domain ID:  {args.domain}")
    print(f"Partition:  {partition}")
    print(f"Run dir:    {run_dir}")

    # Check preflight: display
    res_x = subprocess.run(['xdpyinfo', '-display', ':1'], capture_output=True)
    if res_x.returncode != 0:
        print("[FAIL] DISPLAY=:1 is not accessible. Aborting.")
        sys.exit(1)

    # Component hashes
    guard_path = WORKSPACE / 'scripts/dynamic_speed_guard.py'
    critic_path = WORKSPACE / 'build/adam_corridor_controller/libadam_corridor_controller.so'
    nav2_yaml_path = WORKSPACE / 'install/adam_bringup/share/adam_bringup/config/nav2_iuh_centered.yaml'
    
    hashes = {
        'dynamic_speed_guard.py': get_file_sha256(guard_path),
        'libadam_corridor_controller.so': get_file_sha256(critic_path),
        'nav2_iuh_centered.yaml': get_file_sha256(nav2_yaml_path),
    }
    print("Component hashes:")
    for k, v in hashes.items():
        print(f"  {k}: {v}")

    env = get_ros_env(args.domain, partition)
    
    run_meta = {
        'timestamp': ts,
        'domain_id': args.domain,
        'partition': partition,
        'hashes': hashes,
        'started_wall': wall_now(),
    }
    run_json_path.write_text(json.dumps(run_meta, indent=2))

    launch_proc = None
    cli_proc = None
    bag_proc = None
    session_dir = None
    finished_records = []
    
    try:
        # Step 1: Launch navigation & simulation
        print("\n[Step 1] Launching centered_navigation.launch.py...")
        launch_log_file = open(launch_log_path, 'w')
        launch_cmd = [
            'ros2', 'launch', 'adam_bringup', 'centered_navigation.launch.py',
            f"headless:={'true' if args.headless else 'false'}",
            f"rviz:={'true' if args.rviz else 'false'}",
        ]
        launch_proc = subprocess.Popen(
            launch_cmd,
            stdout=launch_log_file,
            stderr=subprocess.STDOUT,
            start_new_session=True,
            env=env,
        )

        # Step 2: Launch manual_room_test CLI
        print("\n[Step 2] Launching manual_room_test.py --cli --json-events...")
        cli_cmd = [
            sys.executable, '-u', str(WORKSPACE / 'scripts/manual_room_test.py'),
            '--cli', '--json-events',
            '--output-root', str(WORKSPACE / 'outputs/static_final_rehearsal/runs'),
        ]
        cli_proc = subprocess.Popen(
            cli_cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
            env=env,
        )

        snapshot_state = {}
        state_lock = threading.Lock()
        events_queue = queue.Queue()

        def cli_stdout_reader():
            for line in cli_proc.stdout:
                line = line.strip()
                if not line or not line.startswith('{'):
                    continue
                try:
                    ev = json.loads(line)
                    ev_type = ev.get('type')
                    if ev_type == 'session':
                        with state_lock:
                            nonlocal session_dir
                            session_dir = Path(ev['output_dir'])
                        print(f"  [CLI Event] Session directory: {session_dir}")
                    elif ev_type == 'snapshot':
                        with state_lock:
                            snapshot_state.update(ev)
                    elif ev_type == 'job_finished':
                        print(f"  [CLI Event] Job finished: {ev['record']['destination_id']} -> {ev['record']['nav2_status']}")
                        events_queue.put(ev['record'])
                    elif ev_type == 'error':
                        print(f"  [CLI Error] {ev.get('message')}")
                except Exception as e:
                    pass

        reader_thread = threading.Thread(target=cli_stdout_reader, daemon=True)
        reader_thread.start()

        # Step 3: Wait for system ready
        print("\n[Step 3] Waiting for Nav2 & Gazebo to settle (ready && data_ready && !busy)...")
        deadline = time.monotonic() + args.timeout_ready
        is_ready = False
        while time.monotonic() < deadline:
            with state_lock:
                r = snapshot_state.get('ready', False)
                dr = snapshot_state.get('data_ready', False)
                b = snapshot_state.get('busy', False)
                ea = snapshot_state.get('external_active', False)
                msg = snapshot_state.get('message', '')
            if r and dr and not b and not ea:
                is_ready = True
                print(f"  System is READY! (message: {msg})")
                break
            time.sleep(1.0)

        if not is_ready:
            raise RuntimeError(f"Timeout waiting for system ready after {args.timeout_ready}s. Last message: {snapshot_state.get('message')}")

        # Step 4: Spawn rehearsal obstacles
        print("\n[Step 4] Spawning rehearsal obstacles...")
        res_spawn = subprocess.run([sys.executable, str(OBSTACLES_SCRIPT), 'spawn'], capture_output=True, text=True, env=env)
        print(f"  Spawn output: {res_spawn.stdout.strip()}")
        
        # Poll status until all 6 obstacles appear in the Gazebo scene
        present_count = 0
        stat_data = []
        for attempt in range(20):
            time.sleep(0.5)
            res_stat = subprocess.run([sys.executable, str(OBSTACLES_SCRIPT), 'status'], capture_output=True, text=True, env=env)
            if res_stat.returncode == 0:
                try:
                    stat_data = json.loads(res_stat.stdout)
                    present_count = sum(1 for o in stat_data if o.get('present'))
                    if present_count == 6:
                        break
                except Exception:
                    pass
        print(f"  Obstacles status: {present_count}/6 present.")
        if present_count != 6:
            raise RuntimeError(f"Expected 6 obstacles present, found {present_count}: {stat_data}")

        time.sleep(2.0)

        # Step 5: Start rosbag recording
        print(f"\n[Step 5] Starting rosbag recording to {bag_dir}...")
        bag_topics = [
            '/scan', '/tf', '/tf_static', '/odom', '/plan', '/cmd_vel',
            '/dynamic_obstacle_tracks', '/dynamic_obstacle_bodies',
            '/dynamic_speed_guard/state', '/speed_limit'
        ]
        bag_cmd = ['ros2', 'bag', 'record', '-s', 'mcap', '-o', str(bag_dir)] + bag_topics
        bag_proc = subprocess.Popen(bag_cmd, start_new_session=True, env=env)
        time.sleep(2.5)

        # Step 6: Execute 4 legs
        legs = [
            ('bo_mon_co_dien_tu', 'go bo_mon_co_dien_tu\n'),
            ('ptn_do_luong', 'go ptn_do_luong\n'),
            ('truong_khoa', 'go truong_khoa\n'),
            ('home', 'home\n'),
        ]

        for idx, (dest, cmd_str) in enumerate(legs, 1):
            print(f"\n[Step 6.{idx}] Executing leg: {dest}...")
            
            # Ensure idle before sending
            idle_wait = 0
            while idle_wait < 30:
                with state_lock:
                    r = snapshot_state.get('ready', False)
                    b = snapshot_state.get('busy', False)
                if r and not b:
                    break
                time.sleep(1.0)
                idle_wait += 1

            # Send command
            print(f"  Sending command to CLI: {cmd_str.strip()}")
            cli_proc.stdin.write(cmd_str)
            cli_proc.stdin.flush()

            # Wait for job_finished event
            leg_deadline = time.monotonic() + args.timeout_leg
            finished = False
            while time.monotonic() < leg_deadline:
                try:
                    rec = events_queue.get(timeout=1.0)
                    if rec['destination_id'] == dest:
                        finished = True
                        finished_records.append(rec)
                        print(f"  [Leg Complete] status={rec['nav2_status']}, error_xy={rec.get('xy_cm')} cm, recoveries={rec.get('recoveries')}")
                        if rec['nav2_status'] != 'SUCCEEDED' or rec['origin'] != 'manual':
                            raise RuntimeError(f"Leg {dest} failed criteria: status={rec['nav2_status']}, origin={rec['origin']}")
                        break
                except queue.Empty:
                    if cli_proc.poll() is not None:
                        raise RuntimeError(f"manual_room_test CLI exited unexpectedly during leg {dest}!")

            if not finished:
                raise RuntimeError(f"Timeout waiting for leg {dest} to finish after {args.timeout_leg}s!")

            # Allow 2s settle after arrival
            time.sleep(2.0)

        print("\nAll 4 legs successfully completed!")

    finally:
        print("\n[Step 7] Starting Teardown...")
        # Stop rosbag
        if bag_proc and bag_proc.poll() is None:
            print("  Stopping rosbag recording...")
            try:
                os.killpg(os.getpgid(bag_proc.pid), signal.SIGINT)
                bag_proc.wait(timeout=15)
            except Exception as e:
                print(f"  Error stopping rosbag: {e}")

        # Remove obstacles
        print("  Removing rehearsal obstacles...")
        try:
            subprocess.run([sys.executable, str(OBSTACLES_SCRIPT), 'remove'], capture_output=True, text=True, env=env, timeout=10)
        except Exception as e:
            print(f"  Error removing obstacles: {e}")

        # Stop CLI
        if cli_proc and cli_proc.poll() is None:
            print("  Sending quit to manual_room_test CLI...")
            try:
                cli_proc.stdin.write('quit\n')
                cli_proc.stdin.flush()
                cli_proc.wait(timeout=15)
            except Exception:
                cli_proc.terminate()

        # Stop launch
        if launch_proc and launch_proc.poll() is None:
            print("  Stopping navigation launch...")
            try:
                os.killpg(os.getpgid(launch_proc.pid), signal.SIGINT)
                launch_proc.wait(timeout=15)
            except Exception:
                try:
                    os.killpg(os.getpgid(launch_proc.pid), signal.SIGKILL)
                except Exception:
                    pass

        # Cleanup detached Gazebo
        kill_partition_gazebo(partition)
        print("  Teardown complete.")

    # Step 8: Audit & Verdict
    print("\n[Step 8] Running Audit & Verdict generation...")
    if not session_dir or not session_dir.exists():
        print(f"[FAIL] Session dir {session_dir} does not exist!")
        sys.exit(1)

    # Run audit_rehearsal.py
    res_audit = subprocess.run([sys.executable, str(AUDIT_SCRIPT), str(session_dir)], capture_output=True, text=True)
    audit_data = json.loads(res_audit.stdout)

    # Rosbag audit
    bag_report = audit_rosbag(bag_dir)

    # Launch log audit
    log_report = audit_launch_log(launch_log_path)

    # Acceptance criteria evaluation
    criteria = {
        'all_legs_succeeded': len(audit_data) == 4 and all(leg['nav2_status'] == 'SUCCEEDED' for leg in audit_data),
        'all_origins_manual': all(leg['origin'] == 'manual' for leg in audit_data),
        'accuracy_xy_pass': all(leg['xy_cm'] is not None and leg['xy_cm'] < 10.0 for leg in audit_data),
        'zero_recoveries': all(int(leg['recoveries']) == 0 for leg in audit_data),
        'no_contact': all(leg['contact'] is False for leg in audit_data),
        'min_clearance_positive': all(
            all(c > 0.0 for c in leg['min_clearance_cm'].values())
            for leg in audit_data if leg['min_clearance_cm']
        ),
        'speed_median_pass': all(
            leg['speed_moving']['median'] is not None and 0.50 <= leg['speed_moving']['median'] <= 0.60
            for leg in audit_data
        ),
        'speed_max_pass': all(
            leg['speed_moving']['max'] is not None and leg['speed_moving']['max'] <= 0.61
            for leg in audit_data
        ),
        'zero_false_bodies': bag_report['bodies_nonempty'] == 0,
        'zero_false_tracks': bag_report['tracks_was_moving_count'] == 0,
        'zero_speed_limit_violations': bag_report['speed_limit_violations'] == 0,
        'static_vetoed_active': bag_report['static_vetoed_total'] > 0,
        'zero_predict_active_warnings': log_report['predict_active_count'] == 0,
        'zero_optimizer_fail_warnings': log_report['optimizer_fail_count'] == 0,
        'zero_start_occupied_warnings': log_report['start_occupied_count'] == 0,
    }

    overall_pass = all(criteria.values())

    verdict = {
        'run_metadata': run_meta,
        'session_dir': str(session_dir),
        'bag_dir': str(bag_dir),
        'overall_pass': overall_pass,
        'criteria': criteria,
        'legs_audit': audit_data,
        'bag_audit': bag_report,
        'log_audit': log_report,
    }

    verdict_json_path.write_text(json.dumps(verdict, indent=2))
    print(f"\nVerdict written to: {verdict_json_path}")

    # Print Table Summary
    print("\n" + "=" * 95)
    print(f"{'LEG':<20} | {'STATUS':<9} | {'XY ERR (cm)':<11} | {'REC':<4} | {'MIN CLEAR (cm)':<22} | {'MED V':<6} | {'MAX V':<6}")
    print("-" * 95)
    for leg in audit_data:
        dest = leg['destination']
        st = leg['nav2_status']
        xy = f"{leg['xy_cm']:.2f}" if leg['xy_cm'] is not None else "N/A"
        rec = str(leg['recoveries'])
        if leg['min_clearance_cm']:
            min_k, min_v = min(leg['min_clearance_cm'].items(), key=lambda x: x[1])
            clear_str = f"{min_v:.1f} ({min_k.replace('rehearsal_', '')})"
        else:
            clear_str = "None (empty)"
        v_med = f"{leg['speed_moving']['median']:.3f}" if leg['speed_moving']['median'] else "N/A"
        v_max = f"{leg['speed_moving']['max']:.3f}" if leg['speed_moving']['max'] else "N/A"
        print(f"{dest:<20} | {st:<9} | {xy:<11} | {rec:<4} | {clear_str:<22} | {v_med:<6} | {v_max:<6}")
    print("=" * 95)

    print(f"\nL1.1 Static Gate Checks:")
    print(f"  Bodies nonempty:         {bag_report['bodies_nonempty']} (must be 0)")
    print(f"  Tracks was_moving count: {bag_report['tracks_was_moving_count']} (must be 0)")
    print(f"  Static vetoed count:     {bag_report['static_vetoed_total']} (must be > 0)")
    print(f"  Speed limit violations:  {bag_report['speed_limit_violations']} (must be 0)")
    print(f"  Predict active count:    {log_report['predict_active_count']} (must be 0)")
    print(f"  Optimizer fail count:    {log_report['optimizer_fail_count']} (must be 0)")
    print(f"  Start occupied count:    {log_report['start_occupied_count']} (must be 0)")

    print(f"\nFINAL VERDICT: {'>>> PASS <<<' if overall_pass else '>>> FAIL <<<'}")
    sys.exit(0 if overall_pass else 1)


if __name__ == '__main__':
    main()
