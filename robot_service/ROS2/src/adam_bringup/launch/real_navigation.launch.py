#!/usr/bin/env python3
"""Launch file for real Robot ADAM Navigation (use_sim_time:=false, D2_VEL-safe limits)."""

import os
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import Command, LaunchConfiguration
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue
from nav2_common.launch import RewrittenYaml


def generate_launch_description():
    pkg_adam_bringup = get_package_share_directory("adam_bringup")
    pkg_adam_description = get_package_share_directory("adam_description")
    pkg_nav2_bringup = get_package_share_directory("nav2_bringup")

    spine_host = LaunchConfiguration("spine_host")
    autostart = LaunchConfiguration("autostart")
    map_yaml_file = LaunchConfiguration("map")
    params_file = LaunchConfiguration("params_file")
    rviz = LaunchConfiguration("rviz")
    launch_bridge = LaunchConfiguration("launch_bridge")
    launch_nav_bridge = LaunchConfiguration("launch_nav_bridge")
    wheel_radius_m = LaunchConfiguration("wheel_radius_m")
    track_width_m = LaunchConfiguration("track_width_m")
    enable_keepout = LaunchConfiguration("enable_keepout")
    keepout_mask = LaunchConfiguration("keepout_mask")
    waypoints_yaml = LaunchConfiguration("waypoints_yaml")

    default_map = os.path.join(pkg_adam_bringup, "maps", "adam_map.yaml")
    default_keepout_mask = "/home/tinle/DATN/robot_service/ROS2/maps/floor_x3_keepout.yaml"
    default_waypoints = os.path.join(pkg_adam_bringup, "config", "floor_x3_waypoints.yaml")
    default_params = os.path.join(pkg_adam_bringup, "config", "real", "nav2_real_params.yaml")
    rviz_config = os.path.join(pkg_adam_bringup, "config", "adam_nav2.rviz")

    configured_params = RewrittenYaml(
        source_file=params_file,
        param_rewrites={
            "yaml_filename": map_yaml_file,
            "use_sim_time": "False",
        },
        convert_types=True,
    )

    urdf_file = os.path.join(pkg_adam_description, "urdf", "adam.urdf.xacro")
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

    bridge_node = Node(
        package="adam_bringup",
        executable="adam_spine_bridge.py",
        name="adam_spine_bridge",
        parameters=[{
            "use_sim_time": False,
            "spine_host": spine_host,
            "spine_port": 9090,
            "frame_id": "laser_frame",
            "wheel_radius_m": wheel_radius_m,
            "track_width_m": track_width_m,
            "publish_odom_tf": True,
            "box_filter_enabled": True,
            "box_in_base_frame": True,
            "self_filter_radius_m": 0.27,
            "final_cmd_suppress_max_v": 0.55,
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
        condition=IfCondition(launch_bridge),
        output="screen",
    )

    nav2_bringup_launch = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(pkg_nav2_bringup, "launch", "bringup_launch.py")
        ),
        launch_arguments={
            "map": map_yaml_file,
            "use_sim_time": "false",
            "params_file": configured_params,
            "autostart": autostart,
            "use_composition": "False",
            "slam": "False",
        }.items(),
    )

    nav_bridge_node = Node(
        package="adam_bringup",
        executable="adam_nav_bridge.py",
        name="adam_nav_bridge",
        additional_env={"ADAM_USE_SIM_TIME": "0"},
        parameters=[{
            "use_sim_time": False,
            "waypoints_yaml": waypoints_yaml,
            "mqtt_host": spine_host,
        }],
        condition=IfCondition(launch_nav_bridge),
        output="screen",
    )

    filter_mask_server_node = Node(
        package="nav2_map_server",
        executable="map_server",
        name="filter_mask_server",
        parameters=[{
            "use_sim_time": False,
            "frame_id": "map",
            "topic_name": "/keepout_filter_mask",
            "yaml_filename": keepout_mask,
        }],
        condition=IfCondition(enable_keepout),
        output="screen",
    )

    costmap_filter_info_server_node = Node(
        package="nav2_map_server",
        executable="costmap_filter_info_server",
        name="costmap_filter_info_server",
        parameters=[{
            "use_sim_time": False,
            "type": 0,
            "filter_info_topic": "/costmap_filter_info",
            "mask_topic": "/keepout_filter_mask",
            "base": 0.0,
            "multiplier": 1.0,
        }],
        condition=IfCondition(enable_keepout),
        output="screen",
    )

    lifecycle_manager_keepout_node = Node(
        package="nav2_lifecycle_manager",
        executable="lifecycle_manager",
        name="lifecycle_manager_keepout",
        parameters=[{
            "use_sim_time": False,
            "autostart": autostart,
            "node_names": ["filter_mask_server", "costmap_filter_info_server"],
        }],
        condition=IfCondition(enable_keepout),
        output="screen",
    )

    rviz_node = Node(
        package="rviz2",
        executable="rviz2",
        name="rviz2_nav2",
        output="screen",
        arguments=["-d", rviz_config],
        parameters=[{"use_sim_time": False}],
        condition=IfCondition(rviz),
    )

    return LaunchDescription([
        DeclareLaunchArgument("spine_host", default_value="192.168.1.121", description="Pi 5 IP running adam_spine"),
        DeclareLaunchArgument("autostart", default_value="true", description="Auto-activate Nav2 lifecycle nodes"),
        DeclareLaunchArgument("map", default_value=default_map, description="Path to real SLAM map YAML"),
        DeclareLaunchArgument("params_file", default_value=default_params, description="Path to real Nav2 YAML params"),
        DeclareLaunchArgument("rviz", default_value="true", description="Launch RViz2 for Nav2"),
        DeclareLaunchArgument("launch_bridge", default_value="true", description="Launch adam_spine_bridge node"),
        DeclareLaunchArgument("launch_nav_bridge", default_value="false", description="Launch MQTT adam_nav_bridge with ADAM_USE_SIM_TIME=0"),
        DeclareLaunchArgument("wheel_radius_m", default_value="0.0507", description="Effective drive wheel radius (m)"),
        DeclareLaunchArgument("track_width_m", default_value="0.399", description="Effective wheel track separation (m)"),
        DeclareLaunchArgument("enable_keepout", default_value="true", description="Enable Nav2 Keepout Filter mask server"),
        DeclareLaunchArgument("keepout_mask", default_value=default_keepout_mask, description="Path to keepout mask YAML"),
        DeclareLaunchArgument("waypoints_yaml", default_value=default_waypoints, description="Path to real Floor X3 waypoints YAML for adam_nav_bridge"),
        robot_state_publisher,
        bridge_node,
        nav2_bringup_launch,
        filter_mask_server_node,
        costmap_filter_info_server_node,
        lifecycle_manager_keepout_node,
        nav_bridge_node,
        rviz_node,
    ])
