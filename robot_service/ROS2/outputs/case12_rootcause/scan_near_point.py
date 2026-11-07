"""List /scan points (map frame, via trajectory map_pose) within R of a map point during a sim window."""
import sys, csv, json, math, bisect
import rosbag2_py
from rclpy.serialization import deserialize_message
from sensor_msgs.msg import LaserScan
bag, traj, t0, t1, px, py, R = sys.argv[1], sys.argv[2], *map(float, sys.argv[3:8])
rows = [r for r in csv.DictReader(open(traj)) if r['map_pose']]
ts = [float(r['sim_s']) for r in rows]
rd = rosbag2_py.SequentialReader()
rd.open(rosbag2_py.StorageOptions(uri=bag, storage_id='mcap'), rosbag2_py.ConverterOptions('', ''))
rd.set_filter(rosbag2_py.StorageFilter(topics=['/scan']))
n = 0
while rd.has_next():
    _, data, _ = rd.read_next()
    m = deserialize_message(data, LaserScan)
    t = m.header.stamp.sec + m.header.stamp.nanosec * 1e-9
    if t < t0 or t > t1: continue
    i = min(max(bisect.bisect_left(ts, t), 0), len(ts) - 1)
    x, y, yaw = json.loads(rows[i]['map_pose'])
    hits = []
    for k, r in enumerate(m.ranges):
        if not (m.range_min < r < m.range_max): continue
        a = yaw + m.angle_min + k * m.angle_increment
        hx, hy = x + r * math.cos(a), y + r * math.sin(a)
        if math.hypot(hx - px, hy - py) <= R: hits.append((round(hx, 2), round(hy, 2)))
    n += 1
    if n % 5 == 1: print(f"t={t:.2f} robot=({x:.2f},{y:.2f}) hits={len(hits)} {hits[:4]}")
