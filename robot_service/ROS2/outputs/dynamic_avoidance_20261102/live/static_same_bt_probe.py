#!/usr/bin/env python3
"""Navigate to a new point and Home around a small static obstacle, independently measuring errors.

Requires the recorded orange box spawned at (2,11.025,.3), size (.4,.32,.6).
Only Nav2 actions move the robot. Ground truth is used for auditing, never pose correction.
"""
import argparse
import json
import math
from pathlib import Path
import threading
import time
from test_balcony_home_route import HOME, error_against
from obstacle_audit import obstacle_clearance

POINT={'x':-5.,'y':11.025,'z':0.,'roll':0.,'pitch':0.,'yaw':math.pi}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', action='store_true')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--expected-lookahead', type=float)
    args = parser.parse_args()
    if not args.run:
        parser.error('--run is required for simulation Nav2 actions')
    import rclpy
    from rclpy.action import ActionClient
    from rclpy.parameter import Parameter
    from nav2_msgs.action import NavigateToPose
    from sensor_msgs.msg import LaserScan
    from nav_msgs.msg import OccupancyGrid, Path as RosPath
    from rclpy.qos import qos_profile_sensor_data
    from geometry_msgs.msg import PoseStamped, Twist
    from std_msgs.msg import Float64MultiArray
    from lifecycle_msgs.srv import GetState
    from rcl_interfaces.srv import GetParameters
    from action_msgs.msg import GoalStatusArray
    from tf2_ros import Buffer, TransformListener
    from gz.transport13 import Node as GzNode
    from gz.msgs10.pose_v_pb2 import Pose_V

    rclpy.init()
    node = rclpy.create_node('point_home_error_experiment', parameter_overrides=[Parameter('use_sim_time', value=True)])
    tf = Buffer()
    listener = TransformListener(tf, node)
    gz = GzNode()
    lock = threading.Lock()
    state, trace, action_states = {}, [], {}
    phase = 'readiness'
    yield_events,command_trace,planned_paths=[],[],[]
    perception={'scan_matches_max':0,'scan_matches_total':0,'global_lethal_cells_max':0,'costmap_updates':0}
    obstacle={'name':'adam_small_static_test_20261030','center_world':[2.,11.025,.3],'size_m':[.4,.32,.6],'static':True}
    active = None
    last_sample = -math.inf
    report = {'status': 'RUNNING', 'home_target_world': HOME, 'point_target_world': POINT,
              'measurement_frame': 'Gazebo world / adam_robot model origin',
              'goal_frame': 'map, geometry map aligned with Gazebo world',
              'ground_truth_used_for_control': False}
    report['obstacle']=obstacle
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

    def on_scan(msg):
        try:
            robot=snapshot()
            t=tf.lookup_transform('base_footprint',msg.header.frame_id,rclpy.time.Time()).transform
            q=t.rotation
            offset_yaw=math.atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z))
            c,s=math.cos(robot['yaw']),math.sin(robot['yaw'])
            lx=robot['x']+c*t.translation.x-s*t.translation.y
            ly=robot['y']+s*t.translation.x+c*t.translation.y
            matches=0
            for i,range_value in enumerate(msg.ranges):
                if not math.isfinite(range_value) or not msg.range_min<range_value<msg.range_max:continue
                angle=robot['yaw']+offset_yaw+msg.angle_min+i*msg.angle_increment
                x,y=lx+range_value*math.cos(angle),ly+range_value*math.sin(angle)
                if 1.75<x<2.25 and 10.815<y<11.235:matches+=1
            perception['scan_matches_max']=max(perception['scan_matches_max'],matches)
            perception['scan_matches_total']+=matches
        except Exception:
            return
    def on_costmap(msg):
        if msg.header.frame_id!='map':return
        info=msg.info;res=info.resolution
        if res<=0:return
        x0=max(0,int((1.5-info.origin.position.x)/res));x1=min(info.width,int((2.5-info.origin.position.x)/res)+1)
        y0=max(0,int((10.5-info.origin.position.y)/res));y1=min(info.height,int((11.55-info.origin.position.y)/res)+1)
        cells=sum(msg.data[y*info.width+x]>=100 for y in range(y0,y1) for x in range(x0,x1))
        perception['costmap_updates']+=1
        perception['global_lethal_cells_max']=max(perception['global_lethal_cells_max'],cells)
    node.create_subscription(LaserScan,'/scan',on_scan,qos_profile_sensor_data)
    node.create_subscription(OccupancyGrid,'/global_costmap/costmap',on_costmap,10)

    def on_yield(msg):
        try:robot=snapshot()
        except RuntimeError:return
        yield_events.append({'sim_seconds':node.get_clock().now().nanoseconds*1e-9,
            'phase':phase,'world_pose':robot,'data':list(msg.data)})
    def on_command(msg):
        command_trace.append({'sim_seconds':node.get_clock().now().nanoseconds*1e-9,
            'phase':phase,'linear':msg.linear.x,'angular':msg.angular.z})
    def on_plan(msg):
        if phase in ['outbound_point','return_home_online_replanning'] and msg.poses:
            planned_paths.append({'sim_seconds':node.get_clock().now().nanoseconds*1e-9,
                'phase':phase,'frame':msg.header.frame_id,
                'points':[[p.pose.position.x,p.pose.position.y] for p in msg.poses]})
    node.create_subscription(Float64MultiArray,'/corridor_plan_yield',on_yield,10)
    node.create_subscription(Twist,'/cmd_vel',on_command,10)
    node.create_subscription(RosPath,'/plan',on_plan,10)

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
            if state and all(c.server_is_ready() for c in [nav]) and all(c.service_is_ready() for c in states.values()):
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
        controller_parameters=node.create_client(GetParameters,'/controller_server/get_parameters')
        if not controller_parameters.wait_for_service(timeout_sec=5):raise RuntimeError('Controller parameters unavailable')
        query=GetParameters.Request()
        query.names=['FollowPath.lookahead_dist','FollowPath.min_lookahead_dist','FollowPath.rotate_to_heading_min_angle','FollowPath.inflation_cost_scaling_factor']
        response=wait(controller_parameters.call_async(query),5)
        report['runtime_controller_parameters']={k:v.double_value for k,v in zip(query.names,response.values)}
        if args.expected_lookahead is not None and abs(report['runtime_controller_parameters']['FollowPath.lookahead_dist']-args.expected_lookahead)>1e-9:
            raise RuntimeError('Runtime lookahead does not match requested test configuration; no movement')

        report['start_actual_world'] = settled_pose()
        report['start_error_against_home'] = error_against(report['start_actual_world'], HOME)
        if report['start_error_against_home']['distance_xy_cm'] > 25.:
            raise RuntimeError('Robot is not initially near Home')
        save()
        phase = 'verify_obstacle_perception'
        deadline=time.monotonic()+20
        while time.monotonic()<deadline:
            tick(.2)
            if perception['scan_matches_max']>=2 and perception['global_lethal_cells_max']>=3:break
        else:raise RuntimeError('Obstacle not confirmed by both LiDAR and global costmap; no movement')
        print('PERCEPTION_CONFIRMED',perception,flush=True)
        report['perception_before_motion']=dict(perception)
        save()
        phase = 'outbound_point' 
        request = NavigateToPose.Goal()
        request.behavior_tree = str(Path("/home/tinle/DATN/robot_service/ROS2/install/adam_bringup/share/adam_bringup/config/nav_to_pose_stall_watchdog.xml"))
        request.pose = pose(POINT['x'], POINT['y'], POINT['yaw'])
        run_action(nav, request)
        report['point_actual_world'] = settled_pose()
        report['point_error'] = error_against(report['point_actual_world'], POINT)
        print('POINT_ERROR', report['point_error'], flush=True)
        save()

        phase = 'return_home_online_replanning'
        request = NavigateToPose.Goal()
        request.behavior_tree = str(Path("/home/tinle/DATN/robot_service/ROS2/install/adam_bringup/share/adam_bringup/config/nav_to_pose_stall_watchdog.xml"))
        request.pose = pose(HOME['x'], HOME['y'], HOME['yaw'])
        run_action(nav, request)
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
        report['perception']=perception
        args.output.with_name(args.output.stem+'_control.json').write_text(json.dumps({'yield_events':yield_events,'commands':command_trace,'plans':planned_paths},indent=2)+'\n')
        with lock:
            recorded = list(trace)
        clearance={}
        for leg in ['outbound_point','return_home_online_replanning']:
            samples=[x for x in recorded if x['phase']==leg]
            if samples:
                nearest=min(samples,key=obstacle_clearance)
                at_obstacle=[x for x in samples if abs(x['x']-2.)<.25]
                clearance[leg]={'min_padded_footprint_clearance_cm':100*obstacle_clearance(nearest),
                    'pose_at_minimum':nearest,'pass_y_world_m':sum(x['y'] for x in at_obstacle)/len(at_obstacle) if at_obstacle else None,
                    'crossing_samples':len(at_obstacle)}
        report['clearance_audit']=clearance
        report['avoidance_verified']=len(clearance)==2 and all(v['min_padded_footprint_clearance_cm']>0 and v['crossing_samples']>0 for v in clearance.values())
        args.output.with_name(args.output.stem+'_trajectory.json').write_text(json.dumps(recorded, indent=2)+'\n')
        save()
        gz.unsubscribe(topic)
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
