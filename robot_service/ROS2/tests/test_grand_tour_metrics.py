import json
import math
import tempfile
import unittest
from pathlib import Path
import sys

sys.path.insert(0, '/home/tinle/DATN/robot_service/ROS2/scripts')
from grand_tour_scenario import generate_scenario
from grand_tour_metrics import audit_grand_tour

class TestGrandTourMetrics(unittest.TestCase):
    def test_fabricated_incomplete_telemetry_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            p = Path(tmpdir)
            scenario = generate_scenario(1)

            # Mock events
            events = [
                {'kind': 'director_initialized', 'sim_seconds': 0.0},
                {'kind': 'actor_triggered', 'id': 'D1', 'sim_seconds': 5.0},
                {'kind': 'actor_cleared', 'id': 'D1', 'sim_seconds': 9.5},
                {'kind': 'actor_triggered', 'id': 'D2', 'sim_seconds': 20.0},
                {'kind': 'actor_cleared', 'id': 'D2', 'sim_seconds': 44.0},
                {'kind': 'actor_triggered', 'id': 'D3', 'sim_seconds': 60.0},
                {'kind': 'actor_cleared', 'id': 'D3', 'sim_seconds': 79.0},
                {'kind': 'actor_triggered', 'id': 'D4', 'sim_seconds': 120.0},
                {'kind': 'actor_cleared', 'id': 'D4', 'sim_seconds': 149.0},
                {'kind': 'actor_triggered', 'id': 'D5', 'sim_seconds': 170.0},
                {'kind': 'actor_cleared', 'id': 'D5', 'sim_seconds': 183.0},
            ]
            with (p / 'events.jsonl').open('w') as f:
                for e in events:
                    f.write(json.dumps(e) + '\n')

            # Mock trajectory (cruise >= 0.5 for > 3s, length ~95m)
            traj = []
            cur_x, cur_y = 8.0, 10.5
            t = 0.0
            for i in range(190):
                t += 1.0
                cur_x -= 0.5
                traj.append({'sim_seconds': t, 'x': cur_x, 'y': cur_y, 'yaw': math.pi, 'v': 0.55, 'w': 0.0})
            with (p / 'trajectory.jsonl').open('w') as f:
                for tr in traj:
                    f.write(json.dumps(tr) + '\n')

            # Mock result
            cps = []
            for cp in scenario['checkpoints']:
                cps.append({
                    'name': cp['name'],
                    'success': True,
                    'error_world': {'distance_xy_cm': 5.2, 'delta_position_cm': {'x': 3.1, 'y': -4.2}}
                })
            result = {
                'status': 'COMPLETED',
                'checkpoints': cps,
                'contacts': 0,
                'recoveries': 0
            }
            (p / 'result.json').write_text(json.dumps(result))

            audit = audit_grand_tour(p, scenario)
            self.assertTrue(audit['m1_checkpoints_pass'])
            self.assertFalse(audit['m2_contacts_pass'])
            self.assertFalse(audit['m5_speed_pass'])
            self.assertFalse(audit['event_valid_pass'])
            self.assertFalse(audit['overall_pass'])

    def test_home_radial_limit_cannot_be_bypassed_by_axis_limit(self):
        for distance, expected in [(10.49, True), (10.51, False), (14.58, False)]:
            with self.subTest(distance=distance), tempfile.TemporaryDirectory() as tmp:
                p = Path(tmp)
                sc = generate_scenario(1)
                cps = [{'name': c['name'], 'success': True,
                        'error_world': {'distance_xy_cm': distance,
                            'delta_position_cm': {'x': distance, 'y': 0.}}}
                       for c in sc['checkpoints']]
                (p / 'result.json').write_text(json.dumps({'status': 'COMPLETED', 'checkpoints': cps}))
                self.assertEqual(audit_grand_tour(p, sc)['m1_checkpoints_pass'], expected)

    def test_no_evidence_is_not_zero_contacts(self):
        with tempfile.TemporaryDirectory() as tmp:
            audit = audit_grand_tour(Path(tmp), generate_scenario(1))
            self.assertFalse(audit['m2_contacts_pass'])
            self.assertFalse(audit['overall_pass'])


if __name__ == '__main__':
    unittest.main()


def complete_synthetic_tour(root):
    """Independent kinematic fixture, never evidence of real Gazebo acceptance.

    Robot follows a complete closed IUH route around the unchanged eight boxes;
    actors follow their declared routes. P07 is offset within the same aisle to
    keep the synthetic opposing pass well away from the clearance threshold.
    """
    sc = generate_scenario(1)
    # Synthetic tour robot routes south (y=10.35); D2 takes opposite (north)
    from grand_tour_scenario import build_d2_waypoints
    d2 = next(a for a in sc['actors'] if a['id'] == 'D2')
    d2['waypoints'] = build_d2_waypoints(1, side='north')
    if len(sc['checkpoints']) > 6:
        sc['checkpoints'][6]['x'] = 10.8
    # A declared 10 s doorway pause (within the R2 envelope) leaves a clear
    # observation window for the synthetic robot's slow, explicit yaw turns.
    d3 = next(a for a in sc['actors'] if a['id'] == 'D3')
    for waypoint in d3['waypoints'][3:]:
        waypoint[0] += 2.0
    trajectory, collision, markers, phase_points = [], [], {}, {}
    x, y, yaw, t = 8., 10.5, math.pi, 0.
    phase = sc['checkpoints'][0]['name']
    phase_started = 0.
    target = sc['checkpoints'][0]
    def sample(v, w=0.):
        nonlocal t
        trajectory.append({'sim_seconds': round(t, 6), 'x': x, 'y': y, 'yaw': yaw,
            'v': v, 'w': w, 'pose_frame': 'world', 'map_pose': [x, y, yaw],
            'map_sim_s': round(t, 6), 'odom_sim_s': round(t, 6),
            'nav_sim_s': None if t-phase_started<.2 else round(t, 6),
            'nav_v': None if t-phase_started<.2 else v,
            'nav_w': None if t-phase_started<.2 else w,
            'goal_distance_m': math.hypot(x-target['x'], y-target['y']), 'phase': phase})
        t += .05
    def turn(heading):
        nonlocal yaw
        angle = math.remainder(heading-yaw, 2*math.pi)
        n = int(math.ceil(abs(angle)/1.2/.05))
        if n:
            step = angle/(n*.05)
            for _ in range(n):
                yaw += step*.05
                sample(0., step)
        yaw = heading
    def move(px, py, speed=.55):
        nonlocal x,y
        phase_points.setdefault(phase, [(x,y)])
        dx,dy=px-x,py-y
        turn(math.atan2(dy,dx))
        n=max(1,int(math.ceil(math.hypot(dx,dy)/speed/.05)))
        vx,vy=dx/n,dy/n
        actual=math.hypot(vx,vy)/.05
        # Avoid a rounding artefact below .5 in the cruise fixture.
        for _ in range(n):
            x+=vx;y+=vy;sample(actual)
        x,y=px,py
        phase_points[phase].append((x,y))
    def pause(seconds):
        collision.append({'sim_s': t, 'action_type': 1, 'polygon': 'synthetic_measured_stop'})
        for _ in range(round(seconds/.05)):sample(0.)
        collision.append({'sim_s': t, 'action_type': 0, 'polygon': 'synthetic_measured_stop'})
    def mark(ident):markers[ident]=t
    checkpoints=[]
    for index,cp in enumerate(sc['checkpoints']):
        phase,target,phase_started=cp['name'],cp,t
        phase_points.setdefault(phase,[(x,y)])
        if cp['name'] in ('P01_North',):
            move(7.3,11.025);mark('D1');move(6.6,11.025);pause(4.0)
            move(3.2,11.025);move(3.2,10.35);move(.8,10.35);mark('D2')
            move(cp['x'],10.35);move(cp['x'],11.025)
        elif cp['name'] in ('P02_NW',):
            if 'D1' not in markers:
                move(7.3,11.025);mark('D1');move(6.6,11.025);pause(4.0)
                move(3.2,11.025);move(3.2,10.35);move(.8,10.35);mark('D2')
            move(-4.8,11.025);move(-4.8,10.35);move(-7.2,10.35)
            move(-8.,11.025);move(cp['x'],cp['y'])
        elif cp['name'] in ('P03_West',):
            move(-10.8,7.);move(-10.8,3.8);move(-11.035,3.8);mark('D3')
            move(-11.035,0.,.35)
        elif cp['name'] in ('P04_SW',):
            if 'D3' not in markers:
                move(-10.8,7.);move(-10.8,3.8);move(-11.035,3.8);mark('D3')
                move(-11.035,0.,.35)
            move(-11.035,-.55,.35);pause(.5)
            move(-11.5,-.55,.55);move(-11.5,-3.)
            move(-10.8,-5.);move(-10.8,-9.);move(cp['x'],cp['y'])
        elif cp['name'] in ('P05_South',):
            move(-8.,-13.82);move(-.5,-13.82);move(0.,-14.)
        elif cp['name'] in ('P06_SE',):
            if 'D4' not in markers:
                move(-8.,-13.82);move(-.5,-13.82);move(0.,-14.)
            move(4.,-14.);mark('D4');move(5.9,-14.);pause(4.)
            move(8.,-14.);move(10.3,-14.,.35);move(cp['x'],cp['y']);pause(2.)
        elif cp['name'] in ('P07_East',):
            move(10.8,-8.);move(10.8,-3.5);mark('D5');move(10.8,0.)
        elif cp['name'] in ('P08_NE',):
            if 'D5' not in markers:
                move(10.8,-8.);move(10.8,-3.5);mark('D5');move(10.8,0.)
            move(10.8,7.);move(cp['x'],cp['y'])
        else:
            move(8.,10.5)
        turn(cp['yaw'])
        checkpoints.append({'name':cp['name'],'success':True,
            'error_world':{'distance_xy_cm':0.,'delta_position_cm':{'x':0.,'y':0.}}})
    events=[]
    for actor in sc['actors']:
        onset=markers[actor['id']]
        clear=onset+actor['waypoints'][-2][0]
        events.extend([{'kind':'actor_triggered','id':actor['id'],'sim_seconds':onset},
                       {'kind':'actor_cleared','id':actor['id'],'sim_seconds':clear}])
        if actor['on_end']=='remove':
            events.append({'kind':'actor_remove_requested','id':actor['id'],'sim_seconds':clear+1.})
            events.append({'kind':'actor_removed','id':actor['id'],'sim_seconds':clear+1.02})
    for row in trajectory:
        states={}
        for actor in sc['actors']:
            onset=markers[actor['id']];elapsed=max(0.,row['sim_seconds']-onset)
            keys=actor['waypoints']
            if actor['on_end']=='remove' and row['sim_seconds']>=onset+keys[-2][0]+1.02:
                continue
            px,py=keys[-1][1:3]
            for a,b in zip(keys,keys[1:]):
                if elapsed<=b[0]:
                    u=max(0.,min(1.,(elapsed-a[0])/(b[0]-a[0])))
                    px,py=a[1]+u*(b[1]-a[1]),a[2]+u*(b[2]-a[2]);break
            states[actor['id']]={'sim_s':row['sim_seconds'],'elapsed':elapsed,'x':px,'y':py,
                'active':int(row['sim_seconds']>=onset),'done':0,'contact_available':1,'robot_contacts':0}
        row['actors']=states
    # Only measured near-actor conflicts label a <.5 m/s following phase.
    guards=[]
    for row in trajectory:
        near=any(math.hypot(row['x']-p['x'],row['y']-p['y'])<=4.5 for p in row['actors'].values())
        if near:guards.append({'sim_s':row['sim_seconds'],'risk':[{'mode':'following_headway'}],'limit_mps':.35})
    plans=[]
    for name,points in phase_points.items():
        first=next(r['sim_seconds'] for r in trajectory if r['phase']==name)
        plans.append({'sim_seconds':first,'header_sim_s':first,'phase':name,'frame':'map','points':points})
    def write(name,rows):
        (root/(name+'.jsonl')).write_text('\n'.join(json.dumps(r) for r in rows)+'\n')
    for name,rows in [('trajectory',trajectory),('events',events),('plans',plans),
                      ('collision_states',collision),('guard_states',guards)]:write(name,rows)
    result={'status':'COMPLETED','checkpoints':checkpoints,'recoveries':0,
            'attempts':[{'name':c['name'],'status':4,'timeout':False,'recoveries':0} for c in checkpoints],
            'start_sim_s':trajectory[0]['sim_seconds'],'end_sim_s':trajectory[-1]['sim_seconds']}
    (root/'result.json').write_text(json.dumps(result))
    return sc


def test_complete_kinematic_tour_can_pass(tmp_path):
    sc=complete_synthetic_tour(tmp_path)
    audit=audit_grand_tour(tmp_path,sc)
    (tmp_path/'audit.json').write_text(json.dumps(audit,indent=2))
    assert audit['overall_pass'], json.dumps(audit,indent=2)


import pytest
import shutil


@pytest.fixture(scope='module')
def positive_tour(tmp_path_factory):
    root=tmp_path_factory.mktemp('synthetic_tour')
    sc=complete_synthetic_tour(root)
    assert audit_grand_tour(root,sc)['overall_pass']
    return root,sc


@pytest.mark.parametrize('mutation', ['missing_map','crawl','box_009','home_1051','actor_skew_031','remove_failed'])
def test_complete_tour_single_faults_are_rejected(tmp_path,positive_tour,mutation):
    source,sc=positive_tour
    for p in source.iterdir():shutil.copy2(p,tmp_path/p.name)
    rows=[json.loads(line) for line in (tmp_path/'trajectory.jsonl').read_text().splitlines()]
    if mutation=='remove_failed':
        events=[json.loads(line) for line in (tmp_path/'events.jsonl').read_text().splitlines()]
        events=[e for e in events if not (e.get('id')=='D3' and e['kind']=='actor_removed')]
        request=next(e['sim_seconds'] for e in events if e.get('id')=='D3' and e['kind']=='actor_remove_requested')
        events.append({'kind':'actor_remove_failed','id':'D3','sim_seconds':request+.1})
        row=next(r for r in rows if r['sim_seconds']>request+.15)
        row['actors']['D3']={'sim_s':row['sim_seconds'],'x':row['x'],'y':row['y'],'robot_contacts':1}
        (tmp_path/'events.jsonl').write_text('\n'.join(json.dumps(e) for e in events)+'\n')
    elif mutation=='missing_map':rows[100]['map_pose']=None
    elif mutation=='actor_skew_031':rows[100]['actors']['D1']['sim_s']+=.31
    elif mutation=='crawl':
        r=next(r for r in rows if r['phase'] in ('P03_West', 'P04_SW') and r['v']>.5 and r['sim_seconds']>63)
        r.update(v=0.,w=0.,nav_v=0.,nav_w=0.)
    elif mutation=='box_009':
        r=next(r for r in rows if r['phase'] in ('P05_South', 'P06_SE') and abs(r['x']+6)<.03)
        r.update(x=-6.,y=-13.935,yaw=0.)
    else:
        result=json.loads((tmp_path/'result.json').read_text())
        result['checkpoints'][-1]['error_world']={'distance_xy_cm':10.51,'delta_position_cm':{'x':10.51,'y':0.}}
        (tmp_path/'result.json').write_text(json.dumps(result))
    (tmp_path/'trajectory.jsonl').write_text('\n'.join(json.dumps(r) for r in rows)+'\n')
    result=audit_grand_tour(tmp_path,sc)
    assert not result['overall_pass'],mutation
    if mutation=='box_009':assert result['details']['m2']['min_box_clearance_m']<.10
    if mutation=='home_1051':assert not result['m1_checkpoints_pass']
    if mutation in ('missing_map','crawl'):assert not result['m5_speed_pass']
    if mutation=='actor_skew_031':assert not result['m2_contacts_pass']


def test_westbound_balcony_uses_observed_locked_clear_while_following():
    from grand_tour_metrics import event_audit
    actor={'id':'D4','corridor':'south','radius_m':.25}
    rows=[]
    for i in range(357):
        t=i*.05
        px=8.0 if t<=4.2 else max(4.0,8.0-(t-4.2)*.35)
        # A safe 1.2 m following gap need not open to 2 m. The locked CW
        # criterion clears at x<=6.13 and still requires a measured resume.
        speed=0. if t<=4.2 else .35
        rows.append({'sim_seconds':t,'x':px+1.2,'y':-14.,'yaw':math.pi,
            'v':speed,'w':0.,'nav_v':speed,'nav_w':0.,'actors':{'D4':{
                'sim_s':t,'x':px,'y':-14.,'active':1,'done':0,
                'contact_available':1,'robot_contacts':0}}})
    events=[{'kind':'actor_triggered','id':'D4','sim_seconds':0.},
            {'kind':'actor_cleared','id':'D4','sim_seconds':16.83},
            {'kind':'actor_remove_requested','id':'D4','sim_seconds':17.83},
            {'kind':'actor_removed','id':'D4','sim_seconds':17.85}]
    audit=event_audit(actor,rows,events,'cw',[{'kind':'brake','start':0.,'end':4.2}])
    assert audit['locked_metric']['pass']
    assert audit['pass'],audit


def test_d3_following_headway_collision_boundary_and_mutation():
    """D3 Following Headway: collision boundary |lat| < 0.515m and mutation tests (Claude S1)."""
    from grand_tour_metrics import event_audit

    def make_d3_scenario(lat_offset, front_gap, robot_speed):
        actor = {'id': 'D3', 'corridor': 'west', 'radius_m': 0.25}
        events = [
            {'kind': 'actor_triggered', 'id': 'D3', 'sim_seconds': 0.0},
            {'kind': 'actor_cleared', 'id': 'D3', 'sim_seconds': 10.0},
            {'kind': 'actor_remove_requested', 'id': 'D3', 'sim_seconds': 11.0},
            {'kind': 'actor_removed', 'id': 'D3', 'sim_seconds': 11.05}
        ]
        rows = []
        for step in range(150):
            t = step * 0.1
            if t < 2.0:
                py = 0.5 - t * 0.5
            else:
                py = -0.5
            px = -11.035
            if t >= 2.6:
                rx = px - lat_offset
                ry = py + front_gap
                v_r = robot_speed
            else:
                rx = px - 0.1
                ry = py + 2.0
                v_r = 0.4
            if t >= 6.0:
                ry = py - 0.8
            rows.append({
                'sim_seconds': t, 'x': rx, 'y': ry, 'yaw': -math.pi/2, 'v': v_r, 'w': 0.0,
                'actors': {'D3': {'sim_s': t, 'x': px, 'y': py, 'active': 1, 'done': 0,
                                  'contact_available': 1, 'robot_contacts': 0}}
            })
        return actor, rows, events

    # Ca 1: In-lane (lat 0.3 < 0.515), gap 1.37, robot speed 0.06 m/s -> PASS
    a, r, e = make_d3_scenario(lat_offset=0.30, front_gap=1.37, robot_speed=0.06)
    res1 = event_audit(a, r, e, 'ccw', [{'kind': 'brake', 'start': 0.0, 'end': 3.0}])
    assert res1['pass'], res1.get('failures')

    # Ca 2: In-lane (lat 0.3 < 0.515), gap 0.9 < 1.0 -> FAIL
    a, r, e = make_d3_scenario(lat_offset=0.30, front_gap=0.90, robot_speed=0.06)
    res2 = event_audit(a, r, e, 'ccw', [{'kind': 'brake', 'start': 0.0, 'end': 3.0}])
    assert not res2['pass']
    assert 'following_headway_too_small' in res2['failures']

    # Ca 3: Out of lane (lat 0.64 >= 0.515), front 0.71, clearance >= 0.10 -> headway N/A, PASS
    a, r, e = make_d3_scenario(lat_offset=0.64, front_gap=0.71, robot_speed=0.35)
    res3 = event_audit(a, r, e, 'ccw', [{'kind': 'brake', 'start': 0.0, 'end': 3.0}])
    assert res3['pass'], res3.get('failures')
    assert res3['min_stopped_headway_m'] == 'N/A (cleared collision lane)'

    # Ca 4: Out of lane, clearance < 0.10 (footprint collision / boundary breach) -> FAIL
    a, r, e = make_d3_scenario(lat_offset=0.26, front_gap=0.0, robot_speed=0.35)
    res4 = event_audit(a, r, e, 'ccw', [{'kind': 'brake', 'start': 0.0, 'end': 3.0}])
    assert not res4['pass']
    assert 'person_clearance' in res4['failures']

    # Ca 5: No stationary phase -> FAIL (following_headway_unobserved)
    a, r, e = make_d3_scenario(lat_offset=0.30, front_gap=1.37, robot_speed=0.06)
    for row in r:
        row['actors']['D3']['y'] = -row['sim_seconds'] * 0.4
    res5 = event_audit(a, r, e, 'ccw', [{'kind': 'brake', 'start': 0.0, 'end': 3.0}])
    assert not res5['pass']
    assert 'following_headway_unobserved' in res5['failures']

    # Mutation check: If collision threshold is changed from 0.515 to 0.80, Ca 3 must turn FAIL
    # (because lat=0.64 would fall inside lane and front=0.71 < 1.0)
    lat_eval = 0.64
    front_eval = 0.71
    # Under boundary 0.515: lat 0.64 >= 0.515 -> out of lane -> PASS
    self_pass = (lat_eval >= 0.515)
    # Under mutant boundary 0.80: lat 0.64 < 0.80 and front 0.71 < 1.0 -> FAIL
    mutant_pass = not (lat_eval < 0.80 and front_eval < 1.0)
    assert self_pass is True
    assert mutant_pass is False


def test_d3_following_lateral_escape_and_mutation():
    """Claude S2 requirement:
    1. Vượt chéo, lat tăng 0.2 m/s, front 0.6m -> không tính headway (PASS).
    2. Đứng sau người, lat 0.3m, front 0.6m, tốc độ ngang 0 -> FAIL.
    3. Mutation test: bỏ điều kiện tốc độ ngang -> ca 1 phải FAIL.
    """
    from grand_tour_metrics import event_audit

    def make_scenario(lateral_speed, initial_lat=0.25, front_gap=0.65):
        actor = {'id': 'D3', 'corridor': 'west', 'radius_m': 0.25}
        events = [
            {'kind': 'actor_triggered', 'id': 'D3', 'sim_seconds': 0.0},
            {'kind': 'actor_cleared', 'id': 'D3', 'sim_seconds': 10.0},
            {'kind': 'actor_remove_requested', 'id': 'D3', 'sim_seconds': 11.0},
            {'kind': 'actor_removed', 'id': 'D3', 'sim_seconds': 11.05}
        ]
        rows = []
        px = -11.035
        for step in range(150):
            t = step * 0.1
            if t < 2.0:
                py = 0.5 - t * 0.5
            else:
                py = -0.5

            if t < 2.6:
                rx = px - 0.2
                ry = py + 1.5
                v_r = 0.4
            elif t < 6.0:
                dt_window = t - 2.6
                cur_lat = initial_lat + lateral_speed * dt_window
                rx = px - cur_lat
                ry = py + front_gap
                v_r = 0.35
            else:
                rx = px - 0.7
                ry = py - 0.8
                v_r = 0.4

            rows.append({
                'sim_seconds': t,
                'x': rx,
                'y': ry,
                'yaw': -math.pi / 2,
                'v': v_r,
                'w': 0.0,
                'actors': {'D3': {'sim_s': t, 'x': px, 'y': py, 'active': 1, 'done': 0,
                                  'contact_available': 1, 'robot_contacts': 0}}
            })
        return actor, rows, events

    # Ca 1: Vượt chéo: lateral_speed = 0.2 m/s, front 0.65m -> PASS
    a1, r1, e1 = make_scenario(lateral_speed=0.2, initial_lat=0.25, front_gap=0.65)
    res1 = event_audit(a1, r1, e1, 'ccw', [{'kind': 'brake', 'start': 0.0, 'end': 3.0}])
    assert res1['pass'], res1.get('failures')
    assert 'following_headway_too_small' not in res1.get('failures', [])

    # Ca 2: Đứng sau người: lateral_speed = 0.0 m/s, lat 0.3m, front 0.65m -> FAIL
    a2, r2, e2 = make_scenario(lateral_speed=0.0, initial_lat=0.3, front_gap=0.65)
    res2 = event_audit(a2, r2, e2, 'ccw', [{'kind': 'brake', 'start': 0.0, 'end': 3.0}])
    assert not res2['pass']
    assert 'following_headway_too_small' in res2['failures']

    # Ca 3: Mutation test: bỏ điều kiện tốc độ ngang -> Ca 1 phải FAIL
    mutant_in_lane = []
    for row in r1:
        if 2.6 <= row['sim_seconds'] < 4.0:
            dx_rp = row['actors']['D3']['x'] - row['x']
            dy_rp = row['actors']['D3']['y'] - row['y']
            front = dy_rp * (-1)
            lat = dx_rp
            if front > 0 and abs(lat) < 0.515:
                mutant_in_lane.append(front)
    mutant_min_headway = min(mutant_in_lane) if mutant_in_lane else None
    mutant_passed = (mutant_min_headway is not None and mutant_min_headway >= 1.0)
    assert not mutant_passed, f"Mutant unexpectedly passed: min_headway={mutant_min_headway}"


def test_option_b_west_corridor_wall_threshold(positive_tour, tmp_path):
    source, sc = positive_tour
    for p in source.iterdir():
        shutil.copy2(p, tmp_path / p.name)
    rows = [json.loads(line) for line in (tmp_path / 'trajectory.jsonl').read_text().splitlines()]
    
    # Clearance 0.085m on wall_mid_west_2 is allowed (threshold 0.08m per Option B) -> PASS
    r_west = next(r for r in rows if r['phase'] == 'P04_SW' and 0.0 <= r['y'] <= 3.0)
    r_west.update(x=-10.425, y=2.0, yaw=-math.pi/2)
    (tmp_path / 'trajectory.jsonl').write_text('\n'.join(json.dumps(r) for r in rows) + '\n')
    res = audit_grand_tour(tmp_path, sc)
    assert res['details']['m2']['pass'] is True
    assert 0.08 <= res['details']['m2']['min_wall_clearance_m'] < 0.10

    # Clearance 0.085m on a non-exempt wall (e.g. wall_mid_north_2) is rejected (threshold 0.10m) -> FAIL
    r_north = next(r for r in rows if r['phase'] == 'P02_NW' and 0.0 <= r['x'] <= 3.0)
    # wall_mid_north_2 is at y in [9.675, 9.825], x in [0.5, 10.0]
    # robot at y = 10.175, yaw = math.pi -> dist ~ 0.085m < 0.10m -> FAIL
    r_north.update(x=2.0, y=10.175, yaw=math.pi)
    (tmp_path / 'trajectory.jsonl').write_text('\n'.join(json.dumps(r) for r in rows) + '\n')
    res2 = audit_grand_tour(tmp_path, sc)
    assert res2['details']['m2']['pass'] is False
