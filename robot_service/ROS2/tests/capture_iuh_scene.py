#!/usr/bin/env python3
"""Capture actual Gazebo camera images; adds/removes a collision-free inspection camera.

Requires a running upgraded world and the same GZ_PARTITION. Does not move ADAM.
"""
import argparse
import math
from pathlib import Path
import subprocess
import threading
import time


def service(name, req_type, req):
    result = subprocess.run(['gz', 'service', '-s', '/world/iuh_x03_world/'+name,
                             '--reqtype', 'gz.msgs.'+req_type, '--reptype', 'gz.msgs.Boolean',
                             '--timeout', '3000', '--req', req],
                            capture_output=True, text=True, timeout=6)
    if result.returncode or 'data: true' not in result.stdout:
        raise RuntimeError(result.stderr or result.stdout or 'Gazebo request failed')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', type=Path, required=True)
    args = parser.parse_args()
    from gz.transport13 import Node
    from gz.msgs10.image_pb2 import Image
    from PIL import Image as PILImage, ImageDraw
    args.output_dir.mkdir(parents=True, exist_ok=True)
    node = Node()
    lock = threading.Lock()
    state = {'image': None, 'count': 0}

    def callback(msg):
        with lock:
            state['image'] = PILImage.frombytes('RGB', (msg.width, msg.height), msg.data)
            state['count'] += 1

    node.subscribe(Image, '/adam_scene_inspection', callback)
    sdf = '''<sdf version="1.8"><model name="adam_scene_inspection_camera">
      <static>true</static><pose>7.1 10.5 1.45 0 0 3.14159265</pose>
      <link name="camera_link"><sensor name="camera" type="camera">
        <always_on>true</always_on><update_rate>2</update_rate><topic>/adam_scene_inspection</topic>
        <camera><horizontal_fov>1.35</horizontal_fov><image><width>960</width><height>640</height>
          <format>R8G8B8</format></image><clip><near>0.05</near><far>80</far></clip>
        </camera></sensor></link></model></sdf>'''
    import json
    service('create', 'EntityFactory', 'sdf: '+json.dumps(sdf))
    shots = []
    try:
        for name, x, y, yaw in [('corridor_render', 7.1, 11.025, math.pi),
                                ('west_render', -11.035, 8, -math.pi/2),
                                ('east_render', 11.035, 8, -math.pi/2),
                                ('balcony_render', 8, -14, math.pi)]:
            service('set_pose', 'Pose',
                    f'name: "adam_scene_inspection_camera" position: {{x:{x}, y:{y}, z:1.45}} '
                    'orientation: {z:%s, w:%s}' % (math.sin(yaw/2), math.cos(yaw/2)))
            with lock:
                start = state['count']
            deadline = time.monotonic()+20
            while time.monotonic() < deadline:
                time.sleep(.05)
                with lock:
                    if state['count'] >= start+3:
                        im = state['image'].copy()
                        break
            else:
                raise RuntimeError('No fresh Gazebo camera image in 20 s')
            im.save(args.output_dir/(name+'.png'))
            shots.append((name, im))
            print(name, flush=True)
    finally:
        service('remove', 'Entity', 'name: "adam_scene_inspection_camera" type: MODEL')
    sheet = PILImage.new('RGB', (1280, 900), '#eeeeee')
    d = ImageDraw.Draw(sheet)
    for i, (name, im) in enumerate(shots):
        x, y = (i%2)*640, (i//2)*450
        im = im.resize((640, 426))
        sheet.paste(im, (x, y+24))
        d.text((x+10, y+5), name.replace('_render', '').replace('_', ' ').upper(), fill='#182656')
    sheet.save(args.output_dir/'gazebo_preview.jpg', quality=93)


if __name__ == '__main__':
    main()
