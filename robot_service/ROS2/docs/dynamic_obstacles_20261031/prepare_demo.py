"""Verify proxy pause/resume and a closed cycle, leave it paused near north wall."""
import json,math,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];DOC=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'scripts'))
from dynamic_scenarios import TransportClient,scenario,model_sdf,check_spawn_clear
from gz.transport13 import Node
from gz.msgs10.double_v_pb2 import Double_V


def main():
    data=scenario('crossing',True);check_spawn_clear(data)
    rpc=TransportClient();gz=Node();rows=[];topic='/model/'+data['name']+'/motion/state'
    def callback(m):
        if len(m.data)==10:rows.append(list(m.data))
    gz.subscribe(Double_V,topic,callback);spawned=False
    def wait(predicate,seconds=60):
        end=time.monotonic()+seconds
        while time.monotonic()<end:
            if rows and predicate(rows[-1]):return list(rows[-1])
            time.sleep(.02)
        raise TimeoutError('Proxy telemetry/trajectory timeout')
    try:
        rpc.call('spawn',name=data['name'],sdf=model_sdf(data));spawned=True
        wait(lambda r:True,8);rpc.call('enable',name=data['name'],enabled=True)
        wait(lambda r:r[1]>=5.);rpc.call('enable',name=data['name'],enabled=False)
        pause=wait(lambda r:r[6]==0.,5)
        held=wait(lambda r:r[0]>=pause[0]+1.,8)
        assert abs(held[1]-pause[1])<.002 and math.dist(held[2:4],pause[2:4])<.002,'Pause did not freeze model'
        rpc.call('enable',name=data['name'],enabled=True)
        wait(lambda r:r[1]>=17.45,60);rpc.call('enable',name=data['name'],enabled=False)
        final=wait(lambda r:r[6]==0.,5)
        assert abs(final[2]-5.75)<.001 and abs(final[3]-11.95)<.02
        assert all(r[8]==1 and r[9]==0 for r in rows)
        speeds=[math.dist(a[2:4],b[2:4])/(b[0]-a[0]) for a,b in zip(rows,rows[1:]) if b[0]>a[0]]
        assert max(speeds)<.451,'Trajectory teleported or exceeded speed limit'
        out=ROOT/'outputs/dynamic_demo';out.mkdir(exist_ok=True)
        (out/'scenario.json').write_text(json.dumps(data,indent=2)+'\n');(out/'proxy.sdf').write_text(model_sdf(data))
        report={'status':'PASS','pause_sim_duration_s':held[0]-pause[0],'paused_elapsed_difference_s':held[1]-pause[1],'max_proxy_speed_mps':max(speeds),'contact_steps':max(r[9] for r in rows),'final_paused_state':final,'model_left_paused':data['name'],'robot_navigation_sent':False}
        (DOC/'demo_probe.json').write_text(json.dumps(report,indent=2)+'\n');(DOC/'demo_telemetry.json').write_text(json.dumps(rows)+'\n')
        print(json.dumps(report,indent=2))
    except Exception:
        if spawned:rpc.call('remove',name=data['name'])
        raise
    finally:
        gz.unsubscribe(topic);rpc.close()

if __name__=='__main__':main()
