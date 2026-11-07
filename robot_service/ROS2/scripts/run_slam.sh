#!/usr/bin/env bash
# Khởi động SLAM Toolbox cho Robot ADAM
source /opt/ros/jazzy/setup.bash
if [ -f "/home/tinle/DATN/robot_service/ROS2/install/setup.bash" ]; then
    source "/home/tinle/DATN/robot_service/ROS2/install/setup.bash"
fi

echo "=========================================================="
echo "          KHỞI ĐỘNG SLAM TOOLBOX CHO ROBOT ADAM           "
echo "=========================================================="
ros2 launch adam_bringup slam.launch.py
