"""Manual room selection, Home preemption and ground-truth simulation audit."""
import os
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument,IncludeLaunchDescription,RegisterEventHandler,EmitEvent,OpaqueFunction
from launch.conditions import IfCondition
from launch.event_handlers import OnProcessExit,OnShutdown
from launch.events import Shutdown
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue


def stop_owned_gazebo(context):
 # Gazebo's Ruby launcher can leave detached children after shutdown. Only
 # close the partition started by this launch; attached sessions stay open.
 if LaunchConfiguration('start_sim').perform(context).lower()!='true':return []
 import signal
 from pathlib import Path
 partition=os.environ.get('GZ_PARTITION','')
 if not partition:return []
 for proc in Path('/proc').iterdir():
  if not proc.name.isdigit():continue
  try:
   cmd=(proc/'cmdline').read_bytes().replace(b'\0',b' ').decode(errors='ignore').strip()
   env=(proc/'environ').read_bytes().split(b'\0')
   if cmd.startswith('gz sim ') and ('GZ_PARTITION='+partition).encode() in env:os.kill(int(proc.name),signal.SIGTERM)
  except (OSError,ValueError):pass
 return []


def generate_launch_description():
 pkg=get_package_share_directory('adam_bringup')
 panel=Node(package='adam_bringup',executable='manual_room_test.py',name='adam_manual_room_test',output='screen',
  arguments=['--registry',os.path.join(pkg,'config','iuh_x03_waypoints.yaml'),'--output-root',LaunchConfiguration('output_root')],
  parameters=[{'screenshot_path':ParameterValue(LaunchConfiguration('screenshot'),value_type=str)}])
 return LaunchDescription([
  DeclareLaunchArgument('start_sim',default_value='true'),
  DeclareLaunchArgument('output_root',default_value=os.path.join(os.getcwd(),'outputs','manual_room_tests')),
  DeclareLaunchArgument('screenshot',default_value=''),
  IncludeLaunchDescription(PythonLaunchDescriptionSource(os.path.join(pkg,'launch','centered_navigation.launch.py')),condition=IfCondition(LaunchConfiguration('start_sim'))),
  panel,
  RegisterEventHandler(OnShutdown(on_shutdown=[OpaqueFunction(function=stop_owned_gazebo)])),
  RegisterEventHandler(OnProcessExit(target_action=panel,on_exit=[EmitEvent(event=Shutdown(reason='Manual test panel closed'))]))
 ])
