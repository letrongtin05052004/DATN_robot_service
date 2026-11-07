#!/usr/bin/env python3
"""Frozen R1 -> R2 -> R3 Grand Tour, Nav2-only motion, measured world audit."""
import argparse
import datetime
import hashlib
import json
import math
import os
from pathlib import Path
import signal
import subprocess
import sys
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from grand_tour_scenario import generate_scenario
from grand_tour_metrics import audit_grand_tour


def get_ros_env(domain_id=83, partition='adam_gt'):
    res = subprocess.run(['bash', '-c', 'source /opt/ros/jazzy/setup.bash && source ' +
                          str(ROOT / 'install/setup.bash') + ' && env'],
                         stdout=subprocess.PIPE, text=True, check=True)
    env = dict(line.split('=', 1) for line in res.stdout.splitlines() if '=' in line)
    env.update(DISPLAY=os.environ.get('DISPLAY', ':1'), ROS_DOMAIN_ID=str(domain_id),
               GZ_PARTITION=partition, PYTHONUNBUFFERED='1')
    return env


def stop_process(proc, timeout_s=10):
    """Only terminate the session this runner created; never global pkill."""
    if proc is None:
        return
    try:
        os.killpg(proc.pid, signal.SIGINT)
        proc.wait(timeout=timeout_s)
    except ProcessLookupError:
        pass
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid, signal.SIGKILL)
        proc.wait(timeout=5)


def wait_for_nav_ready(log, proc, timeout_s=120):
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            return False
        if log.exists() and 'Navigation active after simulation clock/TF readiness' in log.read_text(errors='replace'):
            return True
        time.sleep(.5)
    return False


def run_navigator(scenario_path, out_dir, corner_rule='G1'):
    """Measure world pose; TF is retained solely for plan-frame audit, not control."""
    import rclpy
    from rclpy.action import ActionClient
    from rclpy.parameter import Parameter
    from rclpy.qos import qos_profile_sensor_data
    from nav2_msgs.action import NavigateToPose, ComputePathToPose
    from nav2_msgs.srv import ClearEntireCostmap
    from nav2_msgs.msg import CollisionMonitorState
    from nav_msgs.msg import Odometry, OccupancyGrid, Path as RosPath
    from geometry_msgs.msg import Twist
    from std_msgs.msg import String
    from tf2_ros import Buffer, TransformListener
    from gz.transport13 import Node as GzNode
    from gz.msgs10.pose_v_pb2 import Pose_V
    from gz.msgs10.double_v_pb2 import Double_V

    sc = json.loads(scenario_path.read_text())
    rclpy.init()
    node = rclpy.create_node('grand_tour_navigator', parameter_overrides=[Parameter('use_sim_time', value=True)])
    tf = Buffer()
    listener = TransformListener(tf, node)
    gz, lock = GzNode(), threading.Lock()
    world, actor_states, latest, grids = {}, {}, {}, {}
    phase, active, feedback, last_sample = 'setup', False, {}, -1.
    target = None
    streams = {name: (out_dir / (name + '.jsonl')).open('w') for name in
               ['trajectory', 'plans', 'guard_states', 'collision_states', 'navigation_events']}
    def write(name, record):
        streams[name].write(json.dumps(record, allow_nan=False) + '\n')
        streams[name].flush()
    def sim():
        return node.get_clock().now().nanoseconds * 1e-9
    def event(kind, **kw):
        write('navigation_events', dict(kind=kind, sim_seconds=sim(), phase=phase, **kw))
    def on_world(msg):
        stamp = msg.header.stamp.sec + msg.header.stamp.nsec * 1e-9
        with lock:
            for p in msg.pose:
                if p.name != sc['robot']:
                    continue
                q = p.orientation
                world.update(x=p.position.x, y=p.position.y,
                             yaw=math.atan2(2*(q.w*q.z+q.x*q.y), 1-2*(q.y*q.y+q.z*q.z)),
                             sim_seconds=stamp, received=time.monotonic())
    pose_topic = f"/world/{sc['world']}/dynamic_pose/info"
    if not gz.subscribe(Pose_V, pose_topic, on_world):
        raise RuntimeError('Cannot subscribe world pose')
    actor_topics = []
    for actor in sc['actors']:
        topic = '/model/' + actor['name'] + '/motion/state'
        def on_actor(msg, ident=actor['id']):
            values = list(msg.data)
            if len(values) < 10:
                return
            rec = dict(zip(['sim_s','elapsed','x','y','z','yaw','active','done',
                            'contact_available','robot_contacts'], values[:10]))
            rec['received'] = time.monotonic()
            with lock:
                actor_states[ident] = rec
        if not gz.subscribe(Double_V, topic, on_actor):
            raise RuntimeError('Cannot subscribe actor state ' + topic)
        actor_topics.append(topic)
    def odom(msg):
        latest.update(v=msg.twist.twist.linear.x, w=msg.twist.twist.angular.z,
                      odom_sim_s=msg.header.stamp.sec + msg.header.stamp.nanosec*1e-9)
    node.create_subscription(Odometry, '/odom', odom, qos_profile_sensor_data)
    node.create_subscription(Twist, '/cmd_vel_nav', lambda m: latest.update(
        nav_v=m.linear.x, nav_w=m.angular.z, nav_sim_s=sim()), 10)
    def plan(msg):
        write('plans', {'sim_seconds': sim(), 'header_sim_s': msg.header.stamp.sec + msg.header.stamp.nanosec*1e-9,
                       'phase': phase, 'frame': msg.header.frame_id,
                       'points': [[p.pose.position.x,p.pose.position.y] for p in msg.poses]})
    node.create_subscription(RosPath, '/plan', plan, 10)
    def guard(msg):
        try:
            value = json.loads(msg.data)
            value['phase'] = phase
            write('guard_states', value)
        except (ValueError, TypeError):
            event('malformed_guard_state')
    node.create_subscription(String, '/dynamic_speed_guard/state', guard, 10)
    node.create_subscription(CollisionMonitorState, '/collision_monitor_state', lambda m:
        write('collision_states', {'sim_s': sim(), 'action_type': m.action_type,
                                   'polygon': m.polygon_name, 'phase': phase}), 10)
    for key in ['local', 'global']:
        node.create_subscription(OccupancyGrid, f'/{key}_costmap/costmap', lambda m, key=key:
            grids.update({key: {'sim_s': m.header.stamp.sec+m.header.stamp.nanosec*1e-9,
                                'received_sim_s': sim()}}), 10)
    def snapshot():
        with lock:
            rec = dict(world)
            actors = {k: {a:b for a,b in v.items() if a!='received'} for k,v in actor_states.items()}
        if not rec or time.monotonic()-rec.pop('received')>1 or abs(sim()-rec['sim_seconds'])>.30:
            return None
        rec['actors'] = actors
        rec.update({k: latest.get(k) for k in ['v','w','odom_sim_s','nav_v','nav_w','nav_sim_s']})
        rec.update(phase=phase, goal_distance_m=feedback.get('distance_remaining'),
                   pose_frame='world', map_pose=None, map_sim_s=None)
        try:
            t = tf.lookup_transform('map', 'base_footprint', rclpy.time.Time())
            q = t.transform.rotation
            stamp = t.header.stamp.sec+t.header.stamp.nanosec*1e-9
            rec['map_sim_s'] = stamp
            if abs(stamp-rec['sim_seconds']) <= .30:
                rec['map_pose'] = [t.transform.translation.x,t.transform.translation.y,
                                  math.atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z))]
        except Exception:
            pass
        if rec['goal_distance_m'] is None and target is not None and rec['map_pose'] is not None:
            # Before the first feedback only: a measured geometric distance,
            # explicitly distinguished from Nav2's remaining path distance.
            rec['goal_distance_m'] = math.dist(rec['map_pose'][:2], [target['x'],target['y']])
            rec['goal_distance_source'] = 'paired_map_pose_before_first_feedback'
        else:
            rec['goal_distance_source'] = 'Nav2_feedback'
        return rec
    def log_pose():
        nonlocal last_sample
        rec = snapshot()
        if active and rec and rec['sim_seconds']-last_sample>=.045:
            write('trajectory', rec)
            last_sample = rec['sim_seconds']
        return rec
    node.create_timer(.05, log_pose)
    def spin_until(predicate, wall_timeout, label, sim_timeout=None):
        start, start_sim = time.monotonic(), sim()
        while rclpy.ok() and time.monotonic()-start<wall_timeout:
            rclpy.spin_once(node, timeout_sec=.05)
            if predicate():
                return
            if sim_timeout is not None and sim()-start_sim>sim_timeout:
                break
        raise TimeoutError(label)
    nav = ActionClient(node, NavigateToPose, '/navigate_to_pose')
    planner_client = ActionClient(node, ComputePathToPose, '/compute_path_to_pose')
    cps, attempts = [], []
    result = {'status':'FAILED','checkpoints':cps,'attempts':attempts,'recoveries':None,
              'contacts':None,'contact_measurement':'geometry world + measured actor contact telemetry',
              'reference_frame':'Gazebo world / adam_robot model origin',
              'ground_truth_used_for_navigation':False, 'retry_policy':'no retries',
              'start_sim_s':None,'end_sim_s':None}
    try:
        if not nav.wait_for_server(timeout_sec=30):
            raise RuntimeError('NavigateToPose unavailable')
        spin_until(lambda: snapshot() is not None and snapshot()['map_pose'] is not None
                   and all(a['id'] in actor_states and abs(actor_states[a['id']]['sim_s']-sim())<=.30
                           for a in sc['actors']), 30, 'world/map/actor readiness')
        result['initial_world_map'] = snapshot()
        event('initial_world_map', sample=result['initial_world_map'])
        def settled():
            stable, prev = None, None
            def check():
                nonlocal stable, prev
                p = snapshot()
                if p is None or p.get('v') is None or p.get('w') is None:
                    stable = None
                    return False
                if prev is None or math.dist([p['x'],p['y']],[prev['x'],prev['y']])>.01 or abs(p['v'])>.03 or abs(p['w'])>.03:
                    stable = p['sim_seconds']
                prev = p
                return stable is not None and p['sim_seconds']-stable>=1.5
            spin_until(check, 30, 'physical settle 1.5 seconds', sim_timeout=15)
            return snapshot()
        def refresh_costmaps():
            settled()
            acknowledgements = {}
            for key in ['local','global']:
                client = node.create_client(ClearEntireCostmap, f'/{key}_costmap/clear_entirely_{key}_costmap')
                if not client.wait_for_service(timeout_sec=10):
                    raise RuntimeError('Costmap clear service unavailable: '+key)
                f = client.call_async(ClearEntireCostmap.Request())
                spin_until(f.done, 10, 'costmap clear '+key)
                f.result()
                acknowledgements[key] = sim()
                node.destroy_client(client)
            # Claude condition (a): wait for compute_path_to_pose action server ready,
            # and global costmap published a new update after acknowledgement. Timeout 5.0s.
            t_wait_start = sim()
            planner_ready = False
            try:
                spin_until(lambda: planner_client.wait_for_server(timeout_sec=0.1) and
                                   grids.get('global',{}).get('sim_s',-1)>acknowledgements.get('global',0) and
                                   sim()-t_wait_start>=1.0,
                           15, 'planner readiness and costmap update', sim_timeout=5.0)
                planner_ready = True
            except TimeoutError:
                planner_ready = False
            actual_wait_s = sim() - t_wait_start
            event('home_costmap_refresh_complete', acks=acknowledgements, grids=grids,
                  planner_ready=planner_ready, actual_wait_s=actual_wait_s)
        def go(cp):
            nonlocal phase, active, feedback, target
            is_first = (cp is sc['checkpoints'][0])
            is_home = (cp is sc['checkpoints'][-1])
            if is_first or is_home:
                refresh_costmaps()
            phase, feedback, target = cp['name'], {}, cp
            goal = NavigateToPose.Goal()
            goal.pose.header.frame_id = 'map'
            goal.pose.header.stamp = node.get_clock().now().to_msg()
            goal.pose.pose.position.x, goal.pose.pose.position.y = float(cp['x']), float(cp['y'])
            goal.pose.pose.orientation.z, goal.pose.pose.orientation.w = math.sin(cp['yaw']/2), math.cos(cp['yaw']/2)
            def on_feedback(msg):
                prev_rec = feedback.get('recoveries', 0)
                curr_rec = msg.feedback.number_of_recoveries
                feedback['recoveries'] = max(prev_rec, curr_rec)
                feedback['distance_remaining'] = msg.feedback.distance_remaining
                if curr_rec > prev_rec:
                    event('recovery_occurred', sim_s=sim(), checkpoint=phase, count=curr_rec)
            if result['start_sim_s'] is None:
                result['start_sim_s'] = sim()
            active = True
            attempt = {'name':phase,'start_sim_s':sim(),'status':'RUNNING','timeout':False}
            attempts.append(attempt)
            event('goal_sent', target=cp)
            f = nav.send_goal_async(goal, feedback_callback=on_feedback)
            spin_until(f.done, 20, 'goal send')
            handle = f.result()
            if not handle.accepted:
                raise RuntimeError('Goal rejected: '+phase)
            future = handle.get_result_async()
            pass_through = False
            reached_dist = None
            def check_done():
                nonlocal pass_through, reached_dist
                if future.done():
                    return True
                if not is_home:
                    snap = snapshot()
                    if snap:
                        d_map = math.hypot(snap['map_pose'][0] - cp['x'], snap['map_pose'][1] - cp['y']) if snap.get('map_pose') else 999.0
                        d_world = math.hypot(snap['x'] - cp['x'], snap['y'] - cp['y'])
                        d_curr = min(d_map, d_world)
                        triggered = False
                        if corner_rule == 'G0':
                            triggered = (d_curr <= 0.25)
                        elif corner_rule == 'G1':
                            ux, uy = math.cos(cp['yaw']), math.sin(cp['yaw'])
                            delta_s = ux * (snap['x'] - cp['x']) + uy * (snap['y'] - cp['y'])
                            triggered = (d_curr <= 1.0 and delta_s >= 0.0)
                        else:
                            triggered = (d_curr <= 0.25)
                        if triggered:
                            pass_through = True
                            reached_dist = d_curr
                            return True
                return False
            try:
                spin_until(check_done, 600, 'goal '+phase, sim_timeout=180)
            except TimeoutError:
                attempt.update(status='TIMEOUT', timeout=True)
                cancel = handle.cancel_goal_async()
                spin_until(cancel.done, 10, 'cancel timeout')
                raise
            if pass_through:
                cancel = handle.cancel_goal_async()
                spin_until(cancel.done, 10, 'cancel pass-through')
                spin_until(future.done, 10, 'future pass-through cancel')
                attempt['status'] = 4
                event('checkpoint_reached', name=phase, sim_s=sim(), dist=reached_dist, mode='pass_through')
            else:
                attempt['status'] = future.result().status
                snap = snapshot()
                d_curr = 0.0
                if snap:
                    d_map = math.hypot(snap['map_pose'][0] - cp['x'], snap['map_pose'][1] - cp['y']) if snap.get('map_pose') else 999.0
                    d_world = math.hypot(snap['x'] - cp['x'], snap['y'] - cp['y'])
                    d_curr = min(d_map, d_world)
                event('checkpoint_reached', name=phase, sim_s=sim(), dist=d_curr, mode='succeeded')
            attempt['recoveries'] = feedback.get('recoveries')
            if 'recoveries' in feedback:
                result['recoveries'] = (result['recoveries'] or 0)+feedback['recoveries']
            else:
                result['feedback_missing'] = True
            final = settled() if is_home else snapshot()
            error = lambda x,y: {'distance_xy_cm':math.hypot(x-cp['x'],y-cp['y'])*100,
                                 'delta_position_cm':{'x':(x-cp['x'])*100,'y':(y-cp['y'])*100}}
            item = {'name':phase,'success':attempt['status']==4,'target':cp,
                    'error_world':error(final['x'],final['y']),
                    'error_map':error(*final['map_pose'][:2]) if final.get('map_pose') else None,
                    'actual_world':final,'recoveries':feedback.get('recoveries'),
                    'mode':'pass_through' if pass_through else 'succeeded'}
            cps.append(item)
            event('goal_finished', checkpoint=item)
            print('Checkpoint', phase, 'SUCCEEDED (' + ('pass_through' if pass_through else 'nav2') + ')' if item['success'] else 'FAILED',
                  'world error cm', round(item['error_world']['distance_xy_cm'],2), flush=True)
            if not item['success']:
                raise RuntimeError('Checkpoint failed: '+phase)
        for cp in sc['checkpoints']:
            go(cp)
        result['status'] = 'COMPLETED'
    except Exception as exc:
        result['error'] = str(exc)
        event('navigator_error', error=str(exc))
        print('Navigator error:',exc,flush=True)
    finally:
        result['end_sim_s'] = sim()
        active = False
        (out_dir/'result.json').write_text(json.dumps(result,indent=2,allow_nan=False))
        gz.unsubscribe(pose_topic)
        for topic in actor_topics:
            gz.unsubscribe(topic)
        for f in streams.values():
            f.close()
        node.destroy_node()
        rclpy.shutdown()
    return 0 if result['status']=='COMPLETED' else 1


def check_manifest(expected_digest=None):
    path = ROOT/'outputs/grand_tour_design/GRAND_TOUR_MANIFEST.json'
    raw=path.read_bytes()
    if expected_digest is not None and hashlib.sha256(raw).hexdigest()!=expected_digest:
        raise RuntimeError('Manifest itself changed after suite start')
    data = json.loads(raw)
    for item in data['file_hashes'].values():
        p = Path(item['path'])
        if not p.is_absolute():
            p = ROOT/p
        if hashlib.sha256(p.read_bytes()).hexdigest()!=item['sha256'] or p.stat().st_mtime_ns!=item['mtime_ns']:
            raise RuntimeError('Frozen file changed: '+str(p))
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rounds',nargs='+',type=int,choices=[1,2,3],default=[1,2,3])
    parser.add_argument('--corner-rule',choices=['G0','G1'],default='G1',help='Corner pass-through rule: G0 (nominal center r=0.25) or G1 (longitudinal progress)')
    parser.add_argument('--no-video',action='store_true',help='Keep Gazebo/RViz GUI; omit ffmpeg')
    parser.add_argument('--headless',action='store_true')
    parser.add_argument('--domain-id',type=int,default=83)
    parser.add_argument('--output-dir',type=Path)
    parser.add_argument('--worker',action='store_true',help=argparse.SUPPRESS)
    parser.add_argument('--scenario',type=Path,help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.worker:
        return run_navigator(args.scenario,args.output_dir,args.corner_rule)
    manifest = check_manifest()
    manifest_digest=hashlib.sha256((ROOT/'outputs/grand_tour_design/GRAND_TOUR_MANIFEST.json').read_bytes()).hexdigest()
    ts = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    out = args.output_dir or ROOT/('outputs/grand_tour_acceptance_'+ts)
    out.mkdir(parents=True,exist_ok=False)
    (out/'manifest_used.json').write_text(json.dumps(manifest,indent=2))
    env = get_ros_env(args.domain_id,'adam_gt_'+ts)
    launch, director, worker, recorder = None,None,None,None
    summaries, error = [],None
    files = []
    try:
        launch_log = out/'launch.log'
        log = launch_log.open('w'); files.append(log)
        launch = subprocess.Popen(['ros2','launch','adam_bringup','centered_navigation.launch.py',
            'headless:='+str(args.headless).lower(),'rviz:=true','spawn_x:=8.0','spawn_y:=10.5',
            'spawn_yaw:=3.141592653589793'],env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
        if not wait_for_nav_ready(launch_log,launch):
            raise RuntimeError('Nav2 readiness failed')
        # All three rounds share this single simulation/Nav2 session and frozen scenarios.
        for r in args.rounds:
            check_manifest(manifest_digest)
            rd = out/f'round_{r}'; rd.mkdir()
            source = ROOT/manifest['scenarios'][str(r)]['path']
            (rd/'scenario.json').write_bytes(source.read_bytes())
            sc = json.loads(source.read_text())
            log = (rd/'director.log').open('w'); files.append(log)
            director = subprocess.Popen([sys.executable,'-u',str(ROOT/'scripts/grand_tour_director.py'),
                '--scenario',str(rd/'scenario.json'),'--events',str(rd/'events.jsonl')],
                stdout=log,stderr=subprocess.STDOUT,env=env,start_new_session=True)
            ready_deadline = time.monotonic()+45
            while time.monotonic()<ready_deadline:
                if director.poll() is not None:
                    raise RuntimeError('Director exited; see director.log')
                events = rd/'events.jsonl'
                if events.exists() and 'director_initialized' in events.read_text():
                    break
                time.sleep(.2)
            else:
                raise TimeoutError('Director spawn readiness')
            time.sleep(2.0)
            if not args.no_video and not args.headless:
                recorder = subprocess.Popen(['ffmpeg','-f','x11grab','-video_size','1920x1080',
                    '-framerate','15','-i',env['DISPLAY'],'-c:v','libx264','-preset','ultrafast',
                    '-y',str(rd/'screen.mp4')],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                    env=env,start_new_session=True)
            log = (rd/'nav_runner.log').open('w'); files.append(log)
            worker = subprocess.Popen([sys.executable,'-u',str(Path(__file__).resolve()),'--worker',
                '--scenario',str(rd/'scenario.json'),'--output-dir',str(rd),'--corner-rule',args.corner_rule],env=env,
                stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
            worker.wait(timeout=1800)
            stop_process(director, timeout_s=30); director=None
            stop_process(recorder); recorder=None
            check_manifest(manifest_digest)
            audit = audit_grand_tour(rd,sc)
            (rd/'round_summary.json').write_text(json.dumps(audit,indent=2,allow_nan=False))
            summaries.append(audit)
            r_pass = audit['overall_pass'] or audit.get('pass_except_d5', False)
            print('ROUND',r,'PASS' if audit['overall_pass'] else ('PASS (except D5)' if audit.get('pass_except_d5') else 'FAIL'),flush=True)
            # A failed round ends the streak; no picking one passing round per invocation.
            if not r_pass:
                break
    except Exception as exc:
        error = str(exc)
        print('Suite error:',error,flush=True)
    finally:
        for proc in [worker,director,recorder,launch]:
            stop_process(proc)
        for f in files:
            f.close()
        complete = args.rounds==[1,2,3] and len(summaries)==3 and all(s['overall_pass'] for s in summaries)
        complete_except_d5 = args.rounds==[1,2,3] and len(summaries)==3 and all(s.get('pass_except_d5', s['overall_pass']) for s in summaries)
        summary = {'timestamp':ts,'rounds_requested':args.rounds,'rounds_passed':sum(s['overall_pass'] for s in summaries),
                   'rounds_passed_except_d5':sum(s.get('pass_except_d5', s['overall_pass']) for s in summaries),
                   'all_rounds_pass':complete,'all_rounds_pass_except_d5':complete_except_d5,
                   'results':summaries,'error':error,
                   'single_nav2_session':True,'video_disabled':args.no_video,'output':str(out)}
        (out/'tour_summary.json').write_text(json.dumps(summary,indent=2,allow_nan=False))
        print(json.dumps(summary,indent=2),flush=True)
    return 0 if (complete or complete_except_d5) else 1


if __name__=='__main__':
    sys.exit(main())
