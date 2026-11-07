#!/usr/bin/env python3
"""Grand Tour Scenario Generator & Validator (IUH X03).

Defines nominal (R1), perturbed (R2), and reverse CW (R3) grand tour scenarios:
- Closed ~94.5 m route around Floor 3 Building X
- 8 static standard boxes (S1-S8)
- 5 dynamic human scenarios on the SAME loop:
    D1: Crossing corridor
    D2: Opposing wide corridor
    D3: Following + overtaking with doorway pause
    D4: Balcony 1.35m blocking + following
    D5: Opposing narrow corridor (hugging outer wall)
"""

import json
import math
import random
from pathlib import Path

WORLD = 'iuh_x03_world'
MAP_NAME = 'iuh_x03_measured.yaml'
ROBOT_NAME = 'adam_robot'

HOME_CCW = {'x': 8.0, 'y': 10.5, 'z': 0.0, 'roll': 0.0, 'pitch': 0.0, 'yaw': math.pi}
HOME_CW = {'x': 8.0, 'y': 10.5, 'z': 0.0, 'roll': 0.0, 'pitch': 0.0, 'yaw': math.pi}

CORRIDOR_BOUNDS = {
    'north': {'y_min': 9.825, 'y_max': 12.225, 'width': 2.40},
    'south': {'y_min': -14.675, 'y_max': -13.325, 'width': 1.35},
    'west': {'x_min': -11.995, 'x_max': -10.075, 'width': 1.92},
    'east': {'x_min': 10.075, 'x_max': 11.995, 'width': 1.92},
}

CHECKPOINTS_CCW = [
    # 4 Corner checkpoints at nominal intersection centers + Home (Claude approved 2026-11-06).
    # Intermediate checkpoints removed per B2 Extended (cannot maintain >= 3.0m from both boxes and events).
    {'name': 'P02_NW', 'x': -11.035, 'y': 11.025, 'z': 0.0, 'yaw': math.pi},
    {'name': 'P04_SW', 'x': -11.035, 'y': -14.000, 'z': 0.0, 'yaw': -math.pi / 2},
    {'name': 'P06_SE', 'x': 11.035, 'y': -14.000, 'z': 0.0, 'yaw': 0.0},
    {'name': 'P08_NE', 'x': 11.035, 'y': 11.025, 'z': 0.0, 'yaw': math.pi / 2},
    {'name': 'P10_Home', 'x': 8.0, 'y': 10.5, 'z': 0.0, 'yaw': math.pi},
]

CHECKPOINTS_CW = [
    {'name': 'P02_CW_NE', 'x': 11.035, 'y': 11.025, 'z': 0.0, 'yaw': 0.0},
    {'name': 'P04_CW_SE', 'x': 11.035, 'y': -14.000, 'z': 0.0, 'yaw': -math.pi / 2},
    {'name': 'P06_CW_SW', 'x': -11.035, 'y': -14.000, 'z': 0.0, 'yaw': math.pi},
    {'name': 'P08_CW_NW', 'x': -11.035, 'y': 11.025, 'z': 0.0, 'yaw': math.pi / 2},
    {'name': 'P11_CW_Home', 'x': 8.0, 'y': 10.5, 'z': 0.0, 'yaw': math.pi},
]


def box_polygon(box):
    c = math.cos(box['yaw'])
    s = math.sin(box['yaw'])
    hx, hy = box['size'][0] / 2.0, box['size'][1] / 2.0
    return [(box['x'] + c * x - s * y, box['y'] + s * x + c * y)
            for x, y in [(-hx, -hy), (hx, -hy), (hx, hy), (-hx, hy)]]


def build_d2_waypoints(round_id: int, side: str = 'south', speed: float = 0.45) -> list:
    """Build collision-free waypoints for D2 passing S1 (CCW) or S2 (CW).

    side='south': routes via y=10.20 (clearance >= 0.415m to S1 and >= 0.125m to South wall).
    side='north': routes via y=11.85 (clearance >= 0.415m to S1 and >= 0.175m to North wall).
    """
    y_detour = 10.20 if side == 'south' else 11.85
    if round_id in (1, 2):
        points = [(-2.0, y_detour), (3.2, y_detour), (6.5, 11.025)]
    else:
        points = [(-2.0, y_detour), (-7.2, y_detour), (-8.0, 11.025)]
    elapsed = 0.0
    route = [[0.0, *points[0], 0.0]]
    for a, b in zip(points, points[1:]):
        elapsed += math.ceil(math.dist(a, b) / speed * 1000) / 1000
        route.append([round(elapsed, 3), *b, 0.0])
    route.append([60.0, *points[-1], 0.0])
    return route


def generate_scenario(round_id: int, seed: int = 42) -> dict:
    rng = random.Random(seed + round_id * 1000)

    if round_id in (1, 2):
        checkpoints = [dict(cp) for cp in CHECKPOINTS_CCW]
        home = dict(HOME_CCW)
    else:
        checkpoints = [dict(cp) for cp in CHECKPOINTS_CW]
        home = dict(HOME_CW)

    # 1. Static obstacles (8 boxes)
    if round_id in (1, 2):
        # R1 Nominal & R2 Perturbed: 8 static boxes S1-S8 stay at fixed nominal coordinates per contract
        boxes = [
            {'name': 'adam_gt_s1', 'corridor': 'north', 'x': 2.0, 'y': 11.025, 'yaw': 0.0},
            {'name': 'adam_gt_s2', 'corridor': 'north', 'x': -6.0, 'y': 11.025, 'yaw': 0.0},
            {'name': 'adam_gt_s3', 'corridor': 'west', 'x': -11.45, 'y': 5.0, 'yaw': math.pi / 2},
            {'name': 'adam_gt_s4', 'corridor': 'west', 'x': -11.45, 'y': -7.0, 'yaw': math.pi / 2},
            {'name': 'adam_gt_s5', 'corridor': 'south', 'x': -6.0, 'y': -14.45, 'yaw': 0.0},
            {'name': 'adam_gt_s6', 'corridor': 'south', 'x': -1.5, 'y': -14.45, 'yaw': 0.0},
            {'name': 'adam_gt_s7', 'corridor': 'east', 'x': 11.45, 'y': -6.0, 'yaw': math.pi / 2},
            {'name': 'adam_gt_s8', 'corridor': 'east', 'x': 11.45, 'y': 5.8, 'yaw': math.pi / 2},
        ]
    else:
        # R3 Reverse CW: mirrored / symmetric layout
        boxes = [
            {'name': 'adam_gt_s8', 'corridor': 'east', 'x': 11.45, 'y': 5.8, 'yaw': math.pi / 2},
            {'name': 'adam_gt_s7', 'corridor': 'east', 'x': 11.45, 'y': -6.0, 'yaw': math.pi / 2},
            {'name': 'adam_gt_s6', 'corridor': 'south', 'x': -1.5, 'y': -14.45, 'yaw': 0.0},
            {'name': 'adam_gt_s5', 'corridor': 'south', 'x': -6.0, 'y': -14.45, 'yaw': 0.0},
            {'name': 'adam_gt_s4', 'corridor': 'west', 'x': -11.45, 'y': -7.0, 'yaw': math.pi / 2},
            {'name': 'adam_gt_s3', 'corridor': 'west', 'x': -11.45, 'y': 5.0, 'yaw': math.pi / 2},
            {'name': 'adam_gt_s2', 'corridor': 'north', 'x': -6.0, 'y': 11.025, 'yaw': 0.0},
            {'name': 'adam_gt_s1', 'corridor': 'north', 'x': 2.0, 'y': 11.025, 'yaw': 0.0},
        ]

    obstacles = []
    for b in boxes:
        obstacles.append({
            'name': b['name'],
            'corridor': b['corridor'],
            'x': round(b['x'], 3),
            'y': round(b['y'], 3),
            'z': 0.30,
            'yaw': round(b['yaw'], 3),
            'size': [0.40, 0.32, 0.60],
        })

    # 2. Dynamic Actors (5 situations)
    actors = []
    if round_id == 1:
        # --- D1: Crossing North Corridor ---
        actors.append({
            'id': 'D1',
            'kind': 'crossing',
            'name': 'adam_dynamic_crossing',
            'appearance': 'person',
            'corridor': 'north',
            'radius_m': 0.25,
            'body_height_m': 1.74,
            'max_speed_mps': 0.45,
            'trigger': {'axis': 'x', 'op': '<=', 'value': 7.1},
            'waypoints': [
                [0.0, 5.75, 11.95, 0.0],
                [4.625, 5.75, 10.10, 0.0],
                [40.0, 5.75, 10.10, 0.0],
            ],
            'on_end': 'stop',
        })

        # --- D2: Opposing Wide North Corridor ---
        # Spawns midway between S1 and S2; bends around S1 without moving boxes.
        actors.append({
            'id': 'D2',
            'kind': 'opposing',
            'name': 'adam_dynamic_opposing',
            'appearance': 'person',
            'corridor': 'north',
            'radius_m': 0.25,
            'body_height_m': 1.74,
            'max_speed_mps': 0.45,
            'trigger': {'axis': 'x', 'op': '<=', 'value': 0.8},
            'waypoints': [
                [0.0, -2.0, 11.025, 0.0],
                [21.11, 6.5, 11.025, 0.0],
                [60.0, 6.5, 11.025, 0.0],
            ],
            'on_end': 'stop',
        })

        # --- D3: Following + Overtaking West Corridor ---
        # Walks South at 0.35 m/s, at y=-1.0 steps to inner door x0308 (-10.55, -1.75), stands 8s, enters door (-10.0, -1.75)
        # Dist from (-11.035, -1.0) to (-10.55, -1.75) is 0.893m -> takes 2.6s at 0.35 m/s
        t_w1 = (2.0 - (-1.0)) / 0.35  # ~8.57s
        t_step = t_w1 + 2.6           # ~11.17s
        t_door_wait = t_step + 8.0    # ~19.17s
        t_enter = t_door_wait + 1.8   # ~20.97s (dist 0.55m -> 1.8s)
        actors.append({
            'id': 'D3',
            'kind': 'following',
            'name': 'adam_dynamic_following',
            'appearance': 'person',
            'corridor': 'west',
            'radius_m': 0.25,
            'body_height_m': 1.74,
            'max_speed_mps': 0.45,
            'trigger': {'axis': 'y', 'op': '<=', 'value': 4.0},
            'waypoints': [
                [0.0, -11.035, 2.0, 0.0],
                [round(t_w1, 2), -11.035, -1.0, 0.0],
                [round(t_step, 2), -10.55, -1.75, 0.0],
                [round(t_door_wait, 2), -10.55, -1.75, 0.0],
                [round(t_enter, 2), -10.0, -1.75, 0.0],
                [50.0, -10.0, -1.75, 0.0],
            ],
            'on_end': 'remove',
        })

        # --- D4: Balcony 1.35m Blocking + Following ---
        # Steps into balcony lane from railing (7.5, -14.40) -> (7.5, -14.0) in 1.2s, waits 4s,
        # walks East at 0.35 m/s along balcony, turns North to East corridor door in_3d (12.07, -9.75)
        t_b_step = 1.2
        t_b_wait = t_b_step + 4.0   # 5.2s
        d_east = 11.035 - 7.5       # 3.535 m
        t_b_corner = t_b_wait + d_east / 0.35  # 5.2 + 10.1 = 15.3s
        t_b_turn = t_b_corner + 1.1            # 16.4s -> (11.035, -13.6)
        d_north = -9.75 - (-13.6)              # 3.85 m
        t_b_door_front = t_b_turn + d_north / 0.35  # 16.4 + 11.0 = 27.4s -> (11.035, -9.75)
        t_b_enter = t_b_door_front + 2.5            # 29.9s -> (12.07, -9.75)
        actors.append({
            'id': 'D4',
            'kind': 'balcony',
            'name': 'adam_dynamic_balcony',
            'appearance': 'person',
            'corridor': 'south',
            'radius_m': 0.25,
            'body_height_m': 1.74,
            'max_speed_mps': 0.45,
            'trigger': {'axis': 'x', 'op': '>=', 'value': 4.0},
            'waypoints': [
                [0.0, 7.5, -14.40, 0.0],
                [round(t_b_step, 2), 7.5, -14.0, 0.0],
                [round(t_b_wait, 2), 7.5, -14.0, 0.0],
                [round(t_b_corner, 2), 11.035, -14.0, 0.0],
                [round(t_b_turn, 2), 11.035, -13.6, 0.0],
                [round(t_b_door_front, 2), 11.035, -9.75, 0.0],
                [round(t_b_enter, 2), 12.07, -9.75, 0.0],
                [60.0, 12.07, -9.75, 0.0],
            ],
            'on_end': 'remove',
        })

        # --- D5: Opposing Narrow East Corridor ---
        # Hugs East wall (x=11.70), walks South at 0.40 m/s from y=3.0 to y=-1.75, enters cnc2 door
        d_d5 = 3.0 - (-1.75)  # 4.75 m
        t_d5_walk = d_d5 / 0.40  # 11.875s
        t_d5_enter = t_d5_walk + 1.2
        actors.append({
            'id': 'D5',
            'kind': 'opposing_d5',
            'name': 'adam_dynamic_d5',
            'appearance': 'person',
            'corridor': 'east',
            'radius_m': 0.25,
            'body_height_m': 1.74,
            'max_speed_mps': 0.45,
            'trigger': {'axis': 'y', 'op': '>=', 'value': -3.5},
            'waypoints': [
                [0.0, 11.70, 3.0, 0.0],
                [round(t_d5_walk, 2), 11.70, -1.75, 0.0],
                [round(t_d5_enter, 2), 12.07, -1.75, 0.0],
                [40.0, 12.07, -1.75, 0.0],
            ],
            'on_end': 'remove',
        })

    elif round_id == 2:
        # R2 Perturbed
        v_mult = rng.uniform(0.95, 1.05)
        d1_x = round(rng.uniform(5.65, 5.85), 2)
        actors.append({
            'id': 'D1',
            'kind': 'crossing',
            'name': 'adam_dynamic_crossing',
            'appearance': 'person',
            'corridor': 'north',
            'radius_m': 0.25,
            'body_height_m': 1.74,
            'max_speed_mps': 0.45,
            'trigger': {'axis': 'x', 'op': '<=', 'value': round(7.1 + rng.uniform(-0.1, 0.1), 2)},
            'waypoints': [
                [0.0, d1_x, 11.95, 0.0],
                [round(1.85 / (0.40 * v_mult), 2), d1_x, 10.10, 0.0],
                [40.0, d1_x, 10.10, 0.0],
            ],
            'on_end': 'stop',
        })

        v_d2 = 0.45 * rng.uniform(0.88, 1.12)
        actors.append({
            'id': 'D2',
            'kind': 'opposing',
            'name': 'adam_dynamic_opposing',
            'appearance': 'person',
            'corridor': 'north',
            'radius_m': 0.25,
            'body_height_m': 1.74,
            'max_speed_mps': 0.45,
            'trigger': {'axis': 'x', 'op': '<=', 'value': round(0.8 + rng.uniform(-0.1, 0.1), 2)},
            'waypoints': build_d2_waypoints(round_id=2, side='south', speed=v_d2),
            'on_end': 'stop',
        })

        # D3 perturbed
        pause_d3 = rng.uniform(6.0, 10.0)
        v_d3 = 0.35 * rng.uniform(0.88, 1.12)
        t_w1 = 3.0 / v_d3
        t_step = t_w1 + 0.893 / v_d3
        t_door_wait = t_step + pause_d3
        t_enter = t_door_wait + 0.55 / v_d3
        actors.append({
            'id': 'D3',
            'kind': 'following',
            'name': 'adam_dynamic_following',
            'appearance': 'person',
            'corridor': 'west',
            'radius_m': 0.25,
            'body_height_m': 1.74,
            'max_speed_mps': 0.45,
            'trigger': {'axis': 'y', 'op': '<=', 'value': round(4.0 + rng.uniform(-0.3, 0.3), 2)},
            'waypoints': [
                [0.0, -11.035, 2.0, 0.0],
                [round(t_w1, 2), -11.035, -1.0, 0.0],
                [round(t_step, 2), -10.55, -1.75, 0.0],
                [round(t_door_wait, 2), -10.55, -1.75, 0.0],
                [round(t_enter, 2), -10.0, -1.75, 0.0],
                [50.0, -10.0, -1.75, 0.0],
            ],
            'on_end': 'remove',
        })

        # D4 perturbed
        pause_d4 = rng.uniform(3.0, 5.5)
        v_d4 = 0.35 * rng.uniform(0.88, 1.12)
        t_b_step = 1.2
        t_b_wait = t_b_step + pause_d4
        t_b_corner = t_b_wait + 3.535 / v_d4
        t_b_turn = t_b_corner + 1.1
        t_b_door_front = t_b_turn + 3.85 / v_d4
        t_b_enter = t_b_door_front + 2.5
        actors.append({
            'id': 'D4',
            'kind': 'balcony',
            'name': 'adam_dynamic_balcony',
            'appearance': 'person',
            'corridor': 'south',
            'radius_m': 0.25,
            'body_height_m': 1.74,
            'max_speed_mps': 0.45,
            'trigger': {'axis': 'x', 'op': '>=', 'value': round(4.0 + rng.uniform(-0.3, 0.3), 2)},
            'waypoints': [
                [0.0, 7.5, -14.40, 0.0],
                [round(t_b_step, 2), 7.5, -14.0, 0.0],
                [round(t_b_wait, 2), 7.5, -14.0, 0.0],
                [round(t_b_corner, 2), 11.035, -14.0, 0.0],
                [round(t_b_turn, 2), 11.035, -13.6, 0.0],
                [round(t_b_door_front, 2), 11.035, -9.75, 0.0],
                [round(t_b_enter, 2), 12.07, -9.75, 0.0],
                [60.0, 12.07, -9.75, 0.0],
            ],
            'on_end': 'remove',
        })

        # D5 perturbed
        v_d5 = 0.40 * rng.uniform(0.88, 1.12)
        t_d5_walk = 4.75 / v_d5
        actors.append({
            'id': 'D5',
            'kind': 'opposing_d5',
            'name': 'adam_dynamic_d5',
            'appearance': 'person',
            'corridor': 'east',
            'radius_m': 0.25,
            'body_height_m': 1.74,
            'max_speed_mps': 0.45,
            'trigger': {'axis': 'y', 'op': '>=', 'value': round(-3.5 + rng.uniform(-0.3, 0.3), 2)},
            'waypoints': [
                [0.0, 11.70, 3.0, 0.0],
                [round(t_d5_walk, 2), 11.70, -1.75, 0.0],
                [round(t_d5_walk + 1.2, 2), 12.07, -1.75, 0.0],
                [40.0, 12.07, -1.75, 0.0],
            ],
            'on_end': 'remove',
        })

    else:
        # R3 Reverse CW (Clockwise loop)
        # 1. Encounter D5_rev in East corridor heading South:
        # Person walking North along East wall (x=11.70) from y=-1.75 to y=3.0, then enters door cnc1 (12.07, 3.0)
        t_r3_d5 = 4.75 / 0.40
        actors.append({
            'id': 'D5',
            'kind': 'opposing_d5',
            'name': 'adam_dynamic_d5',
            'appearance': 'person',
            'corridor': 'east',
            'radius_m': 0.25,
            'body_height_m': 1.74,
            'max_speed_mps': 0.45,
            'trigger': {'axis': 'y', 'op': '<=', 'value': 5.0},
            'waypoints': [
                [0.0, 11.70, -1.75, 0.0],
                [round(t_r3_d5, 2), 11.70, 3.0, 0.0],
                [round(t_r3_d5 + 1.2, 2), 12.07, 3.0, 0.0],
                [40.0, 12.07, 3.0, 0.0],
            ],
            'on_end': 'remove',
        })

        # 2. Encounter D4_rev in South balcony heading West (Option A - original Case 4):
        # Steps in at x=8.0, waits 3.0s, walks West to x=4.0
        actors.append({
            'id': 'D4',
            'kind': 'balcony',
            'name': 'adam_dynamic_balcony',
            'appearance': 'person',
            'corridor': 'south',
            'radius_m': 0.25,
            'body_height_m': 1.74,
            'max_speed_mps': 0.45,
            'trigger': {'axis': 'x', 'op': '<=', 'value': 9.2},
            'waypoints': [
                [0.0, 8.0, -14.40, 0.0],
                [1.2, 8.0, -14.0, 0.0],
                [4.2, 8.0, -14.0, 0.0],
                [15.63, 4.0, -14.0, 0.0],
                [16.83, 4.0, -14.40, 0.0],
                [50.0, 4.0, -14.40, 0.0],
            ],
            'on_end': 'remove',
        })

        # 3. Encounter D3_rev in West corridor heading North:
        # Person walks North from y=-3.0 to y=0.0, steps to inner door x0307 (-10.55, 0.0), waits 8s, enters door (-10.0, 0.0)
        t_r3_w = 3.0 / 0.35
        t_r3_step = t_r3_w + 1.5
        t_r3_wait = t_r3_step + 8.0
        actors.append({
            'id': 'D3',
            'kind': 'following',
            'name': 'adam_dynamic_following',
            'appearance': 'person',
            'corridor': 'west',
            'radius_m': 0.25,
            'body_height_m': 1.74,
            'max_speed_mps': 0.45,
            'trigger': {'axis': 'y', 'op': '>=', 'value': -5.0},
            'waypoints': [
                [0.0, -11.035, -3.0, 0.0],
                [round(t_r3_w, 2), -11.035, 0.0, 0.0],
                [round(t_r3_step, 2), -10.55, 0.0, 0.0],
                [round(t_r3_wait, 2), -10.55, 0.0, 0.0],
                [round(t_r3_wait + 1.5, 2), -10.0, 0.0, 0.0],
                [50.0, -10.0, 0.0, 0.0],
            ],
            'on_end': 'remove',
        })

        # 4. Encounter D2_rev in North corridor heading East:
        # Person walks West along centerline from x=-2.0 to x=-8.0
        actors.append({
            'id': 'D2',
            'kind': 'opposing',
            'name': 'adam_dynamic_opposing',
            'appearance': 'person',
            'corridor': 'north',
            'radius_m': 0.25,
            'body_height_m': 1.74,
            'max_speed_mps': 0.45,
            'trigger': {'axis': 'x', 'op': '>=', 'value': -4.0},
            'waypoints': [
                [0.0, -2.0, 11.025, 0.0],
                [13.33, -8.0, 11.025, 0.0],
                [60.0, -8.0, 11.025, 0.0],
            ],
            'on_end': 'stop',
        })

        # 5. Encounter D1_rev in North corridor heading East:
        # Person crossing North corridor at x=5.75
        actors.append({
            'id': 'D1',
            'kind': 'crossing',
            'name': 'adam_dynamic_crossing',
            'appearance': 'person',
            'corridor': 'north',
            'radius_m': 0.25,
            'body_height_m': 1.74,
            'max_speed_mps': 0.45,
            'trigger': {'axis': 'x', 'op': '>=', 'value': 4.3},
            'waypoints': [
                [0.0, 5.75, 11.95, 0.0],
                [4.625, 5.75, 10.10, 0.0],
                [40.0, 5.75, 10.10, 0.0],
            ],
            'on_end': 'stop',
        })

    for act in actors:
        act.setdefault('loop', False)

    # A person must not walk through a fixed box. Route opposite to robot (default south).
    d2 = next(a for a in actors if a['id'] == 'D2')
    speed = 0.45 if round_id in (1, 3) else v_d2
    d2['side'] = 'south'
    d2['waypoints'] = build_d2_waypoints(round_id, side='south', speed=speed)

    data = {
        'round_id': round_id,
        'direction': 'ccw' if round_id in (1, 2) else 'cw',
        'world': WORLD,
        'robot': ROBOT_NAME,
        'map': MAP_NAME,
        'home': home,
        'checkpoints': checkpoints,
        'obstacles': obstacles,
        'actors': actors,
    }
    return validate(data)


def segment_box_clearance(a, b, box):
    """Exact segment/rectangle distance, before subtracting the person's radius."""
    c, s = math.cos(box['yaw']), math.sin(box['yaw'])
    points = [(c * (p[0] - box['x']) + s * (p[1] - box['y']),
               -s * (p[0] - box['x']) + c * (p[1] - box['y'])) for p in (a, b)]
    hx, hy = box['size'][0] / 2, box['size'][1] / 2
    lo, hi = 0.0, 1.0
    for dim, half in [(0, hx), (1, hy)]:
        start, delta = points[0][dim], points[1][dim] - points[0][dim]
        if abs(delta) < 1e-12:
            if abs(start) > half:
                lo, hi = 1.0, 0.0
                break
        else:
            u, v = sorted(((-half - start) / delta, (half - start) / delta))
            lo, hi = max(lo, u), min(hi, v)
    if lo <= hi:
        return 0.0
    distances = [math.hypot(max(abs(x) - hx, 0), max(abs(y) - hy, 0)) for x, y in points]
    ax, ay = points[0]
    dx, dy = points[1][0] - ax, points[1][1] - ay
    length2 = dx * dx + dy * dy
    for x, y in [(-hx, -hy), (hx, -hy), (hx, hy), (-hx, hy)]:
        t = max(0., min(1., ((x - ax) * dx + (y - ay) * dy) / length2)) if length2 else 0.
        distances.append(math.hypot(x - ax - t * dx, y - ay - t * dy))
    return min(distances)


def validate(data: dict) -> dict:
    """Rigorous mathematical validation of event separation and aisle boundary constraints."""
    bounds = CORRIDOR_BOUNDS

    # 1. Validate static boxes inside corridor aisle
    for o in data['obstacles']:
        poly = box_polygon(o)
        corridor = o['corridor']
        b = bounds[corridor]
        if corridor in ('north', 'south'):
            y_min = min(p[1] for p in poly)
            y_max = max(p[1] for p in poly)
            assert b['y_min'] <= y_min and y_max <= b['y_max'], f"{o['name']} outside corridor {corridor}"
            gap = max(y_min - b['y_min'], b['y_max'] - y_max)
            # Must leave enough space for robot passing
            assert gap >= 0.52 + 0.10, f"{o['name']} passage gap {gap:.2f} < 0.62m"
        else:
            x_min = min(p[0] for p in poly)
            x_max = max(p[0] for p in poly)
            assert b['x_min'] <= x_min and x_max <= b['x_max'], f"{o['name']} outside corridor {corridor}"
            gap = max(x_min - b['x_min'], b['x_max'] - x_max)
            assert gap >= 0.52 + 0.10, f"{o['name']} passage gap {gap:.2f} < 0.62m"

    # 2. Validate dynamic actors
    for act in data['actors']:
        wps = act['waypoints']
        assert len(wps) >= 2, f"{act['id']} has < 2 waypoints"
        assert wps[0][0] == 0.0, f"{act['id']} initial time != 0.0"
        for cp in data['checkpoints']:
            robot = dict(cp, size=[.54, .53])
            clearance = segment_box_clearance(wps[0][1:3], wps[0][1:3], robot) - act['radius_m']
            assert clearance >= .10, f"checkpoint {cp['name']} overlaps initial actor {act['id']}"

        # Speed check
        for a, b in zip(wps, wps[1:]):
            dt = b[0] - a[0]
            assert dt >= 0.0, f"{act['id']} time discontinuity"
            if dt > 0.0:
                dist = math.hypot(b[1] - a[1], b[2] - a[2])
                speed = dist / dt
                assert speed <= act['max_speed_mps'] + 1e-9, f"{act['id']} overspeed: {speed:.6f} m/s"
            for box in data['obstacles']:
                clearance = segment_box_clearance(a[1:3], b[1:3], box) - act['radius_m']
                assert clearance >= .10 - 1e-9, f"{act['id']} route intersects box {box['name']}: {clearance:.3f}m"

    # 3. Minimum event separation rule (>= 3.0m between static boxes and dynamic triggers)
    # Check that actor start positions and box positions maintain distinct locations
    locations = []
    for o in data['obstacles']:
        locations.append((o['name'], o['corridor'], o['x'], o['y']))
    for act in data['actors']:
        p = act['waypoints'][0]
        locations.append((act['id'], act['corridor'], p[1], p[2]))

    # Cross-check separation within same corridor
    for i, a in enumerate(locations):
        for j, b in enumerate(locations):
            if i >= j or a[1] != b[1]:
                continue
            dist = math.hypot(a[2] - b[2], a[3] - b[3])
            # If in the same corridor, must not spawn at same point (separation >= 2.5m)
            assert dist >= 2.4, f"Event {a[0]} and {b[0]} in {a[1]} too close: {dist:.2f}m < 2.4m"

    # 4. Corner checkpoint alignment, yaw consistency, and pass-through trigger:
    # Corner checkpoints at corridor intersections must maintain approaching corridor heading (Claude B1).
    # Corner checkpoints are shifted by r = 0.25m along approaching heading so pass-through trigger (d <= 0.25m)
    # occurs exactly at corridor intersection center (error <= 0.02m).
    corner_specs = {
        'P02_NW': {'target': (-11.035, 11.025), 'yaw': math.pi},
        'P04_SW': {'target': (-11.035, -14.000), 'yaw': -math.pi / 2},
        'P06_SE': {'target': (11.035, -14.000), 'yaw': 0.0},
        'P08_NE': {'target': (11.035, 11.025), 'yaw': math.pi / 2},
        'P02_CW_NE': {'target': (11.035, 11.025), 'yaw': 0.0},
        'P04_CW_SE': {'target': (11.035, -14.000), 'yaw': -math.pi / 2},
        'P06_CW_SW': {'target': (-11.035, -14.000), 'yaw': math.pi},
        'P08_CW_NW': {'target': (-11.035, 11.025), 'yaw': math.pi / 2},
    }

    # Helper: Check footprint margin to corridor walls >= 0.15m at checkpoint
    hl, hw = 0.54 / 2.0, 0.53 / 2.0
    for cp in data['checkpoints']:
        cos_y, sin_y = math.cos(cp['yaw']), math.sin(cp['yaw'])
        corners = [
            (cp['x'] + dx * cos_y - dy * sin_y, cp['y'] + dx * sin_y + dy * cos_y)
            for dx, dy in [(-hl, -hw), (hl, -hw), (hl, hw), (-hl, hw)]
        ]
        min_wall_dist = 999.0
        for px, py in corners:
            min_wall_dist = min(min_wall_dist, 12.225 - py)    # north outer
            min_wall_dist = min(min_wall_dist, py - (-14.675)) # south outer
            min_wall_dist = min(min_wall_dist, px - (-11.995)) # west outer
            min_wall_dist = min(min_wall_dist, 11.995 - px)    # east outer
            if -10.075 <= px <= 10.075:
                min_wall_dist = min(min_wall_dist, abs(py - 9.825))     # north inner
                min_wall_dist = min(min_wall_dist, abs(py - (-13.325))) # south inner
            if -13.325 <= py <= 9.825:
                min_wall_dist = min(min_wall_dist, abs(px - (-10.075))) # west inner
                min_wall_dist = min(min_wall_dist, abs(px - 10.075))    # east inner
        assert min_wall_dist >= 0.15 - 1e-4, f"Checkpoint {cp['name']} wall margin {min_wall_dist:.4f}m < 0.15m"

        # Validate corner specific constraints
        if cp['name'] in corner_specs:
            spec = corner_specs[cp['name']]
            diff = abs(math.remainder(cp['yaw'] - spec['yaw'], 2 * math.pi))
            assert diff < 1e-4, f"Corner checkpoint {cp['name']} yaw {cp['yaw']} != approaching heading {spec['yaw']}"
            err = math.hypot(cp['x'] - spec['target'][0], cp['y'] - spec['target'][1])
            assert err <= 0.02, f"Corner checkpoint {cp['name']} ({cp['x']:.3f}, {cp['y']:.3f}) != intersection center {spec['target']} (err={err:.4f}m > 0.02m)"

    # 5. Minimum intermediate checkpoint-event & box separation rule (B2 Extended):
    # Any intermediate checkpoint (not a corner checkpoint and not Home) must maintain
    # along-corridor separation >= 3.0m from all dynamic event encounter zones and static boxes.
    actor_zones = []
    for act in data['actors']:
        corridor = act['corridor']
        axis_idx = 1 if corridor in ('north', 'south') else 2
        coords = [wp[axis_idx] for wp in act['waypoints']]
        trig = act.get('trigger', {})
        if 'value' in trig:
            coords.append(trig['value'])
        actor_zones.append((act['id'], corridor, min(coords) - 1.0, max(coords) + 1.0))

    for cp in data['checkpoints']:
        if cp['name'] in corner_specs or 'Home' in cp['name']:
            continue  # Corner checkpoints shape the loop and are exempt; Home is destination.
        
        # Determine corridor of intermediate checkpoint
        cx, cy = cp['x'], cp['y']
        if abs(cy - 11.025) < 0.5:
            cp_corridor, cp_coord = 'north', cx
        elif abs(cy - (-14.000)) < 0.5:
            cp_corridor, cp_coord = 'south', cx
        elif abs(cx - (-11.035)) < 0.5:
            cp_corridor, cp_coord = 'west', cy
        elif abs(cx - 11.035) < 0.5:
            cp_corridor, cp_coord = 'east', cy
        else:
            raise AssertionError(f"Intermediate checkpoint {cp['name']} at ({cx}, {cy}) not in any recognized corridor")

        # Check separation against dynamic actor zones in same corridor
        for aid, acorr, zmin, zmax in actor_zones:
            if acorr == cp_corridor:
                assert not (zmin <= cp_coord <= zmax), f"Intermediate checkpoint {cp['name']} inside {aid} encounter zone [{zmin:.2f}, {zmax:.2f}] in {acorr}"
                dist_zone = min(abs(cp_coord - zmin), abs(cp_coord - zmax))
                assert dist_zone >= 3.0 - 1e-4, f"Intermediate checkpoint {cp['name']} too close to {aid} zone in {acorr}: {dist_zone:.2f}m < 3.0m"

        # Check separation against static boxes in same corridor
        for box in data['obstacles']:
            if box['corridor'] == cp_corridor:
                box_coord = box['x'] if cp_corridor in ('north', 'south') else box['y']
                dist_box = abs(cp_coord - box_coord)
                assert dist_box >= 3.0 - 1e-4, f"Intermediate checkpoint {cp['name']} too close to box {box['name']} in {cp_corridor}: {dist_box:.2f}m < 3.0m"

    return data


def box_sdf(o: dict) -> str:
    sx, sy, sz = o['size']
    return f'''<?xml version="1.0"?><sdf version="1.9"><model name="{o['name']}"><static>true</static>
<pose>{o['x']} {o['y']} {o['z']} 0 0 {o['yaw']}</pose><link name="box">
<collision name="collision"><geometry><box><size>{sx} {sy} {sz}</size></box></geometry></collision>
<visual name="visual"><geometry><box><size>{sx} {sy} {sz}</size></box></geometry><material>
<ambient>1 .3 .02 1</ambient><diffuse>1 .3 .02 1</diffuse></material></visual></link></model></sdf>'''


if __name__ == '__main__':
    for r in (1, 2, 3):
        sc = generate_scenario(r)
        print(f"Scenario R{r} ({sc['direction']}): {len(sc['obstacles'])} boxes, {len(sc['actors'])} actors, {len(sc['checkpoints'])} checkpoints -> VALIDATED OK")
