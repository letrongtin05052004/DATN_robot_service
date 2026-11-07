#!/usr/bin/env bash
source /opt/ros/jazzy/setup.bash
source /home/tinle/DATN/robot_service/ROS2/install/setup.bash 2>/dev/null
export ROS_AUTOMATIC_DISCOVERY_RANGE=SUBNET
python3 /home/tinle/DATN/robot_service/ROS2/scripts/homing.py
