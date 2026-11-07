#!/usr/bin/env python3
"""Generate a separate ground-truth map from the widened world's collisions.

This is a simulation map, not a SLAM measurement. Coordinates are Gazebo world
coordinates; the matching AMCL profile initializes at the unchanged spawn pose.
"""
import math
from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np
from PIL import Image
import yaml

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT/'src/adam_bringup'


def main():
    world = ET.parse(PACKAGE/'worlds/iuh_x03_realistic.sdf').find('world')
    building = world.find("model[@name='iuh_building_x03']")

    def center(name, axis):
        return float(building.find(f"link[@name='{name}']/pose").text.split()[axis])

    left, right = center('wall_west_corr_1', 0), center('wall_east_corr_1', 0)
    north, south = center('wall_north_corr_1', 1), center('balcony_railing', 1)
    inner_left, inner_right = center('wall_mid_west_1', 0), center('wall_mid_east', 0)
    inner_top, inner_bottom = center('wall_mid_north_1', 1), center('wall_mid_south', 1)
    t = .075
    rectangles = [(left+t, right-t, inner_top+t, north-t),
                  (left+t, inner_left-t, south+t, north-t),
                  (inner_right+t, right-t, south+t, north-t),
                  (left+t, right-t, south+t, inner_bottom-t)]
    resolution = .05
    origin = (-22., -20.)
    width, height = 880, 840
    xs = origin[0]+(np.arange(width)+.5)*resolution
    ys = origin[1]+(np.arange(height)+.5)*resolution
    pixels = np.full((height, width), 205, dtype=np.uint8)
    for x0, x1, y0, y1 in rectangles:
        mask = ((ys[:, None] >= y0) & (ys[:, None] <= y1) &
                (xs[None, :] >= x0) & (xs[None, :] <= x1))
        pixels[mask] = 254
    # Conservative cell-overlap rasterization of source static collision boxes.
    for model in world.findall('model'):
        if model.get('name') == 'adam_dynamic_cart':
            continue
        mp = list(map(float, model.findtext('pose', '0 0 0 0 0 0').split()))
        for link in model.findall('link'):
            lp = list(map(float, link.findtext('pose', '0 0 0 0 0 0').split()))
            for collision in link.findall('collision'):
                size = collision.findtext('geometry/box/size')
                if size is None:
                    continue
                cp = list(map(float, collision.findtext('pose', '0 0 0 0 0 0').split()))
                assert mp[3:] == lp[3:] == cp[3:] == [0, 0, 0]
                x, y, z = (mp[i]+lp[i]+cp[i] for i in range(3))
                sx, sy, sz = map(float, size.split())
                if not z-sz/2 <= .265 <= z+sz/2:
                    continue
                mask = ((abs(ys[:, None]-y) <= sy/2+resolution/2) &
                        (abs(xs[None, :]-x) <= sx/2+resolution/2))
                pixels[mask] = 0
    output = PACKAGE/'maps/iuh_x03_measured'
    image = Image.fromarray(np.flipud(pixels))
    image.save(output.with_suffix('.pgm'))
    image.save(output.with_suffix('.png'))
    output.with_suffix('.yaml').write_text(yaml.safe_dump({
        'image': output.with_suffix('.pgm').name, 'mode': 'trinary',
        'resolution': resolution, 'origin': [*origin, 0.],
        'negate': 0, 'occupied_thresh': .65, 'free_thresh': .196,
    }, sort_keys=False))
    params = yaml.safe_load((PACKAGE/'config/nav2_params.yaml').read_text())
    params['amcl']['ros__parameters']['initial_pose'] = dict(x=8., y=10.5, z=0., yaw=math.pi)
    params['map_server']['ros__parameters']['yaml_filename'] = str(output.with_suffix('.yaml'))
    # In the wider corridor, more beams return +inf beyond the 12 m sensor range.
    # Treat those returns as free-space rays so departing obstacles can be cleared.
    for name in ('local_costmap', 'global_costmap'):
        params[name][name]['ros__parameters']['obstacle_layer']['scan']['inf_is_valid'] = True
    (PACKAGE/'config/nav2_iuh_measured.yaml').write_text(
        '# Generated simulation profile: measured map, world-frame AMCL pose, valid infinite clearing rays.\n'+
        yaml.safe_dump(params, sort_keys=False, allow_unicode=True))
    print('Generated', output.with_suffix('.yaml'), 'and matching AMCL profile')


if __name__ == '__main__':
    main()
