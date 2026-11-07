"""Recover lost ROS inputs around an existing stationary Gazebo robot at Home.
Does not start Gazebo, spawn/teleport a robot or send velocity commands.
AMCL uses the configured Home prior, NOT Gazebo ground truth. This starts a new
localization segment; metrics across the interruption are not paired trials.
"""
import os,yaml
from launch import LaunchDescription
from launch_ros.actions import Node
from ament_index_python.packages import get_package_share_directory
from launch.substitutions import Command
from launch_ros.parameter_descriptions import ParameterValue

def generate_launch_description():
 p=get_package_share_directory('adam_bringup');d=get_package_share_directory('adam_description')
 with open(os.path.join(p,'config/sim_encoder_calibration.yaml')) as f:c=yaml.safe_load(f)
 description=ParameterValue(Command(['xacro ',os.path.join(d,'urdf/adam.urdf.xacro'),' sim_fused_odometry:=true sim_wheel_separation:=',str(c['wheel_separation']),' sim_wheel_radius:=',str(c['wheel_radius'])]),value_type=str)
 return LaunchDescription([
  Node(package='ros_gz_bridge',executable='parameter_bridge',name='ros_gz_bridge',parameters=[{'use_sim_time':True,'config_file':os.path.join(p,'config/ros_gz_mapping_bridge.yaml')}],output='screen'),
  Node(package='robot_state_publisher',executable='robot_state_publisher',name='robot_state_publisher',parameters=[{'use_sim_time':True,'robot_description':description}],output='screen'),
  Node(package='robot_localization',executable='ekf_node',name='ekf_filter_node',parameters=[os.path.join(p,'config/ekf_mapping.yaml')],remappings=[('odometry/filtered','/odom')],output='screen'),
  Node(package='nav2_map_server',executable='map_server',name='map_server',parameters=[{'use_sim_time':True,'yaml_filename':os.path.join(p,'maps/iuh_x03_measured.yaml')}],output='screen'),
  Node(package='nav2_amcl',executable='amcl',name='amcl',parameters=[os.path.join(p,'config/nav2_iuh_centered.yaml'),{'set_initial_pose':False}],output='screen'),
  Node(package='nav2_lifecycle_manager',executable='lifecycle_manager',name='lifecycle_manager_localization',parameters=[{'use_sim_time':True,'autostart':True,'node_names':['map_server','amcl']}],output='screen')
 ])
