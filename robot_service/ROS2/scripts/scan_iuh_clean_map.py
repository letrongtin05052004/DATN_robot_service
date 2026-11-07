#!/usr/bin/env python3
"""Scan the widened clean corridor through Nav2 goals, never direct velocity commands.

Requires running simulation, SLAM Toolbox and nav2 navigation_launch (no AMCL).
Default spawn is (8,10.5,pi); SLAM map starts at odom origin. Simulation only.
"""
import argparse
import json
import math
from pathlib import Path
import time
import subprocess
import sys


def route(step=2.0):
    anchors = [(0., 0.), (2., -.525), (19.035, -.525), (19.035, 24.5),
               (-3.035, 24.5), (-3.035, -.525), (0., -.525), (0., 0.)]
    result = []
    for a, b in zip(anchors, anchors[1:]):
        count = max(1, math.ceil(math.dist(a, b)/step))
        yaw = math.atan2(b[1]-a[1], b[0]-a[0])
        for i in range(1, count+1):
            result.append((a[0]+(b[0]-a[0])*i/count, a[1]+(b[1]-a[1])*i/count, yaw))
    return result


def center_in_observed_corridor(grid, x, y, yaw, previous_center=None):
    """Center cross-track goals in observed free runs as the SLAM frame adjusts.

    Never label unknown/occupied cells free. At open corners keep the preceding
    cross-track center instead of choosing the middle of a long intersecting hall.
    """
    horizontal = abs(math.cos(yaw)) > .7
    resolution = grid.info.resolution
    ox, oy = grid.info.origin.position.x, grid.info.origin.position.y
    width, height = grid.info.width, grid.info.height
    fixed = int(((x-ox) if horizontal else (y-oy))/resolution)
    nominal = y if horizontal else x
    reference = previous_center if previous_center is not None and abs(previous_center-nominal)<1.5 else nominal
    limit = height if horizontal else width
    start = None
    runs = []
    for i in range(limit+1):
        ix, iy = (fixed, i) if horizontal else (i, fixed)
        free = (i < limit and 0 <= ix < width and 0 <= iy < height and
                grid.data[iy*width+ix] == 0)
        if free and start is None:
            start = i
        if not free and start is not None:
            lo = (oy if horizontal else ox)+start*resolution
            hi = (oy if horizontal else ox)+i*resolution
            # Unknown scan frontier is not a wall. Recenter only when both
            # observed ends of the run are occupied, avoiding half-seen strips.
            def value_at(index):
                ix,iy=(fixed,index) if horizontal else (index,fixed)
                return grid.data[iy*width+ix] if 0<=ix<width and 0<=iy<height else -1
            bounded = value_at(start-1)>=65 and value_at(i)>=65
            if bounded and .65 <= hi-lo <= 3.2 and abs((lo+hi)/2-reference) <= 1.5:
                runs.append((lo,hi))
            start = None
    if runs:
        lo, hi = min(runs, key=lambda p:abs((p[0]+p[1])/2-reference))
        center = (lo+hi)/2
    else:
        center = reference
    return (x,center,center) if horizontal else (center,y,center)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', action='store_true')
    parser.add_argument('--output', type=Path, required=True, help='New map prefix, no extension')
    parser.add_argument('--state', type=Path, required=True)
    parser.add_argument('--resume', action='store_true', help='Resume the same live SLAM session')
    parser.add_argument('--recover-backup', action='store_true', help='Nav2 BackUp 0.25 m before resuming')
    parser.add_argument('--verify-physical-home', action='store_true',
                        help='Require Gazebo physical return and guard against remote loop jumps')
    args = parser.parse_args()
    if not args.run:
        parser.error('--run is required to send simulation navigation goals')
    if args.output.with_suffix('.yaml').exists():
        parser.error('Output map already exists; choose a new prefix')
    import rclpy
    from rclpy.action import ActionClient
    from rclpy.qos import QoSProfile, DurabilityPolicy, qos_profile_sensor_data
    from rclpy.parameter import Parameter
    from nav2_msgs.action import NavigateToPose, BackUp, Spin
    from nav_msgs.msg import OccupancyGrid, Odometry
    from sensor_msgs.msg import LaserScan
    from action_msgs.msg import GoalStatus
    from slam_toolbox.srv import SaveMap, SerializePoseGraph
    from lifecycle_msgs.srv import GetState
    from tf2_ros import Buffer, TransformListener

    rclpy.init()
    node = rclpy.create_node('iuh_clean_slam_survey', parameter_overrides=[Parameter('use_sim_time', value=True)])
    client = ActionClient(node, NavigateToPose, '/navigate_to_pose')
    observed, scans = {}, [0]
    node.create_subscription(OccupancyGrid, '/map', lambda m: observed.update(map=m),
                             QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL))
    node.create_subscription(LaserScan, '/scan', lambda m: scans.__setitem__(0, scans[0]+1), qos_profile_sensor_data)
    node.create_subscription(Odometry, '/odom', lambda m: observed.update(odom=m), qos_profile_sensor_data)
    state = {'phase': 'waiting', 'completed': 0, 'total': len(route()), 'goals': []}
    if args.resume:
        state = json.loads(args.state.read_text())
        if state['total'] != len(route()) or state['phase'] == 'complete':
            raise RuntimeError('State is not compatible with resuming this route')
        state.pop('error', None)
        state['goals'] = [g for g in state['goals'] if g['index'] <= state['completed']]
    centers = {}
    for old_goal in state['goals']:
        tx,ty,yaw=old_goal['target']
        centers[round(yaw,2)] = ty if abs(math.cos(yaw)) > .7 else tx
    args.state.parent.mkdir(parents=True, exist_ok=True)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    current = None
    reference_node = None
    if args.verify_physical_home:
        from gz.transport13 import Node as GazeboNode
        from gz.msgs10.pose_v_pb2 import Pose_V
        reference_node = GazeboNode()
        reference_pose = {}
        def reference_callback(msg):
            for p in msg.pose:
                if p.name == 'adam_robot':
                    q=p.orientation
                    reference_pose.update(x=p.position.x,y=p.position.y,
                        yaw=math.atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z)))
        reference_topic='/world/iuh_x03_world/dynamic_pose/info'
        reference_node.subscribe(Pose_V,reference_topic,reference_callback)
        tf_buffer=Buffer();tf_listener=TransformListener(tf_buffer,node)
        last_map_odom=None

    def write():
        state['scan_messages'] = scans[0]
        if 'map' in observed:
            m = observed['map']; state['map_size'] = [m.info.width, m.info.height]
        if 'odom' in observed:
            p = observed['odom'].pose.pose.position; state['odom'] = [p.x, p.y]
            if args.verify_physical_home and reference_pose:
                state['world_pose'] = dict(reference_pose)
                expected=[8-reference_pose['x'],10.5-reference_pose['y']]
                state['wheel_odom_position_error_m']=math.dist([p.x,p.y],expected)
        args.state.write_text(json.dumps(state, indent=2, ensure_ascii=False)+'\n')

    def wait(future, seconds):
        end = time.monotonic()+seconds
        while not future.done() and time.monotonic() < end:
            rclpy.spin_once(node, timeout_sec=.1)
        if not future.done():
            raise TimeoutError('ROS action/service did not respond')
        return future.result()

    try:
        deadline = time.monotonic()+60
        while time.monotonic() < deadline:
            rclpy.spin_once(node, timeout_sec=.2)
            names = node.get_node_names()
            if 'amcl' in names:
                raise RuntimeError('AMCL is running; refuse simultaneous SLAM localization')
            if 'map' in observed and scans[0] > 2 and client.server_is_ready():
                break
        else:
            raise RuntimeError('SLAM map, scan or Nav2 action not ready within 60 s')
        # Action discovery can complete before DDS endpoint discovery for the
        # velocity chain. Wait for evidence rather than treating an empty graph
        # snapshot as a valid motion pipeline.
        deadline = time.monotonic()+20
        while time.monotonic() < deadline:
            rclpy.spin_once(node, timeout_sec=.2)
            publishers = node.get_publishers_info_by_topic('/cmd_vel')
            if publishers and all(p.node_name == 'collision_monitor' for p in publishers):
                break
        else:
            raise RuntimeError('Expected Collision Monitor as sole /cmd_vel publisher, found: '+
                               str([p.node_name for p in publishers]))
        required = ['controller_server', 'planner_server', 'behavior_server',
                    'velocity_smoother', 'collision_monitor', 'bt_navigator']
        lifecycle = {name:node.create_client(GetState, '/'+name+'/get_state') for name in required}
        deadline = time.monotonic()+60
        active = {}
        while time.monotonic() < deadline:
            if all(c.service_is_ready() for c in lifecycle.values()):
                futures = {name:c.call_async(GetState.Request()) for name,c in lifecycle.items()}
                active = {name:wait(f,5).current_state.id for name,f in futures.items()}
                if all(value == 3 for value in active.values()):
                    break
            rclpy.spin_once(node,timeout_sec=.5)
        else:
            raise RuntimeError('Navigation lifecycle nodes not active: '+str(active))
        state['phase'] = 'scanning'; write()
        if args.recover_backup:
            backup = ActionClient(node, BackUp, '/backup')
            if not backup.wait_for_server(timeout_sec=10):
                raise RuntimeError('Nav2 backup action unavailable')
            request = BackUp.Goal(); request.target.x = .25; request.speed = .1
            request.time_allowance.sec = 15
            current = wait(backup.send_goal_async(request), 10)
            if not current.accepted:
                raise RuntimeError('Nav2 rejected recovery backup')
            reply = wait(current.get_result_async(), 40)
            if reply.status != GoalStatus.STATUS_SUCCEEDED:
                raise RuntimeError('Nav2 backup did not complete')
            current = None
            state['recovery_backup'] = 'Nav2 BackUp 0.25 m succeeded'; write()
        for index, (x, y, yaw) in enumerate(route()[state['completed']:], state['completed']+1):
            nominal = [x,y]
            direction = round(yaw,2)
            x,y,center = center_in_observed_corridor(observed['map'], x,y,yaw,centers.get(direction))
            centers[direction] = center
            goal = NavigateToPose.Goal()
            goal.pose.header.frame_id = 'map'
            goal.pose.header.stamp = node.get_clock().now().to_msg()
            goal.pose.pose.position.x, goal.pose.pose.position.y = x, y
            goal.pose.pose.orientation.z = math.sin(yaw/2)
            goal.pose.pose.orientation.w = math.cos(yaw/2)
            current = wait(client.send_goal_async(goal), 10)
            if not current.accepted:
                raise RuntimeError(f'Nav2 rejected goal {index}')
            result = current.get_result_async()
            started_sim = node.get_clock().now().nanoseconds
            started_wall = report = time.monotonic()
            print(f'Goal {index}/{state["total"]}: ({x:.2f}, {y:.2f})', flush=True)
            while not result.done():
                rclpy.spin_once(node, timeout_sec=.1)
                if args.verify_physical_home and reference_pose:
                    try:
                        t=tf_buffer.lookup_transform('map','odom',rclpy.time.Time()).transform
                        q=t.rotation
                        pose=(t.translation.x,t.translation.y,math.atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z)))
                        if last_map_odom is not None:
                            jump=math.dist(pose[:2],last_map_odom[:2])
                            angle=abs(math.remainder(pose[2]-last_map_odom[2],2*math.pi))
                            far_home=math.hypot(reference_pose['x']-8,reference_pose['y']-10.5)>1.
                            if far_home and (jump>.75 or angle>.2):
                                raise RuntimeError(f'SLAM transform discontinuity away from physical Home: {jump:.3f} m, {angle:.3f} rad')
                        last_map_odom=pose
                    except RuntimeError:
                        raise
                    except Exception:
                        pass
                elapsed = (node.get_clock().now().nanoseconds-started_sim)*1e-9
                if elapsed > 120 or time.monotonic()-started_wall > 240:
                    raise TimeoutError(f'Goal {index} exceeded bounded timeout')
                if time.monotonic()-report > 2:
                    report = time.monotonic(); state['target'] = [x,y]; write()
            status = result.result().status
            state['goals'].append({'index': index, 'nominal': nominal, 'target': [x,y,yaw], 'status': status})
            if status != GoalStatus.STATUS_SUCCEEDED:
                raise RuntimeError(f'Nav2 goal {index} failed with status {status}')
            current = None
            state['completed'] = index; write()
        if args.verify_physical_home:
            # Verify the real simulation pose, not a potentially corrected map
            # pose or a count of completed goals. Gazebo is a validation reference
            # only; SLAM still consumes wheel odometry and measured LaserScan.
            if not reference_pose:
                raise RuntimeError('No Gazebo reference pose; cannot verify Home')
            for attempt in range(4):
                distance=math.hypot(reference_pose['x']-8,reference_pose['y']-10.5)
                if distance<=.15:break
                if distance>1.0:
                    raise RuntimeError(f'Nominal route ended {distance:.3f} m away from physical Home')
                t=tf_buffer.lookup_transform('map','base_footprint',rclpy.time.Time()).transform
                q=t.rotation;map_yaw=math.atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z))
                theta=map_yaw-reference_pose['yaw']
                dx=(8-reference_pose['x'])*(1+.18/distance)
                dy=(10.5-reference_pose['y'])*(1+.18/distance)
                goal=NavigateToPose.Goal();goal.pose.header.frame_id='map';goal.pose.header.stamp=node.get_clock().now().to_msg()
                goal.pose.pose.position.x=t.translation.x+math.cos(theta)*dx-math.sin(theta)*dy
                goal.pose.pose.position.y=t.translation.y+math.sin(theta)*dx+math.cos(theta)*dy
                goal.pose.pose.orientation.w=1.
                current=wait(client.send_goal_async(goal),10)
                if not current.accepted:raise RuntimeError('Nav2 rejected final physical Home correction')
                reply=wait(current.get_result_async(),60);current=None
                if reply.status!=GoalStatus.STATUS_SUCCEEDED:raise RuntimeError('Physical Home correction failed')
            state['physical_home_error_m']=math.hypot(reference_pose['x']-8,reference_pose['y']-10.5)
            state['physical_home_pose']=dict(reference_pose)
            if state['physical_home_error_m']>.15:raise RuntimeError('Physical Home tolerance not met; refuse saving final map')
        # Finish with a Nav2-controlled observation turn at the start region.
        # Heading precision at each travel goal is intentionally unnecessary.
        state['phase'] = 'loop_closure'; write()
        spin_client = ActionClient(node, Spin, '/spin')
        if not spin_client.wait_for_server(timeout_sec=10):
            raise RuntimeError('Nav2 Spin action unavailable')
        request = Spin.Goal(); request.target_yaw = 2*math.pi; request.time_allowance.sec = 45
        current = wait(spin_client.send_goal_async(request), 10)
        if not current.accepted:
            raise RuntimeError('Nav2 rejected final observation spin')
        reply = wait(current.get_result_async(), 90)
        state['spin_status'] = reply.status
        if reply.status != GoalStatus.STATUS_SUCCEEDED:
            raise RuntimeError('Final observation spin did not finish')
        current = None
        if args.verify_physical_home:
            state['physical_home_after_spin']=dict(reference_pose)
            state['physical_home_error_after_spin_m']=math.hypot(reference_pose['x']-8,reference_pose['y']-10.5)
            if state['physical_home_error_after_spin_m']>.2:
                raise RuntimeError('Physical robot moved outside Home tolerance during observation spin')
            heading_report=args.state.with_name(args.state.stem+'_home_heading.json')
            subprocess.run([sys.executable,str(Path(__file__).with_name('restore_sim_home_heading.py')),
                            '--run','--output',str(heading_report)],check=True,timeout=180)
            state['home_heading']=json.loads(heading_report.read_text())
            if state['home_heading']['status']!='PASS':
                raise RuntimeError('Home heading not restored; refuse final map save')
        # Let final scans and graph optimization update the occupancy grid.
        state['phase'] = 'saving'; write()
        end = time.monotonic()+5
        while time.monotonic() < end:
            rclpy.spin_once(node, timeout_sec=.1)
        save = node.create_client(SaveMap, '/slam_toolbox/save_map')
        if not save.wait_for_service(timeout_sec=10):
            raise RuntimeError('SLAM save_map service unavailable')
        req = SaveMap.Request(); req.name.data = str(args.output.resolve())
        reply = wait(save.call_async(req), 30)
        state['save_result'] = reply.result
        if reply.result != 0 or not args.output.with_suffix('.yaml').is_file():
            raise RuntimeError(f'SLAM map save failed: {reply.result}')
        serialize = node.create_client(SerializePoseGraph, '/slam_toolbox/serialize_map')
        if not serialize.wait_for_service(timeout_sec=5):
            raise RuntimeError('SLAM serialize_map service unavailable')
        req2 = SerializePoseGraph.Request(); req2.filename = str(args.output.resolve())
        reply2 = wait(serialize.call_async(req2), 30)
        state['serialize_result'] = reply2.result
        if reply2.result != 0:
            raise RuntimeError('SLAM graph serialization failed')
        from PIL import Image
        Image.open(args.output.with_suffix('.pgm')).save(args.output.with_suffix('.png'))
        state['phase'] = 'complete'; write()
        print('SLAM map and pose graph saved:',args.output,flush=True)
    except BaseException as exc:
        if current is not None:
            try: wait(current.cancel_goal_async(), 5)
            except Exception: pass
        state.update(phase='failed', error=str(exc)); write()
        raise
    finally:
        if reference_node is not None:
            reference_node.unsubscribe(reference_topic)
            del reference_node
        node.destroy_node(); rclpy.shutdown()


if __name__ == '__main__':
    main()
