import os
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from nav2_common.launch import RewrittenYaml


def generate_launch_description():
    pkg_adam_bringup = get_package_share_directory('adam_bringup')
    pkg_nav2_bringup = get_package_share_directory('nav2_bringup')

    # Biến cấu hình
    use_sim_time = LaunchConfiguration('use_sim_time', default='true')
    autostart = LaunchConfiguration('autostart', default='true')
    map_yaml_file = LaunchConfiguration(
        'map',
        default=os.path.join(pkg_adam_bringup, 'maps', 'iuh_x03_map.yaml')
    )
    # Nếu file trong maps của workspace tồn tại thì ưu tiên dùng
    workspace_map = '/home/tinle/DATN/robot_service/ROS2/maps/iuh_x03_map.yaml'
    default_map = workspace_map if os.path.exists(workspace_map) else os.path.join(pkg_adam_bringup, 'maps', 'iuh_x03_map.yaml')

    params_file = LaunchConfiguration(
        'params_file',
        default=os.path.join(pkg_adam_bringup, 'config', 'nav2_params.yaml')
    )
    rviz = LaunchConfiguration('rviz', default='true')
    rviz_config = os.path.join(pkg_adam_bringup, 'config', 'adam_nav2.rviz')
    # A node-specific yaml_filename in the parameter file takes precedence over
    # Nav2's wildcard map override. Rewrite the node parameter itself so map:=
    # consistently selects the requested map, including the widened scene.
    configured_params = RewrittenYaml(
        source_file=params_file,
        param_rewrites={'yaml_filename': map_yaml_file},
        convert_types=True
    )

    # 1. Khởi động Nav2 Stack (AMCL, Costmap, Planner, Controller, BT Navigator, Map Server)
    nav2_bringup_launch = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(pkg_nav2_bringup, 'launch', 'bringup_launch.py')
        ),
        launch_arguments={
            'map': map_yaml_file,
            'use_sim_time': use_sim_time,
            'params_file': configured_params,
            'autostart': autostart,
            'use_composition': 'False',
            'slam': 'False'
        }.items()
    )

    # 2. Khởi động RViz2 chuyên dụng cho Điều hướng Nav2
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
            'autostart',
            default_value='true',
            description='Tự động kích hoạt toàn bộ Lifecycle nodes của Nav2'
        ),
        DeclareLaunchArgument(
            'map',
            default_value=default_map,
            description='Đường dẫn file bản đồ adam_map.yaml'
        ),
        DeclareLaunchArgument(
            'params_file',
            default_value=os.path.join(pkg_adam_bringup, 'config', 'nav2_params.yaml'),
            description='Đường dẫn file cấu hình Nav2'
        ),
        DeclareLaunchArgument(
            'rviz',
            default_value='true',
            description='Mở giao diện RViz2 Nav2'
        ),
        nav2_bringup_launch,
        rviz_node
    ])
