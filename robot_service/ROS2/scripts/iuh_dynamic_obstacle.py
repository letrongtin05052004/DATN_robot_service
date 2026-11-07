#!/usr/bin/env python3
"""Move ONLY adam_dynamic_cart via Gazebo Harmonic UserCommands.

Requires sourcing ROS Jazzy (gz.transport13 / gz.msgs10). The cart is a
scripted static collision body, not a reactive pedestrian or a physics vehicle.
Ctrl+C leaves it stationary at its last pose. No ROS velocity topic is used.
"""
import argparse
import math
import signal
import subprocess
import threading
import time


def cart_position(seconds):
    # Smooth 90 s cycle, x in [2,6.5], max speed pi/20 ~= 0.157 m/s.
    # Offset clears obstacle_box_1 already present in the original world.
    return 4.25 - 2.25 * math.cos(2 * math.pi * seconds / 90), 10.8


def set_cart_pose(x):
    if not math.isfinite(x) or not 2 <= x <= 6.5:
        raise ValueError('Cart x must be inside the verified route [2, 6.5]')
    # Keep synchronous requests in a separate process. In transport13, a clock
    # callback and a blocking Python request can contend for the receiver/GIL.
    # No shell interpolation; fixed model/service, bounded timeout.
    result = subprocess.run([
        'gz', 'service', '-s', '/world/iuh_x03_world/set_pose',
        '--reqtype', 'gz.msgs.Pose', '--reptype', 'gz.msgs.Boolean',
        '--timeout', '2000', '--req',
        f'name: "adam_dynamic_cart" position: {{x: {x:.6f}, y: 10.8, z: 0}} '
        'orientation: {w: 1}',
    ], capture_output=True, text=True, timeout=5)
    if result.returncode or 'data: true' not in result.stdout:
        raise RuntimeError('Không đặt được pose xe; dừng. ' + (result.stderr or result.stdout).strip())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--enable', action='store_true', help='Explicitly start the scripted motion')
    parser.add_argument('--duration', type=float, default=0, help='Simulation seconds; 0 = until Ctrl+C')
    args = parser.parse_args()
    if not args.enable:
        parser.exit(0, 'Xe đang đứng yên. Thêm --enable để chạy kịch bản.\n')
    if args.duration < 0 or not math.isfinite(args.duration):
        parser.error('--duration must be finite and non-negative')

    from gz.transport13 import Node
    from gz.msgs10.clock_pb2 import Clock

    node = Node()
    lock = threading.Lock()
    state = {'sim': None, 'received': time.monotonic()}
    stop = threading.Event()

    def clock(msg):
        with lock:
            state.update(sim=msg.sim.sec + msg.sim.nsec * 1e-9, received=time.monotonic())

    node.subscribe(Clock, '/world/iuh_x03_world/clock', clock)
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    start = last = None
    print('Chỉ điều khiển adam_dynamic_cart, x=2..6.5, y=10.8; Ctrl+C để dừng.', flush=True)
    while not stop.wait(.02):
        with lock:
            now, received = state['sim'], state['received']
        if time.monotonic() - received > 10:
            raise RuntimeError('Không nhận clock Gazebo trong 10 s; dừng điều khiển xe.')
        if now is None:
            continue
        if start is None or (last is not None and now < last):
            start, last = now, None
        elapsed = now - start
        if args.duration and elapsed >= args.duration:
            break
        if last is not None and now-last < .1:
            continue  # Pause freezes the trajectory and produces no pose commands.
        x, _ = cart_position(elapsed)
        set_cart_pose(x)
        last = now
    print('Đã dừng; xe giữ nguyên vị trí cuối.', flush=True)


if __name__ == '__main__':
    main()
