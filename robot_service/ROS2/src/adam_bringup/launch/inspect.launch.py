from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    # ponytail: inspect-only launch bringing up bare RViz2; upgrade when hardware drivers and Nav2 stack are calibrated
    use_sim_time_arg = DeclareLaunchArgument(
        'use_sim_time',
        default_value='false',
        description='Sử dụng thời gian mô phỏng (clock) nếu chạy cùng simulator'
    )

    rviz_node = Node(
        package='rviz2',
        executable='rviz2',
        name='rviz2_inspect',
        output='screen',
        parameters=[{'use_sim_time': LaunchConfiguration('use_sim_time')}]
    )

    return LaunchDescription([
        use_sim_time_arg,
        rviz_node
    ])
