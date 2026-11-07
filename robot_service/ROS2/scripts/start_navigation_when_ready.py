#!/usr/bin/env python3
"""Activate the mapping navigation lifecycle only after sim clock and TF are live."""
import time
import rclpy
from rclpy.parameter import Parameter
from tf2_ros import Buffer,TransformListener
from nav2_msgs.srv import ManageLifecycleNodes


def main():
    rclpy.init();node=rclpy.create_node('navigation_inputs_ready',parameter_overrides=[Parameter('use_sim_time',value=True)])
    buffer=Buffer();listener=TransformListener(buffer,node)
    client=node.create_client(ManageLifecycleNodes,'/lifecycle_manager_mapping/manage_nodes')
    deadline=time.monotonic()+90;stable=None
    try:
        while time.monotonic()<deadline:
            rclpy.spin_once(node,timeout_sec=.1)
            ready=(node.get_clock().now().nanoseconds>0 and client.service_is_ready() and
                   buffer.can_transform('map','base_footprint',rclpy.time.Time()) and
                   buffer.can_transform('odom','base_footprint',rclpy.time.Time()))
            if not ready:stable=None;continue
            if stable is None:stable=time.monotonic()
            if time.monotonic()-stable>=2.:break
        else:raise RuntimeError('Navigation inputs not ready; no activation attempted')
        for attempt in range(2):
            request=ManageLifecycleNodes.Request();request.command=request.STARTUP
            future=client.call_async(request);rclpy.spin_until_future_complete(node,future,timeout_sec=45)
            if future.done() and future.result().success:
                node.get_logger().info('Navigation active after simulation clock/TF readiness');return
            request.command=request.RESET;future=client.call_async(request)
            rclpy.spin_until_future_complete(node,future,timeout_sec=20)
            if not future.done() or not future.result().success:break
        raise RuntimeError('Navigation activation failed; keep robot idle')
    finally:node.destroy_node();rclpy.shutdown()


if __name__=='__main__':main()
