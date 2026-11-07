#!/usr/bin/env python3
"""Restore initial simulation Home yaw through Nav2 Spin; verify Gazebo pose.

No direct velocity, TF, odometry or robot-pose publication. Home=(8,10.5,pi).
"""
import argparse
import json
import math
from pathlib import Path
import time


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run',action='store_true');parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    if not args.run:parser.error('--run required for simulation action')
    import rclpy
    from rclpy.action import ActionClient
    from nav2_msgs.action import Spin
    from gz.transport13 import Node
    from gz.msgs10.pose_v_pb2 import Pose_V
    rclpy.init();node=rclpy.create_node('restore_survey_home_heading');gz=Node();state={};active=None
    topic='/world/iuh_x03_world/dynamic_pose/info'
    def callback(msg):
        for p in msg.pose:
            if p.name=='adam_robot':
                q=p.orientation;state.update(x=p.position.x,y=p.position.y,
                    yaw=math.atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z)),received=time.monotonic())
    gz.subscribe(Pose_V,topic,callback);client=ActionClient(node,Spin,'/spin')
    def wait(future,seconds):
        end=time.monotonic()+seconds
        while not future.done() and time.monotonic()<end:rclpy.spin_once(node,timeout_sec=.05)
        if not future.done():raise TimeoutError('Nav2 Spin timeout')
        return future.result()
    def tick(seconds):
        end=time.monotonic()+seconds
        while time.monotonic()<end:rclpy.spin_once(node,timeout_sec=.05)
    result={}
    try:
        end=time.monotonic()+15
        while time.monotonic()<end:
            tick(.1)
            if state and client.server_is_ready():break
        if not state or not client.server_is_ready():raise RuntimeError('Gazebo pose or Nav2 Spin unavailable')
        if math.hypot(state['x']-8,state['y']-10.5)>.2:raise RuntimeError('Robot is not within Home position tolerance')
        result['before']={k:state[k] for k in ['x','y','yaw']}
        for attempt in range(5):
            if time.monotonic()-state['received']>1.:raise RuntimeError('Stale physical pose')
            error=math.remainder(math.pi-state['yaw'],2*math.pi)
            if abs(error)<math.radians(2):break
            goal=Spin.Goal();goal.target_yaw=error;goal.time_allowance.sec=30
            active=wait(client.send_goal_async(goal),10)
            if not active.accepted:raise RuntimeError('Nav2 rejected Home heading goal')
            reply=wait(active.get_result_async(),60);active=None
            if reply.status!=4:raise RuntimeError('Nav2 Spin failed: '+str(reply.status))
            tick(.5)
        error=abs(math.remainder(math.pi-state['yaw'],2*math.pi))
        position=math.hypot(state['x']-8,state['y']-10.5)
        result.update(after={k:state[k] for k in ['x','y','yaw']},position_error_m=position,
                      yaw_error_deg=math.degrees(error),target_world_yaw=math.pi)
        if error>math.radians(2) or position>.2:raise RuntimeError('Final Home position/yaw tolerance not met')
        result['status']='PASS'
    except BaseException as exc:
        if active:
            try:wait(active.cancel_goal_async(),5)
            except Exception:pass
        result.update(status='CHANGES_REQUIRED',error=str(exc));raise
    finally:
        args.output.parent.mkdir(parents=True,exist_ok=True);args.output.write_text(json.dumps(result,indent=2)+'\n')
        print(json.dumps(result,indent=2),flush=True)
        gz.unsubscribe(topic);node.destroy_node();rclpy.shutdown()


if __name__=='__main__':main()
