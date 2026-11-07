"""Nonblocking operator control for one pedestrian; never commands ADAM.

RPC work is on a dedicated thread/process. UI state requires fresh telemetry,
not just an enable-service ACK. Pausing the pedestrian does not remove it.
"""
import json,queue,threading,time
from pathlib import Path
from dynamic_scenarios import TransportClient,scenario,model_sdf,check_spawn_clear

NAME='adam_dynamic_crossing'
TOPIC='/model/'+NAME+'/motion/state'

class PedestrianControl:
    def __init__(self,output_dir,gz=None,rpc_factory=TransportClient,spawn_check=check_spawn_clear,clock=time.monotonic):
        self.clock=clock;self.lock=threading.Lock();self.tasks=queue.Queue();self.events=queue.Queue();self.closed=False
        self.busy=True;self.present=None;self.appearance=None;self.telemetry=None;self.received=0.;self.error='';self.rpc_factory=rpc_factory;self.spawn_check=spawn_check
        self.output_dir=Path(output_dir);self.gz=gz;self.worker=threading.Thread(target=self._run,daemon=True,name='pedestrian_control')
        if gz is not None:
            from gz.msgs10.double_v_pb2 import Double_V
            gz.subscribe(Double_V,TOPIC,self._telemetry)
        self.tasks.put('inspect');self.worker.start()
    def _telemetry(self,m):
        if len(m.data)!=10:return
        with self.lock:self.telemetry=list(m.data);self.received=self.clock()
    def snapshot(self):
        with self.lock:
            fresh=self.telemetry is not None and self.clock()-self.received<2.
            active=bool(self.telemetry[6]) if fresh else None
            return {'busy':self.busy,'present':self.present,'appearance':self.appearance,'fresh':fresh,'active':active,'done':bool(self.telemetry[7]) if fresh else None,'error':self.error,'xy_m':self.telemetry[2:4] if fresh else None}
    def request(self,action):
        if action not in ['spawn','pause','resume','remove','inspect']:return False
        with self.lock:
            if self.busy or self.closed:return False
            self.busy=True;self.error=''
        self.tasks.put(action);return True
    def _confirmed(self,active,after):
        end=self.clock()+4.
        while self.clock()<end and not self.closed:
            with self.lock:
                if self.received>after and self.telemetry is not None and bool(self.telemetry[6])==active:return
            time.sleep(.025)
        raise RuntimeError('Chưa xác nhận trạng thái mới từ Gazebo; kiểm tra mô phỏng đang chạy.')
    def _run(self):
        rpc=None
        try:
            rpc=self.rpc_factory()
            while True:
                action=self.tasks.get()
                if action is None:break
                try:
                    if action in ['inspect','spawn']:
                        existing=next((m for m in rpc.call('scene') if m['name']==NAME),None)
                        with self.lock:self.present=existing is not None;self.appearance=existing.get('appearance') if existing else None
                        if action=='spawn':
                            if existing:raise RuntimeError('Model đã có; gỡ model cũ trước khi đặt người mới.')
                            data=scenario('crossing',True,person=True);sdf=model_sdf(data)
                            self.spawn_check(data)
                            began=self.clock();rpc.call('spawn',name=NAME,sdf=sdf)
                            with self.lock:self.present=True;self.appearance='person'
                            self._confirmed(False,began)
                            self.output_dir.mkdir(parents=True,exist_ok=True)
                            (self.output_dir/'pedestrian_scene.json').write_text(json.dumps(data,indent=2)+'\n')
                            (self.output_dir/'pedestrian.sdf').write_text(sdf)
                    elif action=='remove':
                        rpc.call('remove',name=NAME)
                        with self.lock:self.present=False;self.appearance=None;self.telemetry=None;self.received=0.
                    else:
                        with self.lock:
                            if self.appearance!='person':raise RuntimeError('Model hiện tại chưa phải người đi bộ; gỡ rồi thêm người.')
                        began=self.clock();rpc.call('enable',name=NAME,enabled=action=='resume');self._confirmed(action=='resume',began)
                    self.events.put({'action':action,'ok':True})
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
        if self.gz:self.gz.unsubscribe(TOPIC)
        self.worker.join(timeout=15)
