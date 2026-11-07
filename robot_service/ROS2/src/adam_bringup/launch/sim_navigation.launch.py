import os
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, GroupAction, IncludeLaunchDescription
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration, PythonExpression
from launch_ros.actions import Node


def generate_launch_description():
    pkg_adam_bringup = get_package_share_directory('adam_bringup')

    use_sim_time = LaunchConfiguration('use_sim_time', default='true')
    world = LaunchConfiguration('world', default='iuh_x03_world.sdf')
    workspace_map = '/home/tinle/DATN/robot_service/ROS2/maps/iuh_x03_map.yaml'
    default_map = workspace_map if os.path.exists(workspace_map) else os.path.join(pkg_adam_bringup, 'maps', 'iuh_x03_map.yaml')
    measured_worlds = "['iuh_x03_realistic.sdf', 'iuh_x03_realistic_overview.sdf', 'iuh_x03_dynamic.sdf']"
    default_map = PythonExpression([
        repr(os.path.join(pkg_adam_bringup, 'maps', 'iuh_x03_measured.yaml')),
        ' if ', "'", world, "' in ", measured_worlds, ' else ', repr(default_map)
    ])
    default_params = PythonExpression([
        repr(os.path.join(pkg_adam_bringup, 'config', 'nav2_iuh_measured.yaml')),
        ' if ', "'", world, "' in ", measured_worlds, ' else ',
        repr(os.path.join(pkg_adam_bringup, 'config', 'nav2_params.yaml'))
    ])

    map_yaml_file = LaunchConfiguration('map', default=default_map)
    params_file = LaunchConfiguration(
        'params_file',
        default=default_params
    )
    rviz = LaunchConfiguration('rviz', default='true')
    rviz_config = os.path.join(pkg_adam_bringup, 'config', 'adam_nav2.rviz')
    headless = LaunchConfiguration('headless', default='false')

    # 1. Khởi động Gazebo Harmonic + Adam Robot + Cầu nối ROS-GZ Bridge (tắt RViz mặc định để mở RViz Nav2)
    # Dùng GroupAction scoped=True để tránh ghi đè biến rviz sang ngữ cảnh toàn cục
    sim_launch = GroupAction(
        actions=[
            IncludeLaunchDescription(
                PythonLaunchDescriptionSource(
                    os.path.join(pkg_adam_bringup, 'launch', 'sim.launch.py')
                ),
                launch_arguments={
                    'use_sim_time': use_sim_time,
                    'rviz': 'false',
                    'headless': headless,
                    'world': world
                }.items()
            )
        ],
        scoped=True
    )

    # 2. Khởi động Ngăn xếp Nav2 (tắt rviz bên trong navigation_launch vì rviz_node được quản lý trực tiếp bên dưới)
    nav2_launch = GroupAction(
        actions=[
            IncludeLaunchDescription(
                PythonLaunchDescriptionSource(
                    os.path.join(pkg_adam_bringup, 'launch', 'navigation.launch.py')
                ),
                launch_arguments={
                    'use_sim_time': use_sim_time,
                    'map': map_yaml_file,
                    'params_file': params_file,
                    'autostart': 'true',
                    'rviz': 'false'
                }.items()
            )
        ],
        scoped=True
    )

    # 3. Khởi động RViz2 chuyên dụng cho Điều hướng Nav2
    rviz_node = Node(
        package='rviz2',
        executable='rviz2',
        name='rviz2_nav2',
        output='screen',
        arguments=['-d', rviz_config],
        parameters=[{'use_sim_time': use_sim_time}],
        condition=IfCondition(rviz)
    )

    return LaunchDescription([
        DeclareLaunchArgument(
            'use_sim_time',
            default_value='true',
            description='Sử dụng simulation time'
        ),
        DeclareLaunchArgument(
            'rviz',
            default_value='true',
            description='Mở giao diện RViz2'
        ),
        DeclareLaunchArgument(
            'world',
            default_value='iuh_x03_world.sdf',
            description='Tên file SDF thế giới mô phỏng'
        ),
        DeclareLaunchArgument(
            'headless',
            default_value='false',
            description='Chạy Gazebo ở chế độ server không mở window đồ hoạ'
        ),
        DeclareLaunchArgument(
            'map',
            default_value=default_map,
            description='Đường dẫn file bản đồ adam_map.yaml'
        ),
        DeclareLaunchArgument(
            'params_file',
            default_value=default_params,
            description='Đường dẫn file cấu hình Nav2'
        ),
        sim_launch,
        nav2_launch,
        rviz_node
    ])
