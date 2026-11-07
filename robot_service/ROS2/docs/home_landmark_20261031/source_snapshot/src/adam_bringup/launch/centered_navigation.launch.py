"""Reproducible corridor navigation with IMU/EKF, strict goal yaw and centering.

Defaults to the geometry map. Override map/initial pose only after validating
the saved SLAM map; never launch together with clean_mapping/SLAM.
"""
import os
import yaml
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument,IncludeLaunchDescription,GroupAction,SetEnvironmentVariable
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch.conditions import IfCondition
from launch_ros.actions import Node
from nav2_common.launch import RewrittenYaml


def generate_launch_description():
    pkg=get_package_share_directory('adam_bringup')
    nav=get_package_share_directory('nav2_bringup')
    with open(os.path.join(pkg,'config','sim_encoder_calibration.yaml')) as stream:
        calibration=yaml.safe_load(stream)
    return LaunchDescription([
        SetEnvironmentVariable('FASTDDS_BUILTIN_TRANSPORTS',os.environ.get('FASTDDS_BUILTIN_TRANSPORTS','UDPv4')),
        DeclareLaunchArgument('rviz',default_value='true'),
        DeclareLaunchArgument('headless',default_value='false'),
        DeclareLaunchArgument('map',default_value=os.path.join(pkg,'maps','iuh_x03_measured.yaml')),
        DeclareLaunchArgument('params_file',default_value=os.path.join(pkg,'config','nav2_iuh_centered.yaml')),
        GroupAction(actions=[IncludeLaunchDescription(
            PythonLaunchDescriptionSource(os.path.join(pkg,'launch','sim.launch.py')),
            launch_arguments={'world':'iuh_x03_realistic.sdf','rviz':'false',
                'headless':LaunchConfiguration('headless'),'sim_fused_odometry':'true',
                'sim_wheel_separation':str(calibration['wheel_separation']),
                'sim_wheel_radius':str(calibration['wheel_radius']),
                'bridge_config':os.path.join(pkg,'config','ros_gz_mapping_bridge.yaml')}.items())]),
        Node(package='robot_localization',executable='ekf_node',name='ekf_filter_node',
            parameters=[os.path.join(pkg,'config','ekf_mapping.yaml')],
            remappings=[('odometry/filtered','/odom')],output='screen'),
        GroupAction(actions=[IncludeLaunchDescription(PythonLaunchDescriptionSource(
            os.path.join(nav,'launch','localization_launch.py')),
            launch_arguments={'map':LaunchConfiguration('map'),
                'params_file':RewrittenYaml(source_file=LaunchConfiguration('params_file'),
                    param_rewrites={'yaml_filename':LaunchConfiguration('map')},convert_types=True),
                'use_sim_time':'true','autostart':'true','use_composition':'False'}.items())]),
        IncludeLaunchDescription(PythonLaunchDescriptionSource(os.path.join(pkg,'launch','mapping_navigation.launch.py')),
            launch_arguments={'params_file':LaunchConfiguration('params_file')}.items()),
        Node(package='adam_bringup',executable='home_landmark.py',name='adam_home_landmark',
            parameters=[{'use_sim_time':True}],output='screen'),
        Node(package='rviz2',executable='rviz2',name='rviz2_centered_navigation',
            arguments=['-d',os.path.join(pkg,'config','adam_nav2.rviz')],
            parameters=[{'use_sim_time':True}],condition=IfCondition(LaunchConfiguration('rviz')))
    ])
