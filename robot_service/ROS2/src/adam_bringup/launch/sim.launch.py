import os
import uuid
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription, SetEnvironmentVariable, LogInfo
from launch.conditions import IfCondition, UnlessCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import Command, LaunchConfiguration, PathJoinSubstitution
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue


def generate_launch_description():
    pkg_adam_bringup = get_package_share_directory('adam_bringup')
    pkg_adam_description = get_package_share_directory('adam_description')
    pkg_ros_gz_sim = get_package_share_directory('ros_gz_sim')

    # Khai báo biến launch
    use_sim_time = LaunchConfiguration('use_sim_time', default='true')
    rviz = LaunchConfiguration('rviz', default='true')
    headless = LaunchConfiguration('headless', default='false')
    world = LaunchConfiguration('world', default='iuh_x03_world.sdf')
    # A second server on the same Gazebo partition can interleave entity IDs in
    # the GUI. Isolate default launches, but honor explicit external partitions.
    partition_default = os.environ.get('GZ_PARTITION') or ('adam_' + uuid.uuid4().hex[:12])
    gz_partition = LaunchConfiguration('gz_partition')
    spawn_x = LaunchConfiguration('spawn_x', default='8.0')
    spawn_y = LaunchConfiguration('spawn_y', default='10.5')
    spawn_z = LaunchConfiguration('spawn_z', default='0.05')
    spawn_yaw = LaunchConfiguration('spawn_yaw', default='3.14159')
    sim_wheel_separation = LaunchConfiguration('sim_wheel_separation', default='0.400')
    sim_wheel_radius = LaunchConfiguration('sim_wheel_radius', default='0.050')
    sim_fused_odometry = LaunchConfiguration('sim_fused_odometry', default='false')
    use_ros2_control = LaunchConfiguration('use_ros2_control', default='false')

    # Đảm bảo Gazebo Harmonic tìm thấy toàn bộ 3D mesh và mô hình của package
    gz_resource_paths = [
        os.path.dirname(pkg_adam_bringup),
        os.path.dirname(pkg_adam_description),
        pkg_adam_description,
        pkg_adam_bringup,
        os.environ.get('GZ_SIM_RESOURCE_PATH', '')
    ]
    set_gz_resource_path = SetEnvironmentVariable(
        name='GZ_SIM_RESOURCE_PATH',
        value=':'.join([p for p in gz_resource_paths if p])
    )

    # Đường dẫn các file cấu hình
    urdf_file = os.path.join(pkg_adam_description, 'urdf', 'adam.urdf.xacro')
    world_file = PathJoinSubstitution([pkg_adam_bringup, 'worlds', world])
    bridge_config = LaunchConfiguration('bridge_config', default=os.path.join(
        pkg_adam_bringup, 'config', 'ros_gz_bridge.yaml'))
    rviz_config = os.path.join(pkg_adam_bringup, 'config', 'adam_sim.rviz')

    # 1. Node Robot State Publisher: phân tích Xacro và phát cây toạ độ TF của robot
    robot_description = ParameterValue(
        Command(['xacro ', urdf_file, ' sim_wheel_separation:=', sim_wheel_separation,
                 ' sim_wheel_radius:=', sim_wheel_radius,
                 ' sim_fused_odometry:=', sim_fused_odometry,
                 ' use_ros2_control:=', use_ros2_control]),
        value_type=str
    )
    robot_state_publisher = Node(
        package='robot_state_publisher',
        executable='robot_state_publisher',
        name='robot_state_publisher',
        output='screen',
        parameters=[{
            'robot_description': robot_description,
            'use_sim_time': use_sim_time
        }]
    )

    # 2. Khởi động Gazebo Harmonic với thế giới world_file (-r: tự động chạy mô phỏng không cần bấm Play)
    gazebo_sim_gui = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(pkg_ros_gz_sim, 'launch', 'gz_sim.launch.py')
        ),
        launch_arguments={'gz_args': ['-r ', world_file]}.items(),
        condition=UnlessCondition(headless)
    )

    gazebo_sim_headless = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(pkg_ros_gz_sim, 'launch', 'gz_sim.launch.py')
        ),
        launch_arguments={'gz_args': ['-r -s ', world_file]}.items(),
        condition=IfCondition(headless)
    )

    # 3. Thả Robot ADAM vào thế giới Gazebo (tại vị trí Homing hành lang Bắc)
    spawn_robot = Node(
        package='ros_gz_sim',
        executable='create',
        name='spawn_adam_robot',
        output='screen',
        arguments=[
            '-topic', 'robot_description',
            '-name', 'adam_robot',
            '-x', spawn_x,
            '-y', spawn_y,
            '-z', spawn_z,
            '-Y', spawn_yaw
        ]
    )

    # 4. Cầu nối ros_gz_bridge: chuyển đổi topic giữa ROS 2 và Gazebo Harmonic
    ros_gz_bridge = Node(
        package='ros_gz_bridge',
        executable='parameter_bridge',
        name='ros_gz_bridge',
        output='screen',
        parameters=[{
            'config_file': bridge_config,
            'use_sim_time': use_sim_time
        }]
    )

    # 5. Khởi động RViz2 với giao diện trực quan RobotModel, LaserScan, TF, Odometry
    rviz_node = Node(
        package='rviz2',
        executable='rviz2',
        name='rviz2_sim',
        output='screen',
        arguments=['-d', rviz_config],
        parameters=[{'use_sim_time': use_sim_time}],
        condition=IfCondition(rviz)
    )

    # 6. ros2_control Spawners & Twist Mux (khi use_ros2_control:=true)
    joint_state_broadcaster_spawner = Node(
        package='controller_manager',
        executable='spawner',
        arguments=['joint_state_broadcaster'],
        output='screen',
        condition=IfCondition(use_ros2_control)
    )

    diff_drive_controller_spawner = Node(
        package='controller_manager',
        executable='spawner',
        arguments=['diff_drive_controller',
                   '--controller-ros-args',
                   '-r', '~/odom:=/odom'],
        output='screen',
        condition=IfCondition(use_ros2_control)
    )

    twist_mux_node = Node(
        package='twist_mux',
        executable='twist_mux',
        name='twist_mux',
        output='screen',
        parameters=[os.path.join(pkg_adam_bringup, 'config', 'twist_mux.yaml'), {'use_sim_time': use_sim_time}],
        remappings=[('cmd_vel_out', '/diff_drive_controller/cmd_vel')],
        condition=IfCondition(use_ros2_control)
    )

    return LaunchDescription([
        DeclareLaunchArgument('use_ros2_control', default_value='false',
                              description='Sử dụng ros2_control HAL thay cho plugin diff_drive'),
        DeclareLaunchArgument('sim_wheel_separation', default_value='0.400'),
        DeclareLaunchArgument('sim_wheel_radius', default_value='0.050'),
        DeclareLaunchArgument('sim_fused_odometry', default_value='false'),
        DeclareLaunchArgument('gz_partition', default_value=partition_default,
                              description='Gazebo transport partition; defaults to a unique session'),
        SetEnvironmentVariable('GZ_PARTITION', gz_partition),
        LogInfo(msg=['Gazebo session: GZ_PARTITION=', gz_partition]),
        set_gz_resource_path,
        DeclareLaunchArgument(
            'use_sim_time',
            default_value='true',
            description='Sử dụng clock từ simulator'
        ),
        DeclareLaunchArgument(
            'rviz',
            default_value='true',
            description='Khởi động RViz2 trực quan'
        ),
        DeclareLaunchArgument(
            'headless',
            default_value='false',
            description='Chạy Gazebo chế độ server không mở GUI window'
        ),
        DeclareLaunchArgument(
            'world',
            default_value='iuh_x03_world.sdf',
            description='Tên file SDF thế giới mô phỏng'
        ),
        robot_state_publisher,
        gazebo_sim_gui,
        gazebo_sim_headless,
        spawn_robot,
        ros_gz_bridge,
        rviz_node,
        joint_state_broadcaster_spawner,
        diff_drive_controller_spawner,
        twist_mux_node
    ])
