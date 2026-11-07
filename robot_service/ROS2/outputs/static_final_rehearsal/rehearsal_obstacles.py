#!/usr/bin/env python3
"""Spawn / remove / status the static final-rehearsal obstacles in the running Gazebo session.

usage: rehearsal_obstacles.py {spawn|remove|status} [--only N1,W2,...] [--yaml obstacles.yaml]
Must run with the SAME GZ_PARTITION (and ROS_DOMAIN_ID) as the dashboard session.
Only touches models whose name starts with 'rehearsal_'.
"""
import argparse, json, sys
from pathlib import Path
import yaml
from gz.transport13 import Node
from gz.msgs10.entity_factory_pb2 import EntityFactory
from gz.msgs10.boolean_pb2 import Boolean
from gz.msgs10.entity_pb2 import Entity
from gz.msgs10.scene_pb2 import Scene
from gz.msgs10.empty_pb2 import Empty

PREFIX = 'rehearsal_'


def sdf(o):
    r, g, b = o.get('color', [1.0, 0.3, 0.02])
    if o['shape'] == 'cylinder':
        geom = f"<cylinder><radius>{o['radius']}</radius><length>{o['height']}</length></cylinder>"; h = o['height']
    elif o['shape'] == 'box':
        sx, sy, sz = o['size']; geom = f"<box><size>{sx} {sy} {sz}</size></box>"; h = sz
    else:
        raise ValueError(o['shape'])
    return (f'<?xml version="1.0"?><sdf version="1.9"><model name="{o["name"]}"><static>true</static>'
            f'<pose>{o["x"]} {o["y"]} {h / 2} 0 0 {o.get("yaw", 0.0)}</pose><link name="body">'
            f'<collision name="collision"><geometry>{geom}</geometry></collision>'
            f'<visual name="visual"><geometry>{geom}</geometry><material><ambient>{r} {g} {b} 1</ambient>'
            f'<diffuse>{r} {g} {b} 1</diffuse></material></visual></link></model></sdf>')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('op', choices=['spawn', 'remove', 'status'])
    p.add_argument('--yaml', type=Path, default=Path(__file__).with_name('obstacles.yaml'))
    p.add_argument('--only', default='', help='comma list of short ids, e.g. N1,W2')
    a = p.parse_args()
    cfg = yaml.safe_load(a.yaml.read_text()); world = cfg['world']; obs = cfg['obstacles']
    if a.only:
        keep = {s.strip() for s in a.only.split(',') if s.strip()}
        obs = [o for o in obs if o['name'].split('_')[1] in keep]
    assert all(o['name'].startswith(PREFIX) for o in obs)
    t = Node()
    ok, scene = t.request(f'/world/{world}/scene/info', Empty(), Empty, Scene, 3000)
    if not ok:
        print(json.dumps({'error': 'scene service unavailable: check GZ_PARTITION matches the dashboard session'})); sys.exit(1)
    present = {m.name for m in scene.model}
    out = []; fail = False
    for o in obs:
        n = o['name']
        if a.op == 'status':
            out.append({'name': n, 'present': n in present}); continue
        if a.op == 'spawn':
            if n in present: out.append({'name': n, 'ack': True, 'note': 'already_present'}); continue
            ok, rep = t.request(f'/world/{world}/create', EntityFactory(sdf=sdf(o), allow_renaming=False), EntityFactory, Boolean, 4000)
        else:
            if n not in present: out.append({'name': n, 'ack': True, 'note': 'not_present'}); continue
            ok, rep = t.request(f'/world/{world}/remove', Entity(name=n, type=Entity.MODEL), Entity, Boolean, 4000)
        ack = bool(ok and rep.data); fail |= not ack; out.append({'name': n, 'op': a.op, 'ack': ack})
    print(json.dumps(out, ensure_ascii=False, indent=1)); sys.exit(2 if fail else 0)


if __name__ == '__main__':
    main()
