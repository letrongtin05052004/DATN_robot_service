"""Harmonic collision proxies: validated routes and isolated Gazebo RPC worker.

Only the obstacle is scripted. Robot navigation never uses its ground truth.
"""
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import time
import re
from random_static_obstacles import geometry,rect_distance

ROOT=Path(__file__).resolve().parents[1]
WORLD='iuh_x03_world'
CASES=('crossing','opposing','balcony','following')


def scenario(case,loop=False,person=False,stop=False,remove_after_s=None):
    if case not in CASES:raise ValueError('Unknown dynamic scenario')
    if loop and case!='crossing':raise ValueError('Only crossing has a verified closed demo route')
    if stop and case not in ('opposing','following'):raise ValueError('Only opposing and following support stop')
    if case=='crossing':
        keys=[(0,5.75,11.95),(4.7,5.75,10.10)]
        if loop:keys=[(0,5.75,11.95),(2,5.75,11.95),(6.7,5.75,10.10),(9.7,5.75,10.10),(14.4,5.75,11.95),(17.4,5.75,11.95)]
    elif case=='opposing':
        keys=[(0,3.2,11.025),(12.667,7.,11.025)]
        if stop:keys=[(0,3.2,11.025),(1.5,3.65,11.025)]
    elif case=='following':
        if stop:
            keys=[(0.0,5.0,11.025),(3.0,5.0,11.025),(10.143,2.5,11.025),(35.0,2.5,11.025)]
        else:
            # Stop 2 at x=+1.0 (user-approved 2026-11-04): after the overtake the robot needs >= 3 s of straight
            # cruise before the room turn (~x=-6.75); a stop at x=-1.0 left only ~2.25 m. 1.5 m at .35 m/s = 4.286 s.
            keys=[(0.0,5.0,11.025),(3.0,5.0,11.025),(10.143,2.5,11.025),(13.0,2.5,10.65),(18.0,2.5,10.65),(22.286,1.0,10.65),(35.0,1.0,10.65)]
    else:
        # Balcony (Case 4 - Option A, approved by Codex 2026-11-04): Person steps from railing (y=-14.4)
        # to corridor centerline (y=-14.0) at x=8.0, blocks from t=3.2->6.2s (robot yields in narrow 1.35m balcony),
        # then clears WEST along centerline to x=4.0 at 0.35 m/s (t=17.63s), well past goal x=6.9.
        keys=[(0.0,8.0,-14.4),(2.0,8.0,-14.4),(3.2,8.0,-14.0),(6.2,8.0,-14.0),(17.63,4.0,-14.0),(35.0,4.0,-14.0)]
    data={'case':case,'name':'adam_dynamic_'+case,'world':WORLD,'loop':loop,
          'radius_m':.22,'body_height_m':.90,'max_speed_mps':.45,
          'waypoints':[[t,x,y,0.] for t,x,y in keys]}
    if person:data.update(appearance='person',radius_m=.25,body_height_m=1.74)
    if stop and case=='opposing':data['stop_after_s']=1.5
    elif stop and case=='following':data['stop_after_s']=35.0
    if remove_after_s is not None:data['remove_after_s']=remove_after_s
    return validate(data)


def validate(data):
    boxes,_=geometry();route=data['waypoints']
    if len(route)<2 or route[0][0]!=0:raise ValueError('Invalid start')
    if data['loop'] and route[0][1:]!=route[-1][1:]:raise ValueError('Loop discontinuity')
    for key in ('stop_after_s','remove_after_s'):
        if key in data and (not isinstance(data[key],(int,float)) or not math.isfinite(data[key]) or data[key]<=0):raise ValueError('Invalid '+key)
    if 'stop_after_s' in data and route[-1][0]>data['stop_after_s']+1e-9:raise ValueError('Stop waypoint after stop time')
    for a,b in zip(route,route[1:]):
        if not all(math.isfinite(v) for v in a+b) or b[0]<=a[0]:raise ValueError('Invalid key')
        if math.dist(a[1:],b[1:])/(b[0]-a[0])>data['max_speed_mps']+1e-9:raise ValueError('Overspeed')
        for i in range(101):
            x=a[1]+(b[1]-a[1])*i/100;y=a[2]+(b[2]-a[2])*i/100;r=data['radius_m']
            q=[x-r,x+r,y-r,y+r]
            if min(rect_distance(q,wall) for wall in boxes.values())<.02:raise ValueError('Route intersects building')
            # Current static fixtures, source-of-truth manifests. Model names
            # remain unchanged; this only prevents proxy routes crossing them.
            for folder in ['20261031_seed31031','20261031_balcony_center','20261031_ptn_co_dien_tu_block']:
                path=ROOT/'outputs/manual_static_random'/folder/'scenario.json'
                if not path.exists():continue
                for ob in json.loads(path.read_text())['obstacles']:
                    sx,sy,_=ob['size'];p=[ob['x']-sx/2,ob['x']+sx/2,ob['y']-sy/2,ob['y']+sy/2]
                    if rect_distance(q,p)<.10:raise ValueError('Proxy route intersects static fixture '+ob['name'])
    return data


def model_sdf(data):
    from ament_index_python.packages import get_package_prefix
    lib=Path(get_package_prefix('adam_dynamic_obstacles'))/'lib/libadam_dynamic_motion_v3.so'
    if not lib.is_file():raise RuntimeError('Build adam_dynamic_obstacles first')
    name=data['name'];r=data['radius_m'];h=data['body_height_m'];p=data['waypoints'][0]
    if data.get('appearance')=='person':
        from pedestrian_model import human_links
        lib=lib.with_name('libadam_dynamic_person_v5.so')
        if not lib.is_file():raise RuntimeError('Build pedestrian plugin first')
        body,limbs=human_links()
        keys=''.join(f'<waypoint><time>{k[0]}</time><position>{k[1]} {k[2]} {k[3]}</position></waypoint>' for k in data['waypoints'])
        return f'''<sdf version="1.9"><model name="{name}"><static>true</static>
<pose>{p[1]} {p[2]} {p[3]} 0 0 -1.57079632679</pose><link name="body">
<collision name="body_collision"><pose>0 0 {h/2} 0 0 0</pose><geometry><cylinder><radius>{r}</radius><length>{h}</length></cylinder></geometry></collision>
{body}</link>{limbs}
<plugin filename="{lib}" name="adam_dynamic_obstacles::PersonV5"><pedestrian>true</pedestrian><max_speed>{data['max_speed_mps']}</max_speed><loop>{str(data['loop']).lower()}</loop>{keys}</plugin>
</model></sdf>'''
    keys=''.join(f'<waypoint><time>{k[0]}</time><position>{k[1]} {k[2]} {k[3]}</position></waypoint>' for k in data['waypoints'])
    return f'''<sdf version="1.9"><model name="{name}"><static>true</static>
<pose>{p[1]} {p[2]} {p[3]} 0 0 0</pose><link name="body">
<collision name="body_collision"><pose>0 0 {h/2} 0 0 0</pose><geometry><cylinder><radius>{r}</radius><length>{h}</length></cylinder></geometry></collision>
<visual name="blue_body"><pose>0 0 {h/2} 0 0 0</pose><geometry><cylinder><radius>{r}</radius><length>{h}</length></cylinder></geometry><material><ambient>.04 .45 .9 1</ambient><diffuse>.04 .45 .9 1</diffuse></material></visual>
<visual name="head"><pose>0 0 {h+.13} 0 0 0</pose><geometry><sphere><radius>.13</radius></sphere></geometry><material><ambient>.95 .8 .55 1</ambient><diffuse>.95 .8 .55 1</diffuse></material></visual>
</link>
<plugin filename="{lib}" name="adam_dynamic_obstacles::MotionV2"><max_speed>{data['max_speed_mps']}</max_speed><loop>{str(data['loop']).lower()}</loop>{keys}</plugin>
</model></sdf>'''


def check_spawn_clear(data):
    """Read fresh physics pose; never use scene/info's initial robot pose."""
    from gz.transport13 import Node
    from gz.msgs10.pose_v_pb2 import Pose_V
    poses=[];gz=Node();topic='/world/'+WORLD+'/dynamic_pose/info'
    def cb(msg):
        for p in msg.pose:
            if p.name=='adam_robot':poses.append((time.monotonic(),p.position.x,p.position.y))
    gz.subscribe(Pose_V,topic,cb)
    try:time.sleep(1.)
    finally:gz.unsubscribe(topic)
    if len(poses)<10 or time.monotonic()-poses[-1][0]>.5:raise RuntimeError('Fresh robot pose unavailable')
    recent=[p for p in poses if poses[-1][0]-p[0]<.7]
    if max(math.dist(p[1:],poses[-1][1:]) for p in recent)>.01:raise RuntimeError('Stop the robot before spawning a proxy')
    x,y=poses[-1][1:]
    if math.dist((x,y),data['waypoints'][0][1:3])<1.5:raise RuntimeError('Proxy start too near robot')
    for a,b in zip(data['waypoints'],data['waypoints'][1:]):
        for i in range(51):
            q=[a[j]+(b[j]-a[j])*i/50 for j in [1,2]]
            if math.dist((x,y),q)<.8:raise RuntimeError('Proxy route passes too near stationary robot')
    return {'robot_world_xy':[x,y]}


class TransportClient:
    """Native scene/mutation worker plus a separate warm motion RPC process."""
    def __init__(self):
        if not os.environ.get('GZ_PARTITION'):raise RuntimeError('Explicit GZ_PARTITION required')
        self.workers=[]
        try:
            for flag in ['--rpc-worker','--motion-worker']:
                process=subprocess.Popen([sys.executable,str(Path(__file__).resolve()),flag],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,bufsize=1,start_new_session=True)
                self.workers.append(process)
                if json.loads(process.stdout.readline())!={'ready':True}:raise RuntimeError('RPC worker unavailable')
            self.process,self.motion_process=self.workers
        except Exception:
            self.close();raise
    def call(self,op,**values):
        process=self.motion_process if op=='enable' else self.process
        process.stdin.write(json.dumps({'op':op,**values})+'\n');process.stdin.flush()
        line=process.stdout.readline()
        if not line:raise RuntimeError('Gazebo RPC worker stopped')
        reply=json.loads(line)
        if not reply.get('ok'):raise RuntimeError(reply.get('error','RPC failed'))
        return reply.get('result')
    def close(self):
        for process in self.workers:
            if process.stdin and not process.stdin.closed:process.stdin.close()
        for process in self.workers:
            try:process.wait(timeout=4)
            except subprocess.TimeoutExpired:process.terminate();process.wait(timeout=3)


def motion_worker():
    from gz.transport13 import Node
    from gz.msgs10.boolean_pb2 import Boolean
    from gz.msgs10.double_v_pb2 import Double_V
    gz=Node();time.sleep(.5);print(json.dumps({'ready':True}),flush=True)
    for line in sys.stdin:
        topic=None
        try:
            d=json.loads(line);name=d.get('name','')
            if d.get('op')!='enable' or not (re.fullmatch(r'adam_dynamic_(crossing|opposing|balcony|following|d[1-5]|opposing_d5)(_[0-9]{19})?',name) or name in [f'adam_dynamic_crowd_{i:02d}' for i in range(1,7)]):raise ValueError('Refusing unrelated motion command')
            evidence=[];topic='/model/'+name+'/motion/state'
            gz.subscribe(Double_V,topic,lambda m,evidence=evidence:evidence.append((time.monotonic(),list(m.data))))
            began=time.monotonic()
            ok,reply=gz.request('/model/'+name+'/motion/enable',Boolean(data=d['enabled']),Boolean,Boolean,3000)
            if ok and not reply.data:raise RuntimeError('Motion command refused')
            if not ok:
                end=time.monotonic()+3.0
                while time.monotonic()<end:
                    if any(t>began and len(v)>=10 and bool(v[6])==d['enabled'] for t,v in evidence):break
                    time.sleep(.02)
                else:raise RuntimeError('Motion state unconfirmed: '+name)
            print(json.dumps({'ok':True,'result':True}),flush=True)
        except Exception as e:print(json.dumps({'ok':False,'error':str(e)}),flush=True)
        finally:
            if topic:gz.unsubscribe(topic)


def worker():
    from gz.msgs10.scene_pb2 import Scene
    from gz.msgs10.entity_factory_pb2 import EntityFactory
    from gz.msgs10.entity_pb2 import Entity
    from gz.msgs10.boolean_pb2 import Boolean
    # Keep this IPC worker free of a live Python transport context. Every
    # operation uses an isolated native client; observation clients stay in
    # their owning dashboard/audit process.
    print(json.dumps({'ready':True}),flush=True)
    def request(service,msg,reqtype,reptype,timeout_ms=5000):
        # Python transport can time out with callbacks/GIL contention even
        # after a mutation succeeded. Use one native request, never retry a
        # mutation blindly; callers reconcile scene/telemetry on failure.
        from google.protobuf.text_format import MessageToString,Parse
        result=subprocess.run(['gz','service','-s',service,
            '--reqtype',msg.DESCRIPTOR.full_name,'--reptype',reptype.DESCRIPTOR.full_name,
            '--timeout',str(timeout_ms),'--req',MessageToString(msg)],
            capture_output=True,text=True,timeout=timeout_ms/1000+3,start_new_session=True)
        if result.returncode or not result.stdout.strip():raise RuntimeError('Service response unavailable: '+service)
        reply=reptype();Parse(result.stdout,reply)
        return reply
    def scene():
        # The read-only scene response is large. Use the native C++ CLI for
        # discovery/request handling instead of Python transport's intermittent
        # startup timeout. Mutations below retain their single-request behavior.
        from google.protobuf.text_format import Parse
        for attempt in range(2):
            try:
                result=subprocess.run(['gz','service','-s','/world/'+WORLD+'/scene/info',
                    '--reqtype','gz.msgs.Empty','--reptype','gz.msgs.Scene',
                    '--timeout','6000','--req',''],capture_output=True,text=True,timeout=10,start_new_session=True)
                if result.returncode or not result.stdout.strip():raise RuntimeError('Scene CLI failed: '+result.stderr[-300:])
                s=Scene();Parse(result.stdout,s)
                if not s.model:raise RuntimeError('Empty scene response')
                break
            except Exception as e:
                if attempt==1:raise RuntimeError('Read-only scene query failed: '+str(e)) from e
                time.sleep(.3)
        return [{'name':m.name,'id':m.id,'xyz':[m.pose.position.x,m.pose.position.y,m.pose.position.z],'appearance':'person' if any(l.name=='left_leg' for l in m.link) else 'proxy'} for m in s.model]
    for line in sys.stdin:
        try:
            data=json.loads(line);op=data['op'];name=data.get('name','')
            controlled=bool(re.fullmatch(r'(adam_dynamic_(crossing|opposing|balcony|following|d[1-5]|opposing_d5)(_[0-9]{19})?|adam_gt_s[1-8])',name))
            if op not in ('scene', 'pause') and not controlled and name not in [f'adam_dynamic_crowd_{i:02d}' for i in range(1,7)]:raise ValueError('Refusing unrelated model')
            if op=='scene':result=scene()
            elif op=='pause':
                from gz.msgs10.world_control_pb2 import WorldControl
                request('/world/'+WORLD+'/control',WorldControl(pause=data['pause']),WorldControl,Boolean,4000)
                result=True
            elif op=='spawn':
                if name in [m['name'] for m in scene()]:raise RuntimeError('Model already present: '+name)
                try:
                    reply=request('/world/'+WORLD+'/create',EntityFactory(sdf=data['sdf'],allow_renaming=False),EntityFactory,Boolean,8000)
                    if not reply.data:raise RuntimeError('Model create refused')
                except Exception:
                    # Reconcile acknowledgement loss; do not create twice.
                    if name not in [m['name'] for m in scene()]:raise
                result=True
            elif op=='enable':
                try:
                    reply=request('/model/'+name+'/motion/enable',Boolean(data=data['enabled']),Boolean,Boolean,1500)
                    if not reply.data:raise RuntimeError('Motion command refused (finite route may be complete)')
                except Exception:
                    # Reconcile lost acknowledgement using a newly received
                    # state sample. No retry of the mutation itself.
                    sample=subprocess.run(['gz','topic','-e','-n','1','-t','/model/'+name+'/motion/state','--json-output'],capture_output=True,text=True,timeout=4,start_new_session=True)
                    state=json.loads(sample.stdout.strip()).get('data',[])
                    if sample.returncode or len(state)<10 or bool(state[6])!=data['enabled']:raise RuntimeError('Motion state unconfirmed: '+name)
                result=True
            elif op=='remove':
                if name not in [m['name'] for m in scene()]:result=False
                else:
                    try:
                        reply=request('/world/'+WORLD+'/remove',Entity(name=name,type=Entity.MODEL),Entity,Boolean,8000)
                        if not reply.data:raise RuntimeError('Model removal refused')
                    except Exception:
                        # Confirm disappearance before reporting removal.
                        if name in [m['name'] for m in scene()]:raise
                    result=True
            else:raise ValueError('Unknown operation')
            print(json.dumps({'ok':True,'result':result}),flush=True)
        except Exception as e:print(json.dumps({'ok':False,'error':str(e)}),flush=True)


if __name__=='__main__':
    if '--rpc-worker' in sys.argv:worker()
    elif '--motion-worker' in sys.argv:motion_worker()
