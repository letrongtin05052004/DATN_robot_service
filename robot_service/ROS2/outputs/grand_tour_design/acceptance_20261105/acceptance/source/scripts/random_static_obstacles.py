#!/usr/bin/env python3
"""Seeded, reversible static obstacles for the existing manual Gazebo test session.

No navigation commands, map edits or simulator restart. Only this manifest's
named models can be removed. Run with the SAME GZ_PARTITION and ROS_DOMAIN_ID.
"""
import argparse
import datetime
import hashlib
import json
import math
import os
from pathlib import Path
import random
import threading
import time
import xml.etree.ElementTree as ET

import yaml

ROOT = Path(__file__).resolve().parents[1]
WORLD = ROOT / 'src/adam_bringup/worlds/iuh_x03_realistic.sdf'
REGISTRY = ROOT / 'src/adam_bringup/config/iuh_x03_waypoints.yaml'
PREFIX = 'adam_manual_random_'


def geometry():
    model = ET.parse(WORLD).find("world/model[@name='iuh_building_x03']")
    assert list(map(float, model.findtext('pose').split())) == [0.] * 6
    boxes = {}
    for link in model.findall('link'):
        c = link.find('collision')
        if c is None or c.find('geometry/box/size') is None:
            continue
        p = list(map(float, link.findtext('pose').split()))
        cp = list(map(float, c.findtext('pose', '0 0 0 0 0 0').split()))
        assert p[3:] == cp[3:] == [0.] * 3
        sx, sy, sz = map(float, c.findtext('geometry/box/size').split())
        x, y, z = [p[i] + cp[i] for i in range(3)]
        boxes[link.get('name')] = [x-sx/2, x+sx/2, y-sy/2, y+sy/2]
    b = boxes
    bounds = {
        'north': (b['wall_mid_north_1'][3], b['wall_north_corr_1'][2]),
        'west': (b['wall_west_corr_1'][1], b['wall_mid_west_1'][0]),
        'east': (b['wall_mid_east'][1], b['wall_east_corr_1'][0]),
        'south': (b['balcony_railing'][3], b['wall_mid_south'][2]),
    }
    return boxes, bounds


def rect(o):
    return [o['x']-o['size'][0]/2, o['x']+o['size'][0]/2,
            o['y']-o['size'][1]/2, o['y']+o['size'][1]/2]


def rect_distance(a, b):
    return math.hypot(max(a[0]-b[1], b[0]-a[1], 0),
                      max(a[2]-b[3], b[2]-a[3], 0))


def targets():
    registry = yaml.safe_load(REGISTRY.read_text())
    entries = []
    for key, entry in registry['waypoints'].items():
        entries.append((key, entry))
        entries += [(key+'/'+k, v) for k, v in entry.get('alternate_entrances', {}).items()]
    return entries


def generate(seed):
    rng = random.Random(seed)
    boxes, bounds = geometry()
    entries = targets()
    obstacles = []
    for corridor in ['north', 'west', 'south', 'east']:
        horizontal = corridor in ['north', 'south']
        lo, hi = bounds[corridor]
        along_ranges = [(-7., -3.), (1.3, 3.1)] if corridor == 'north' else (
            [(-8., -3.), (3., 8.)] if corridor == 'south' else [(1., 4.), (-7.8, -4.)])
        for side, (start, end) in enumerate(along_ranges):
            for attempt in range(2000):
                along = rng.uniform(start, end)
                long = rng.uniform(.36, .52)
                narrow = rng.uniform(.18, .22) if corridor == 'south' else rng.uniform(.28, .38)
                offset = rng.uniform(.45, .46) if corridor == 'south' else rng.uniform(.30, .40)
                if side % 2 == 0:
                    offset = -offset
                cross = (lo+hi)/2 + offset
                x, y = (along, cross) if horizontal else (cross, along)
                sx, sy = (long, narrow) if horizontal else (narrow, long)
                o = {'name': f'{PREFIX}{seed}_{len(obstacles)+1:02d}',
                     'label': f'R{len(obstacles)+1:02d}', 'corridor': corridor,
                     'x': round(x, 3), 'y': round(y, 3), 'z': .325,
                     'yaw': 0., 'size': [round(sx, 3), round(sy, 3), .65], 'static': True}
                q = rect(o)
                a, b = (q[2], q[3]) if horizontal else (q[0], q[1])
                gap = max(a-lo, hi-b)
                if not lo+.06 <= a < b <= hi-.06 or gap < 1.0:
                    continue
                if any(rect_distance(q, wall) < .06 for wall in boxes.values()):
                    continue
                # Protect every arrival point, including Home and balcony.
                if any(rect_distance(q, [e['pose'][0]]*2+[e['pose'][1]]*2) < 1.25
                       for _, e in entries):
                    continue
                # Leave the full doorway segment clear, irrespective of target yaw.
                blocked_door = False
                for _, e in entries:
                    if e.get('corridor') != corridor or 'door_center_world' not in e:
                        continue
                    axis = 0 if horizontal else 1
                    door_along = e['door_center_world'][axis]
                    half = e['door_width_m']/2
                    if abs(along-door_along) < half + long/2 + .50:
                        blocked_door = True
                if blocked_door or any(rect_distance(q, rect(p)) < 4.0 for p in obstacles):
                    continue
                o['largest_side_gap_m'] = round(gap, 3)
                obstacles.append(o)
                break
            else:
                raise RuntimeError('No safe random placement: '+corridor)
    return {'seed': seed, 'world': 'iuh_x03_world', 'robot': 'adam_robot',
            'created_wall': datetime.datetime.now().astimezone().isoformat(),
            'gz_partition': os.environ.get('GZ_PARTITION', ''),
            'ros_domain_id': os.environ.get('ROS_DOMAIN_ID', ''),
            'world_sha256': hashlib.sha256(WORLD.read_bytes()).hexdigest(),
            'units': 'm, rad', 'map_modified': False,
            'generation': 'Seeded rejection sampling with corridor/wall/door/arrival/spacing guards',
            'obstacles': obstacles}


def sdf(o):
    sx, sy, sz = o['size']
    return f'''<sdf version="1.9"><model name="{o['name']}"><static>true</static>
<pose>{o['x']} {o['y']} {o['z']} 0 0 0</pose><link name="box">
<collision name="collision"><geometry><box><size>{sx} {sy} {sz}</size></box></geometry></collision>
<visual name="visual"><geometry><box><size>{sx} {sy} {sz}</size></box></geometry>
<material><ambient>0.95 0.24 0.035 1</ambient><diffuse>0.95 0.24 0.035 1</diffuse></material>
</visual></link></model></sdf>'''


def operate(data, directory, action):
    import rclpy
    from action_msgs.msg import GoalStatusArray
    from rclpy.qos import qos_profile_action_status_default
    from gz.transport13 import Node
    from gz.msgs10.empty_pb2 import Empty
    from gz.msgs10.scene_pb2 import Scene
    from gz.msgs10.pose_v_pb2 import Pose_V
    from gz.msgs10.entity_factory_pb2 import EntityFactory
    from gz.msgs10.entity_pb2 import Entity
    from gz.msgs10.boolean_pb2 import Boolean
    if not os.environ.get('GZ_PARTITION') or not os.environ.get('ROS_DOMAIN_ID'):
        raise RuntimeError('Explicit GZ_PARTITION and ROS_DOMAIN_ID are required')
    rclpy.init()
    ros = rclpy.create_node('adam_static_scene_setup')
    statuses = {}
    for name in ['navigate_to_pose', 'follow_path', 'navigate_through_poses']:
        ros.create_subscription(GoalStatusArray, '/'+name+'/_action/status',
                                lambda m, k=name: statuses.update({k: [s.status for s in m.status_list]}),
                                qos_profile_action_status_default)
    gz = Node()
    samples = []
    lock = threading.Lock()
    def on_pose(msg):
        for p in msg.pose:
            if p.name == data['robot']:
                with lock:
                    samples.append((time.monotonic(), p.position.x, p.position.y))
                    del samples[:-300]
    gz.subscribe(Pose_V, '/world/'+data['world']+'/dynamic_pose/info', on_pose)
    def guard():
        until = time.monotonic()+2.5
        while time.monotonic() < until:
            rclpy.spin_once(ros, timeout_sec=.05)
        if any(s in [1, 2, 3] for v in statuses.values() for s in v):
            raise RuntimeError('Navigation is active; wait until dashboard journey finishes')
        with lock:
            recent = [p for p in samples if time.monotonic()-p[0] < 1.]
        if len(recent) < 10 or time.monotonic()-recent[-1][0] > .5:
            raise RuntimeError('Robot physical pose absent/stale')
        if max(math.hypot(p[1]-recent[-1][1], p[2]-recent[-1][2]) for p in recent) > .01:
            raise RuntimeError('Robot is moving; scene unchanged')
        for o in data['obstacles']:
            if rect_distance(rect(o), [recent[-1][1]]*2+[recent[-1][2]]*2) < 2.:
                raise RuntimeError('Obstacle too near current robot pose: '+o['name'])
        return recent[-1][1:]
    try:
        robot_xy = guard()  # Also gives Gazebo transport time to discover services.
        # The native request is blocking: stop Python pose callbacks after the
        # idle guard so they cannot contend with the request/reply dispatcher.
        gz.unsubscribe('/world/'+data['world']+'/dynamic_pose/info')
        def scene():
            # A read-only request is safe to retry while transport discovers peers.
            for _ in range(3):
                ok, msg = gz.request('/world/'+data['world']+'/scene/info', Empty(), Empty, Scene, 4000)
                if ok:
                    return msg
                time.sleep(.5)
            raise RuntimeError('Gazebo scene request failed')
        before = scene()
        existing = {m.name for m in before.model}
        if not {data['robot'], 'iuh_building_x03'}.issubset(existing):
            raise RuntimeError('Wrong simulator session')
        allowed = {'ground_plane', 'iuh_building_x03', 'iuh_visual_ceiling', data['robot']}
        allowed.update(o['name'] for o in data['obstacles'])
        # Other recorded scenarios may coexist; they are never mutated here.
        allowed.update(data.get('coexisting_models', []))
        if action == 'spawn' and existing-allowed:
            raise RuntimeError('Unaccounted models; check scene first: '+str(existing-allowed))
        (directory/f'{action}_before.json').write_text(json.dumps(sorted(existing), indent=2)+'\n')
        changes = []
        for o in data['obstacles']:
            if not o['name'].startswith(PREFIX+str(data['seed'])+'_'):
                raise RuntimeError('Refusing model outside this scenario')
            if action == 'spawn' and o['name'] not in existing:
                text = sdf(o)
                (directory/(o['name']+'.sdf')).write_text(text)
                ok, msg = gz.request('/world/'+data['world']+'/create',
                    EntityFactory(sdf=text, allow_renaming=False), EntityFactory, Boolean, 5000)
            elif action == 'remove' and o['name'] in existing:
                ok, msg = gz.request('/world/'+data['world']+'/remove',
                    Entity(name=o['name'], type=Entity.MODEL), Entity, Boolean, 5000)
            else:
                changes.append({'name': o['name'], 'status': 'already_present' if action=='spawn' else 'already_absent'})
                continue
            if not ok or not msg.data:
                raise RuntimeError(action+' failed: '+o['name'])
            changes.append({'name': o['name'], 'status': action})
        time.sleep(1.)
        after = scene()
        by_name = {m.name: m for m in after.model}
        for o in data['obstacles']:
            if action == 'spawn':
                m = by_name[o['name']]
                assert abs(m.pose.position.x-o['x']) < 1e-6 and abs(m.pose.position.y-o['y']) < 1e-6
            else:
                assert o['name'] not in by_name
        result = {'action': action, 'robot_xy_before': robot_xy, 'changes': changes,
                  'models_after': sorted(by_name), 'verified': True}
        (directory/f'{action}_result.json').write_text(json.dumps(result, indent=2)+'\n')
        print(json.dumps(result, indent=2))
    finally:
        # Finish the native transport callback before Python destroys its closure.
        gz.unsubscribe('/world/'+data['world']+'/dynamic_pose/info')
        ros.destroy_node()
        rclpy.shutdown()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('action', choices=['plan', 'spawn', 'remove'])
    p.add_argument('--seed', type=int, default=31031)
    p.add_argument('--output-dir', type=Path, required=True)
    a = p.parse_args()
    a.output_dir.mkdir(parents=True, exist_ok=True)
    path = a.output_dir/'scenario.json'
    if a.action == 'remove':
        data = json.loads(path.read_text())
        if data['gz_partition'] != os.environ.get('GZ_PARTITION') or data['ros_domain_id'] != os.environ.get('ROS_DOMAIN_ID'):
            raise RuntimeError('Scenario environment differs from current session')
    else:
        data = generate(a.seed)
        if path.exists():
            previous = json.loads(path.read_text())
            if previous['obstacles'] != data['obstacles'] or previous['gz_partition'] != data['gz_partition']:
                raise RuntimeError('Use a new directory for a different scenario')
        else:
            path.write_text(json.dumps(data, ensure_ascii=False, indent=2)+'\n')
    if a.action == 'plan':
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        operate(data, a.output_dir, a.action)


if __name__ == '__main__':
    main()
