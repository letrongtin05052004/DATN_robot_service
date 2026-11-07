#!/usr/bin/env bash
source /opt/ros/jazzy/setup.bash
if [ -f "/home/tinle/DATN/robot_service/ROS2/install/setup.bash" ]; then
    source "/home/tinle/DATN/robot_service/ROS2/install/setup.bash"
fi

python3 /home/tinle/DATN/robot_service/ROS2/scripts/return_home.py
