"""Navigation servers needed for surveying, without AMCL, docking or teaching."""
import os
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    package = get_package_share_directory('adam_bringup')
    params = LaunchConfiguration('params_file')
    servers = [('nav2_controller', 'controller_server'),
               ('nav2_smoother', 'smoother_server'),
               ('nav2_planner', 'planner_server'),
               ('nav2_behaviors', 'behavior_server'),
               ('nav2_velocity_smoother', 'velocity_smoother'),
               ('nav2_collision_monitor', 'collision_monitor'),
               ('nav2_bt_navigator', 'bt_navigator')]
    actions = [DeclareLaunchArgument('params_file', default_value=os.path.join(
        package, 'config', 'nav2_iuh_centered.yaml'))]
    actions.append(Node(package='adam_bringup',executable='dynamic_speed_guard.py',
                        name='adam_dynamic_speed_guard',output='screen',parameters=[{'use_sim_time':True}]))
    for pkg, name in servers:
        remaps = [('/tf', 'tf'), ('/tf_static', 'tf_static')]
        if name in ('controller_server', 'behavior_server', 'velocity_smoother'):
            remaps.append(('cmd_vel', 'cmd_vel_nav'))
        actions.append(Node(package=pkg, executable=name, name=name, output='screen',
                            parameters=[params, {'use_sim_time': True}], remappings=remaps))
    actions.append(Node(package='nav2_lifecycle_manager', executable='lifecycle_manager',
                        name='lifecycle_manager_mapping', output='screen', parameters=[{
                            'use_sim_time': True, 'autostart': False,
                            'node_names': [name for _, name in servers]
                        }]))
    actions.append(Node(package='adam_bringup',executable='start_navigation_when_ready.py',
                        name='navigation_inputs_ready',output='screen'))
    return LaunchDescription(actions)
