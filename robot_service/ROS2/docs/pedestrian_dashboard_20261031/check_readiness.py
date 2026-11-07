import pathlib,sys,argparse,queue,threading,time,json
ROOT=pathlib.Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'scripts'))
from manual_room_test import Backend
import rclpy
from rclpy.signals import SignalHandlerOptions
rclpy.init(signal_handler_options=SignalHandlerOptions.NO)
b=Backend(argparse.Namespace(registry=ROOT/'install/adam_bringup/share/adam_bringup/config/iuh_x03_waypoints.yaml',output_root=ROOT/'docs/pedestrian_dashboard_20261031/readiness_sessions',screenshot=None,disable_pedestrian_control=True),queue.Queue(),queue.Queue())
t=threading.Thread(target=b.run);t.start();time.sleep(12)
state={'world':b.world_verified,'map':b.map_verified,'states':b.states,'world_error':b.world_error,'map_error':b.map_error,'data_ready':b.data_ready(),'clock_age':time.monotonic()-b.clock_received,'guard_age':time.monotonic()-b.dynamic_guard_received,'guard_sim':b.dynamic_guard_sim,'now_sim':b.node.get_clock().now().nanoseconds*1e-9,'action_ready':b.nav.server_is_ready(),'tf':b.tf.can_transform('map','base_footprint',b.rclpy.time.Time()),'cmd_vel_publishers':[p.node_name for p in b.node.get_publishers_info_by_topic('/cmd_vel')],'guard_publishers':[p.node_name for p in b.node.get_publishers_info_by_topic('/dynamic_speed_guard/state')],'nodes':b.node.get_node_names()}
print(json.dumps(state,indent=2));b.done.set();t.join(timeout=5);b.close();rclpy.shutdown()
