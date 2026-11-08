#!/usr/bin/env python3
"""Launch file to start Real RPLiDAR bridge and Laser Filter."""

import os
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.conditions import IfCondition
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    bringup_dir = get_package_share_directory("adam_bringup")

    spine_host_arg = DeclareLaunchArgument(
        "spine_host",
        default_value="192.168.1.121",
        description="IP address of Raspberry Pi 5 running adam_spine",
    )

    rviz_arg = DeclareLaunchArgument(
        "rviz",
        default_value="false",
        description="Launch RViz2 for lidar visualization",
    )

    # 1. Static TF: base_link -> laser_frame
    static_tf_node = Node(
        package="tf2_ros",
        executable="static_transform_publisher",
        name="base_to_laser_tf",
        arguments=[
            "--x", "0.0",
            "--y", "0.0",
            "--z", "0.28",
            "--roll", "0.0",
            "--pitch", "0.0",
            "--yaw", "0.0",
            "--frame-id", "base_link",
            "--child-frame-id", "laser_frame",
        ],
        output="screen",
    )

    # 2. Adam Spine Bridge Node (publishes /scan and /scan_filtered)
    bridge_node = Node(
        package="adam_bringup",
        executable="adam_spine_bridge.py",
        name="adam_spine_bridge",
        parameters=[{
            "spine_host": LaunchConfiguration("spine_host"),
            "spine_port": 9090,
            "frame_id": "laser_frame",
            "box_filter_enabled": True,
            "box_min_x": -0.22,
            "box_max_x": 0.22,
            "box_min_y": -0.20,
            "box_max_y": 0.20,
        }],
        output="screen",
    )

    # 3. RViz2 (optional)
    rviz_config_path = os.path.join(bringup_dir, "config", "real_lidar.rviz")
    rviz_node = Node(
        package="rviz2",
        executable="rviz2",
        name="rviz2",
        arguments=["-d", rviz_config_path],
        condition=IfCondition(LaunchConfiguration("rviz")),
        output="screen",
    )

    return LaunchDescription([
        spine_host_arg,
        rviz_arg,
        static_tf_node,
        bridge_node,
        rviz_node,
    ])
