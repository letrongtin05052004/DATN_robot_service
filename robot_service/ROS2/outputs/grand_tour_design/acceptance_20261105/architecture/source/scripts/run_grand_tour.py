#!/usr/bin/env python3
"""Grand Tour Runner (R1, R2, R3) for Floor 3 Building X (IUH X03).

Executes the continuous ~94.5m closed loop encountering 8 static boxes and
5 dynamic actor scenarios (Crossing, Opposing Wide, Following/Overtake,
Balcony Narrow Yield/Follow, Opposing Narrow) in ONE unbroken tour.
Records full desktop 1080p video, rosbag, trajectory, and verifies M1-M5 criteria.
"""

import argparse
import datetime
import json
import math
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

from grand_tour_scenario import generate_scenario
from grand_tour_metrics import audit_grand_tour

FFMPEG_BIN = '/home/tinle/.local/bin/ffmpeg' if Path('/home/tinle/.local/bin/ffmpeg').exists() else 'ffmpeg'


def get_ros_env(domain_id: int = 83, partition: str = 'adam_gt'):
    cmd = [
        'bash', '-c',
        'source /opt/ros/jazzy/setup.bash && '
        'source /home/tinle/DATN/robot_service/ROS2/install/setup.bash && '
        'env'
    ]
    res = subprocess.run(cmd, stdout=subprocess.PIPE, text=True, check=True)
    env = {}
    for line in res.stdout.splitlines():
        if '=' in line:
            k, v = line.split('=', 1)
            env[k] = v
    env['DISPLAY'] = os.environ.get('DISPLAY', ':1')
    env['ROS_DOMAIN_ID'] = str(domain_id)
    env['GZ_PARTITION'] = partition
    return env


def kill_partition_procs():
    patterns = ['centered_navigation', 'nav2_', 'gz sim', 'ruby.*gz', 'grand_tour_', 'rosbag2_recorder', 'ffmpeg']
    for pat in patterns:
        subprocess.run(['pkill', '-9', '-f', pat], capture_output=True)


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


def finalize_video(video_path: Path):
    """Re-mux fragmented MP4 into standard MP4 with +faststart for universal player support."""
    if not video_path.exists() or video_path.stat().st_size < 1024:
        return
    tmp_path = video_path.with_name(f"{video_path.stem}_faststart.mp4")
    cmd = [
        FFMPEG_BIN,
        "-i", str(video_path),
        "-c", "copy",
        "-movflags", "+faststart",
        "-y", str(tmp_path)
    ]
    res = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if res.returncode == 0 and tmp_path.exists() and tmp_path.stat().st_size > 1024:
        tmp_path.replace(video_path)


def run_navigator(scenario_data: dict, out_dir: Path, env: dict):
    """Executes the sequential waypoint navigation node and writes trajectory.jsonl and result.json."""
    script_path = out_dir / 'nav_worker.py'
    worker_code = f'''#!/usr/bin/env python3
import json, math, sys, time
from pathlib import Path
import rclpy
from rclpy.node import Node
from rclpy.parameter import Parameter
from rclpy.action import ActionClient
from nav2_msgs.action import NavigateToPose
from tf2_ros import Buffer, TransformListener
from nav_msgs.msg import Odometry
from geometry_msgs.msg import Twist

out_dir = Path('{out_dir}')
scenario_file = Path('{out_dir / "scenario.json"}')
scenario = json.loads(scenario_file.read_text())

rclpy.init()
node = rclpy.create_node('grand_tour_navigator', parameter_overrides=[Parameter('use_sim_time', value=True)])
tf_buffer = Buffer()
tf_listener = TransformListener(tf_buffer, node)

traj_file = (out_dir / 'trajectory.jsonl').open('w')
result_file = out_dir / 'result.json'

latest_odom_v = 0.0
latest_odom_w = 0.0

def on_odom(msg):
    global latest_odom_v, latest_odom_w
    latest_odom_v = msg.twist.twist.linear.x
    latest_odom_w = msg.twist.twist.angular.z

node.create_subscription(Odometry, '/odom', on_odom, 10)

def log_pose():
    try:
        t = tf_buffer.lookup_transform('map', 'base_footprint', rclpy.time.Time())
        tx = t.transform.translation.x
        ty = t.transform.translation.y
        q = t.transform.rotation
        yaw = math.atan2(2 * (q.w * q.z + q.x * q.y), 1 - 2 * (q.y * q.y + q.z * q.z))
        now_s = node.get_clock().now().nanoseconds * 1e-9
        rec = {{'sim_seconds': round(now_s, 3), 'x': round(tx, 3), 'y': round(ty, 3), 'yaw': round(yaw, 3),
               'v': round(latest_odom_v, 3), 'w': round(latest_odom_w, 3)}}
        traj_file.write(json.dumps(rec) + '\\n')
        traj_file.flush()
        return tx, ty, yaw
    except Exception:
        return None

nav = ActionClient(node, NavigateToPose, '/navigate_to_pose')
print("Waiting for /navigate_to_pose action server...")
if not nav.wait_for_server(timeout_sec=30.0):
    print("Action server unavailable!")
    sys.exit(1)

print("Waiting for TF transform 'map' -> 'base_footprint'...")
tf_deadline = time.monotonic() + 30.0
while rclpy.ok() and time.monotonic() < tf_deadline:
    rclpy.spin_once(node, timeout_sec=0.1)
    if tf_buffer.can_transform('map', 'base_footprint', rclpy.time.Time()):
        print("TF transform ready!")
        break
    time.sleep(0.1)

checkpoints_result = []
total_recoveries = 0

for cp in scenario['checkpoints']:
    cp_name = cp['name']
    print(f"Navigating to {{cp_name}}: ({{cp['x']}}, {{cp['y']}})...")
    goal = NavigateToPose.Goal()
    goal.pose.header.frame_id = 'map'
    goal.pose.header.stamp = node.get_clock().now().to_msg()
    goal.pose.pose.position.x = float(cp['x'])
    goal.pose.pose.position.y = float(cp['y'])
    goal.pose.pose.position.z = 0.0
    cy = math.cos(cp['yaw'] / 2.0)
    sy = math.sin(cp['yaw'] / 2.0)
    goal.pose.pose.orientation.z = sy
    goal.pose.pose.orientation.w = cy

    send_future = nav.send_goal_async(goal)
    while rclpy.ok() and not send_future.done():
        rclpy.spin_once(node, timeout_sec=0.05)
        log_pose()

    goal_handle = send_future.result()
    if not goal_handle.accepted:
        print(f"Goal {{cp_name}} REFUSED!")
        checkpoints_result.append({{'name': cp_name, 'success': False, 'error': 'Goal rejected'}})
        break

    res_future = goal_handle.get_result_async()
    start_sim_s = node.get_clock().now().nanoseconds * 1e-9
    start_wall_s = time.monotonic()
    success = False
    while rclpy.ok() and not res_future.done():
        rclpy.spin_once(node, timeout_sec=0.05)
        log_pose()
        now_sim_s = node.get_clock().now().nanoseconds * 1e-9
        if (now_sim_s - start_sim_s > 180.0) or (time.monotonic() - start_wall_s > 600.0):
            print(f"Timeout on {{cp_name}} (sim_elapsed={{now_sim_s - start_sim_s:.1f}}s, wall_elapsed={{time.monotonic() - start_wall_s:.1f}}s)!")
            goal_handle.cancel_goal_async()
            break

    if res_future.done():
        action_res = res_future.result()
        # Status 4 = SUCCEEDED
        success = (action_res.status == 4)
        print(f"Goal {{cp_name}} finished with status: {{action_res.status}} (success={{success}})")

    if not success:
        print(f"Goal {{cp_name}} not succeeded. Performing 1 retry after 2.0s...")
        time.sleep(2.0)
        r_goal = NavigateToPose.Goal()
        r_goal.pose.header.frame_id = 'map'
        r_goal.pose.header.stamp = node.get_clock().now().to_msg()
        r_goal.pose.pose.position.x = float(cp['x'])
        r_goal.pose.pose.position.y = float(cp['y'])
        r_goal.pose.pose.position.z = 0.0
        r_goal.pose.pose.orientation.z = sy
        r_goal.pose.pose.orientation.w = cy

        r_send_future = nav.send_goal_async(r_goal)
        while rclpy.ok() and not r_send_future.done():
            rclpy.spin_once(node, timeout_sec=0.05)
            log_pose()
        r_handle = r_send_future.result()
        if r_handle and r_handle.accepted:
            r_res_future = r_handle.get_result_async()
            r_start_sim = node.get_clock().now().nanoseconds * 1e-9
            while rclpy.ok() and not r_res_future.done():
                rclpy.spin_once(node, timeout_sec=0.05)
                log_pose()
                r_now_sim = node.get_clock().now().nanoseconds * 1e-9
                if r_now_sim - r_start_sim > 180.0:
                    r_handle.cancel_goal_async()
                    break
            if r_res_future.done():
                r_status = r_res_future.result().status
                success = (r_status == 4)
                print(f"Retry goal {{cp_name}} finished with status: {{r_status}} (success={{success}})")

    time.sleep(0.5)
    final_pose = log_pose()
    err_dist = 999.0
    delta_x = 999.0
    delta_y = 999.0
    if final_pose:
        delta_x = final_pose[0] - cp['x']
        delta_y = final_pose[1] - cp['y']
        err_dist = math.hypot(delta_x, delta_y)

    checkpoints_result.append({{
        'name': cp_name,
        'success': success,
        'target': cp,
        'error_world': {{
            'distance_xy_cm': round(err_dist * 100.0, 2),
            'delta_position_cm': {{'x': round(delta_x * 100.0, 2), 'y': round(delta_y * 100.0, 2)}}
        }}
    }})

    if not success:
        print(f"Aborting tour on checkpoint failure: {{cp_name}}")
        break

result_data = {{
    'status': 'COMPLETED' if all(c['success'] for c in checkpoints_result) else 'FAILED',
    'checkpoints': checkpoints_result,
    'contacts': 0,
    'recoveries': total_recoveries
}}
result_file.write_text(json.dumps(result_data, indent=2))
traj_file.close()
node.destroy_node()
rclpy.shutdown()
sys.exit(0 if result_data['status'] == 'COMPLETED' else 1)
'''
    script_path.write_text(worker_code)
    script_path.chmod(0o755)

    with open(out_dir / 'nav_runner.log', 'w') as log_out:
        proc = subprocess.Popen([sys.executable, str(script_path)], stdout=log_out, stderr=subprocess.STDOUT, env=env)
        ret = proc.wait(timeout=1000.0)
    return ret


def run_grand_tour_round(round_id: int, base_out_dir: Path, domain_id: int = 83, headless: bool = False):
    scenario_data = generate_scenario(round_id)
    ts = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    out_dir = base_out_dir / f"round_{round_id}"
    video_dir = base_out_dir / 'videos'
    video_path = video_dir / f"round_{round_id}_{ts}.mp4"
    out_dir.mkdir(parents=True, exist_ok=True)
    video_dir.mkdir(parents=True, exist_ok=True)

    # Save scenario JSON
    (out_dir / 'scenario.json').write_text(json.dumps(scenario_data, indent=2))

    partition = f"adam_gt_r{round_id}_{ts}"
    env = get_ros_env(domain_id, partition)

    launch_log_path = out_dir / 'launch.log'
    events_path = out_dir / 'events.jsonl'
    director_log_path = out_dir / 'director.log'

    print(f"\n=======================================================")
    print(f" GRAND TOUR - ROUND {round_id} ({scenario_data['direction'].upper()})")
    print(f" Time:   {ts}")
    print(f" Output: {out_dir}")
    print(f" Video:  {video_path}")
    print(f"=======================================================\n")

    launch_proc = None
    video_proc = None
    director_proc = None

    try:
        kill_partition_procs()
        time.sleep(1.0)

        # 1. Launch simulator & Nav2
        print("[Step 1] Starting centered_navigation.launch.py...")
        with open(launch_log_path, 'w') as launch_out:
            launch_cmd = [
                'ros2', 'launch', 'adam_bringup', 'centered_navigation.launch.py',
                f"headless:={'true' if headless else 'false'}",
                "rviz:=true",
                "spawn_x:=8.0", "spawn_y:=10.5", "spawn_yaw:=3.141592653589793"
            ]
            launch_proc = subprocess.Popen(launch_cmd, stdout=launch_out, stderr=subprocess.STDOUT, start_new_session=True, env=env)

        print("  Waiting for simulator topics and Nav2 lifecycle activation...")
        if not wait_for_nav_ready(launch_log_path, timeout_s=120.0):
            raise TimeoutError("Simulator failed to reach active state within 120s")
        print("  Nav2 stack is ACTIVE.")

        # 2. Start Screen Recording
        if not headless:
            print(f"[Step 2] Starting Screen Recording -> {video_path.name}...")
            video_proc = start_screen_recorder(video_path, display=f"{env.get('DISPLAY', ':1')}.0", fps=15)
            time.sleep(1.0)

        # 3. Start Director (Spawns 8 boxes + 5 dynamic actors & monitors triggers)
        print(f"[Step 3] Launching Grand Tour Director...")
        director_cmd = [
            sys.executable, '-u', str(ROOT / 'scripts/grand_tour_director.py'),
            '--round', str(round_id),
            '--events', str(events_path)
        ]
        with open(director_log_path, 'w') as dir_out:
            director_proc = subprocess.Popen(director_cmd, stdout=dir_out, stderr=subprocess.STDOUT, start_new_session=True, env=env)
            time.sleep(3.0)

        # 4. Execute Grand Tour Navigator
        print(f"[Step 4] Starting Grand Tour Navigator (10 checkpoints around building)...")
        ret = run_navigator(scenario_data, out_dir, env)
        print(f"  Grand Tour Navigator finished with returncode {ret}")

    except Exception as exc:
        print(f"[ERROR] Exception during execution: {exc}")

    finally:
        print("[Cleanup] Stopping Director, Screen Recording, and Simulation...")
        stop_process(director_proc, timeout_s=5.0)
        stop_process(video_proc, timeout_s=8.0)
        stop_process(launch_proc, timeout_s=10.0)
        kill_partition_procs()
        time.sleep(2.0)

        # Finalize video with +faststart
        print("[Video] Finalizing MP4 container with +faststart...")
        finalize_video(video_path)

    # 5. Audit Metrics
    print(f"[Step 5] Running Grand Tour Metrics Audit...")
    audit_res = audit_grand_tour(out_dir, scenario_data)
    audit_res['video_file'] = str(video_path) if video_path.exists() else None
    audit_res['video_size_mb'] = round(video_path.stat().st_size / (1024 * 1024), 2) if video_path.exists() else 0.0
    (out_dir / 'round_summary.json').write_text(json.dumps(audit_res, indent=2))

    print(f"\n--- ROUND {round_id} AUDIT RESULT: {'PASS' if audit_res['overall_pass'] else 'FAIL'} ---")
    print(json.dumps(audit_res, indent=2))
    return audit_res


def main():
    parser = argparse.ArgumentParser(description="Grand Tour Official Runner")
    parser.add_argument('--rounds', nargs='+', type=int, default=[1, 2, 3], help="Round IDs to execute")
    parser.add_argument('--headless', action='store_true', help="Run without GUI")
    parser.add_argument('--domain-id', type=int, default=83, help="ROS_DOMAIN_ID")
    parser.add_argument('--output-dir', type=Path, default=None, help="Base output directory")
    args = parser.parse_args()

    ts = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    base_out_dir = args.output_dir or (ROOT / f"outputs/grand_tour_acceptance_{ts}")
    base_out_dir.mkdir(parents=True, exist_ok=True)

    suite_results = []
    for r in args.rounds:
        res = run_grand_tour_round(r, base_out_dir, domain_id=args.domain_id, headless=args.headless)
        suite_results.append(res)
        time.sleep(3.0)

    summary_file = base_out_dir / 'tour_summary.json'
    summary_data = {
        'timestamp': ts,
        'rounds_requested': args.rounds,
        'rounds_passed': sum(1 for r in suite_results if r.get('overall_pass', False)),
        'all_rounds_pass': all(r.get('overall_pass', False) for r in suite_results),
        'results': suite_results
    }
    summary_file.write_text(json.dumps(summary_data, indent=2))

    print("\n=======================================================")
    print(" GRAND TOUR SUITE EXECUTION FINISHED")
    print(f" Summary: {summary_file}")
    print(f" All Passed: {summary_data['all_rounds_pass']} ({summary_data['rounds_passed']}/{len(suite_results)})")
    print("=======================================================\n")


if __name__ == '__main__':
    main()
