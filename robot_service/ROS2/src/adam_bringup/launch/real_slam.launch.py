#!/usr/bin/env python3
"""Launch file to run live 2D SLAM Mapping from real Robot ADAM hardware via Pi 5."""

import os
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.conditions import IfCondition, UnlessCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import Command, LaunchConfiguration
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue


def generate_launch_description():
    bringup_dir = get_package_share_directory("adam_bringup")
    description_dir = get_package_share_directory("adam_description")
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
    wheel_radius_arg = DeclareLaunchArgument(
        "wheel_radius_m",
        default_value="0.0507",
        description="Effective drive wheel radius (m)",
    )
    track_width_arg = DeclareLaunchArgument(
        "track_width_m",
        default_value="0.399",
        description="Effective wheel track separation (m)",
    )
    manhattan_arg = DeclareLaunchArgument(
        "manhattan",
        default_value="true",
        description="Enable Manhattan-World yaw corrector (odom_mw -> odom) and corridor SLAM params",
    )

    # 1. Canonical static TF tree from URDF (base_footprint -> base_link -> laser_link -> laser_frame)
    urdf_file = os.path.join(description_dir, "urdf", "adam.urdf.xacro")
    robot_description = ParameterValue(
        Command(["xacro ", urdf_file, " use_ros2_control:=false lidar_x:=0.165 lidar_y:=0.020"]),
        value_type=str,
    )
    robot_state_publisher = Node(
        package="robot_state_publisher",
        executable="robot_state_publisher",
        name="robot_state_publisher",
        parameters=[{
            "robot_description": robot_description,
            "use_sim_time": False,
        }],
        output="screen",
    )

    # 2. Single-socket Spine Bridge Node (/scan, /scan_filtered, /odom, /joint_states, TF odom->base_footprint, /cmd_vel)
    bridge_node = Node(
        package="adam_bringup",
        executable="adam_spine_bridge.py",
        name="adam_spine_bridge",
        parameters=[{
            "use_sim_time": False,
            "spine_host": LaunchConfiguration("spine_host"),
            "spine_port": 9090,
            "frame_id": "laser_frame",
            "wheel_radius_m": LaunchConfiguration("wheel_radius_m"),
            "track_width_m": LaunchConfiguration("track_width_m"),
            "publish_odom_tf": True,
            "box_filter_enabled": True,
            "box_in_base_frame": True,
            "self_filter_radius_m": 0.27,
            "fov_min_deg": -108.0,
            "fov_max_deg": 108.0,
            "scan_min_range_m": 0.15,
            "lidar_x": 0.165,
            "lidar_y": 0.020,
            "box_min_x": -0.27,
            "box_max_x": 0.27,
            "box_min_y": -0.27,
            "box_max_y": 0.27,
            "scan_yaw_offset_deg": 180,
            "invert_scan_angles": True,
        }],
        output="screen",
    )

    # 3. Optional Manhattan-World Yaw Corrector (TF: odom_mw -> odom, leaves /odom untouched)
    manhattan_node = Node(
        package="adam_bringup",
        executable="manhattan_yaw_corrector.py",
        name="manhattan_yaw_corrector",
        parameters=[{"use_sim_time": False, "enable": True}],
        condition=IfCondition(LaunchConfiguration("manhattan")),
        output="screen",
    )

    # 4. SLAM Toolbox Online Async Node (publishes map -> odom_mw when manhattan:=true, else map -> odom)
    slam_params_corridor = os.path.join(bringup_dir, "config", "real", "real_slam_corridor.yaml")
    slam_params_default = os.path.join(bringup_dir, "config", "real", "real_slam.yaml")
    slam_launch_mw = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(slam_toolbox_dir, "launch", "online_async_launch.py")
        ),
        launch_arguments={
            "use_sim_time": "false",
            "slam_params_file": slam_params_corridor,
        }.items(),
        condition=IfCondition(LaunchConfiguration("manhattan")),
    )
    slam_launch_default = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(slam_toolbox_dir, "launch", "online_async_launch.py")
        ),
        launch_arguments={
            "use_sim_time": "false",
            "slam_params_file": slam_params_default,
        }.items(),
        condition=UnlessCondition(LaunchConfiguration("manhattan")),
    )

    # 5. RViz2 visualization
    rviz_config_path = os.path.join(bringup_dir, "config", "adam_slam.rviz")
    rviz_node = Node(
        package="rviz2",
        executable="rviz2",
        name="rviz2",
        arguments=["-d", rviz_config_path],
        parameters=[{"use_sim_time": False}],
        condition=IfCondition(LaunchConfiguration("rviz")),
        output="screen",
    )

    return LaunchDescription([
        spine_host_arg,
        rviz_arg,
        wheel_radius_arg,
        track_width_arg,
        manhattan_arg,
        robot_state_publisher,
        bridge_node,
        manhattan_node,
        slam_launch_mw,
        slam_launch_default,
        rviz_node,
    ])
