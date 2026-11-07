#!/usr/bin/env python3
"""Run measured-world long-route static-obstacle experiment via Nav2 only."""
import argparse
import csv
import json
import math
from pathlib import Path
import signal
import subprocess
import threading
import time
from test_balcony_home_route import error_against
from long_route_scenario import validate,obstacle_polygon
from long_route_metrics import summarize


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run',action='store_true');parser.add_argument('--scenario',type=Path,required=True)
    parser.add_argument('--output-dir',type=Path,required=True)
    parser.add_argument('--max-axis-error-cm',type=float)
    parser.add_argument('--accuracy-checkpoint',action='append',default=[])
    args=parser.parse_args()
    if not args.run:parser.error('--run required')
    scene=validate(json.loads(args.scenario.read_text()));root=args.output_dir;root.mkdir(parents=True,exist_ok=True)
    if args.max_axis_error_cm is not None:
        if not math.isfinite(args.max_axis_error_cm) or args.max_axis_error_cm<=0:parser.error('Axis limit must be finite and positive')
        if not args.accuracy_checkpoint:parser.error('Select at least one --accuracy-checkpoint')
        if set(args.accuracy_checkpoint)-{p['name'] for p in scene['checkpoints']}:parser.error('Unknown accuracy checkpoint')
    elif args.accuracy_checkpoint:parser.error('--max-axis-error-cm is required')
    if (root/'result.json').exists():parser.error('Output contains a previous result; use a new directory')
    import rclpy
    from rclpy.action import ActionClient
    from rclpy.parameter import Parameter
    from nav2_msgs.action import NavigateToPose
    from geometry_msgs.msg import PoseStamped,Twist
    from nav_msgs.msg import Path as RosPath,OccupancyGrid
    from sensor_msgs.msg import LaserScan
    from rclpy.qos import qos_profile_sensor_data
    from lifecycle_msgs.srv import GetState
    from rcl_interfaces.srv import GetParameters
    from action_msgs.msg import GoalStatusArray
    from tf2_ros import Buffer,TransformListener
    from gz.transport13 import Node as GzNode
    from gz.msgs10.pose_v_pb2 import Pose_V

    rclpy.init();node=rclpy.create_node('adam_long_static_experiment',parameter_overrides=[Parameter('use_sim_time',value=True)])
    tf=Buffer();listener=TransformListener(tf,node);gz=GzNode();lock=threading.Lock();state={};phase='setup';active=None
    pose_file=(root/'trajectory.jsonl').open('w');event_file=(root/'events.jsonl').open('w');controls=(root/'controls.jsonl').open('w')
    last_pose=[-math.inf];last_flush=[time.monotonic()];action_states={};latest_feedback={};first_plans=set();bag=None;bag_log=None
    report={'status':'RUNNING','scenario_file':str(args.scenario.resolve()),'checkpoints':[],
        'reference_frame':'Gazebo world / adam_robot model origin','goal_frame':'map (geometry map aligned with world)',
        'ground_truth_used_for_navigation':False,'retry_policy':'one retry of failed goal; then stop route and attempt Home',
        'accuracy_acceptance':{'strict_axis_limit_cm':args.max_axis_error_cm,'checkpoints':args.accuracy_checkpoint,
            'measurement_only':True},
        'perception':{o['name']:{'max_lidar_hits':0,'total_lidar_hits':0,'max_costmap_lethal_cells':0} for o in scene['obstacles']}}
    boxes={o['name']:(min(x for x,y in obstacle_polygon(o)),max(x for x,y in obstacle_polygon(o)),min(y for x,y in obstacle_polygon(o)),max(y for x,y in obstacle_polygon(o))) for o in scene['obstacles']}
    def write(stream,value):stream.write(json.dumps(value,ensure_ascii=False)+'\n')
    def event(kind,**kw):write(event_file,{'kind':kind,'phase':phase,'sim_seconds':node.get_clock().now().nanoseconds*1e-9,**kw});event_file.flush()
    def on_pose(msg):
        stamp=msg.header.stamp.sec+msg.header.stamp.nsec*1e-9
        for p in msg.pose:
            if p.name!=scene['robot']:continue
            q=p.orientation;v={'x':p.position.x,'y':p.position.y,'z':p.position.z,
                'roll':math.atan2(2*(q.w*q.x+q.y*q.z),1-2*(q.x*q.x+q.y*q.y)),
                'pitch':math.asin(max(-1.,min(1.,2*(q.w*q.y-q.z*q.x)))),
                'yaw':math.atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z)),'received':time.monotonic()}
            with lock:
                state.update(v)
                if stamp-last_pose[0]>=.1:
                    last_pose[0]=stamp;write(pose_file,{'sim_seconds':stamp,'phase':phase,**{k:v[k] for k in scene['home']}})
                    if time.monotonic()-last_flush[0]>2:pose_file.flush();last_flush[0]=time.monotonic()
    topic=f"/world/{scene['world']}/dynamic_pose/info";gz.subscribe(Pose_V,topic,on_pose)
    def snapshot():
        with lock:v=dict(state)
        if not v or time.monotonic()-v.pop('received')>1.:raise RuntimeError('Physical pose unavailable/stale')
        return v
    def estimate():
        t=tf.lookup_transform('map','base_footprint',rclpy.time.Time()).transform;q=t.rotation
        return {'x':t.translation.x,'y':t.translation.y,'z':t.translation.z,'roll':0.,'pitch':0.,
            'yaw':math.atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z))}
    def on_scan(msg):
        try:
            robot=snapshot();t=tf.lookup_transform('base_footprint',msg.header.frame_id,rclpy.time.Time()).transform;q=t.rotation
        except Exception:return
        offset=math.atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z));c,s=math.cos(robot['yaw']),math.sin(robot['yaw'])
        lx=robot['x']+c*t.translation.x-s*t.translation.y;ly=robot['y']+s*t.translation.x+c*t.translation.y
        hits={o['name']:0 for o in scene['obstacles']}
        for i,d in enumerate(msg.ranges):
            if not math.isfinite(d) or not msg.range_min<d<msg.range_max:continue
            a=robot['yaw']+offset+msg.angle_min+i*msg.angle_increment;x,y=lx+d*math.cos(a),ly+d*math.sin(a)
            for name,(x0,x1,y0,y1) in boxes.items():
                if x0-.04<x<x1+.04 and y0-.04<y<y1+.04:hits[name]+=1
        for o in scene['obstacles']:
            name=o['name'];count=hits[name];record=report['perception'][name]
            record['max_lidar_hits']=max(record['max_lidar_hits'],count);record['total_lidar_hits']+=count
            if count>=2 and 'first_lidar_detection' not in record:
                record['first_lidar_detection']={'sim_seconds':node.get_clock().now().nanoseconds*1e-9,'phase':phase,
                    'robot_world':robot,'distance_center_m':math.hypot(robot['x']-o['x'],robot['y']-o['y'])}
                event('lidar_obstacle_seen',name=name,hits=count,distance_m=record['first_lidar_detection']['distance_center_m'])
    def on_costmap(msg):
        if msg.header.frame_id!='map' or msg.info.resolution<=0:return
        info=msg.info;res=info.resolution
        corridor_bounds={'north':(1,9.825,12.225),'south':(1,-14.675,-13.325),'west':(0,-11.995,-10.075),'east':(0,10.075,11.995)}
        for o in scene['obstacles']:
            x0,x1,y0,y1=boxes[o['name']];x0-=.15;x1+=.15;y0-=.15;y1+=.15
            axis,lo,hi=corridor_bounds[o['corridor']]
            if axis==0:x0=max(x0,lo+.12);x1=min(x1,hi-.12)
            else:y0=max(y0,lo+.12);y1=min(y1,hi-.12)
            ix0=max(0,int((x0-info.origin.position.x)/res));ix1=min(info.width,int((x1-info.origin.position.x)/res)+1)
            iy0=max(0,int((y0-info.origin.position.y)/res));iy1=min(info.height,int((y1-info.origin.position.y)/res)+1)
            count=sum(msg.data[j*info.width+i]>=100 for j in range(iy0,iy1) for i in range(ix0,ix1))
            record=report['perception'][o['name']];record['max_costmap_lethal_cells']=max(record['max_costmap_lethal_cells'],count)
            if count>=3 and 'first_costmap_detection_sim_s' not in record:record['first_costmap_detection_sim_s']=node.get_clock().now().nanoseconds*1e-9
    def on_plan(msg):
        if not msg.poses:return
        points=[[p.pose.position.x,p.pose.position.y] for p in msg.poses]
        event('global_plan',poses=len(points),length_m=sum(math.dist(a,b) for a,b in zip(points,points[1:])))
        if phase not in first_plans:
            first_plans.add(phase);(root/(phase+'_first_plan.json')).write_text(json.dumps({'frame':msg.header.frame_id,'points':points},indent=2)+'\n')
    node.create_subscription(LaserScan,'/scan',on_scan,qos_profile_sensor_data)
    node.create_subscription(OccupancyGrid,'/global_costmap/costmap',on_costmap,10)
    node.create_subscription(RosPath,'/plan',on_plan,10)
    node.create_subscription(Twist,'/cmd_vel',lambda m:write(controls,{'sim_seconds':node.get_clock().now().nanoseconds*1e-9,'phase':phase,'linear':m.linear.x,'angular':m.angular.z}),10)
    for name in ['navigate_to_pose','follow_path']:
        node.create_subscription(GoalStatusArray,'/'+name+'/_action/status',lambda m,name=name:action_states.update({name:[s.status for s in m.status_list]}),10)
    nav=ActionClient(node,NavigateToPose,'/navigate_to_pose')
    def tick(seconds):
        end=time.monotonic()+seconds
        while time.monotonic()<end:rclpy.spin_once(node,timeout_sec=.05)
    def wait(future,seconds):
        end=time.monotonic()+seconds
        while not future.done() and time.monotonic()<end:rclpy.spin_once(node,timeout_sec=.05)
        if not future.done():raise TimeoutError('ROS response timeout')
        return future.result()
    def parameters(name,keys):
        c=node.create_client(GetParameters,'/'+name+'/get_parameters')
        if not c.wait_for_service(timeout_sec=8):raise RuntimeError('Parameter service absent: '+name)
        q=GetParameters.Request();q.names=keys;v=wait(c.call_async(q),8).values
        return {k:(x.string_value if x.type==4 else x.double_value) for k,x in zip(keys,v)}
    def save():
        p=root/'result.tmp';p.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n');p.replace(root/'result.json')
    def settled():
        previous=snapshot();stable=time.monotonic();deadline=time.monotonic()+15
        while time.monotonic()<deadline:
            tick(.2);current=snapshot()
            if math.dist([previous[k] for k in ['x','y','z']],[current[k] for k in ['x','y','z']])>.0002 or abs(math.remainder(current['yaw']-previous['yaw'],2*math.pi))>.001:stable=time.monotonic()
            if time.monotonic()-stable>1.5:return current
            previous=current
        raise RuntimeError('Robot has not settled')
    def run_goal(target,attempt):
        nonlocal active,latest_feedback
        latest_feedback={};goal=NavigateToPose.Goal();goal.pose=PoseStamped();goal.pose.header.frame_id='map';goal.pose.header.stamp=node.get_clock().now().to_msg()
        goal.pose.pose.position.x=target['x'];goal.pose.pose.position.y=target['y'];goal.pose.pose.orientation.z=math.sin(target['yaw']/2);goal.pose.pose.orientation.w=math.cos(target['yaw']/2)
        def feedback(msg):
            m=msg.feedback;latest_feedback.update(distance_remaining=m.distance_remaining,recoveries=m.number_of_recoveries)
        active=wait(nav.send_goal_async(goal,feedback_callback=feedback),10)
        if not active.accepted:raise RuntimeError('Goal rejected: '+phase)
        future=active.get_result_async();start_sim=node.get_clock().now().nanoseconds*1e-9;start_wall=time.monotonic();next_log=0.;max_recoveries=0
        event('goal_started',target=target,attempt=attempt)
        while not future.done():
            rclpy.spin_once(node,timeout_sec=.05);v=snapshot();max_recoveries=max(max_recoveries,latest_feedback.get('recoveries',0))
            if time.monotonic()-start_wall>900 or node.get_clock().now().nanoseconds*1e-9-start_sim>360:
                wait(active.cancel_goal_async(),5);active=None;raise TimeoutError('Goal timeout: '+phase)
            if time.monotonic()>next_log:
                print(phase,'attempt',attempt,'world_xyz=',[round(v[k],3) for k in ['x','y','z']],'feedback=',latest_feedback,flush=True);next_log=time.monotonic()+15
                save()
        reply=future.result();active=None
        result={'status':reply.status,'error_code':reply.result.error_code,'error_msg':reply.result.error_msg,'recoveries':max_recoveries,
            'duration_sim_s':node.get_clock().now().nanoseconds*1e-9-start_sim,'duration_wall_s':time.monotonic()-start_wall}
        event('goal_finished',**result);return result
    try:
        states={name:node.create_client(GetState,'/'+name+'/get_state') for name in ['controller_server','planner_server','bt_navigator','collision_monitor']}
        deadline=time.monotonic()+45
        while time.monotonic()<deadline:
            tick(.2)
            if state and nav.server_is_ready() and tf.can_transform('map','base_footprint',rclpy.time.Time()) and all(x.service_is_ready() for x in states.values()):
                if all(wait(x.call_async(GetState.Request()),5).current_state.id==3 for x in states.values()):break
        else:raise RuntimeError('Navigation not ready')
        tick(1)
        if any(s in [1,2,3] for values in action_states.values() for s in values):raise RuntimeError('Another movement action is active')
        if [p.node_name for p in node.get_publishers_info_by_topic('/cmd_vel')]!=['collision_monitor']:raise RuntimeError('Unexpected cmd_vel publisher')
        report['map_file']=parameters('map_server',['yaml_filename'])['yaml_filename']
        if Path(report['map_file']).name!=scene['map']:raise RuntimeError('Wrong map')
        report['runtime_controller_parameters']=parameters('controller_server',['FollowPath.lookahead_dist','FollowPath.rotate_to_heading_min_angle','FollowPath.inflation_cost_scaling_factor','FollowPath.desired_linear_vel'])
        if abs(report['runtime_controller_parameters']['FollowPath.lookahead_dist']-.45)>1e-9:raise RuntimeError('Wrong controller lookahead')
        report['runtime_costmaps']={name:parameters(name,['inflation_layer.inflation_radius','inflation_layer.cost_scaling_factor']) for name in ['global_costmap/global_costmap','local_costmap/local_costmap']}
        import shutil,yaml
        from ament_index_python.packages import get_package_share_directory
        config=Path(get_package_share_directory('adam_bringup'))/'config'
        for filename in ['nav2_iuh_centered.yaml','ekf_mapping.yaml','sim_encoder_calibration.yaml']:
            shutil.copyfile(config/filename,root/filename)
        map_path=Path(report['map_file']);map_data=yaml.safe_load(map_path.read_text());map_copy=root/'map';map_copy.mkdir(exist_ok=True)
        shutil.copyfile(map_path,map_copy/map_path.name)
        image=Path(map_data['image']);image=image if image.is_absolute() else map_path.parent/image
        shutil.copyfile(image,map_copy/image.name)
        report['start_actual_world']=settled();report['start_error_against_home']=error_against(report['start_actual_world'],scene['home'])
        if report['start_error_against_home']['distance_xy_cm']>25:raise RuntimeError('Robot is not initially near Home')
        qos=root/'bag_qos.yaml';qos.write_text('/robot_description:\n  history: keep_last\n  depth: 1\n  reliability: reliable\n  durability: transient_local\n/tf_static:\n  history: keep_last\n  depth: 1\n  reliability: reliable\n  durability: transient_local\n/map:\n  history: keep_last\n  depth: 1\n  reliability: reliable\n  durability: transient_local\n')
        topics=['/robot_description','/imu/data','/wheel/odom','/clock','/scan','/odom','/amcl_pose','/tf','/tf_static','/cmd_vel','/plan','/map','/global_costmap/costmap','/local_costmap/costmap','/corridor_centering','/corridor_plan_yield','/collision_monitor_state']
        argv=['ros2','bag','record','-o',str(root/'rosbag'),'-s','mcap','--storage-preset-profile','zstd_fast','--use-sim-time','--disable-keyboard-controls','--max-cache-size','67108864','--qos-profile-overrides-path',str(qos),'--topics',*topics]
        report['rosbag_command']=argv;bag_log=(root/'rosbag.log').open('w');bag=subprocess.Popen(argv,stdout=bag_log,stderr=subprocess.STDOUT);tick(3)
        if bag.poll() is not None:raise RuntimeError('ROS bag recorder exited before motion')
        save()
        for target in scene['checkpoints']:
            phase=target['name'];record={'target':target,'attempts':[],'success':False};report['checkpoints'].append(record)
            for attempt in [1,2]:
                result=run_goal(target,attempt);record['attempts'].append(result)
                if result['status']==4 and result['error_code']==0:record['success']=True;break
                tick(2)
            record['actual_world']=settled();record['estimated_map']=estimate();record['error_world']=error_against(record['actual_world'],target);record['error_map']=error_against(record['estimated_map'],target)
            event('checkpoint_measured',record=record);save();print('CHECKPOINT',phase,'xy_cm',record['error_world']['distance_xy_cm'],'yaw_deg',record['error_world']['delta_angle_deg']['yaw'],'success',record['success'],flush=True)
            if not record['success']:raise RuntimeError('Checkpoint failed twice: '+phase)
            if phase in args.accuracy_checkpoint:
                delta=record['error_world']['delta_position_cm']
                passed=all(math.isfinite(delta[a]) and abs(delta[a])<args.max_axis_error_cm for a in ['x','y'])
                record['axis_accuracy']={'limit_cm':args.max_axis_error_cm,'strict_less_than':True,'passed':passed}
                event('axis_accuracy_checked',checkpoint=phase,delta_cm=delta,passed=passed);save()
                if not passed:raise RuntimeError('Physical XY axis error exceeds acceptance: '+phase)
        report['home_actual_world']=report['checkpoints'][-1]['actual_world'];report['home_error_against_target']=report['checkpoints'][-1]['error_world'];report['return_error_against_start']=error_against(report['home_actual_world'],report['start_actual_world']);report['status']='COMPLETED'
    except BaseException as exc:
        report.update(status='CHANGES_REQUIRED',error=str(exc),failed_phase=phase)
        if active:
            try:wait(active.cancel_goal_async(),5)
            except Exception:pass
            active=None
        if not isinstance(exc,KeyboardInterrupt) and report.get('start_actual_world') and phase!='P10_Home':
            try:
                phase='fallback_home';result=run_goal(scene['home'],1);report['fallback_home']={'action':result,'actual_world':settled()};report['fallback_home']['error_world']=error_against(report['fallback_home']['actual_world'],scene['home'])
            except Exception as home_exc:report['fallback_home_error']=str(home_exc)
        print('EXPERIMENT_INCOMPLETE',str(exc),flush=True)
    finally:
        if bag and bag.poll() is None:
            bag.send_signal(signal.SIGINT)
            try:bag.wait(timeout=15)
            except subprocess.TimeoutExpired:bag.terminate();bag.wait(timeout=5)
        if bag_log:bag_log.close()
        gz.unsubscribe(topic)
        with lock:pose_file.flush();pose_file.close()
        event_file.close();controls.close()
        trace=[json.loads(line) for line in (root/'trajectory.jsonl').read_text().splitlines()]
        report['summary']=summarize(report,trace,scene)
        metadata=root/'rosbag'/'metadata.yaml'
        if metadata.exists():
            import yaml
            report['rosbag_metadata']=yaml.safe_load(metadata.read_text())
        save()
        fields=['checkpoint','success','target_x_cm','target_y_cm','target_z_cm','target_yaw_deg','actual_x_cm','actual_y_cm','actual_z_cm','actual_yaw_deg','dx_cm','dy_cm','dz_cm','distance_xy_cm','yaw_error_deg','map_distance_xy_cm','recoveries','attempts']
        with (root/'checkpoint_errors.csv').open('w',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=fields);writer.writeheader()
            for q in report['checkpoints']:
                if 'error_world' not in q:continue
                t=q['target'];v=q['actual_world'];e=q['error_world'];d=e['delta_position_cm']
                writer.writerow({'checkpoint':t['name'],'success':q['success'],**{'target_'+a+'_cm':100*t[a] for a in ['x','y','z']},'target_yaw_deg':math.degrees(t['yaw'])%360,
                    **{'actual_'+a+'_cm':100*v[a] for a in ['x','y','z']},'actual_yaw_deg':math.degrees(v['yaw'])%360,'dx_cm':d['x'],'dy_cm':d['y'],'dz_cm':d['z'],'distance_xy_cm':e['distance_xy_cm'],'yaw_error_deg':e['delta_angle_deg']['yaw'],
                    'map_distance_xy_cm':q['error_map']['distance_xy_cm'],'recoveries':sum(a['recoveries'] for a in q['attempts']),'attempts':len(q['attempts'])})
        print('FINAL_STATUS',report['status'],json.dumps(report['summary'],ensure_ascii=False),flush=True)
        node.destroy_node();rclpy.shutdown()


if __name__=='__main__':main()
