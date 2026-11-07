#!/usr/bin/env python3
"""Resume the recorded balcony experiment with Nav2 online replanning.

Preserves the first attempt and its independent measurements. No direct Twist,
TF or odometry publication. World pose is read only for the final error audit.
"""
import argparse
import json
import math
from pathlib import Path
import threading
import time
from test_balcony_home_route import HOME, corridor_graph, shortest_route, error_against


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run',action='store_true');parser.add_argument('--input',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    if not args.run:parser.error('--run is required')
    report=json.loads(args.input.read_text())
    report['initial_return_attempt']={k:report[k] for k in ['status','error','failed_phase'] if k in report}
    report['obstacle_event']='Người dùng xác nhận đã đặt vật cản lớn gây dừng, sau đó đã xóa vật cản.'
    for k in ['error','failed_phase']:report.pop(k,None)
    report['status']='RESUMING'
    import rclpy
    from rclpy.action import ActionClient
    from rclpy.parameter import Parameter
    from nav2_msgs.action import ComputePathToPose,NavigateToPose
    from geometry_msgs.msg import PoseStamped
    from nav_msgs.msg import Path as RosPath
    from tf2_ros import Buffer,TransformListener
    from gz.transport13 import Node as GzNode
    from gz.msgs10.pose_v_pb2 import Pose_V
    rclpy.init();n=rclpy.create_node('resume_balcony_home',parameter_overrides=[Parameter('use_sim_time',value=True)])
    tf=Buffer();listener=TransformListener(tf,n);g=GzNode();state={};trace=[];plans=[];lock=threading.Lock();last=[-1.];active=None
    def on_pose(m):
        for p in m.pose:
            if p.name!='adam_robot':continue
            q=p.orientation;v={'x':p.position.x,'y':p.position.y,'z':p.position.z,
              'roll':math.atan2(2*(q.w*q.x+q.y*q.z),1-2*(q.x*q.x+q.y*q.y)),
              'pitch':math.asin(max(-1.,min(1.,2*(q.w*q.y-q.z*q.x)))),
              'yaw':math.atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z)),
              'received':time.monotonic()}
            stamp=m.header.stamp.sec+m.header.stamp.nsec*1e-9
            with lock:
                state.update(v)
                if stamp-last[0]>=.1:last[0]=stamp;trace.append({'sim_seconds':stamp,'phase':'return_home_online_replan',**{k:v[k] for k in HOME}})
    topic='/world/iuh_x03_world/dynamic_pose/info';g.subscribe(Pose_V,topic,on_pose)
    def path_data(p):
        points=[[x.pose.position.x,x.pose.position.y] for x in p.poses]
        return {'points_map':points,'length_m':sum(math.dist(a,b) for a,b in zip(points,points[1:]))}
    def on_plan(p):
        if p.poses:
            d=path_data(p);plans.append({'sim_seconds':n.get_clock().now().nanoseconds*1e-9,'length_m':d['length_m'],
                'min_x':min(x[0] for x in d['points_map']),'max_x':max(x[0] for x in d['points_map'])})
    n.create_subscription(RosPath,'/plan',on_plan,10)
    planner=ActionClient(n,ComputePathToPose,'/compute_path_to_pose');nav=ActionClient(n,NavigateToPose,'/navigate_to_pose')
    def tick(t):
        end=time.monotonic()+t
        while time.monotonic()<end:rclpy.spin_once(n,timeout_sec=.05)
    def snapshot():
        with lock:v=dict(state)
        if not v or time.monotonic()-v.pop('received')>1.:raise RuntimeError('Physical pose absent or stale')
        return v
    def wait(future,t):
        end=time.monotonic()+t
        while not future.done() and time.monotonic()<end:rclpy.spin_once(n,timeout_sec=.05)
        if not future.done():raise TimeoutError('ROS response timeout')
        return future.result()
    def run(client,goal,t):
        nonlocal active
        active=wait(client.send_goal_async(goal),10)
        if not active.accepted:raise RuntimeError('Action rejected')
        future=active.get_result_async();end=time.monotonic()+t;next_log=0.
        while not future.done():
            rclpy.spin_once(n,timeout_sec=.05)
            if time.monotonic()>end:raise TimeoutError('Action timeout')
            p=snapshot()
            if time.monotonic()>next_log:print('return_home_replan world_xy=',[round(p['x'],3),round(p['y'],3)],flush=True);next_log=time.monotonic()+15
        result=future.result();active=None
        if result.status!=4 or result.result.error_code:raise RuntimeError('Nav2 failed: '+str(result.status)+' / '+str(result.result.error_code))
        return result.result
    def save():args.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    try:
        deadline=time.monotonic()+30
        while time.monotonic()<deadline:
            tick(.2)
            if state and planner.server_is_ready() and nav.server_is_ready() and tf.can_transform('map','base_footprint',rclpy.time.Time()):break
        else:raise RuntimeError('Navigation not ready')
        if [p.node_name for p in n.get_publishers_info_by_topic('/cmd_vel')]!=['collision_monitor']:raise RuntimeError('Unexpected cmd_vel publisher')
        report['resume_actual_world']=snapshot()
        t=tf.lookup_transform('map','base_footprint',rclpy.time.Time()).transform
        x,y=t.translation.x,t.translation.y
        if not (8.<x<13. and -14.5<y<11.5):raise RuntimeError('Expected a stopped robot on the East branch')
        points,edges=corridor_graph();py=max(-14.,min(11.025,y));points['E_projection']=(11.035,py);points['S']=(x,y)
        del edges['NE']['SE'];del edges['SE']['NE']
        edges['E_projection']={'NE':11.025-py,'SE':py+14.,'S':math.dist(points['S'],points['E_projection'])}
        edges['NE']['E_projection']=11.025-py;edges['SE']['E_projection']=py+14.
        edges['S']={'E_projection':math.dist(points['S'],points['E_projection'])}
        distance,route=shortest_route(edges,'S','H')
        report['resume_dijkstra']={'start_estimate_map':[x,y],'centerline_remaining_m':distance,'route':route}
        target=PoseStamped();target.header.frame_id='map';target.header.stamp=n.get_clock().now().to_msg()
        target.pose.position.x=HOME['x'];target.pose.position.y=HOME['y'];target.pose.orientation.z=1.;target.pose.orientation.w=0.
        request=ComputePathToPose.Goal();request.goal=target;request.planner_id='GridBased';request.use_start=False
        result=run(planner,request,45);report['resume_nav2_path']=path_data(result.path)
        print('REPLAN',report['resume_dijkstra'],'Nav2 remaining',report['resume_nav2_path']['length_m'],flush=True);save()
        goal=NavigateToPose.Goal();goal.pose=target
        run(nav,goal,600)
        # Measure only after physical position and heading remain stationary.
        previous=snapshot();stable=time.monotonic();end=time.monotonic()+15
        while time.monotonic()<end:
            tick(.2);current=snapshot()
            if math.dist([current[k] for k in ['x','y','z']],[previous[k] for k in ['x','y','z']])>.0002 or abs(math.remainder(current['yaw']-previous['yaw'],2*math.pi))>.001:stable=time.monotonic()
            if time.monotonic()-stable>1.5:break
            previous=current
        else:raise RuntimeError('Robot did not settle')
        report['home_actual_world']=snapshot()
        report['home_error_against_target']=error_against(report['home_actual_world'],HOME)
        report['return_error_against_start']=error_against(report['home_actual_world'],report['start_actual_world'])
        report['status']='COMPLETED_WITH_REPLAN'
        report['last_phase']='home_reached_after_online_replan'
        print('HOME_ERROR',report['home_error_against_target'],flush=True)
    except BaseException as exc:
        if active:
            try:wait(active.cancel_goal_async(),5)
            except Exception:pass
        report.update(status='CHANGES_REQUIRED',resume_error=str(exc));raise
    finally:
        report['online_plans']=plans
        args.output.with_name(args.output.stem+'_trajectory.json').write_text(json.dumps(trace,indent=2)+'\n')
        save();g.unsubscribe(topic);n.destroy_node();rclpy.shutdown()


if __name__=='__main__':main()
