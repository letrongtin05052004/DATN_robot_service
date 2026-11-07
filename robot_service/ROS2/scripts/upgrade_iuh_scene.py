#!/usr/bin/env python3
"""Derive a photo-inspired scene with user-confirmed clear corridor widths.

Run with system Python + python3-pil. No network or Fuel assets are required.
The original SDF is retained. Inner block and world origin remain fixed;
outer room banks move outward to widen north/east/west corridors.
"""
import argparse
import math
import random
import xml.etree.ElementTree as ET
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / 'src/adam_bringup'
ASSETS = PACKAGE / 'meshes/iuh_scene'
URI = 'model://adam_bringup/meshes/iuh_scene/'
# User confirmed 2026-10-30: north=2.40, east/west=1.92; balcony unchanged.
WIDTHS = {'north': 2.40, 'west': 1.92, 'east': 1.92, 'south': 1.35}
THICKNESS = .15


def widen_layout(world):
    """Move room banks, preserving central block, wall thickness and door topology.

    Axis mapping is identity within the central block. Outside banks translate;
    longitudinal wall endpoints spanning corners extend to meet moved banks.
    A wall's thin axis is translated, never scaled.
    """
    dx = WIDTHS['east'] - 1.35
    dy = WIDTHS['north'] - 1.35

    def map_x(x):
        if x <= -11.5:
            return x-dx
        if x < -10:
            return -10+(x+10)*(1.5+dx)/1.5
        if x <= 10:
            return x
        if x < 11.5:
            return 10+(x-10)*(1.5+dx)/1.5
        return x+dx

    def map_y(y):
        if y <= 9.75:
            return y
        if y < 11.25:
            return 9.75+(y-9.75)*(1.5+dy)/1.5
        return y+dy

    building = world.find("model[@name='iuh_building_x03']")
    for link in building.findall('link'):
        pose = list(map(float, link.findtext('pose').split()))
        size = list(map(float, link.findtext('collision/geometry/box/size').split()))
        # All source walls are axis-aligned boxes in identity model pose.
        assert pose[3:] == [0, 0, 0]
        for axis, mapping in ((0, map_x), (1, map_y)):
            if size[axis] <= THICKNESS + 1e-6:
                pose[axis] = mapping(pose[axis])
            else:
                lo, hi = mapping(pose[axis]-size[axis]/2), mapping(pose[axis]+size[axis]/2)
                pose[axis], size[axis] = (lo+hi)/2, hi-lo
        link.find('pose').text = numbers(pose)
        for shape in ('collision', 'visual'):
            link.find(f'{shape}/geometry/box/size').text = numbers(size)
ROOMS = {
    'bcn_pho_b': ('PHÓ TRƯỞNG KHOA', 'X03.02B'),
    'bcn_pho_a': ('PHÓ TRƯỞNG KHOA', 'X03.02A'),
    'bcn_truong_khoa': ('TRƯỞNG KHOA', 'X03.01B'),
    'bcn_giao_vu': ('GIÁO VỤ KHOA', 'Secretary'),
    'west_co_dien_tu': ('PTN. CƠ ĐIỆN TỬ', 'X03.03'),
    'west_tu_dong_hoa': ('PTN. TỰ ĐỘNG HÓA', 'X03.04'),
    'west_khi_nen': ('KHÍ NÉN THỦY LỰC 1', 'X03.05'),
    'west_bm_cdt': ('BỘ MÔN CƠ ĐIỆN TỬ', 'X03.06'),
    'mid_north_x0307': ('PTN. NHÀ MÁY THÔNG MINH', 'X03.07'),
    'mid_west_x0307': ('PTN. NHÀ MÁY THÔNG MINH', 'X03.07'),
    'mid_west_x0308': ('PTH. CAD / CAM / CAE', 'X03.08'),
    'mid_west_x0309': ('PTH. CNC1', 'X03.09'),
    'east_do_luong': ('PTN. ĐO LƯỜNG', 'X03.10'),
    'east_cnc2': ('PTN. CNC2', 'X03.11'),
    'east_in_3d': ('PTN. IN3D / EDM', 'X03.12'),
}


def element(parent, tag, text=None, **attrs):
    node = ET.SubElement(parent, tag, attrs)
    if text is not None:
        node.text = str(text)
    return node


def numbers(values):
    return ' '.join(f'{v:.6f}' for v in values)


def material(visual, color, texture=None, roughness=.5, metalness=0):
    mat = element(visual, 'material')
    element(mat, 'ambient', numbers((*color, 1)))
    element(mat, 'diffuse', numbers((*color, 1)))
    workflow = element(element(mat, 'pbr'), 'metal')
    element(workflow, 'roughness', roughness)
    element(workflow, 'metalness', metalness)
    if texture:
        element(workflow, 'albedo_map', URI + texture)
    return mat


def box(parent, name, size, pose, color, texture=None, roughness=.5):
    vis = element(parent, 'visual', name=name)
    element(vis, 'pose', numbers((*pose, 0, 0, 0)))
    element(element(element(vis, 'geometry'), 'box'), 'size', numbers(size))
    material(vis, color, texture, roughness)
    return vis


def plane_mesh(name, width, height, repeat_x=1, repeat_y=1):
    """OBJ quad in XY, explicitly UV mapped for repeatable physical tile size."""
    (ASSETS / name).write_text(
        f'v {-width/2} {-height/2} 0\nv {width/2} {-height/2} 0\n'
        f'v {width/2} {height/2} 0\nv {-width/2} {height/2} 0\n'
        f'vt 0 0\nvt {repeat_x} 0\nvt {repeat_x} {repeat_y}\nvt 0 {repeat_y}\n'
        'vn 0 0 1\nf 1/1/1 2/2/1 3/3/1\nf 1/1/1 3/3/1 4/4/1\n'
    )


def mesh_visual(parent, name, mesh, pose, texture, roughness=.45):
    vis = element(parent, 'visual', name=name)
    element(vis, 'pose', numbers(pose))
    element(element(element(vis, 'geometry'), 'mesh'), 'uri', URI + mesh)
    material(vis, (1, 1, 1), texture, roughness)
    return vis


def textures():
    ASSETS.mkdir(parents=True, exist_ok=True)
    rng = random.Random(303)
    n = 1024
    # Four tiles per side: atlas length = 4 * 0.96 m. Procedural reference-inspired stone.
    im = Image.new('RGB', (n, n), (32, 35, 39))
    draw = ImageDraw.Draw(im)
    for i in range(4):
        for j in range(4):
            shade = rng.randrange(25, 39)
            draw.rectangle((i*256, j*256, (i+1)*256, (j+1)*256), fill=(shade, shade+2, shade+5))
    for _ in range(85):
        x, y = rng.randrange(n), rng.randrange(n)
        pts = [(x, y)]
        for step in range(rng.randrange(5, 20)):
            x += rng.randrange(8, 27)
            y += rng.randrange(-16, 23)
            pts.append((x, y))
        shade = rng.randrange(95, 170)
        draw.line(pts, fill=(shade, shade, shade-2), width=1)
    im = im.filter(ImageFilter.GaussianBlur(.35))
    draw = ImageDraw.Draw(im)
    for k in range(0, n, 256):
        draw.line((k, 0, k, n), fill=(107, 108, 107), width=2)
        draw.line((0, k, n, k), fill=(107, 108, 107), width=2)
    im.save(ASSETS / 'black_marble_tiles.png')
    im = Image.new('RGB', (256, 256), (194, 197, 196))
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, 255, 255), outline=(112, 120, 124), width=3)
    d.line((4, 4, 251, 4), fill=(230, 231, 229), width=2)
    im.save(ASSETS / 'ceiling_tile.png')
    for key, lines in ROOMS.items():
        im = Image.new('RGB', (768, 256), (22, 38, 86))
        d = ImageDraw.Draw(im)
        d.rectangle((5, 5, 762, 250), outline=(179, 188, 207), width=3)
        for y, text in zip((70, 157), lines):
            size = 42
            while True:
                font = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', size)
                if d.textlength(text, font=font) < 720 or size <= 16:
                    break
                size -= 1
            d.text((384, y), text, font=font, anchor='mm', fill=(247, 247, 248))
        im.save(ASSETS / f'sign_{key}.png')


def decorate_building(building):
    dark = (.13, .15, .17)
    for link in building.findall('link'):
        name = link.get('name')
        if not (name.startswith(('wall_north_corr', 'wall_west_corr', 'wall_east_corr',
                                 'wall_mid_', 'door_'))):
            continue
        original = link.find('visual')
        sx, sy, sz = map(float, original.findtext('geometry/box/size').split())
        # Same bounding box as original visual; all details fit inside wall thickness.
        link.remove(original)
        along_x = sx > sy
        length, thickness = (sx, sy) if along_x else (sy, sx)

        def panel(tag, length_, thick, height, along=0, z=0, color=dark, texture=None):
            size = (length_, thick, height) if along_x else (thick, length_, height)
            pose = (along, 0, z) if along_x else (0, along, z)
            return box(link, tag, size, pose, color, texture)

        panel('stone_base', length, thickness, .80, z=-sz/2+.4,
              color=(1, 1, 1), texture='black_marble_tiles.png')
        glass = panel('glazing', length, thickness*.84, sz-.8,
                      z=.4, color=(.60, .72, .73))
        # Mild tint; laser plane intersects opaque stone rather than transparent glass.
        element(glass, 'transparency', .22)
        panel('frosted_band', length, thickness*.94, .48, z=-.02,
              color=(.70, .78, .76))
        for z in (-.34, .28):
            panel('frost_stripe_' + str(z), length, thickness*.96, .035, z=z,
                  color=(.81, .85, .81))
        for i, z in enumerate((-.44, sz/2-.025)):
            panel(f'rail_{i}', length, thickness, .045, z=z)
        count = max(1, math.ceil(length / 1.2))
        for i in range(count+1):
            p = -length/2 + .018 + (length-.036)*i/count
            panel(f'mullion_{i}', .036, thickness, sz, along=p)
        if name.startswith('door_'):
            key = name[5:]
            # Both faces readable. Sign geometry remains inside original wall bounds.
            for side in (-1, 1):
                pose = ((0, side*(thickness/2-.001), .91, math.pi/2, 0,
                         0 if side < 0 else math.pi) if along_x else
                        (side*(thickness/2-.001), 0, .91, math.pi/2, 0,
                         math.pi/2 if side > 0 else -math.pi/2))
                mesh_visual(link, f'room_sign_{side}', 'sign.obj', pose,
                            f'sign_{key}.png')
            for side in (-1, 1):
                # Handle bars are within original door volume.
                h = box(link, f'handle_{side}',
                        (.025, .025, .32),
                        (.35 if along_x else side*.065,
                         side*.065 if along_x else .35, -.15), (.32, .34, .35))
    railing = building.find("link[@name='balcony_railing']")
    # The collision and envelope are retained; only the original solid visual is replaced.
    for v in railing.findall('visual'):
        railing.remove(v)
    length = float(railing.findtext('collision/geometry/box/size').split()[0])
    box(railing, 'railing_top', (length, .15, .05), (0, 0, .525), dark)
    box(railing, 'railing_bottom', (length, .12, .05), (0, 0, -.50), dark)
    count = math.ceil(length/.3)
    for i in range(count):
        box(railing, f'baluster_{i}', (.025, .08, 1.0),
            (-length/2+.05+i*(length-.1)/(count-1), 0, 0), dark)


def ceiling(world):
    model = element(world, 'model', name='iuh_visual_ceiling')
    element(model, 'static', 'true')
    link = element(model, 'link', name='ceiling')
    span = 2*(10+WIDTHS['east']+THICKNESS)
    side_center = 10+THICKNESS/2+WIDTHS['east']/2
    strips = [(0, 9.75+THICKNESS/2+WIDTHS['north']/2, span, WIDTHS['north']),
              (-side_center, -1.75, WIDTHS['west'], 23),
              (side_center, -1.75, WIDTHS['east'], 23), (0, -14, span, WIDTHS['south'])]
    for i, (x, y, sx, sy) in enumerate(strips):
        name = f'ceiling_{i}.obj'
        plane_mesh(name, sx, sy, sx/.6, sy/.6)
        mesh_visual(link, f'ceiling_{i}', name, (x, y, 2.53, math.pi, 0, 0),
                    'ceiling_tile.png', .9)
        count = max(1, round(max(sx, sy)/3.5))
        for j in range(count):
            px = x + (-sx/2+(j+.5)*sx/count if sx > sy else 0)
            py = y + (-sy/2+(j+.5)*sy/count if sy > sx else 0)
            vis = box(link, f'panel_{i}_{j}', (.58, .58, .025), (px, py, 2.50),
                      (.95, .97, 1))
            element(vis.find('material'), 'emissive', '.7 .73 .78 1')
            light = element(world, 'light', name=f'panel_light_{i}_{j}', type='point')
            element(light, 'pose', numbers((px, py, 2.35, 0, 0, 0)))
            element(light, 'diffuse', '.40 .43 .48 1')
            element(light, 'specular', '.12 .12 .12 1')
            element(light, 'cast_shadows', 'false')
            att = element(light, 'attenuation')
            for tag, val in [('range', 5), ('constant', 1), ('linear', .3), ('quadratic', .2)]:
                element(att, tag, val)


def obstacle(world):
    model = element(world, 'model', name='adam_dynamic_cart')
    # Scripted test object, not a human actor or a physically reactive vehicle.
    element(model, 'static', 'true')
    element(model, 'pose', '2 10.8 0 0 0 0')
    link = element(model, 'link', name='cart')
    collision = element(link, 'collision', name='cart_collision')
    element(collision, 'pose', '0 0 .5 0 0 0')
    element(element(element(collision, 'geometry'), 'box'), 'size', '.5 .42 1.0')
    box(link, 'body', (.5, .42, .8), (0, 0, .5), (.16, .32, .58))
    box(link, 'top', (.5, .42, .04), (0, 0, .92), (.76, .78, .79))
    for x in (-.17, .17):
        for y in (-.15, .15):
            box(link, f'wheel_{x}_{y}', (.10, .08, .16), (x, y, .08), (.05, .05, .06))
    plugin = element(model, 'plugin', filename='gz-sim-pose-publisher-system',
                     name='gz::sim::systems::PosePublisher')
    element(plugin, 'publish_model_pose', 'true')
    element(plugin, 'use_pose_vector_msg', 'true')
    element(plugin, 'update_frequency', '10')


def generate(source, output, dynamic=False, roof=True):
    tree = ET.parse(source)
    world = tree.getroot().find('world')
    # Default scene is clean for SLAM. Keep the optional moving cart only in
    # the explicitly selected dynamic variant; never bake test boxes into maps.
    for model in list(world.findall('model')):
        if model.get('name', '').startswith('obstacle_box_'):
            world.remove(model)
    widen_layout(world)
    scene = world.find('scene')
    scene.find('ambient').text = '.38 .40 .43 1'
    scene.find('background').text = '.78 .84 .90 1'
    # Keep shadows disabled for deterministic GPU LiDAR performance on integrated GPUs.
    ground = world.find("model[@name='ground_plane']/link")
    for vis in ground.findall('visual'):
        ground.remove(vis)
    mesh_visual(ground, 'marble_floor', 'floor.obj', (0, 0, .001, 0, 0, 0),
                'black_marble_tiles.png', .28)
    decorate_building(world.find("model[@name='iuh_building_x03']"))
    ceiling(world)
    if not roof:
        # Retain lights, hide only the overhead model in the overview variant.
        world.remove(world.find("model[@name='iuh_visual_ceiling']"))
    if dynamic:
        obstacle(world)
    # Sensor cameras and the GUI are separate renderers. Give the GUI the same
    # scene lighting and a useful starting pose rather than the global default.
    gui = ET.parse(PACKAGE/'config/iuh_gui_template.xml').getroot()
    view = gui.find("plugin[@filename='MinimalScene']")
    view.find('camera_pose').text = ('7.1 11.025 1.45 0 0 3.141592654' if roof else
                                     '27 -33 30 0 0.60 2.2')
    view.find('ambient_light').text = '.38 .40 .43'
    view.find('background_color').text = '.78 .84 .90'
    world.append(gui)
    ET.indent(tree, space='  ')
    tree.write(output, encoding='utf-8', xml_declaration=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=PACKAGE/'worlds/iuh_x03_world.sdf')
    args = parser.parse_args()
    textures()
    plane_mesh('floor.obj', 60, 60, 60/3.84, 60/3.84)
    plane_mesh('sign.obj', .70, .235)
    for name, dynamic, roof in [('iuh_x03_realistic.sdf', False, True),
                                ('iuh_x03_realistic_overview.sdf', False, False),
                                ('iuh_x03_dynamic.sdf', True, True)]:
        path = PACKAGE/'worlds'/name
        generate(args.source, path, dynamic, roof)
        print(path)


if __name__ == '__main__':
    main()
