#!/usr/bin/env bash
# Khởi động mô phỏng Robot ADAM (Gazebo Harmonic + RViz2 + Bridge)
source /opt/ros/jazzy/setup.bash
if [ -f "/home/tinle/DATN/robot_service/ROS2/install/setup.bash" ]; then
    source "/home/tinle/DATN/robot_service/ROS2/install/setup.bash"
fi

ros2 launch adam_bringup sim.launch.py
