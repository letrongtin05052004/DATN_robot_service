#!/usr/bin/env python3
"""Instrument actual Nav2 encounters with Harmonic scripted collision proxies.

Only Backend/Nav2 sends robot goals. Gazebo ground truth is audit/scenario timing,
never localization correction or velocity control. Scene remains otherwise intact.
"""
import argparse,csv,json,math,queue,sys,threading,time
from collections import deque
from pathlib import Path
from dynamic_scenarios import TransportClient,scenario,model_sdf,check_spawn_clear,ROOT
from manual_room_test import Backend


def circle_clearance(robot,proxy,radius=.22):
    dx,dy=proxy['x']-robot['x'],proxy['y']-robot['y'];c,s=math.cos(robot['yaw']),math.sin(robot['yaw'])
    x,y=c*dx+s*dy,-s*dx+c*dy
    return math.hypot(max(abs(x)-.27,0.),max(abs(y)-.26,0.))-radius


def _path_ref(path,x,y):
    """Nearest map-plan reference: (lateral, signed, px, py, tx, ty)."""
    best=None
    for a,b in zip(path,path[1:]):
        dx,dy=b[0]-a[0],b[1]-a[1];length=math.hypot(dx,dy)
        if length<=1e-9:continue
        tx,ty=dx/length,dy/length;along=max(0.,min(length,(x-a[0])*tx+(y-a[1])*ty))
        px,py=a[0]+tx*along,a[1]+ty*along;signed=-ty*(x-px)+tx*(y-py)
        if best is None or abs(signed)<abs(best[1]):best=(abs(signed),signed,px,py,tx,ty)
    return best


def proactive_metrics(rows,path):
    """Proactive pass: measured lateral shift completed while person blocks plan lane."""
    failures=[];lateral=0.;signed=0.;person_left=False;shift_in_lane=False;conflict=False;pass_t=None
    if not rows or len(path or [])<2:return {'pass':False,'failures':['data'],'lateral_shift_m':0.,'signed_shift_m':0.,'pass_time_s':None,'person_left_lane':False}
    if not any(r.get('contact_available') for r in rows):failures.append('contact_telemetry')
    valid=[]
    for r in rows:
        try:
            values=[r[k] for k in ('sim_s','x','y','proxy_x','proxy_y')]
            if all(math.isfinite(v) for v in values):valid.append(r)
        except (KeyError,TypeError):continue
    if len(valid)<2:failures.append('data')
    for r in valid:
        rr=_path_ref(path,r['x'],r['y']);pr=_path_ref(path,r['proxy_x'],r['proxy_y'])
        if not rr or not pr:continue
        gap=(r['proxy_x']-rr[2])*rr[4]+(r['proxy_y']-rr[3])*rr[5]
        if abs(rr[1])>abs(lateral):lateral=abs(rr[1]);signed=rr[1]
        if not conflict and r.get('proxy_active') and 0<gap<3. and abs(pr[1])<=.45:conflict=True
        if conflict and gap>-.25 and abs(pr[1])>.5:person_left=True
        if conflict and 0<gap<3.5 and abs(pr[1])<=.45 and abs(rr[1])>=.20:shift_in_lane=True
        if conflict and gap<=-.25 and pass_t is None:pass_t=r['sim_s']
    if not conflict:failures.append('conflict')
    if lateral<.20:failures.append('lateral_shift')
    if person_left and not shift_in_lane:failures.append('shift_before_person_left_lane')
    elif conflict and not shift_in_lane:failures.append('conflict_shift')
    if pass_t is None or pass_t-valid[0]['sim_s']>30.:failures.append('pass_deadline')
    return {'pass':not failures,'failures':failures,'lateral_shift_m':lateral,'signed_shift_m':signed,'pass_time_s':pass_t,'person_left_lane':person_left,'initial_reference':'map_planned_path'}


def speed_audit(rows,path,events=()):
    """Explicit start/goal/brake exceptions; crawl and overspeed never excused."""
    failures=[];heading_ok=False;crawl=False;coverage=[]
    if not rows or len(path or [])<2:return {'pass':False,'failures':['data'],'straight_pass':False,'straight_longest_s':0.}
    allowed={'brake','guard','collision','collision_monitor','obstacle','yield'}
    try:phase=[float(e['sim_s']) for e in events if e.get('kind') not in allowed]
    except (KeyError,TypeError,ValueError):phase=[]
    start=rows[0]['sim_s']+1.
    for r in rows:
        try:t=float(r['sim_s']);v=float(r['speed_mps'])
        except (KeyError,TypeError,ValueError):failures.append('speed_data');continue
        if not math.isfinite(t) or not math.isfinite(v):failures.append('speed_data');continue
        if v>.6:failures.append('overspeed')
        ref=_path_ref(path,r.get('x',path[0][0]),r.get('y',path[0][1]));heading=math.atan2(ref[5],ref[4]) if ref else None
        yaw=r.get('yaw');aligned=heading is not None and yaw is not None and abs(math.remainder(yaw-heading,2*math.pi))<=.1
        heading_ok=heading_ok or aligned
        goal=r.get('goal_distance_m');exception=t<start or (goal is not None and goal<=1.)
        exception=exception or any(abs(t-e['sim_s'])<=.15 for e in events if e.get('kind') in allowed and isinstance(e.get('sim_s'),(int,float)))
        # ponytail: phase events are explicit non-straight evidence; no time-based excuse.
        in_phase=any(abs(t-e)<=1. for e in phase)
        if aligned and not exception and not in_phase:
            if v<.3:crawl=True
            if v>=.3:coverage.append(t)
    if not heading_ok:failures.append('heading')
    if crawl:failures.append('crawl')
    longest=0.;begin=None;last=None
    for t in coverage:
        if begin is None or last is None or t-last>.11:begin=t
        last=t;longest=max(longest,last-begin)
    straight=longest>=3.
    if not straight:failures.append('straight_window')
    return {'pass':not failures and straight,'failures':failures,'straight_pass':straight,'straight_longest_s':longest,'max_speed_mps':max((r.get('speed_mps') for r in rows if isinstance(r.get('speed_mps'),(int,float))),default=None)}


class Audit:
    def __init__(self,b):
        import rclpy
        from rclpy.qos import qos_profile_sensor_data
        from sensor_msgs.msg import LaserScan
        from nav_msgs.msg import OccupancyGrid,Path as RosPath
        from geometry_msgs.msg import Twist
        from nav2_msgs.msg import CollisionMonitorState
        from std_msgs.msg import String
        from gz.transport13 import Node
        from gz.msgs10.double_v_pb2 import Double_V
        self.b=b;self.gz=Node();self.lock=threading.Lock();self.topic=None;self.proxy=None
        self.robot_history=deque(maxlen=40);self.proxy_history=deque(maxlen=10);self.last_sample=-1.
        self.phase='idle';self.target=None;self.rows=[];self.plans=[];self.guard_states=[];self.perception={'scan_messages':0,'scan_hits_total':0,'scan_hits_max':0,'global_hits_max':0,'local_hits_max':0};self.commands={};self.states=[]
        def scan(m):
            self.perception['scan_messages']+=1
            r=b.snapshot();p=self.snapshot()
            if not r or not p or abs(r['sim_s']-p['sim_s'])>.15:return
            try:t=b.tf.lookup_transform('base_footprint',m.header.frame_id,rclpy.time.Time()).transform
            except Exception:return
            q=t.rotation;angle=math.atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z));c,s=math.cos(r['yaw']),math.sin(r['yaw'])
            x=r['x']+c*t.translation.x-s*t.translation.y;y=r['y']+s*t.translation.x+c*t.translation.y
            hits=0
            for i,v in enumerate(m.ranges):
                if not math.isfinite(v) or not m.range_min<v<m.range_max:continue
                a=r['yaw']+angle+m.angle_min+i*m.angle_increment
                if math.hypot(x+v*math.cos(a)-p['x'],y+v*math.sin(a)-p['y'])<.31:hits+=1
            self.perception['scan_hits_total']+=hits;self.perception['scan_hits_max']=max(self.perception['scan_hits_max'],hits)
        def grid(m,key):
            r=b.snapshot();p=self.snapshot()
            if not r or not p:return
            # Ignore endpoint ROIs touching walls: cannot attribute those cells
            # uniquely to this proxy. Scan/world alignment remains independent.
            if self.case in ['crossing','opposing'] and abs(p['y']-11.025)>.4:return
            if self.case=='balcony' and abs(p['y']+14.)>.25:return
            try:t=b.tf.lookup_transform(m.header.frame_id,'base_footprint',rclpy.time.Time()).transform
            except Exception:return
            q=t.rotation;ang=math.atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z))
            dx,dy=p['x']-r['x'],p['y']-r['y'];c,s=math.cos(r['yaw']),math.sin(r['yaw']);u,v=c*dx+s*dy,-s*dx+c*dy
            x=t.translation.x+math.cos(ang)*u-math.sin(ang)*v;y=t.translation.y+math.sin(ang)*u+math.cos(ang)*v
            res=m.info.resolution;ox=m.info.origin.position.x;oy=m.info.origin.position.y
            xs=range(max(0,int((x-.37-ox)/res)),min(m.info.width,int((x+.37-ox)/res)+1));ys=range(max(0,int((y-.37-oy)/res)),min(m.info.height,int((y+.37-oy)/res)+1))
            hits=sum(m.data[j*m.info.width+i]==100 for j in ys for i in xs)
            self.perception[key+'_hits_max']=max(self.perception[key+'_hits_max'],hits)
        def command(m,key):self.commands[key]=(m.linear.x,m.angular.z,time.monotonic())
        def plan(m):
            if self.topic:self.plans.append({'sim_s':b.node.get_clock().now().nanoseconds*1e-9,'phase':self.phase,'frame':m.header.frame_id,'points':[[p.pose.position.x,p.pose.position.y] for p in m.poses]})
        def state(m):
            if self.topic:self.states.append({'sim_s':b.node.get_clock().now().nanoseconds*1e-9,'action_type':m.action_type,'polygon':m.polygon_name})
        b.node.create_subscription(LaserScan,'/scan',scan,qos_profile_sensor_data)
        for key in ['local','global']:b.node.create_subscription(OccupancyGrid,f'/{key}_costmap/costmap',lambda m,key=key:grid(m,key),10)
        for key,topic in [('nav','/cmd_vel_nav'),('final','/cmd_vel')]:b.node.create_subscription(Twist,topic,lambda m,key=key:command(m,key),10)
        b.node.create_subscription(RosPath,'/plan',plan,10);b.node.create_subscription(CollisionMonitorState,'/collision_monitor_state',state,10)
        def guard(m):
            if self.topic:
                value=json.loads(m.data)
                try:
                    t=b.tf.lookup_transform('map','odom',rclpy.time.Time()).transform;q=t.rotation
                    value['audit_map_from_odom']=[t.translation.x,t.translation.y,math.atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z))]
                except Exception:pass
                self.guard_states.append(value)
        b.node.create_subscription(String,'/dynamic_speed_guard/state',guard,10)
        self.timer=b.node.create_timer(.05,self.sample)
        self.Double_V=Double_V
    def snapshot(self):
        with self.lock:return dict(self.proxy) if self.proxy else None
    def attach(self,data):
        self.radius=data['radius_m'];self.case=data['case'];self.rows=[];self.plans=[];self.states=[];self.guard_states=[];self.phase='arming';self.proxy=None
        self.perception={k:0 for k in self.perception};self.topic='/model/'+data['name']+'/motion/state'
        self.robot_history.clear();self.proxy_history.clear();self.last_sample=-1.
        def cb(msg):
            v=list(msg.data)
            if len(v)<10:return
            with self.lock:
                self.proxy=dict(zip(['sim_s','elapsed','x','y','z','yaw','active','done','contact_available','robot_contacts'],v[:10]));self.proxy_history.append(dict(self.proxy))
        self.gz.subscribe(self.Double_V,self.topic,cb)
    def detach(self):
        if self.topic:self.gz.unsubscribe(self.topic)
        self.topic=None
    def sample(self):
        r=self.b.snapshot()
        if not self.topic or not r:return
        if not self.robot_history or r['sim_s']>self.robot_history[-1]['sim_s']:self.robot_history.append(r)
        with self.lock:proxies=list(self.proxy_history)
        possible=[p for p in proxies if self.last_sample<p['sim_s']<=r['sim_s']]
        if not possible:return
        p=possible[-1];history=list(self.robot_history)
        pair=next(((a,z) for a,z in zip(history,history[1:]) if a['sim_s']<=p['sim_s']<=z['sim_s']),None)
        if pair is None:return
        a,z=pair;bracket=z['sim_s']-a['sim_s']
        if not 0<bracket<.15:return
        fraction=(p['sim_s']-a['sim_s'])/bracket
        r={**r,**{k:a[k]+fraction*(z[k]-a[k]) for k in ['x','y','z']},'yaw':a['yaw']+fraction*math.remainder(z['yaw']-a['yaw'],2*math.pi),'sim_s':p['sim_s']}
        self.last_sample=p['sim_s']
        dist=math.hypot(r['x']-p['x'],r['y']-p['y'])
        row={'sim_s':r['sim_s'],'proxy_sim_s':p['sim_s'],'phase':self.phase,'x':r['x'],'y':r['y'],'yaw':r['yaw'],'proxy_x':p['x'],'proxy_y':p['y'],'proxy_elapsed':p['elapsed'],'proxy_active':p['active'],'proxy_done':p['done'],'contact_available':p['contact_available'],'robot_contacts':p['robot_contacts'],'clearance_m':circle_clearance(r,p,getattr(self,'radius',.22)),'center_distance_m':dist,'goal_distance_m':math.hypot(r['x']-self.target['x'],r['y']-self.target['y']) if self.target else None,'speed_mps':self.b.odom_sample.get('linear_speed') if self.b.odom_sample else None}
        row['robot_interpolation_bracket_s']=bracket
        for key in ['nav','final']:
            v=self.commands.get(key);row[key+'_v']=v[0] if v and time.monotonic()-v[2]<.3 else None;row[key+'_w']=v[1] if v and time.monotonic()-v[2]<.3 else None
        self.rows.append(row)
    def save(self,root):
        root.mkdir(parents=True,exist_ok=True)
        if self.rows:
            with (root/'trajectory.csv').open('w',newline='') as f:
                w=csv.DictWriter(f,fieldnames=list(self.rows[0]));w.writeheader();w.writerows(self.rows)
        (root/'planned_paths.json').write_text(json.dumps(self.plans)+'\n');(root/'collision_monitor_states.json').write_text(json.dumps(self.states)+'\n')
        (root/'speed_guard_states.json').write_text(json.dumps(self.guard_states)+'\n')
        rows=[r for r in self.rows if r['phase']=='outbound'];near=[r for r in rows if r['center_distance_m']<2.5 and r['goal_distance_m'] is not None and r['goal_distance_m']>.6]
        # Initial map plan, captured before the confirmed conflict; never robot history.
        path=next((p['points'] for p in self.plans if p.get('phase')!='after_goal' and len(p.get('points') or [])>=2),None)
        events=[]
        for s in self.states:
            if s.get('action_type'):events.append({'sim_s':s.get('sim_s'),'kind':'collision'})
        for g in self.guard_states:
            if g.get('limit_mps',1.)<=.05 and isinstance(g.get('sim_s'),(int,float)):events.append({'sim_s':g['sim_s'],'kind':'guard'})
        proactive=proactive_metrics(rows,path);speed=speed_audit(rows,path,events)
        minimum=min((r['clearance_m'] for r in rows),default=None);gaps=[z['sim_s']-a['sim_s'] for a,z in zip(rows,rows[1:])]
        stopped=sum(max(0,min(.2,z['sim_s']-a['sim_s'])) for a,z in zip(rows,rows[1:]) if a['center_distance_m']<3 and a['goal_distance_m'] is not None and a['goal_distance_m']>.6 and a['speed_mps'] is not None and a['speed_mps']<.03)
        data={'samples':len(rows),'min_conservative_footprint_clearance_m':minimum,'max_sample_gap_sim_s':max(gaps,default=None),'stationary_near_obstacle_sim_s':stopped,'min_measured_speed_near_mps':min((r['speed_mps'] for r in near if r['speed_mps'] is not None),default=None),'max_measured_speed_mps':max((r['speed_mps'] for r in rows if r['speed_mps'] is not None),default=None),'proxy_travel_m':sum(math.hypot(z['proxy_x']-a['proxy_x'],z['proxy_y']-a['proxy_y']) for a,z in zip(rows,rows[1:])),'contact_sensor_available':any(r['contact_available'] for r in rows),'robot_contact_samples':sum(r['robot_contacts']>0 for r in rows),'perception':self.perception.copy()}
        data['clearance_pass']=minimum is not None and minimum>=.10;data['perception_pass']=data['perception']['scan_hits_total']>10 and data['perception']['global_hits_max']>0
        data['proactive']=proactive;data['speed']=speed;data['proactive_pass']=proactive['pass'];data['speed_pass']=speed['pass']
        data['predictive_limit_messages']=sum(v['limit_mps']>0 for v in self.guard_states)
        data['mppi_selection_messages']=sum(v.get('controller')=='DynamicAvoidance' for v in self.guard_states)
        data['robot_contact_steps']=int(max((r['robot_contacts'] for r in rows),default=0))
        data['contact_pass']=data['contact_sensor_available'] and data['robot_contact_steps']==0
        data['max_robot_interpolation_bracket_s']=max((r['robot_interpolation_bracket_s'] for r in rows),default=None)
        health=[s['frames'] for s in self.guard_states if 'frames' in s]
        if len(health)>1:
            received=health[-1]['received']-health[0]['received'];processed=health[-1]['processed']-health[0]['processed']
            data['scan_tf_processing_fraction']=processed/received if received else None
        if data['robot_contact_steps']>0:data['clearance_pass']=False
        (root/'metrics.json').write_text(json.dumps(data,indent=2)+'\n');return data


def main():
    import rclpy
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--person',action='store_true');p.add_argument('--stop',action='store_true');p.add_argument('--remove-after',type=float);p.add_argument('--run',action='store_true');p.add_argument('--cases',nargs='+',choices=['crossing','opposing','balcony'],default=['crossing','opposing','balcony']);p.add_argument('--output-dir',type=Path,required=True);a=p.parse_args()
    if not a.run:p.error('--run required')
    a.output_dir.mkdir(parents=True,exist_ok=True);rpc=TransportClient();before=rpc.call('scene')
    if any(m['name'].startswith('adam_dynamic_') for m in before):raise RuntimeError('Remove existing ADAM dynamic proxies before automated tests')
    from rclpy.signals import SignalHandlerOptions
    rclpy.init(signal_handler_options=SignalHandlerOptions.NO);ui=queue.Queue();commands=queue.Queue();b=Backend(argparse.Namespace(registry=ROOT/'install/adam_bringup/share/adam_bringup/config/iuh_x03_waypoints.yaml',output_root=a.output_dir/'sessions',screenshot=None,disable_pedestrian_control=True),ui,commands);audit=Audit(b)
    for key,x,y,yaw in [('dynamic_balcony_start',10.2,-14.,math.pi),('dynamic_balcony_goal',6.9,-14.,math.pi)]:b.targets[key]={'id':key,'label':key,'frame_id':'map','x':x,'y':y,'z':0.,'yaw':yaw}
    worker=threading.Thread(target=b.run);worker.start();last={};finished=[];report={'cases':[],'session':str(b.record.root)};active_model=None;interrupted=False
    def pump():
        nonlocal last
        try:
            while True:
                e=ui.get_nowait()
                if e['type']=='snapshot':last=e
                elif e['type']=='job_finished':finished.append(e['record']);print('MEASURE',json.dumps(e['record']),flush=True)
        except queue.Empty:pass
    def wait(predicate,timeout,label):
        end=time.monotonic()+timeout;log=time.monotonic()
        while time.monotonic()<end:
            pump()
            if predicate():return
            if time.monotonic()>log:print(label,last.get('message'),flush=True);log=time.monotonic()+15
            time.sleep(.05)
        raise TimeoutError(label+'; '+str(last.get('message')))
    def ready():return last.get('ready') and last.get('data_ready') and not last.get('busy') and not last.get('external_active')
    def go(key,timeout=180):
        n=len(finished);commands.put({'command':'home'} if key=='home' else {'command':'go','destination':key})
        wait(lambda:len(finished)>n,timeout,'goal '+key)
        row=finished[n];wait(lambda:ready(),35,'wait idle/refresh');return row
    try:
        wait(ready,45,'readiness')
        for case in a.cases:
            root=a.output_dir/case;root.mkdir(exist_ok=True);entry={'case':case,'status':'RUNNING'};report['cases'].append(entry)
            audit.rows=[];audit.plans=[];audit.states=[];audit.guard_states=[];audit.target=None
            try:
                # Every encounter starts from a reproducible Nav2 pose; never teleport ADAM.
                if case=='balcony':
                    setup=go('dynamic_balcony_start',240);entry['setup']=setup
                    if setup['nav2_status']!='SUCCEEDED':raise RuntimeError('Balcony setup goal failed')
                else:
                    home=go('home');entry['initial_home']=home
                    if home['nav2_status']!='SUCCEEDED':raise RuntimeError('Home setup failed')
                data=scenario(case,person=a.person,stop=a.stop,remove_after_s=a.remove_after)
                # A long-lived Gazebo server may retain a removed plugin's
                # service endpoint. Isolate each controlled encounter by name.
                data['name']+='_'+str(time.time_ns())
                (root/'scenario.json').write_text(json.dumps(data,indent=2)+'\n');(root/'proxy.sdf').write_text(model_sdf(data))
                check_spawn_clear(data);audit.attach(data);active_model=data['name'];rpc.call('spawn',name=data['name'],sdf=model_sdf(data))
                wait(lambda:audit.snapshot() is not None,8,'proxy telemetry')
                goal='dynamic_balcony_goal' if case=='balcony' else 'pho_truong_khoa_a';audit.target=b.targets[goal]
                if case=='balcony':wait(lambda:audit.perception['scan_hits_total']>10,10,'perception before temporary blockage')
                n=len(finished);audit.phase='outbound';triggered=False
                if case!='crossing':
                    rpc.call('enable',name=active_model,enabled=True)
                    wait(lambda:bool((audit.snapshot() or {}).get('active')),3,'confirm pedestrian active')
                    triggered=True
                commands.put({'command':'go','destination':goal})
                end=time.monotonic()+300;next_log=time.monotonic()
                while len(finished)==n and time.monotonic()<end:
                    pump();robot=b.snapshot()
                    proxy=audit.snapshot()
                    if proxy and proxy['robot_contacts']>0:raise RuntimeError('Physics contact detected; abort encounter and remove proxy')
                    if audit.rows and audit.rows[-1]['clearance_m']<.02:raise RuntimeError('Conservative clearance below 2cm; abort encounter')
                    if data.get('remove_after_s') and active_model and proxy and proxy['proxy_elapsed']>=data['remove_after_s']:
                        rpc.call('remove',name=active_model);entry['removed_after_s']=proxy['proxy_elapsed'];active_model=None
                    if case=='crossing' and not triggered and robot and robot['x']<=7.1:
                        rpc.call('enable',name=active_model,enabled=True);triggered=True
                        entry['trigger']={'sim_s':robot['sim_s'],'robot_world_xy':[robot['x'],robot['y']],'condition':'world x<=7.1, scenario timing only'}
                    if time.monotonic()>next_log:
                        print('ENCOUNTER',case,robot and [round(robot['x'],2),round(robot['y'],2)],audit.snapshot(),last.get('message'),flush=True);next_log=time.monotonic()+15
                    time.sleep(.03)
                pump()
                if len(finished)==n:raise TimeoutError('Encounter did not finish')
                entry['goal']=finished[n];audit.phase='after_goal';entry['metrics']=audit.save(root)
                if case=='crossing' and entry.get('trigger'):
                    onsets=[r['proxy_sim_s']-r['proxy_elapsed'] for r in audit.rows if r['proxy_active']]
                    entry['activation_latency_sim_s']=min(onsets)-entry['trigger']['sim_s'] if onsets else None

                entry['avoidance_pass']=triggered and finished[n]['destination_id']==goal and finished[n]['nav2_status']=='SUCCEEDED' and entry['metrics']['clearance_pass'] and entry['metrics']['perception_pass'] and entry['metrics']['proactive_pass'] and entry['metrics']['speed_pass'] and entry['metrics']['contact_pass'] and entry['metrics']['proxy_travel_m']>.3
                entry['accuracy_pass']=finished[n].get('axis_15_pass') is True
                entry['scan_sync_pass']=(entry['metrics'].get('scan_tf_processing_fraction') or 0)>=.8
                entry['status']='PASS' if entry['avoidance_pass'] and entry['accuracy_pass'] and entry['scan_sync_pass'] else 'FAIL'
            except (Exception,KeyboardInterrupt) as exc:
                interrupted=isinstance(exc,KeyboardInterrupt)
                entry.update(status='FAIL',error=repr(exc));entry['metrics']=audit.save(root)
                commands.put({'command':'stop'});wait(lambda:not last.get('busy') and not last.get('external_active'),30,'stop failed encounter')
            finally:
                audit.phase='cleanup'
                if active_model:
                    rpc.call('remove',name=active_model);active_model=None
                audit.detach();audit.target=None
                wait(lambda:not last.get('busy') and not last.get('external_active'),240,'idle before Home')
                entry['home']=go('home',240)
                (root/'result.json').write_text(json.dumps(entry,ensure_ascii=False,indent=2)+'\n');(a.output_dir/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
                print('CASE_RESULT',case,entry['status'],entry.get('metrics'),flush=True)
            if interrupted:break
    finally:
        commands.put({'command':'stop'})
        try:wait(lambda:not last.get('busy') and not last.get('external_active'),30,'final stop')
        finally:
            if active_model:rpc.call('remove',name=active_model)
            audit.detach();commands.put({'command':'quit'});worker.join(20)
            if not worker.is_alive():b.close();rclpy.shutdown()
            after=rpc.call('scene');rpc.close()
            fixed=lambda scene:sorted([m for m in scene if m['name']!='adam_robot' and not m['name'].startswith('adam_dynamic_')],key=lambda m:m['name'])
            report['static_scene_unchanged']=fixed(before)==fixed(after);report['all_pass']=report['static_scene_unchanged'] and len(report['cases'])==len(a.cases) and all(c['status']=='PASS' and c.get('home',{}).get('nav2_status')=='SUCCEEDED' and c.get('home',{}).get('axis_15_pass') is True for c in report['cases'])
            (a.output_dir/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
            print(json.dumps(report,ensure_ascii=False,indent=2),flush=True)

if __name__=='__main__':main()
