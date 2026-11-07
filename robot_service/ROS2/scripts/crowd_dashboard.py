"""Asynchronous crowd controls. No robot motion commands."""
import json,queue,secrets,threading,time
from pathlib import Path
from crowd_scenarios import NAMES,crowd,model_sdf,fresh_robot
from dynamic_scenarios import TransportClient

class CrowdControl:
    def __init__(self,output_dir,gz=None,rpc_factory=TransportClient,robot_reader=fresh_robot,clock=time.monotonic):
        self.output_dir=Path(output_dir);self.gz=gz;self.rpc_factory=rpc_factory;self.robot_reader=robot_reader;self.clock=clock
        self.lock=threading.Lock();self.events=queue.Queue();self.tasks=queue.Queue();self.closed=False;self.busy=True;self.names=[];self.known=False;self.rows={};self.error='';self.seed=None
        if gz:
            from gz.msgs10.double_v_pb2 import Double_V
            for name in NAMES:gz.subscribe(Double_V,f'/model/{name}/motion/state',lambda m,name=name:self._telemetry(name,m))
        self.tasks.put({'action':'inspect'});self.worker=threading.Thread(target=self._run,daemon=True,name='crowd_control');self.worker.start()
    def _telemetry(self,name,msg):
        if len(msg.data)>=18:
            with self.lock:self.rows[name]=(self.clock(),list(msg.data))
    def snapshot(self):
        with self.lock:
            fresh=bool(self.names) and all(n in self.rows and self.clock()-self.rows[n][0]<2.5 for n in self.names)
            active_count=sum(bool(self.rows[n][1][6]) for n in self.names if n in self.rows) if fresh else 0
            return {'mode':'random_online','busy':self.busy,'present':bool(self.names) if self.known else None,'appearance':'person','fresh':fresh,'active':active_count>0 if fresh else None,'all_active':active_count==len(self.names) if fresh else None,'active_count':active_count,'count':len(self.names),'error':self.error,'seed':self.seed,'people':{n:{'xy_m':self.rows[n][1][2:4],'goals':self.rows[n][1][13],'blocked':bool(self.rows[n][1][14]),'robot_contacts':self.rows[n][1][9]} for n in self.names if n in self.rows}}
    def request(self,action,count=4,seed=None):
        if action not in ['spawn','pause','resume','remove','inspect','randomize']:return False
        if action in ['spawn','randomize'] and (not isinstance(count,int) or isinstance(count,bool) or not 1<=count<=6):return False
        if seed is not None and (not isinstance(seed,int) or isinstance(seed,bool) or not 0<=seed<=2147483647):return False
        with self.lock:
            if self.busy or self.closed:return False
            self.busy=True;self.error=''
        self.tasks.put({'action':action,'count':count,'seed':seed});return True
    def _confirm(self,active,after):
        end=self.clock()+10
        while self.clock()<end and not self.closed:
            with self.lock:
                if self.names and all(n in self.rows and self.rows[n][0]>after and bool(self.rows[n][1][6])==active for n in self.names):return
            time.sleep(.025)
        raise RuntimeError('Chưa xác nhận đủ người từ Gazebo; nhóm có thể đang ở trạng thái hỗn hợp. Bấm Tạm dừng nhóm để thử lại.')
    def _scene(self,rpc):
        scene=rpc.call('scene');names=[m['name'] for m in scene if m['name'] in NAMES]
        with self.lock:self.names=names;self.known=True
        return scene
    def _remove(self,rpc):
        # Try every owned model even if an earlier removal fails.
        failures=[]
        for name in list(self.names):
            try:rpc.call('remove',name=name)
            except Exception as e:failures.append(str(e))
        self._scene(rpc)
        # If all owned models are gone from Gazebo, treat removal as successful
        # even if an individual remove RPC hit a transient response timeout.
        if self.names:raise RuntimeError('Chưa gỡ hết nhóm: '+'; '.join(failures or [f'Còn tồn tại: {self.names}']))
        with self.lock:self.rows={}
    def _run(self):
        rpc=None
        try:
            while True:
                task=self.tasks.get()
                if task is None:break
                action=task['action']
                try:
                    if rpc is None:rpc=self.rpc_factory()
                    scene=self._scene(rpc)
                    if action in ['spawn','randomize']:
                        robot=self.robot_reader()  # Must pass BEFORE any mutation.
                        if action=='randomize':self._remove(rpc)
                        elif self.names:raise RuntimeError('Nhóm đã có. Gỡ hoặc bấm Đổi ngẫu nhiên khi ADAM đứng yên.')
                        if any(m['name']=='adam_dynamic_crossing' for m in scene):raise RuntimeError('Còn người thử một tuyến; gỡ model cũ trước khi tạo nhóm.')
                        seed=task['seed'] if task.get('seed') is not None else secrets.randbelow(2147483647)
                        data=crowd(task['count'],seed,robot);created=[];began=self.clock()
                        try:
                            for person in data['people']:
                                rpc.call('spawn',name=person['name'],sdf=model_sdf(person,data['grid']));created.append(person['name'])
                            with self.lock:self.names=created;self.seed=seed
                            self._confirm(False,began)
                        except Exception:
                            # Reconcile by owned scene names: a timed-out create
                            # may still have succeeded on the simulator side.
                            self._scene(rpc);self._remove(rpc);raise
                        self.output_dir.mkdir(parents=True,exist_ok=True)
                        stamp=time.time_ns();(self.output_dir/f'crowd_{stamp}.json').write_text(json.dumps(data,indent=2)+'\n');(self.output_dir/'crowd_latest.json').write_text(json.dumps(data,indent=2)+'\n')
                    elif action=='remove':self._remove(rpc)
                    elif action in ['pause','resume']:
                        if not self.names:raise RuntimeError('Chưa có nhóm người')
                        began=self.clock();failures=[]
                        for name in list(self.names):
                            try:rpc.call('enable',name=name,enabled=action=='resume')
                            except Exception as e:failures.append(name+': '+str(e))
                        if failures:
                            # Partial resume must fall back to paused, best effort.
                            for name in self.names:
                                try:rpc.call('enable',name=name,enabled=False)
                                except Exception:pass
                            raise RuntimeError('; '.join(failures))
                        self._confirm(action=='resume',began)
                    self.events.put({'action':action,'ok':True,'seed':self.seed,'count':len(self.names)})
                except Exception as e:
                    with self.lock:self.error=str(e)
                    self.events.put({'action':action,'ok':False,'error':str(e)})
                finally:
                    with self.lock:self.busy=False
        except Exception as e:
            with self.lock:self.error=str(e);self.busy=False
            self.events.put({'action':'connect','ok':False,'error':str(e)})
        finally:
            if rpc:rpc.close()
    def close(self):
        with self.lock:self.closed=True
        self.tasks.put(None)
        if self.gz:
            for name in NAMES:self.gz.unsubscribe(f'/model/{name}/motion/state')
        self.worker.join(timeout=20)
