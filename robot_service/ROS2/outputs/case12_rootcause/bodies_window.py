"""Print /dynamic_obstacle_bodies and /dynamic_obstacle_tracks content in a sim window (stamp-less msgs use bag receive time mapped via /odom)."""
import sys, rosbag2_py
from rclpy.serialization import deserialize_message
from rosidl_runtime_py.utilities import get_message
bag, t0, t1 = sys.argv[1], float(sys.argv[2]), float(sys.argv[3])
rd = rosbag2_py.SequentialReader()
rd.open(rosbag2_py.StorageOptions(uri=bag, storage_id='mcap'), rosbag2_py.ConverterOptions('', ''))
types = {t.name: t.type for t in rd.get_all_topics_and_types()}
want = ['/dynamic_obstacle_bodies', '/dynamic_obstacle_tracks', '/odom']
rd.set_filter(rosbag2_py.StorageFilter(topics=want))
sim = None; last = {}
while rd.has_next():
    topic, data, _ = rd.read_next()
    m = deserialize_message(data, get_message(types[topic]))
    if topic == '/odom':
        sim = m.header.stamp.sec + m.header.stamp.nanosec * 1e-9; continue
    if sim is None or sim < t0 or sim > t1: continue
    key = topic
    if key in last and sim - last[key] < 0.5: continue
    last[key] = sim
    d = list(getattr(m, 'data', [])) if hasattr(m, 'data') else None
    print(f"{sim:.2f} {topic} {[round(v, 2) for v in d][:14] if d is not None else str(m)[:200]}")
