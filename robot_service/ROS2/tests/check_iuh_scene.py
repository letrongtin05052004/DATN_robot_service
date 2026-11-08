#!/usr/bin/env python3
"""Regression checks for collision, coordinate and resource preservation."""
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT/'src/adam_bringup'
WORLD = PACKAGE/'worlds'
BASELINE = ROOT/'docs/gazebo_upgrade_20261030/baseline_geometry.json'


def normalized(node):
    return (node.tag, tuple(sorted(node.attrib.items())), (node.text or '').strip(),
            tuple(normalized(child) for child in node))


def collision_records(world):
    return {(m.get('name'), l.get('name')):
            (m.findtext('pose', '0 0 0 0 0 0'), l.findtext('pose', '0 0 0 0 0 0'),
             tuple(normalized(c) for c in l.findall('collision')))
            for m in world.findall('model') for l in m.findall('link') if l.findall('collision')}


class SceneTest(unittest.TestCase):
    def test_clean_world_has_no_test_obstacles(self):
        for filename in ('iuh_x03_realistic.sdf', 'iuh_x03_realistic_overview.sdf'):
            names = [m.get('name') for m in ET.parse(WORLD/filename).findall('world/model')]
            self.assertFalse(any(n.startswith('obstacle_') or n == 'adam_dynamic_cart' for n in names))

    def test_scan_route_stays_in_widened_corridors(self):
        spec = importlib.util.spec_from_file_location('survey', ROOT/'scripts/scan_iuh_clean_map.py')
        module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
        previous = (0., 0.)
        for x, y, _ in module.route():
            self.assertLessEqual(math.dist(previous, (x,y)), 2.000001)
            wx, wy = 8-x, 10.5-y
            safe = ((-11.695 <= wx <= 11.695 and 10.125 <= wy <= 11.925) or
                    (-11.695 <= wx <= -10.375 and -14.375 <= wy <= 11.925) or
                    (10.375 <= wx <= 11.695 and -14.375 <= wy <= 11.925) or
                    (-11.695 <= wx <= 11.695 and -14.375 <= wy <= -13.625))
            self.assertTrue(safe, (wx,wy))
            previous = x,y

    def test_survey_recenters_only_observed_free_cells(self):
        from types import SimpleNamespace
        spec = importlib.util.spec_from_file_location('survey', ROOT/'scripts/scan_iuh_clean_map.py')
        module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
        grid = SimpleNamespace(info=SimpleNamespace(resolution=.05,width=100,height=100,
            origin=SimpleNamespace(position=SimpleNamespace(x=0.,y=0.))), data=[-1]*10000)
        for iy in range(56,84):
            for ix in range(100):grid.data[iy*100+ix]=0
        for ix in range(100):
            grid.data[55*100+ix]=100
            grid.data[84*100+ix]=100
        x,y,c = module.center_in_observed_corridor(grid,2.,4.5,math.pi)
        self.assertEqual(x,2.);self.assertAlmostEqual(y,3.5);self.assertEqual(c,y)
        # An open crossing is not a new corridor center; retain previous centering.
        grid.data=[0]*10000
        _,y,_=module.center_in_observed_corridor(grid,2.,4.5,math.pi,3.5)
        self.assertEqual(y,3.5)
        # A different leg may have the same heading (e.g. final return).
        # Never inherit the west-corridor x=19 center for a short Home x=0 leg.
        x,_,_=module.center_in_observed_corridor(grid,0.,2.,math.pi/2,19.)
        self.assertEqual(x,0.)

    def test_mapping_controller_and_goal_checker_agree(self):
        import yaml
        params=yaml.safe_load((PACKAGE/'config/nav2_iuh_mapping.yaml').read_text())
        controller=params['controller_server']['ros__parameters']
        self.assertEqual(controller['general_goal_checker']['xy_goal_tolerance'],
                         controller['FollowPath']['xy_goal_tolerance'])

    def test_centered_profile_preserves_collision_and_heading_checks(self):
        import yaml
        params=yaml.safe_load((PACKAGE/'config/nav2_iuh_centered.yaml').read_text())
        controller=params['controller_server']['ros__parameters']
        follow=controller['FollowPath']
        self.assertEqual(follow['plugin'],'nav2_rotation_shim_controller::RotationShimController')
        self.assertEqual(follow['primary_controller'],'nav2_mppi_controller::MPPIController')
        self.assertTrue(follow['rotate_to_goal_heading'])
        self.assertTrue(follow['rotate_to_heading_once'])
        cost_critic = follow.get('CostCritic') or follow['CostDiagCritic']
        self.assertTrue(cost_critic['consider_footprint'])
        collision_cost = cost_critic.get('collision_cost', cost_critic.get('critical_cost', 0.))
        self.assertGreaterEqual(collision_cost, 1000.)
        self.assertLessEqual(follow['vx_max'],.60)
        self.assertLessEqual(controller['general_goal_checker']['yaw_goal_tolerance'],.035)
        self.assertLessEqual(controller['general_goal_checker']['xy_goal_tolerance'],.06)
        for name in ['local_costmap','global_costmap']:
            layer=params[name][name]['ros__parameters']
            self.assertTrue(layer['obstacle_layer']['enabled'])
            self.assertGreaterEqual(layer['inflation_layer']['inflation_radius'],1.2)
            self.assertLess(layer['dynamic_prediction']['mark_cost'],253)
            self.assertEqual(layer['footprint_padding'],.01)
        self.assertEqual(params['collision_monitor']['ros__parameters']['cmd_vel_out_topic'],'cmd_vel')
        self.assertLessEqual(params['behavior_server']['ros__parameters']['min_rotational_vel'],.08)

    def test_sim_encoder_calibration_keeps_physical_geometry(self):
        import subprocess
        import yaml
        calibration=yaml.safe_load((PACKAGE/'config/sim_encoder_calibration.yaml').read_text())
        source=ROOT/'src/adam_description/urdf/adam.urdf.xacro'
        import shutil
        if shutil.which('xacro') is None:
            self.skipTest('Source Jazzy to expand calibrated robot')
        out=subprocess.check_output(['xacro',str(source),
            'sim_wheel_separation:='+str(calibration['wheel_separation']),
            'sim_wheel_radius:='+str(calibration['wheel_radius'])],text=True)
        robot=ET.fromstring(out)
        diff=robot.find("gazebo/plugin[@name='gz::sim::systems::DiffDrive']")
        self.assertAlmostEqual(float(diff.findtext('wheel_separation')),calibration['wheel_separation'])
        self.assertAlmostEqual(float(diff.findtext('wheel_radius')),calibration['wheel_radius'])
        self.assertEqual(robot.find("link[@name='left_wheel_link']/collision/geometry/cylinder").get('radius'),'0.05')
        self.assertEqual(robot.find("joint[@name='left_wheel_joint']/origin").get('xyz'),'0 0.2 0')
        self.assertEqual(len(robot.findall("gazebo/plugin[@name='gz::sim::systems::DiffDrive']")),1)

    def test_fused_mapping_has_single_odom_tf_source(self):
        import yaml,subprocess,shutil
        bridge=yaml.safe_load((PACKAGE/'config/ros_gz_mapping_bridge.yaml').read_text())
        self.assertFalse(any(x['ros_topic_name']=='/tf' for x in bridge))
        self.assertFalse(any(x['ros_topic_name']=='/odom' for x in bridge))
        self.assertTrue(any(x['ros_topic_name']=='/wheel/odom' for x in bridge))
        self.assertTrue(any(x['ros_topic_name']=='/imu/data' for x in bridge))
        params=yaml.safe_load((PACKAGE/'config/ekf_mapping.yaml').read_text())['ekf_filter_node']['ros__parameters']
        self.assertTrue(params['publish_tf']);self.assertTrue(params['imu0_relative'])
        self.assertFalse(any(params['odom0_config'][:6]))
        self.assertTrue(params['odom0_config'][6]);self.assertTrue(params['imu0_config'][5])
        if shutil.which('xacro'):
            out=subprocess.check_output(['xacro',str(ROOT/'src/adam_description/urdf/adam.urdf.xacro'),
                                         'sim_fused_odometry:=true'],text=True)
            robot=ET.fromstring(out)
            diff=robot.find("gazebo/plugin[@name='gz::sim::systems::DiffDrive']")
            self.assertEqual(diff.findtext('tf_topic'),'/wheel/tf_unused')
            self.assertEqual(diff.findtext('odom_topic'),'/wheel/odom')
            self.assertIsNotNone(robot.find("gazebo/sensor[@name='adam_mapping_imu']"))

    def test_gui_camera_matches_corridor_preview(self):
        for name in ('iuh_x03_realistic.sdf', 'iuh_x03_dynamic.sdf'):
            view = ET.parse(WORLD/name).find("world/gui/plugin[@filename='MinimalScene']")
            self.assertIsNotNone(view)
            self.assertEqual(view.findtext('engine'), 'ogre2')
            pose = list(map(float, view.findtext('camera_pose').split()))
            self.assertEqual(pose[:3], [7.1, 11.025, 1.45])
            self.assertAlmostEqual(pose[5], math.pi, places=8)
        view = ET.parse(WORLD/'iuh_x03_realistic_overview.sdf').find(
            "world/gui/plugin[@filename='MinimalScene']")
        self.assertGreater(float(view.findtext('camera_pose').split()[2]), 20)

    def test_launch_isolates_default_gazebo_sessions(self):
        try:
            from launch import LaunchContext
            from launch.actions import DeclareLaunchArgument
            from launch.utilities import perform_substitutions
        except ImportError:
            self.skipTest('Source Jazzy to validate launch behavior')
        import runpy
        from unittest.mock import patch
        generate = runpy.run_path(str(PACKAGE/'launch/sim.launch.py'))['generate_launch_description']
        def default_partition():
            action = next(x for x in generate().entities
                          if isinstance(x, DeclareLaunchArgument) and x.name == 'gz_partition')
            return perform_substitutions(LaunchContext(), action.default_value)
        with patch.dict(os.environ, {'GZ_PARTITION': ''}):
            first, second = default_partition(), default_partition()
            self.assertTrue(first.startswith('adam_'))
            self.assertNotEqual(first, second)
        with patch.dict(os.environ, {'GZ_PARTITION': 'chosen_partition'}):
            self.assertEqual(default_partition(), 'chosen_partition')

    def test_controller_executable(self):
        # colcon --symlink-install preserves source mode; ros2 run needs executable permission.
        self.assertTrue(os.access(ROOT/'scripts/iuh_dynamic_obstacle.py', os.X_OK))

    def test_source_unchanged(self):
        expected = json.loads(BASELINE.read_text())['source_sha256']
        self.assertEqual(hashlib.sha256((WORLD/'iuh_x03_world.sdf').read_bytes()).hexdigest(), expected)

    def test_collisions_and_coordinates(self):
        original = ET.parse(WORLD/'iuh_x03_world.sdf').find('world')
        before = collision_records(original)
        before = {k:v for k,v in before.items() if not k[0].startswith('obstacle_box_')}
        for name in ('iuh_x03_realistic.sdf', 'iuh_x03_realistic_overview.sdf', 'iuh_x03_dynamic.sdf'):
            with self.subTest(world=name):
                world = ET.parse(WORLD/name).find('world')
                self.assertEqual(world.get('name'), original.get('name'))
                after = collision_records(world)
                self.assertEqual(set(before), set(after)-{('adam_dynamic_cart', 'cart')})
                for key, record in before.items():
                    if key[0] != 'iuh_building_x03':
                        self.assertEqual(after[key], record, key)
                for key in before:
                    after.pop(key)
                self.assertEqual(set(after), {('adam_dynamic_cart', 'cart')} if 'dynamic' in name else set())
                self.assertEqual(normalized(world.find('physics')), normalized(original.find('physics')))
                self.assertEqual([normalized(x) for x in world.findall('plugin')],
                                 [normalized(x) for x in original.findall('plugin')])

    def test_measured_widths_and_fixed_inner_block(self):
        for filename in ('iuh_x03_realistic.sdf', 'iuh_x03_realistic_overview.sdf', 'iuh_x03_dynamic.sdf'):
            b = ET.parse(WORLD/filename).find("world/model[@name='iuh_building_x03']")
            def p(name, axis):
                return float(b.find(f"link[@name='{name}']/pose").text.split()[axis])
            self.assertAlmostEqual(p('wall_north_corr_1', 1)-p('wall_mid_north_1', 1)-.15, 2.4)
            self.assertAlmostEqual(p('wall_mid_west_1', 0)-p('wall_west_corr_1', 0)-.15, 1.92)
            self.assertAlmostEqual(p('wall_east_corr_1', 0)-p('wall_mid_east', 0)-.15, 1.92)
            self.assertAlmostEqual(p('wall_mid_south', 1)-p('balcony_railing', 1)-.15, 1.35)
            original = ET.parse(WORLD/'iuh_x03_world.sdf').find("world/model[@name='iuh_building_x03']")
            for link in original.findall('link'):
                if link.get('name').startswith(('wall_mid_', 'door_mid_', 'div_mid_')):
                    changed = b.find(f"link[@name='{link.get('name')}']")
                    for tag in ('pose', 'collision/geometry/box/size'):
                        self.assertEqual(list(map(float, link.findtext(tag).split())),
                                         list(map(float, changed.findtext(tag).split())))
            for link in b.findall('link'):
                size = list(map(float, link.findtext('collision/geometry/box/size').split()))
                self.assertAlmostEqual(min(size[:2]), .15)

    def test_measured_map_matches_open_corridor(self):
        from PIL import Image
        import yaml
        config = yaml.safe_load((PACKAGE/'maps/iuh_x03_measured.yaml').read_text())
        im = Image.open(PACKAGE/'maps'/config['image'])
        def pixel(x, y):
            ix = int((x-config['origin'][0])/config['resolution'])
            iy = im.height-1-int((y-config['origin'][1])/config['resolution'])
            return im.getpixel((ix, iy))
        for xy in ((8, 10.5), (8, 11.8), (-11.7, 0), (11.7, 0), (0, -14), (4.5, 10.3), (1, 10.7)):
            self.assertEqual(pixel(*xy), 254, xy)
        for xy in ((8, 12.3), (-12.07, 0), (12.07, 0), (0, -14.75)):
            self.assertEqual(pixel(*xy), 0, xy)
        params = yaml.safe_load((PACKAGE/'config/nav2_iuh_measured.yaml').read_text())
        self.assertEqual(params['amcl']['ros__parameters']['initial_pose']['x'], 8.)
        for name in ('local_costmap', 'global_costmap'):
            self.assertTrue(params[name][name]['ros__parameters']['obstacle_layer']['scan']['inf_is_valid'])

        # Confirm all four corridors remain connected after moving/lengthening corners.
        from collections import deque
        def cell(x, y):
            return (int((x-config['origin'][0])/config['resolution']),
                    im.height-1-int((y-config['origin'][1])/config['resolution']))
        start = cell(8, 10.5)
        queue, visited = deque([start]), {start}
        while queue:
            x, y = queue.popleft()
            for p in ((x-1, y), (x+1, y), (x, y-1), (x, y+1)):
                if (p not in visited and 0 <= p[0] < im.width and 0 <= p[1] < im.height
                        and im.getpixel(p) == 254):
                    visited.add(p)
                    queue.append(p)
        for xy in ((8, 11.8), (-11.035, 0), (11.035, 0), (0, -14)):
            self.assertIn(cell(*xy), visited, xy)

    def test_outer_wall_and_door_seams(self):
        b = ET.parse(WORLD/'iuh_x03_realistic.sdf').find("world/model[@name='iuh_building_x03']")
        for prefixes, axis in ((('wall_north_corr_', 'door_bcn_'), 0),
                               (('wall_west_corr_', 'door_west_'), 1),
                               (('wall_east_corr_', 'door_east_'), 1)):
            spans = []
            for link in b.findall('link'):
                if link.get('name').startswith(prefixes):
                    p = float(link.findtext('pose').split()[axis])
                    s = float(link.findtext('collision/geometry/box/size').split()[axis])
                    spans.append((p-s/2, p+s/2))
            spans.sort()
            for prev, nxt in zip(spans, spans[1:]):
                self.assertAlmostEqual(prev[1], nxt[0], places=5)

    def test_resources_and_names(self):
        for path in WORLD.glob('iuh_x03_*.sdf'):
            world = ET.parse(path).find('world')
            for node in world.iter():
                if node.tag in ('uri', 'albedo_map'):
                    uri = node.text
                    self.assertTrue(uri.startswith('model://adam_bringup/'), uri)
                    self.assertTrue((PACKAGE/uri.removeprefix('model://adam_bringup/')).is_file(), uri)
                children = [c.get('name') for c in node if c.get('name')]
                self.assertEqual(len(children), len(set(children)), (path, node.tag))

    def test_dynamic_path_inside_original_corridor(self):
        spec = importlib.util.spec_from_file_location('cart', ROOT/'scripts/iuh_dynamic_obstacle.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        previous = None
        for i in range(1201):
            x, y = module.cart_position(i*.1)
            self.assertGreaterEqual(x-.25, -11.425)
            self.assertLessEqual(x+.25, 11.425)
            self.assertGreater(y-.21, 9.825)
            self.assertLess(y+.21, 11.175)
            self.assertLessEqual(x+.25, 6.75)  # Keeps default spawn x=8 clear.
            world = ET.parse(WORLD/'iuh_x03_world.sdf').find('world') if i == 0 else world
            for model in world.findall('model'):
                mp = list(map(float, model.findtext('pose', '0 0 0 0 0 0').split()))
                for link in model.findall('link'):
                    lp = list(map(float, link.findtext('pose', '0 0 0 0 0 0').split()))
                    for collision in link.findall('collision'):
                        size = collision.findtext('geometry/box/size')
                        if size is None:
                            continue
                        sx, sy, _ = map(float, size.split())
                        self.assertTrue(abs(x-mp[0]-lp[0]) > .25+sx/2 or
                                        abs(y-mp[1]-lp[1]) > .21+sy/2,
                                        f'Cart overlaps {model.get("name")}/{link.get("name")} at {x,y}')
            if previous is not None:
                self.assertLessEqual(math.dist((x, y), previous)/.1, .158)
            previous = x, y


if __name__ == '__main__':
    unittest.main()
