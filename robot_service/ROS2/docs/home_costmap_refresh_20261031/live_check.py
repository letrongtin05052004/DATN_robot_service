"""Run dashboard Backend through room -> Home -> rebuilt costmaps; no scene edits."""
import argparse
import hashlib
import json
from pathlib import Path
import queue
import subprocess
import sys
import threading
import time

ROOT=Path(__file__).resolve().parents[2]
DOC=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'scripts'))
from manual_room_test import Backend
import rclpy
from nav_msgs.msg import OccupancyGrid


def scene():
    code='''import json,time
from gz.transport13 import Node
from gz.msgs10.empty_pb2 import Empty
from gz.msgs10.scene_pb2 import Scene
n=Node();time.sleep(1.2)
for _ in range(3):
 ok,s=n.request('/world/iuh_x03_world/scene/info',Empty(),Empty,Scene,4000)
 if ok:break
 time.sleep(.3)
assert ok
print(json.dumps(sorted([{'name':m.name,'id':m.id,'xyz':[m.pose.position.x,m.pose.position.y,m.pose.position.z]} for m in s.model if m.name!='adam_robot'],key=lambda m:m['name'])))
'''
    return json.loads(subprocess.check_output([sys.executable,'-c',code],text=True,cwd=ROOT,timeout=20))


def main():
    before=scene()
    files=[ROOT/'src/adam_bringup/worlds/iuh_x03_realistic.sdf',ROOT/'src/adam_bringup/maps/iuh_x03_measured.yaml',ROOT/'src/adam_bringup/maps/iuh_x03_measured.pgm']
    hashes={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    rclpy.init();ui=queue.Queue();commands=queue.Queue()
    b=Backend(argparse.Namespace(registry=ROOT/'install/adam_bringup/share/adam_bringup/config/iuh_x03_waypoints.yaml',output_root=DOC/'live_runs',screenshot=None),ui,commands)
    grids={}
    def grid_cb(m,key):
        evidence={'sim_s':m.header.stamp.sec+m.header.stamp.nanosec*1e-9,'lethal_cells':sum(v==100 for v in m.data)}
        if key=='global':
            # R02's central ROI excludes nearby corridor walls.
            xs=range(max(0,int((1.403-.4-m.info.origin.position.x)/m.info.resolution)),min(m.info.width,int((1.403+.4-m.info.origin.position.x)/m.info.resolution)+1))
            ys=range(max(0,int((11.366-.4-m.info.origin.position.y)/m.info.resolution)),min(m.info.height,int((11.366+.4-m.info.origin.position.y)/m.info.resolution)+1))
            evidence['r02_lethal_cells']=sum(m.data[j*m.info.width+i]==100 for j in ys for i in xs)
        grids[key]=evidence
    for key in ['local','global']:
        b.node.create_subscription(OccupancyGrid,f'/{key}_costmap/costmap',lambda m,key=key:grid_cb(m,key),10)
    worker=threading.Thread(target=b.run);worker.start()
    last={};rows=[];ui_events=[]
    def wait(predicate,timeout,label):
        nonlocal last
        end=time.monotonic()+timeout;log_at=time.monotonic()
        while time.monotonic()<end:
            try:
                e=ui.get(timeout=.1);ui_events.append(e)
                if e['type']=='snapshot':last=e
                if e['type']=='job_finished':rows.append(e['record']);print('MEASURE',json.dumps(e['record']),flush=True)
            except queue.Empty:pass
            if predicate():return
            if time.monotonic()>log_at:
                print(label,last.get('phase'),last.get('message'),flush=True);log_at=time.monotonic()+10
        raise TimeoutError(label+'; '+str(last.get('message')))
    result={'status':'RUNNING','session':str(b.record.root)}
    try:
        wait(lambda:last.get('ready') and last.get('data_ready') and not last.get('busy') and not last.get('external_active'),40,'ready')
        commands.put({'command':'go','destination':'truong_khoa'})
        wait(lambda:len(rows)>=1,120,'normal room goal')
        assert rows[0]['nav2_status']=='SUCCEEDED',rows[0]
        assert not b.costmap_refresh_needed and b.costmap_refresh is None,'Room arrival unexpectedly clears costmaps'
        commands.put({'command':'home'})
        wait(lambda:len(rows)>=2 and last.get('ready') and not last.get('busy'),120,'Home and automatic refresh')
        assert rows[-1]['destination_id']=='home' and rows[-1]['nav2_status']=='SUCCEEDED'
        events=[json.loads(l) for l in (b.record.root/'events.jsonl').read_text().splitlines()]
        resets=[e for e in events if e['kind']=='home_costmap_reset_begin']
        done=[e for e in events if e['kind']=='home_costmap_reset_complete']
        assert len(resets)==len(done)==1 and resets[0]['test_id']==rows[-1]['test_id']
        assert not any(e['kind']=='home_costmap_reset_failed' for e in events)
        ack=[e for e in events if e['kind']=='home_costmap_clear_ack']
        assert {e['costmap'] for e in ack}=={'local','global'}
        last_ack=max(e['sim_s'] for e in ack)
        assert all(v['sim_s']>=last_ack+1 for v in done[0]['grids'].values())
        assert any(e.get('costmap_refreshing') and not e['ready'] and e['busy'] for e in ui_events if e['type']=='snapshot')
        wait(lambda:all(grids.get(k,{}).get('sim_s',0)>=last_ack+1 for k in ['local','global']),5,'rebuilt map evidence')
        assert grids['global']['lethal_cells']>100 and grids['local']['lethal_cells']>0
        r02_present=any(m['name']=='adam_manual_random_31031_02' for m in before)
        if r02_present:assert grids['global']['r02_lethal_cells']>0,'Visible R02 was not marked again'
        result.update(status='PASS',rows=rows,refresh=done[0],grid_evidence=grids.copy(),r02_physically_present=r02_present,room_did_not_reset=True,controls_blocked_until_fresh_costmaps=True)
    except Exception as e:
        result.update(status='FAIL',error=repr(e),rows=rows);raise
    finally:
        commands.put({'command':'stop'})
        try:wait(lambda:not last.get('busy') and not last.get('external_active'),25,'stop before shutdown')
        finally:
            commands.put({'command':'quit'});worker.join(20)
            if worker.is_alive():result['shutdown_unconfirmed']=True
            else:b.close();rclpy.shutdown()
            after=scene();result['scene_unchanged']=before==after
            result['source_files_unchanged']=all(hashlib.sha256(p.read_bytes()).hexdigest()==hashes[str(p)] for p in files)
            (DOC/'scene_before.json').write_text(json.dumps(before,indent=2)+'\n')
            (DOC/'scene_after.json').write_text(json.dumps(after,indent=2)+'\n')
            (DOC/'live_result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
            print(json.dumps(result,ensure_ascii=False,indent=2),flush=True)


if __name__=='__main__':main()
