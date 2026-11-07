"""Exercise the same Backend used by the dashboard; only Nav2 actions move ADAM."""
import argparse
import json
import os
from pathlib import Path
import queue
import subprocess
import sys
import threading
import time

ROOT = Path(__file__).resolve().parents[2]
DOC = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT/'scripts'))
from manual_room_test import Backend
import rclpy
from nav_msgs.msg import OccupancyGrid


def main():
    rclpy.init()
    ui, commands = queue.Queue(), queue.Queue()
    args = argparse.Namespace(registry=ROOT/'install/adam_bringup/share/adam_bringup/config/iuh_x03_waypoints.yaml',
                              output_root=DOC/'live_runs', screenshot=None)
    b = Backend(args, ui, commands)
    cost = {'value': None}
    def grid_cb(m):
        if m.header.frame_id != 'map':
            return
        # LiDAR marks the visible surface, not the solid box interior. Inspect
        # its central ROI, away from both corridor walls and other test boxes.
        xs = range(max(0,int((-1.75-m.info.origin.position.x)/m.info.resolution)),
                   min(m.info.width,int((-.75-m.info.origin.position.x)/m.info.resolution)+1))
        ys = range(max(0,int((10.425-m.info.origin.position.y)/m.info.resolution)),
                   min(m.info.height,int((11.625-m.info.origin.position.y)/m.info.resolution)+1))
        cost['value'] = max((m.data[j*m.info.width+i] for j in ys for i in xs),default=None)
    b.node.create_subscription(OccupancyGrid, '/global_costmap/costmap', grid_cb, 10)
    worker = threading.Thread(target=b.run)
    worker.start()
    events, rows = [], []
    last = {}
    def wait(predicate, timeout, label):
        nonlocal last
        end = time.monotonic()+timeout
        next_log = time.monotonic()
        while time.monotonic() < end:
            try:
                event = ui.get(timeout=.1)
                events.append(event)
                if event['type'] == 'snapshot':
                    last = event
                if event['type'] == 'job_finished':
                    rows.append(event['record'])
                    print('MEASURE', json.dumps(event['record']), flush=True)
            except queue.Empty:
                pass
            if predicate():
                return
            if time.monotonic() > next_log:
                print(label, last.get('phase'), last.get('message'), last.get('stall'), flush=True)
                next_log = time.monotonic()+10
        raise TimeoutError(label+'; '+str(last.get('message')))
    block_dir = ROOT/'outputs/manual_static_random/20261031_auto_home_full_block'
    spawned = False
    result = {'status': 'RUNNING', 'session': str(b.record.root)}
    def scene(action):
        code = "import sys,json;from pathlib import Path;sys.path.insert(0,'scripts');from random_static_obstacles import operate;p=Path(sys.argv[1]);operate(json.loads((p/'scenario.json').read_text()),p,sys.argv[2])"
        # The scene helper performs an idle/fresh-physical-pose guard as well.
        for attempt in range(3):
            proc = subprocess.run([sys.executable, '-c', code, str(block_dir), action], cwd=ROOT, text=True, capture_output=True, timeout=40)
            (DOC/f'block_{action}_{attempt}.log').write_text(proc.stdout+proc.stderr)
            if proc.returncode == 0:
                return
            print('Scene helper retry', action, attempt, flush=True)
        raise RuntimeError('Scene helper failed: '+action)
    try:
        wait(lambda: last.get('ready') and last.get('data_ready') and not last.get('busy') and not last.get('external_active'), 45, 'readiness')
        commands.put({'command': 'go', 'destination': 'truong_khoa'})
        wait(lambda: len(rows) >= 1, 120, 'normal route to start away from Home')
        assert rows[0]['nav2_status'] == 'SUCCEEDED', rows[0]
        old = json.loads((ROOT/'outputs/manual_static_random/20261031_seed31031/scenario.json').read_text())
        narrow = json.loads((ROOT/'outputs/manual_static_random/20261031_balcony_center/scenario.json').read_text())
        block = dict(old, obstacles=[{'name': 'adam_manual_random_31031_auto_home_full_block', 'x': -1.25, 'y': 11.025, 'z': .325, 'yaw': 0., 'size': [.20, 2.38, .65], 'static': True}],
                     coexisting_models=[o['name'] for o in old['obstacles']+narrow['obstacles']])
        block_dir.mkdir(parents=True, exist_ok=True)
        (block_dir/'scenario.json').write_text(json.dumps(block, indent=2)+'\n')
        scene('spawn');spawned = True
        wait(lambda: cost['value'] == 100, 25, 'LiDAR/global costmap sees full-width box at requested goal')
        result['goal_costmap_value'] = cost['value']
        commands.put({'command': 'go', 'destination': 'pho_truong_khoa_a'})
        wait(lambda: len(rows) >= 3, 120, 'blocked route -> 20s -> automatic Home')
        blocked, home = rows[1:3]
        assert blocked['nav2_status'] == 'CANCELED' and blocked['cancel_reason'] == 'blocked_20s_auto_home', blocked
        assert home['destination_id'] == 'home' and home['origin'] == 'auto_home' and home['return_trigger_test_id'] == blocked['test_id'], home
        assert home['nav2_status'] == 'SUCCEEDED' and home['measurement_valid'] and home['axis_15_pass'], home
        record_events = [json.loads(l) for l in (b.record.root/'events.jsonl').read_text().splitlines()]
        hits = [e for e in record_events if e['kind'] == 'stall_timeout']
        assert len(hits) == 1 and 20 <= hits[0]['elapsed_s'] < 20.5, hits
        measure_index = next(i for i,e in enumerate(record_events) if e['kind']=='measurement' and e['record']['test_id']==blocked['test_id'])
        home_send_index = next(i for i,e in enumerate(record_events) if e['kind']=='auto_home_send_queued')
        assert measure_index < home_send_index
        result.update(status='PASS', stall_timeout=hits[0], rows=rows,
                      no_home_before_terminal_and_settled_measurement=True)
    except Exception as exc:
        result.update(status='FAIL', error=repr(exc), rows=rows)
        raise
    finally:
        commands.put({'command':'stop'})
        try:
            wait(lambda: not last.get('busy') and not last.get('external_active'), 25, 'stop before cleanup')
            if block_dir.exists():
                # Safe on partial spawn too: only the temporary model is removed.
                scene('remove');result['temporary_block_removed'] = True
        finally:
            commands.put({'command':'quit'})
            worker.join(20)
            if worker.is_alive():
                result['shutdown_unconfirmed'] = True
            else:
                b.close();rclpy.shutdown()
            (DOC/'live_result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n')
            (DOC/'live_ui_events.json').write_text(json.dumps(events, ensure_ascii=False)+'\n')
            print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)


if __name__ == '__main__':
    main()
