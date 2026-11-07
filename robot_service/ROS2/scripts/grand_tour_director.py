#!/usr/bin/env python3
"""Grand Tour Director: Spawns static boxes and dynamic actors, manages triggers and logs events."""

import argparse
import json
import math
import os
import signal
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

from grand_tour_scenario import generate_scenario, box_sdf, build_d2_waypoints
from dynamic_scenarios import TransportClient, model_sdf

import rclpy
from rclpy.node import Node
from rclpy.parameter import Parameter
from gz.transport13 import Node as GzNode
from gz.msgs10.pose_v_pb2 import Pose_V


class GrandTourDirector(Node):
    def __init__(self, scenario_data: dict, events_path: Path):
        super().__init__('grand_tour_director', parameter_overrides=[Parameter('use_sim_time', value=True)])
        self.scenario = scenario_data
        self.events_path = events_path
        self.events_path.parent.mkdir(parents=True, exist_ok=True)
        self.event_file = self.events_path.open('w')

        self.pose_lock = threading.Lock()
        self.world_pose = None
        self.gz = GzNode()
        self.pose_topic = f"/world/{self.scenario['world']}/dynamic_pose/info"
        if not self.gz.subscribe(Pose_V, self.pose_topic, self.on_world_pose):
            raise RuntimeError('World pose subscription failed')

        self.client = TransportClient()
        self.actors = {act['name']: dict(act) for act in self.scenario['actors']}
        self.triggered = set()
        self.cleared = set()
        self.removed = set()
        self.onset_times = {}

        self.robot_pose = None
        self.running = True
        self.direction = self.scenario.get('direction', 'ccw')
        self.visited_corridors = set()

        # Clean existing models first
        self.cleanup_existing_models()

        # Spawn obstacles and actors
        self.spawn_all()
        time.sleep(1.0)

        # Timer loop at 10Hz
        self.timer = self.create_timer(0.1, self.director_step)
        self.log_event('director_initialized', round_id=self.scenario.get('round_id', 1), direction=self.scenario.get('direction', 'ccw'))
        self.get_logger().info(f"Grand Tour Director initialized for Round {self.scenario.get('round_id', 1)}")

    def log_event(self, kind: str, **kwargs):
        sim_s = self.get_clock().now().nanoseconds * 1e-9
        record = {'kind': kind, 'sim_seconds': round(sim_s, 3), **kwargs}
        self.event_file.write(json.dumps(record, ensure_ascii=False) + '\n')
        self.event_file.flush()

    def cleanup_existing_models(self):
        scene_models = []
        for attempt in range(5):
            try:
                scene_models = [m['name'] for m in self.client.call('scene')]
                break
            except Exception as e:
                self.get_logger().warn(f"Waiting for Gazebo scene service (attempt {attempt+1}/5): {e}")
                time.sleep(1.0)

        to_remove = [
            'adam_dynamic_crossing', 'adam_dynamic_opposing', 'adam_dynamic_following',
            'adam_dynamic_balcony', 'adam_dynamic_d5'
        ] + [f'adam_gt_s{i}' for i in range(1, 9)]

        for name in to_remove:
            if name in scene_models:
                try:
                    self.client.call('remove', name=name)
                    self.get_logger().info(f"Removed existing model: {name}")
                except Exception as e:
                    self.get_logger().warn(f"Failed to remove {name}: {e}")

    def spawn_all(self):
        # 1. Spawn static boxes
        for ob in self.scenario['obstacles']:
            sdf_str = box_sdf(ob)
            try:
                self.client.call('spawn', name=ob['name'], sdf=sdf_str)
                self.get_logger().info(f"Spawned box: {ob['name']} at ({ob['x']}, {ob['y']})")
                self.log_event('box_spawned', name=ob['name'], x=ob['x'], y=ob['y'], corridor=ob['corridor'])
            except Exception as e:
                self.get_logger().error(f"Failed to spawn box {ob['name']}: {e}")
                raise

        # 2. Spawn dynamic actors (initially disabled)
        for act in self.scenario['actors']:
            sdf_str = model_sdf(act)
            try:
                self.client.call('spawn', name=act['name'], sdf=sdf_str)
                self.get_logger().info(f"Spawned actor: {act['name']} ({act['id']}) at {act['waypoints'][0][1:3]}")
                self.log_event('actor_spawned', id=act['id'], name=act['name'], spawn=act['waypoints'][0][1:3])
            except Exception as e:
                self.get_logger().error(f"Failed to spawn actor {act['name']}: {e}")
                raise

    def on_world_pose(self, msg):
        for p in msg.pose:
            if p.name != self.scenario['robot']:
                continue
            q = p.orientation
            yaw = math.atan2(2 * (q.w * q.z + q.x * q.y), 1 - 2 * (q.y * q.y + q.z * q.z))
            stamp = msg.header.stamp.sec + msg.header.stamp.nsec * 1e-9
            with self.pose_lock:
                self.world_pose = (p.position.x, p.position.y, yaw, stamp, time.monotonic())

    def get_robot_pose(self):
        with self.pose_lock:
            p = self.world_pose
        now = self.get_clock().now().nanoseconds * 1e-9
        return p[:3] if p and time.monotonic() - p[4] <= 1.0 and abs(now - p[3]) <= .30 else None

    def director_step(self):
        if not self.running:
            return

        pose = self.get_robot_pose()
        if pose is None:
            return
        rx, ry, ryaw = pose
        self.robot_pose = pose
        now_sim = self.get_clock().now().nanoseconds * 1e-9

        # Track visited corridors for sequence gating
        if ry >= 9.8 and rx < 9.0:
            self.visited_corridors.add('north')
        if ry <= -13.0:
            self.visited_corridors.add('south')
        if rx <= -9.8:
            self.visited_corridors.add('west')
        if rx >= 9.8 and ry < 10.0:
            self.visited_corridors.add('east')

        # Check triggers for un-triggered actors
        for name, act in self.actors.items():
            act_id = act['id']
            if name not in self.triggered:
                # Corridor constraint check
                corridor = act.get('corridor')
                in_corridor = True
                if corridor == 'north' and ry < 9.8:
                    in_corridor = False
                elif corridor == 'south' and ry > -13.0:
                    in_corridor = False
                elif corridor == 'west' and rx > -9.8:
                    in_corridor = False
                elif corridor == 'east' and rx < 9.8:
                    in_corridor = False

                # Sequence constraint to prevent premature triggers at Home or wrong order
                if in_corridor:
                    if self.direction == 'cw':
                        if corridor == 'north' and 'west' not in self.visited_corridors:
                            in_corridor = False
                        elif corridor == 'west' and 'south' not in self.visited_corridors:
                            in_corridor = False
                        elif corridor == 'south' and 'east' not in self.visited_corridors:
                            in_corridor = False
                    elif self.direction == 'ccw':
                        if corridor == 'east' and 'south' not in self.visited_corridors:
                            in_corridor = False
                        elif corridor == 'south' and 'west' not in self.visited_corridors:
                            in_corridor = False
                        elif corridor == 'west' and 'north' not in self.visited_corridors:
                            in_corridor = False

                if not in_corridor:
                    continue

                trig = act['trigger']
                axis = trig['axis']
                val = trig['value']
                op = trig['op']
                pos_val = rx if axis == 'x' else ry

                satisfied = False
                if op == '<=' and pos_val <= val:
                    satisfied = True
                elif op == '>=' and pos_val >= val:
                    satisfied = True

                if satisfied:
                    self.triggered.add(name)
                    if act_id == 'D2':
                        # Dynamic side selection: choose opposite side of actual robot y
                        chosen_side = 'south' if ry >= 11.025 else 'north'
                        current_side = act.get('side', 'south')
                        round_id = self.scenario.get('round_id', 1)
                        speed = act.get('max_speed_mps', 0.45)
                        if chosen_side != current_side:
                            self.get_logger().info(f"D2 switching side from {current_side} to {chosen_side} for robot at y={ry:.3f}")
                            try:
                                self.client.call('pause', pause=True)
                                self.client.call('remove', name=name)
                                act['waypoints'] = build_d2_waypoints(round_id, side=chosen_side, speed=speed)
                                act['side'] = chosen_side
                                sdf_str = model_sdf(act)
                                self.client.call('spawn', name=name, sdf=sdf_str)
                            except Exception as e:
                                self.get_logger().error(f"Failed to switch D2 side: {e}")
                            finally:
                                try:
                                    self.client.call('pause', pause=False)
                                except Exception:
                                    pass
                        spawn_y = act['waypoints'][0][2] if act.get('waypoints') else (10.20 if chosen_side == 'south' else 11.85)
                        self.log_event('d2_side_selected', side=chosen_side, robot_y=round(ry, 3), robot_x=round(rx, 3), spawn_y=round(spawn_y, 3))

                    self.onset_times[name] = self.get_clock().now().nanoseconds * 1e-9
                    self.get_logger().info(f"TRIGGERED {act_id} ({name}): robot at ({rx:.2f}, {ry:.2f})")
                    self.log_event('actor_triggered', id=act_id, name=name, robot_x=round(rx, 3), robot_y=round(ry, 3))

                    try:
                        self.client.call('enable', name=name, enabled=True)
                        self.log_event('actor_motion_enabled', id=act_id, name=name)
                    except Exception as e:
                        self.get_logger().error(f"Failed to enable motion for {name}: {e}")

            # Check cleared status
            if name in self.triggered and name not in self.cleared:
                elapsed = now_sim - self.onset_times[name]
                wps = act['waypoints']
                # Clearing time is when actor reaches final position / curb
                clear_time = wps[-2][0] if len(wps) >= 3 else wps[-1][0]
                if elapsed >= clear_time:
                    self.cleared.add(name)
                    self.log_event('actor_cleared', id=act_id, name=name, elapsed_s=round(elapsed, 2))
                    self.get_logger().info(f"CLEARED {act_id} ({name}) after {elapsed:.1f}s")

            # Check remove status
            if name in self.cleared and name not in self.removed:
                if act.get('on_end') == 'remove':
                    elapsed = now_sim - self.onset_times[name]
                    remove_time = act['waypoints'][-2][0] + 1.0 if len(act['waypoints']) >= 3 else act['waypoints'][-1][0]
                    if elapsed >= remove_time:
                        self.removed.add(name)
                        try:
                            self.log_event('actor_remove_requested', id=act_id, name=name)
                            if self.client.call('remove', name=name) is not True:
                                raise RuntimeError('Gazebo did not confirm actor removal')
                            self.log_event('actor_removed', id=act_id, name=name)
                            self.get_logger().info(f"REMOVED {act_id} ({name}) from scene")
                        except Exception as e:
                            self.log_event('actor_remove_failed', id=act_id, name=name, error=str(e))
                            self.get_logger().warn(f"Failed to remove {name}: {e}")

    def shutdown(self):
        if not self.running:
            return
        self.running = False
        self.get_logger().info("Director shutting down, cleaning up models...")
        self.cleanup_existing_models()
        self.client.close()
        self.gz.unsubscribe(self.pose_topic)
        self.event_file.close()


def main():
    parser = argparse.ArgumentParser(description="Grand Tour Director")
    parser.add_argument('--round', type=int, default=1, choices=[1, 2, 3], help="Grand Tour round ID")
    parser.add_argument('--events', type=Path, default=Path('/tmp/events.jsonl'), help="Output events.jsonl path")
    parser.add_argument('--scenario', type=Path, help="Frozen scenario JSON shared with navigator")
    args = parser.parse_args()

    rclpy.init()
    scenario_data = json.loads(args.scenario.read_text()) if args.scenario else generate_scenario(args.round)
    director = GrandTourDirector(scenario_data, args.events)

    def sig_handler(sig, frame):
        raise KeyboardInterrupt

    signal.signal(signal.SIGINT, sig_handler)
    signal.signal(signal.SIGTERM, sig_handler)

    try:
        rclpy.spin(director)
    except KeyboardInterrupt:
        pass
    finally:
        director.shutdown()
        director.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
