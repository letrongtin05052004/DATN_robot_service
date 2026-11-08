#!/usr/bin/env python3
"""Launch file to run live 2D SLAM Mapping from real RPLiDAR on Raspberry Pi 5."""

import os
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    bringup_dir = get_package_share_directory("adam_bringup")
    slam_toolbox_dir = get_package_share_directory("slam_toolbox")

    spine_host_arg = DeclareLaunchArgument(
        "spine_host",
        default_value="192.168.1.121",
        description="IP address of Raspberry Pi 5 running adam_spine",
    )

    rviz_arg = DeclareLaunchArgument(
        "rviz",
        default_value="true",
        description="Launch RViz2 for live SLAM map visualization",
    )

    # 1. Static TF transforms: odom -> base_footprint -> base_link -> laser_frame
    tf_odom_to_base = Node(
        package="tf2_ros",
        executable="static_transform_publisher",
        name="tf_odom_to_base",
        arguments=[
            "--x", "0.0", "--y", "0.0", "--z", "0.0",
            "--roll", "0.0", "--pitch", "0.0", "--yaw", "0.0",
            "--frame-id", "odom",
            "--child-frame-id", "base_footprint",
        ],
        output="screen",
    )

    tf_base_to_link = Node(
        package="tf2_ros",
        executable="static_transform_publisher",
        name="tf_base_to_link",
        arguments=[
            "--x", "0.0", "--y", "0.0", "--z", "0.0",
            "--roll", "0.0", "--pitch", "0.0", "--yaw", "0.0",
            "--frame-id", "base_footprint",
            "--child-frame-id", "base_link",
        ],
        output="screen",
    )

    tf_link_to_laser = Node(
        package="tf2_ros",
        executable="static_transform_publisher",
        name="tf_link_to_laser",
        arguments=[
            "--x", "0.0", "--y", "0.0", "--z", "0.28",
            "--roll", "0.0", "--pitch", "0.0", "--yaw", "0.0",
            "--frame-id", "base_link",
            "--child-frame-id", "laser_frame",
        ],
        output="screen",
    )

    # 2. Adam Spine Bridge Node (publishes /scan and /scan_filtered from Pi 5)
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

    # 3. SLAM Toolbox Online Async Node
    slam_params_file = os.path.join(bringup_dir, "config", "real", "real_slam.yaml")
    slam_launch = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(slam_toolbox_dir, "launch", "online_async_launch.py")
        ),
        launch_arguments={
            "use_sim_time": "false",
            "slam_params_file": slam_params_file,
        }.items(),
    )

    # 4. RViz2 visualization
    rviz_config_path = os.path.join(bringup_dir, "config", "adam_slam.rviz")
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
        tf_odom_to_base,
        tf_base_to_link,
        tf_link_to_laser,
        bridge_node,
        slam_launch,
        rviz_node,
    ])
