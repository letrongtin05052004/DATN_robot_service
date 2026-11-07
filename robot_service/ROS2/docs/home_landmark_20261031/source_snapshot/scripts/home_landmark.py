#!/usr/bin/env python3
"""HOME ROBOT: static Gazebo wall landmark and map-frame RViz markers.

No robot commands, localization changes or TF publisher. Gazebo RPC runs in an
isolated process so synchronous discovery never blocks sensor/ROS callbacks.
"""
import json,math,os,subprocess,sys,threading,time
from pathlib import Path
NAME='adam_home_robot_landmark'

def worker():
    import yaml
    from gz.transport13 import Node
    from gz.msgs10.empty_pb2 import Empty
    from gz.msgs10.scene_pb2 import Scene
    from gz.msgs10.entity_factory_pb2 import EntityFactory
    from gz.msgs10.boolean_pb2 import Boolean
    from ament_index_python.packages import get_package_share_directory
    pkg=Path(get_package_share_directory('adam_bringup'));registry=yaml.safe_load((pkg/'config/iuh_x03_waypoints.yaml').read_text());home=registry['waypoints']['home']['pose']
    sdf=(pkg/'models/home_robot/model.sdf').read_text()
    import xml.etree.ElementTree as ET
    p=list(map(float,ET.fromstring(sdf).findtext('model/pose').split()))
    if math.dist(p[:2],home[:2])>1e-6:raise RuntimeError('Landmark asset differs from current Home registry')
    gz=Node();time.sleep(1)
    for line in sys.stdin:
        try:
            if json.loads(line).get('op')!='ensure':raise ValueError('Unsupported operation')
            ok,scene=gz.request('/world/'+registry['world_id']+'/scene/info',Empty(),Empty,Scene,4000)
            if not ok:raise RuntimeError('Gazebo scene chưa sẵn sàng')
            found=next((m for m in scene.model if m.name==NAME),None)
            if found:
                if math.dist([found.pose.position.x,found.pose.position.y],home[:2])>.001:raise RuntimeError('Existing Home landmark has wrong pose; refusing replacement')
                result='present'
            else:
                ok,reply=gz.request('/world/'+registry['world_id']+'/create',EntityFactory(sdf=sdf,allow_renaming=False),EntityFactory,Boolean,4000)
                if not ok or not reply.data:raise RuntimeError('Gazebo refused Home landmark')
                result='created'
            print(json.dumps({'ok':True,'gazebo':result}),flush=True)
        except Exception as e:print(json.dumps({'ok':False,'error':str(e)}),flush=True)


def main():
    import rclpy,yaml
    from rclpy.parameter import Parameter
    from rclpy.clock import Clock,ClockType
    from rclpy.qos import QoSProfile,DurabilityPolicy,ReliabilityPolicy
    from visualization_msgs.msg import Marker,MarkerArray
    from std_msgs.msg import String
    from ament_index_python.packages import get_package_share_directory
    rclpy.init();node=rclpy.create_node('adam_home_landmark',parameter_overrides=[Parameter('use_sim_time',value=True)])
    pkg=Path(get_package_share_directory('adam_bringup'));registry=yaml.safe_load((pkg/'config/iuh_x03_waypoints.yaml').read_text());x,y,yaw=registry['waypoints']['home']['pose']
    qos=QoSProfile(depth=1,durability=DurabilityPolicy.TRANSIENT_LOCAL,reliability=ReliabilityPolicy.RELIABLE)
    pub=node.create_publisher(MarkerArray,'/adam/home_marker',qos);diag=node.create_publisher(String,'/adam/home_landmark/state',qos)
    state={'home_map_xyz_m':[x,y,0.],'home_yaw_deg':math.degrees(yaw),'label':'HOME ROBOT','gazebo':'waiting'};stop=threading.Event()
    def ensure():
        if not os.environ.get('GZ_PARTITION'):
            state.update(gazebo='error',error='Explicit GZ_PARTITION required to annotate Gazebo');return
        # A bounded one-shot RPC avoids stale discovery state in a long-lived
        # Python transport worker after an initial server discovery timeout.
        while not stop.is_set():
            try:
                result=subprocess.run([sys.executable,str(Path(__file__).resolve()),'--gazebo-worker'],
                    input='{"op":"ensure"}\n',capture_output=True,text=True,timeout=12)
                if result.returncode:raise RuntimeError(result.stderr[-500:])
                response=json.loads(result.stdout.strip().splitlines()[-1])
                state.update(gazebo=response.get('gazebo','waiting'),error=response.get('error',''))
            except Exception as e:state.update(gazebo='error',error=str(e))
            stop.wait(15.)
    thread=threading.Thread(target=ensure,daemon=True);thread.start()
    def publish():
        def marker(i,kind,pos,scale,color):
            m=Marker();m.header.frame_id=registry['frame_id'];m.ns='home_robot';m.id=i;m.type=kind;m.action=Marker.ADD;m.pose.position.x=float(pos[0]);m.pose.position.y=float(pos[1]);m.pose.position.z=float(pos[2]);m.pose.orientation.w=1.
            m.scale.x,m.scale.y,m.scale.z=map(float,scale);m.color.r,m.color.g,m.color.b,m.color.a=map(float,color);return m
        ring=marker(0,Marker.CYLINDER,(x,y,.012),(.90,.90,.012),(.05,.95,.60,.28))
        wall=marker(1,Marker.CUBE,(x,y-.695,.85),(1.20,.04,1.70),(.025,.25,.27,.95))
        arrow=marker(2,Marker.ARROW,(x,y,.04),(.65,.08,.13),(.05,1.,.6,1.));arrow.pose.orientation.z=math.sin(yaw/2);arrow.pose.orientation.w=math.cos(yaw/2)
        label=marker(3,Marker.TEXT_VIEW_FACING,(x,y,1.85),(0,0,.25),(1,1,1,1));label.text='HOME ROBOT'
        pub.publish(MarkerArray(markers=[ring,wall,arrow,label]));diag.publish(String(data=json.dumps(state.copy())))
    node.create_timer(1.,publish,clock=Clock(clock_type=ClockType.STEADY_TIME));publish()
    try:rclpy.spin(node)
    except (KeyboardInterrupt,rclpy.executors.ExternalShutdownException):pass
    finally:stop.set();thread.join(timeout=10);node.destroy_node();rclpy.try_shutdown()

if __name__=='__main__':
    if '--gazebo-worker' in sys.argv:worker()
    else:main()
