import json
import math
import os
import sys

sys.path.insert(0, '/home/tinle/DATN/robot_service/ROS2/scripts')
from dynamic_speed_guard import YieldLatch

runs = [
    ('acceptance_v19_run1', '/home/tinle/DATN/robot_service/ROS2/outputs/crossing_acceptance_20261103/acceptance_v19_run1/nav_output/crossing/speed_guard_states.json'),
    ('acceptance_v19_run3', '/home/tinle/DATN/robot_service/ROS2/outputs/crossing_acceptance_20261103/acceptance_v19_run3/nav_output/crossing/speed_guard_states.json'),
    ('comprehensive_trial_1', '/home/tinle/DATN/robot_service/ROS2/outputs/comprehensive_acceptance_20261104/trial_1/nav_output/crossing/speed_guard_states.json'),
    ('comprehensive_round_1', '/home/tinle/DATN/robot_service/ROS2/outputs/comprehensive_acceptance_20261104/round_1/nav_output/crossing/speed_guard_states.json'),
    ('comprehensive_round_2', '/home/tinle/DATN/robot_service/ROS2/outputs/comprehensive_acceptance_20261104/round_2/nav_output/crossing/speed_guard_states.json'),
    ('comprehensive_round_3', '/home/tinle/DATN/robot_service/ROS2/outputs/comprehensive_acceptance_20261104/round_3/nav_output/crossing/speed_guard_states.json'),
    ('sim_regression_1', '/home/tinle/DATN/robot_service/ROS2/outputs/comprehensive_acceptance_20261104/sim_regression_1/nav_output/crossing/speed_guard_states.json'),
]

print(f"{'Run Name':<24} | {'Old Release (s)':<15} | {'New Pred Rel (s)':<16} | {'Actual Lat':<10} | {'Pred Lat':<10} | {'Lat +1.3s':<10}")
print("-" * 95)

for name, path in runs:
    if not os.path.exists(path):
        continue
    with open(path) as f:
        data = json.load(f)
    
    # Track latched frames in speed_guard_states
    latched_frames = []
    for r in data:
        t = r.get('sim_s', 0.)
        risks = r.get('risk', [])
        for item in risks:
            if item.get('latched'):
                latched_frames.append((t, item))
                break
                
    if not latched_frames:
        print(f"{name:<24} | No latched frames found")
        continue

    t_first_arm = latched_frames[0][0]
    t_last_latch = latched_frames[-1][0]
    
    # Simulate kinematic projection on each latched frame to find when kinematic_clear fires
    earliest_kinematic_t = None
    lat_at_release = None
    pred_at_release = None
    
    for t, item in latched_frames:
        lat = item.get('lateral_m', 0.)
        vx = item.get('vx', 0.)
        vy = item.get('vy', 0.)
        # Corridor yaw is pi (West), ay = cos(pi) = -1
        lat_v = -vy
        # Front distance estimate
        bx = item.get('x', 0.)
        front = abs(bx)
        
        # Check has_crossed and moving_away
        # Initial lat is North (negative or positive depending on frame)
        init_lat = latched_frames[0][1].get('lateral_m', 0.)
        has_crossed = (init_lat * lat < -1e-4) if abs(init_lat) > 0.15 else False
        moving_away = (lat * lat_v > 0)
        
        a_acc = 0.5
        t_arrival = math.sqrt(2.0 * max(front - 0.27 - 0.25, 0.0) / a_acc)
        pred_lat = abs(lat) + abs(lat_v) * t_arrival
        
        if has_crossed and moving_away and pred_lat >= 0.765:
            earliest_kinematic_t = t
            lat_at_release = abs(lat)
            pred_at_release = pred_lat
            break
            
    # Find actual lat 1.3s after release
    lat_13s = None
    if earliest_kinematic_t is not None:
        target_t = earliest_kinematic_t + 1.3
        for t, item in latched_frames:
            if t >= target_t:
                lat_13s = abs(item.get('lateral_m', 0.))
                break
        if lat_13s is None and latched_frames:
            lat_13s = abs(latched_frames[-1][1].get('lateral_m', 0.))

    old_s = f"{t_last_latch:.2f} s"
    new_s = f"{earliest_kinematic_t:.2f} s" if earliest_kinematic_t else "N/A"
    act_s = f"{lat_at_release:.3f} m" if lat_at_release else "N/A"
    pred_s = f"{pred_at_release:.3f} m" if pred_at_release else "N/A"
    lat13_s = f"{lat_13s:.3f} m" if lat_13s else "N/A"
    
    print(f"{name:<24} | {old_s:<15} | {new_s:<16} | {act_s:<10} | {pred_s:<10} | {lat13_s:<10}")
