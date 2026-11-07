"""Clean measured scene + SLAM + normal Nav2 pipeline; no AMCL."""
import os
import yaml
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription, GroupAction, SetEnvironmentVariable
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    package = get_package_share_directory('adam_bringup')
    calibration_path = os.path.join(package, 'config', 'sim_encoder_calibration.yaml')
    if os.path.isfile(calibration_path):
        with open(calibration_path) as stream:
            calibration = yaml.safe_load(stream)
    else:
        calibration = {'wheel_separation': .4, 'wheel_radius': .05}
    return LaunchDescription([
        SetEnvironmentVariable('FASTDDS_BUILTIN_TRANSPORTS',
                               os.environ.get('FASTDDS_BUILTIN_TRANSPORTS', 'UDPv4')),
        DeclareLaunchArgument('rviz', default_value='true'),
        DeclareLaunchArgument('sim_wheel_separation', default_value=str(calibration['wheel_separation'])),
        DeclareLaunchArgument('sim_wheel_radius', default_value=str(calibration['wheel_radius'])),
        GroupAction(actions=[IncludeLaunchDescription(
            PythonLaunchDescriptionSource(os.path.join(package, 'launch', 'sim_slam.launch.py')),
            launch_arguments={'world': 'iuh_x03_realistic.sdf',
                              'rviz': LaunchConfiguration('rviz'), 'use_sim_time': 'true',
                              'sim_wheel_separation': LaunchConfiguration('sim_wheel_separation'),
                              'sim_wheel_radius': LaunchConfiguration('sim_wheel_radius'),
                              'sim_fused_odometry': 'true',
                              'bridge_config': os.path.join(package,'config','ros_gz_mapping_bridge.yaml'),
                              'slam_params_file': os.path.join(package,'config','slam_iuh_calibrated.yaml')}.items()
        )]),
        Node(package='robot_localization',executable='ekf_node',name='ekf_filter_node',
             parameters=[os.path.join(package,'config','ekf_mapping.yaml')],
             remappings=[('odometry/filtered','/odom')],output='screen'),
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(os.path.join(package, 'launch', 'mapping_navigation.launch.py'))
        )
    ])
