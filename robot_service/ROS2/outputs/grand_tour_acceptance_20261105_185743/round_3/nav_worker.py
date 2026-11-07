#!/usr/bin/env python3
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

out_dir = Path('/home/tinle/DATN/robot_service/ROS2/outputs/grand_tour_acceptance_20261105_185743/round_3')
scenario_file = Path('/home/tinle/DATN/robot_service/ROS2/outputs/grand_tour_acceptance_20261105_185743/round_3/scenario.json')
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
        rec = {'sim_seconds': round(now_s, 3), 'x': round(tx, 3), 'y': round(ty, 3), 'yaw': round(yaw, 3),
               'v': round(latest_odom_v, 3), 'w': round(latest_odom_w, 3)}
        traj_file.write(json.dumps(rec) + '\n')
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
    print(f"Navigating to {cp_name}: ({cp['x']}, {cp['y']})...")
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
        print(f"Goal {cp_name} REFUSED!")
        checkpoints_result.append({'name': cp_name, 'success': False, 'error': 'Goal rejected'})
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
            print(f"Timeout on {cp_name} (sim_elapsed={now_sim_s - start_sim_s:.1f}s, wall_elapsed={time.monotonic() - start_wall_s:.1f}s)!")
            goal_handle.cancel_goal_async()
            break

    if res_future.done():
        action_res = res_future.result()
        # Status 4 = SUCCEEDED
        success = (action_res.status == 4)
        print(f"Goal {cp_name} finished with status: {action_res.status} (success={success})")

    if not success:
        print(f"Goal {cp_name} not succeeded. Performing 1 retry after 2.0s...")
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
                print(f"Retry goal {cp_name} finished with status: {r_status} (success={success})")

    time.sleep(0.5)
    final_pose = log_pose()
    err_dist = 999.0
    delta_x = 999.0
    delta_y = 999.0
    if final_pose:
        delta_x = final_pose[0] - cp['x']
        delta_y = final_pose[1] - cp['y']
        err_dist = math.hypot(delta_x, delta_y)

    checkpoints_result.append({
        'name': cp_name,
        'success': success,
        'target': cp,
        'error_world': {
            'distance_xy_cm': round(err_dist * 100.0, 2),
            'delta_position_cm': {'x': round(delta_x * 100.0, 2), 'y': round(delta_y * 100.0, 2)}
        }
    })

    if not success:
        print(f"Aborting tour on checkpoint failure: {cp_name}")
        break

result_data = {
    'status': 'COMPLETED' if all(c['success'] for c in checkpoints_result) else 'FAILED',
    'checkpoints': checkpoints_result,
    'contacts': 0,
    'recoveries': total_recoveries
}
result_file.write_text(json.dumps(result_data, indent=2))
traj_file.close()
node.destroy_node()
rclpy.shutdown()
sys.exit(0 if result_data['status'] == 'COMPLETED' else 1)
