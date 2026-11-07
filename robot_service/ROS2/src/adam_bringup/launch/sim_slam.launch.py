import os
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, GroupAction, IncludeLaunchDescription
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    pkg_adam_bringup = get_package_share_directory('adam_bringup')

    use_sim_time = LaunchConfiguration('use_sim_time', default='true')
    rviz = LaunchConfiguration('rviz', default='true')
    rviz_config = os.path.join(pkg_adam_bringup, 'config', 'adam_slam.rviz')
    world = LaunchConfiguration('world', default='iuh_x03_world.sdf')
    slam_params_file = LaunchConfiguration(
        'slam_params_file',
        default=os.path.join(pkg_adam_bringup, 'config', 'slam_toolbox_params.yaml')
    )

    # 1. Khởi động Gazebo Harmonic (Giao diện 3D) + Adam Robot + Cầu nối ROS-GZ Bridge
    sim_launch = GroupAction(
        actions=[
            IncludeLaunchDescription(
                PythonLaunchDescriptionSource(
                    os.path.join(pkg_adam_bringup, 'launch', 'sim.launch.py')
                ),
                launch_arguments={
                    'use_sim_time': use_sim_time,
                    'rviz': 'false',
                    'headless': 'false',
                    'world': world,
                    'spawn_x': '8.0',
                    'spawn_y': '10.5',
                    'spawn_z': '0.05',
                    'spawn_yaw': '3.14159',
                    'sim_wheel_separation': LaunchConfiguration('sim_wheel_separation', default='0.400'),
                    'sim_wheel_radius': LaunchConfiguration('sim_wheel_radius', default='0.050'),
                    'sim_fused_odometry': LaunchConfiguration('sim_fused_odometry', default='false'),
                    'bridge_config': LaunchConfiguration('bridge_config', default=os.path.join(
                        pkg_adam_bringup,'config','ros_gz_bridge.yaml'))
                }.items()
            )
        ],
        scoped=True
    )

    # 2. Khởi động SLAM Toolbox để tạo bản đồ thời gian thực
    slam_launch = GroupAction(
        actions=[
            IncludeLaunchDescription(
                PythonLaunchDescriptionSource(
                    os.path.join(pkg_adam_bringup, 'launch', 'slam.launch.py')
                ),
                launch_arguments={
                    'use_sim_time': use_sim_time,
                    'slam_params_file': slam_params_file
                }.items()
            )
        ],
        scoped=True
    )

    # 3. Khởi động RViz2 chuyên dụng cho SLAM
    rviz_node = Node(
        package='rviz2',
        executable='rviz2',
        name='rviz2_slam',
        arguments=['-d', rviz_config],
        parameters=[{'use_sim_time': use_sim_time}],
        output='screen',
        condition=IfCondition(rviz)
    )

    return LaunchDescription([
        DeclareLaunchArgument('use_sim_time', default_value='true', description='Dùng sim time'),
        DeclareLaunchArgument('rviz', default_value='true', description='Mở RViz2 SLAM'),
        DeclareLaunchArgument('world', default_value='iuh_x03_world.sdf', description='File world'),
        sim_launch,
        slam_launch,
        rviz_node
    ])
