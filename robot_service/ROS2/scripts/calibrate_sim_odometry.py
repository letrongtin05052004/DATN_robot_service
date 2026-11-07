#!/usr/bin/env python3
"""Simulation-only wheel odometry audit/calibration using Gazebo as reference.

Moves through Nav2 actions only. Gazebo pose is read to verify the physical
return and calibration measurements; it is never published as replacement odom.
"""
import argparse
import json
import math
from pathlib import Path
import time


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run',action='store_true');p.add_argument('--output',type=Path,required=True)
    p.add_argument('--navigation-frame',default='map',choices=['map','odom'])
    p.add_argument('--home-only',action='store_true',help='Verify nearby physical Home; no calibration motion')
    args=p.parse_args()
    if not args.run:p.error('--run required for simulation Nav2 actions')
    import rclpy
    from rclpy.action import ActionClient
    from rclpy.parameter import Parameter
    from nav2_msgs.action import NavigateToPose,Spin
    from nav_msgs.msg import Odometry
    from tf2_ros import Buffer,TransformListener
    from gz.transport13 import Node as GzNode
    from gz.msgs10.pose_v_pb2 import Pose_V
    rclpy.init();n=rclpy.create_node('iuh_sim_odom_calibration',parameter_overrides=[Parameter('use_sim_time',value=True)])
    tf=Buffer();listener=TransformListener(tf,n);gz=GzNode();state={};totals={'gt_distance':0.,'wheel_distance':0.,'gt_yaw':0.,'wheel_yaw':0.}
    previous={};active=None;report={}
    def accumulate(key,pose):
        if key in previous:
            old=previous[key];totals[key+'_distance']+=math.dist(old[:2],pose[:2]);totals[key+'_yaw']+=math.remainder(pose[2]-old[2],2*math.pi)
        previous[key]=pose;state[key]=pose
    def gt_callback(msg):
        for pose in msg.pose:
            if pose.name=='adam_robot':
                q=pose.orientation;yaw=math.atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z))
                accumulate('gt',[pose.position.x,pose.position.y,yaw])
    def odom_callback(msg):
        pose=msg.pose.pose;q=pose.orientation
        accumulate('wheel',[pose.position.x,pose.position.y,math.atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z))])
    topic='/world/iuh_x03_world/dynamic_pose/info';gz.subscribe(Pose_V,topic,gt_callback)
    n.create_subscription(Odometry,'/odom',odom_callback,10)
    nav=ActionClient(n,NavigateToPose,'/navigate_to_pose');spin=ActionClient(n,Spin,'/spin')
    def tick(seconds):
        end=time.monotonic()+seconds
        while time.monotonic()<end:rclpy.spin_once(n,timeout_sec=.05)
    def wait(future,timeout):
        end=time.monotonic()+timeout
        while not future.done() and time.monotonic()<end:rclpy.spin_once(n,timeout_sec=.05)
        if not future.done():raise TimeoutError('Nav2 action response timeout')
        return future.result()
    def save():
        args.output.parent.mkdir(parents=True,exist_ok=True);args.output.write_text(json.dumps(report,indent=2)+'\n')
    def go_world(x,y,tolerance=.15):
        nonlocal active
        for attempt in range(6):
            tick(.5);wx,wy,world_yaw=state['gt'];distance=math.hypot(x-wx,y-wy)
            if distance<=tolerance:return
            t=tf.lookup_transform(args.navigation_frame,'base_footprint',rclpy.time.Time()).transform
            q=t.rotation;map_yaw=math.atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z));theta=map_yaw-world_yaw
            # Compensate the existing 0.25 m travel-goal acceptance, then verify
            # actual physical arrival rather than equating action success/home.
            dx,dy=(x-wx)*(1+.18/distance),(y-wy)*(1+.18/distance)
            mx=t.translation.x+math.cos(theta)*dx-math.sin(theta)*dy
            my=t.translation.y+math.sin(theta)*dx+math.cos(theta)*dy
            request=NavigateToPose.Goal();request.pose.header.frame_id=args.navigation_frame;request.pose.header.stamp=n.get_clock().now().to_msg()
            request.pose.pose.position.x=mx;request.pose.pose.position.y=my;request.pose.pose.orientation.w=1.
            active=wait(nav.send_goal_async(request),10)
            if not active.accepted:raise RuntimeError('Nav2 rejected physical return goal')
            result=active.get_result_async();deadline=time.monotonic()+100
            print('world target',x,y,'map target',round(mx,3),round(my,3),'attempt',attempt+1,flush=True)
            while not result.done() and time.monotonic()<deadline:
                rclpy.spin_once(n,timeout_sec=.05)
                if math.dist(state['gt'][:2],[x,y])<=tolerance:
                    wait(active.cancel_goal_async(),5);wait(result,5);active=None;tick(.5);return
            if not result.done():wait(active.cancel_goal_async(),5)
            active=None;tick(1)
        raise RuntimeError('Could not verify arrival at physical world target '+str((x,y)))
    def turn(angle):
        nonlocal active
        request=Spin.Goal();request.target_yaw=angle;request.time_allowance.sec=60
        active=wait(spin.send_goal_async(request),10)
        if not active.accepted:raise RuntimeError('Nav2 rejected calibration spin')
        reply=wait(active.get_result_async(),90);active=None;tick(1)
        if reply.status!=4:raise RuntimeError('Calibration spin did not succeed')
    try:
        end=time.monotonic()+15
        while time.monotonic()<end:
            tick(.2)
            if 'gt' in state and 'wheel' in state and nav.server_is_ready() and spin.server_is_ready():break
        else:raise RuntimeError('Simulation pose/odom/actions not ready')
        end=time.monotonic()+20
        while time.monotonic()<end:
            tick(.2);publishers=[p.node_name for p in n.get_publishers_info_by_topic('/cmd_vel')]
            if publishers and all(name=='collision_monitor' for name in publishers):break
        else:raise RuntimeError('Unexpected final velocity publishers: '+str(publishers))
        report['phase']='returning';save()
        if args.home_only:
            if math.dist(state['gt'][:2],[8,10.5])>2.:
                raise RuntimeError('Home-only correction is limited to within 2 m of physical Home')
            go_world(8.,10.5)
            report.update(phase='complete',home_world=state['gt'].copy(),home_error_m=math.dist(state['gt'][:2],[8,10.5]))
            save();print(json.dumps(report,indent=2),flush=True);return
        # Finish the east corridor, turn LEFT along north corridor, then return
        # to the measured simulation start. No teleport or pose commands.
        for target in [(11.035,11.025),(9.5,11.025),(8.,10.5)]:go_world(*target)
        report.update(phase='at_physical_home',home_world=state['gt'].copy(),home_error_m=math.dist(state['gt'][:2],[8,10.5]));save()
        print('Physical home verified',report['home_error_m'],flush=True)
        for _ in range(3):
            error=math.remainder(math.pi-state['gt'][2],2*math.pi)
            if abs(error)<.04:break
            turn(error)
        before=totals.copy();turn(2*math.pi);after=totals.copy()
        gt_angle=after['gt_yaw']-before['gt_yaw'];wheel_angle=after['wheel_yaw']-before['wheel_yaw']
        if gt_angle<5 or wheel_angle<5:raise RuntimeError('Incomplete calibration rotation')
        report['rotation']={'world_rad':gt_angle,'wheel_rad':wheel_angle,
                            'effective_wheel_separation':.4*wheel_angle/gt_angle}
        before=totals.copy();go_world(5.,10.5);after=totals.copy()
        gd=after['gt_distance']-before['gt_distance'];wd=after['wheel_distance']-before['wheel_distance']
        report['translation']={'world_path_m':gd,'wheel_path_m':wd,'effective_wheel_radius':.05*gd/wd}
        go_world(8.,10.5)
        report.update(phase='complete',final_world_pose=state['gt'].copy(),final_home_error_m=math.dist(state['gt'][:2],[8,10.5]));save()
        print(json.dumps(report,indent=2),flush=True)
    except BaseException as e:
        if active is not None:
            try:wait(active.cancel_goal_async(),5)
            except Exception:pass
        report.update(phase='failed',error=str(e));save();raise
    finally:
        gz.unsubscribe(topic);del gz;tick(.1);n.destroy_node();rclpy.shutdown()


if __name__=='__main__':main()
