#!/usr/bin/env python3
"""Simulation acceptance route for wall/wall and wall/railing centering.

Sends only Nav2 goals; measures Gazebo pose without changing robot/TF/odom.
"""
import argparse
import json
import math
from pathlib import Path
import time


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--run',action='store_true')
    parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    if not args.run:parser.error('--run required to send simulation goals')
    import rclpy
    from rclpy.action import ActionClient
    from rclpy.parameter import Parameter
    from nav2_msgs.action import NavigateToPose
    from std_msgs.msg import Float64MultiArray
    from gz.transport13 import Node
    from gz.msgs10.pose_v_pb2 import Pose_V
    from tf2_ros import Buffer,TransformListener
    from lifecycle_msgs.srv import GetState
    import numpy as np
    rclpy.init();node=rclpy.create_node('corridor_control_acceptance',parameter_overrides=[Parameter('use_sim_time',value=True)])
    buffer=Buffer();listener=TransformListener(buffer,node);gz=Node();state={};active=None;diagnostics=[0];latest_diag={}
    topic='/world/iuh_x03_world/dynamic_pose/info'
    def callback(msg):
        for p in msg.pose:
            if p.name=='adam_robot':
                q=p.orientation;state.update(x=p.position.x,y=p.position.y,
                    yaw=math.atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z)))
    gz.subscribe(Pose_V,topic,callback)
    def on_diagnostic(msg):
        diagnostics[0]+=1;latest_diag.update(data=list(msg.data),received=time.monotonic())
    node.create_subscription(Float64MultiArray,'/corridor_centering',on_diagnostic,10)
    nav=ActionClient(node,NavigateToPose,'/navigate_to_pose');report={'status':'RUNNING','goals':[],'segments':{}}
    args.output.parent.mkdir(parents=True,exist_ok=True)
    def save():args.output.write_text(json.dumps(report,indent=2)+'\n')
    def tick(seconds):
        end=time.monotonic()+seconds
        while time.monotonic()<end:rclpy.spin_once(node,timeout_sec=.05)
    def wait(future,timeout):
        end=time.monotonic()+timeout
        while not future.done() and time.monotonic()<end:rclpy.spin_once(node,timeout_sec=.05)
        if not future.done():raise TimeoutError('ROS response timed out')
        return future.result()
    def goal(x,y,yaw,measure=None):
        nonlocal active
        t=buffer.lookup_transform('map','base_footprint',rclpy.time.Time()).transform;q=t.rotation
        map_yaw=math.atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z));theta=map_yaw-state['yaw']
        dx=x-state['x'];dy=y-state['y'];mx=t.translation.x+math.cos(theta)*dx-math.sin(theta)*dy;my=t.translation.y+math.sin(theta)*dx+math.cos(theta)*dy
        request=NavigateToPose.Goal();request.pose.header.frame_id='map';request.pose.header.stamp=node.get_clock().now().to_msg()
        request.pose.pose.position.x=mx;request.pose.pose.position.y=my
        request.pose.pose.orientation.z=math.sin((yaw+theta)/2);request.pose.pose.orientation.w=math.cos((yaw+theta)/2)
        active=wait(nav.send_goal_async(request),10)
        if not active.accepted:raise RuntimeError('Nav2 rejected acceptance goal')
        future=active.get_result_async();started=time.monotonic();start_sim=node.get_clock().now().nanoseconds
        samples=[];trace=[];last_sim=-1.;diag_before=diagnostics[0]
        print('Target',x,y,yaw,'measurement',measure,flush=True)
        while not future.done():
            rclpy.spin_once(node,timeout_sec=.05);now_sim=node.get_clock().now().nanoseconds
            if time.monotonic()-started>600 or (now_sim-start_sim)*1e-9>220:
                raise TimeoutError('Acceptance goal timeout')
            if measure and (now_sim-last_sim)>100000000:
                last_sim=now_sim
                horizontal=abs(math.cos(yaw))>.7
                remaining=abs((x-state['x']) if horizontal else (y-state['y']))
                # Exclude merging into the centerline and goal-position deceleration.
                if 1.0<remaining<4.5:
                    lateral=abs((state['y']-y) if horizontal else (state['x']-x))
                    angle=abs(math.remainder(state['yaw']-yaw,2*math.pi))
                    samples.append([lateral,math.degrees(angle)])
                    trace.append({'world_pose':dict(state),'lateral_m':lateral,'yaw_deg':math.degrees(angle),
                        'diagnostic':dict(latest_diag),'wall_time':time.monotonic()})
        result=future.result();active=None
        report['goals'].append({'world_target':[x,y,yaw],'status':result.status,'world_end':dict(state)})
        if result.status!=4:raise RuntimeError('Acceptance Nav2 goal failed: '+str(result.status))
        if measure:
            if len(samples)<10:raise RuntimeError('Not enough straight segment samples')
            values=np.array(samples)
            report['segments'][measure]={'samples':len(samples),'lateral_p95_m':float(np.percentile(values[:,0],95)),
                'lateral_max_m':float(values[:,0].max()),'yaw_p95_deg':float(np.percentile(values[:,1],95)),
                'yaw_max_deg':float(values[:,1].max()),'centering_commands':diagnostics[0]-diag_before}
            args.output.with_name(args.output.stem+'_'+measure+'_samples.json').write_text(json.dumps(trace,indent=2)+'\n')
            print(measure,report['segments'][measure],flush=True)
        save();tick(.5)
    try:
        deadline=time.monotonic()+60
        states={name:node.create_client(GetState,'/'+name+'/get_state')
                for name in ['controller_server','planner_server','bt_navigator','collision_monitor']}
        while time.monotonic()<deadline:
            tick(.2)
            if state and nav.server_is_ready() and all(c.service_is_ready() for c in states.values()):
                ready=all(wait(c.call_async(GetState.Request()),5).current_state.id==3 for c in states.values())
                if ready and buffer.can_transform('map','base_footprint',rclpy.time.Time()) and node.get_clock().now().nanoseconds>0:break
        else:raise RuntimeError('Controller not active')
        for x,y,yaw,label in [
            (7.,11.025,math.pi,None),(1.,11.025,math.pi,'north_wall_wall'),
            (-11.035,11.025,math.pi,None),(-11.035,9.,-math.pi/2,None),
            (-11.035,3.,-math.pi/2,'west_wall_wall'),(-11.035,-14.,-math.pi/2,None),
            (-9.,-14.,0.,None),(-3.,-14.,0.,'south_wall_railing'),
            (11.035,-14.,0.,None),(11.035,11.025,math.pi/2,None),
            (8.,11.025,math.pi,None),(8.,10.5,math.pi,None)]:
            goal(x,y,yaw,label)
        for name,values in report['segments'].items():
            if values['lateral_p95_m']>.12 or values['yaw_p95_deg']>3.:
                raise RuntimeError('Centering tolerance not met: '+name)
            if values['centering_commands']<5:raise RuntimeError('Centering controller did not engage: '+name)
        report['status']='PASS'
    except BaseException as exc:
        if active:
            try:wait(active.cancel_goal_async(),5)
            except Exception:pass
        report.update(status='CHANGES_REQUIRED',error=str(exc));raise
    finally:
        save();gz.unsubscribe(topic);node.destroy_node();rclpy.shutdown()


if __name__=='__main__':main()
