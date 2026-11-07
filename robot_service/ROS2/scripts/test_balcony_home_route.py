#!/usr/bin/env python3
"""Simulation experiment: fixed map goal on balcony, shortest corridor route Home.

Dijkstra minimizes centerline length in the rectangular corridor network.
Nav2 computes collision-aware paths for both feasible branches; FollowPath
executes the shorter candidate through the existing safety pipeline.
Gazebo is read only, for baseline, independent errors and trajectory recording.
"""
import argparse
import heapq
import json
import math
from pathlib import Path
import threading
import time

HOME = {'x': 8., 'y': 10.5, 'z': 0., 'roll': 0., 'pitch': 0., 'yaw': math.pi}
BALCONY = {'x': 5., 'y': -14., 'z': 0., 'roll': 0., 'pitch': 0., 'yaw': 0.}


def corridor_graph():
    points = {'NW': (-11.035, 11.025), 'NE': (11.035, 11.025),
              'SW': (-11.035, -14.), 'SE': (11.035, -14.),
              'B': (5., -14.), 'H_projection': (8., 11.025), 'H': (8., 10.5)}
    adjacency = {key: {} for key in points}
    for a, b in [('NW', 'H_projection'), ('H_projection', 'NE'), ('NW', 'SW'),
                 ('NE', 'SE'), ('SW', 'B'), ('B', 'SE'), ('H_projection', 'H')]:
        distance = math.dist(points[a], points[b])
        adjacency[a][b] = distance
        adjacency[b][a] = distance
    return points, adjacency


def shortest_route(adjacency, start, goal):
    pending = [(0., start, [start])]
    best = {start: 0.}
    while pending:
        distance, vertex, route = heapq.heappop(pending)
        if distance > best[vertex]:
            continue
        if vertex == goal:
            return distance, route
        for neighbor, length in adjacency[vertex].items():
            candidate = distance + length
            if candidate < best.get(neighbor, math.inf):
                best[neighbor] = candidate
                heapq.heappush(pending, (candidate, neighbor, route + [neighbor]))
    raise ValueError('No corridor route')


def error_against(actual, reference):
    delta = {axis: 100 * (actual[axis] - reference[axis]) for axis in ['x', 'y', 'z']}
    angles = {axis: math.degrees(math.remainder(actual[axis] - reference[axis], 2 * math.pi))
              for axis in ['roll', 'pitch', 'yaw']}
    return {'delta_position_cm': delta, 'delta_angle_deg': angles,
            'distance_xy_cm': math.hypot(delta['x'], delta['y']),
            'distance_xyz_cm': math.sqrt(sum(value * value for value in delta.values()))}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', action='store_true')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if not args.run:
        parser.error('--run is required for simulation Nav2 actions')
    import rclpy
    from rclpy.action import ActionClient
    from rclpy.parameter import Parameter
    from nav2_msgs.action import NavigateToPose, ComputePathThroughPoses, FollowPath
    from geometry_msgs.msg import PoseStamped
    from lifecycle_msgs.srv import GetState
    from rcl_interfaces.srv import GetParameters
    from action_msgs.msg import GoalStatusArray
    from tf2_ros import Buffer, TransformListener
    from gz.transport13 import Node as GzNode
    from gz.msgs10.pose_v_pb2 import Pose_V

    rclpy.init()
    node = rclpy.create_node('balcony_home_error_experiment', parameter_overrides=[Parameter('use_sim_time', value=True)])
    tf = Buffer()
    listener = TransformListener(tf, node)
    gz = GzNode()
    lock = threading.Lock()
    state, trace, action_states = {}, [], {}
    phase = 'readiness'
    active = None
    last_sample = -math.inf
    report = {'status': 'RUNNING', 'home_target_world': HOME, 'balcony_target_world': BALCONY,
              'measurement_frame': 'Gazebo world / adam_robot model origin',
              'goal_frame': 'map, geometry map aligned with Gazebo world',
              'ground_truth_used_for_control': False}
    args.output.parent.mkdir(parents=True, exist_ok=True)

    def on_pose(msg):
        nonlocal last_sample
        for p in msg.pose:
            if p.name != 'adam_robot':
                continue
            q = p.orientation
            value = {'x': p.position.x, 'y': p.position.y, 'z': p.position.z,
                     'roll': math.atan2(2*(q.w*q.x + q.y*q.z), 1-2*(q.x*q.x + q.y*q.y)),
                     'pitch': math.asin(max(-1., min(1., 2*(q.w*q.y-q.z*q.x)))),
                     'yaw': math.atan2(2*(q.w*q.z + q.x*q.y), 1-2*(q.y*q.y+q.z*q.z)),
                     'received': time.monotonic()}
            stamp = msg.header.stamp.sec + msg.header.stamp.nsec * 1e-9
            with lock:
                state.update(value)
                if stamp - last_sample >= .1:
                    last_sample = stamp
                    trace.append({'sim_seconds': stamp, 'phase': phase,
                                  **{k: value[k] for k in ['x', 'y', 'z', 'roll', 'pitch', 'yaw']}})

    topic = '/world/iuh_x03_world/dynamic_pose/info'
    gz.subscribe(Pose_V, topic, on_pose)
    for name in ['navigate_to_pose', 'follow_path']:
        node.create_subscription(GoalStatusArray, '/' + name + '/_action/status',
                                 lambda msg, name=name: action_states.update({name: [s.status for s in msg.status_list]}), 10)
    nav = ActionClient(node, NavigateToPose, '/navigate_to_pose')
    planner = ActionClient(node, ComputePathThroughPoses, '/compute_path_through_poses')
    follower = ActionClient(node, FollowPath, '/follow_path')

    def save():
        temp = args.output.with_suffix('.tmp')
        temp.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n')
        temp.replace(args.output)

    def tick(seconds):
        end = time.monotonic()+seconds
        while time.monotonic() < end:
            rclpy.spin_once(node, timeout_sec=.05)

    def snapshot():
        with lock:
            value = dict(state)
        if not value or time.monotonic()-value.pop('received') > 1.:
            raise RuntimeError('Gazebo physical pose is absent or stale')
        return value

    def wait(future, timeout):
        end = time.monotonic()+timeout
        while not future.done() and time.monotonic() < end:
            rclpy.spin_once(node, timeout_sec=.05)
        if not future.done():
            raise TimeoutError('ROS response timeout')
        return future.result()

    def pose(x, y, yaw):
        value = PoseStamped()
        value.header.frame_id = 'map'
        value.header.stamp = node.get_clock().now().to_msg()
        value.pose.position.x, value.pose.position.y = float(x), float(y)
        value.pose.orientation.z = math.sin(yaw/2)
        value.pose.orientation.w = math.cos(yaw/2)
        return value

    def run_action(client, request, timeout=600):
        nonlocal active
        active = wait(client.send_goal_async(request), 10)
        if not active.accepted:
            raise RuntimeError('Action rejected: '+phase)
        future = active.get_result_async()
        end = time.monotonic()+timeout
        next_log = time.monotonic()
        while not future.done():
            rclpy.spin_once(node, timeout_sec=.05)
            if time.monotonic() > end:
                raise TimeoutError('Action timeout: '+phase)
            current = snapshot()
            if time.monotonic() >= next_log:
                print(phase, 'world_xy=', [round(current['x'], 3), round(current['y'], 3)], flush=True)
                next_log = time.monotonic()+15
        reply = future.result()
        active = None
        if reply.status != 4 or getattr(reply.result, 'error_code', 0):
            raise RuntimeError(f'Action {phase} failed: status={reply.status}, error={reply.result.error_code}, {reply.result.error_msg}')
        return reply.result

    def settled_pose():
        previous = snapshot()
        stable_since = time.monotonic()
        end = time.monotonic()+12
        while time.monotonic() < end:
            tick(.2)
            current = snapshot()
            movement = math.dist([current[a] for a in ['x', 'y', 'z']], [previous[a] for a in ['x', 'y', 'z']])
            angle = abs(math.remainder(current['yaw']-previous['yaw'], 2*math.pi))
            if movement > .0002 or angle > .001:
                stable_since = time.monotonic()
            if time.monotonic()-stable_since >= 1.5:
                return current
            previous = current
        raise RuntimeError('Robot has not settled after action')

    try:
        states = {name: node.create_client(GetState, '/'+name+'/get_state') for name in
                  ['controller_server', 'planner_server', 'bt_navigator', 'collision_monitor']}
        deadline = time.monotonic()+45
        while time.monotonic() < deadline:
            tick(.2)
            if state and all(c.server_is_ready() for c in [nav, planner, follower]) and all(c.service_is_ready() for c in states.values()):
                if node.get_clock().now().nanoseconds > 0 and tf.can_transform('map', 'base_footprint', rclpy.time.Time()):
                    if all(wait(c.call_async(GetState.Request()), 5).current_state.id == 3 for c in states.values()):
                        break
        else:
            raise RuntimeError('Navigation inputs not ready')
        tick(1.)
        if any(status in [1, 2, 3] for values in action_states.values() for status in values):
            raise RuntimeError('Another movement action is active')
        if [p.node_name for p in node.get_publishers_info_by_topic('/cmd_vel')] != ['collision_monitor']:
            raise RuntimeError('Unexpected cmd_vel publisher')
        parameters = node.create_client(GetParameters, '/map_server/get_parameters')
        if not parameters.wait_for_service(timeout_sec=5):
            raise RuntimeError('Map server parameters unavailable')
        request = GetParameters.Request();request.names = ['yaml_filename']
        filename = wait(parameters.call_async(request), 5).values[0].string_value
        if Path(filename).name != 'iuh_x03_measured.yaml':
            raise RuntimeError('This experiment requires the geometry map aligned with world')
        report['map_file'] = filename
        report['start_actual_world'] = settled_pose()
        report['start_error_against_home'] = error_against(report['start_actual_world'], HOME)
        if report['start_error_against_home']['distance_xy_cm'] > 25.:
            raise RuntimeError('Robot is not initially near Home')
        save()
        phase = 'outbound_balcony'
        request = NavigateToPose.Goal()
        request.pose = pose(BALCONY['x'], BALCONY['y'], BALCONY['yaw'])
        run_action(nav, request)
        report['balcony_actual_world'] = settled_pose()
        report['balcony_error'] = error_against(report['balcony_actual_world'], BALCONY)
        print('BALCONY_ERROR', report['balcony_error'], flush=True)
        save()

        phase = 'plan_home'
        points, adjacency = corridor_graph()
        distance, vertices = shortest_route(adjacency, 'B', 'H')
        report['dijkstra'] = {'route': vertices, 'centerline_length_m': distance,
                              'east_centerline_m': math.dist(points['B'], points['SE']) + math.dist(points['SE'], points['NE']) + math.dist(points['NE'], points['H_projection']) + math.dist(points['H_projection'], points['H']),
                              'west_centerline_m': math.dist(points['B'], points['SW']) + math.dist(points['SW'], points['NW']) + math.dist(points['NW'], points['H_projection']) + math.dist(points['H_projection'], points['H']),
                              'optimality_scope': 'shortest length in corridor centerline graph, not continuous free-space global optimum'}
        candidates, paths = {}, {}
        for branch, route in [('east', ['SE', 'NE', 'H_projection', 'H']),
                              ('west', ['SW', 'NW', 'H_projection', 'H'])]:
            request = ComputePathThroughPoses.Goal()
            request.planner_id = 'GridBased'
            request.use_start = False
            for i, vertex in enumerate(route):
                x, y = points[vertex]
                nx, ny = points[route[i+1]] if i+1 < len(route) else (x-1., y)
                request.goals.append(pose(x, y, math.atan2(ny-y, nx-x)))
            result = run_action(planner, request, timeout=45)
            path = result.path
            if len(path.poses) < 2:
                raise RuntimeError('Planner returned an empty path')
            path.poses[-1].pose.orientation = pose(HOME['x'], HOME['y'], HOME['yaw']).pose.orientation
            length = sum(math.hypot(b.pose.position.x-a.pose.position.x, b.pose.position.y-a.pose.position.y)
                         for a, b in zip(path.poses, path.poses[1:]))
            paths[branch] = path
            candidates[branch] = {'length_m': length, 'poses': len(path.poses),
                                  'points_map': [[p.pose.position.x, p.pose.position.y] for p in path.poses]}
        selected = min(candidates, key=lambda branch: candidates[branch]['length_m'])
        report['nav2_paths'] = candidates
        report['selected_branch'] = selected
        print('HOME_PLAN', report['dijkstra'], 'Nav2 lengths', {k: v['length_m'] for k,v in candidates.items()}, 'selected', selected, flush=True)
        save()
        phase = 'return_home_follow_planned_path'
        request = FollowPath.Goal()
        request.path = paths[selected]
        request.controller_id = 'FollowPath'
        request.goal_checker_id = 'general_goal_checker'
        request.progress_checker_id = 'progress_checker'
        run_action(follower, request)
        report['home_actual_world'] = settled_pose()
        report['home_error_against_target'] = error_against(report['home_actual_world'], HOME)
        report['return_error_against_start'] = error_against(report['home_actual_world'], report['start_actual_world'])
        report['status'] = 'COMPLETED'
        print('HOME_ERROR', report['home_error_against_target'], flush=True)
    except BaseException as exc:
        if active:
            try:
                wait(active.cancel_goal_async(), 5)
            except Exception:
                pass
        report.update(status='CHANGES_REQUIRED', error=str(exc), failed_phase=phase)
        raise
    finally:
        report['last_phase'] = phase
        with lock:
            recorded = list(trace)
        args.output.with_name(args.output.stem+'_trajectory.json').write_text(json.dumps(recorded, indent=2)+'\n')
        save()
        gz.unsubscribe(topic)
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
