#!/usr/bin/env bash
# Khởi động toàn bộ Hệ thống Tự Hành & Tự Động Né Cản Robot ADAM
# (Gazebo Harmonic + Adam Robot + Cầu nối ROS-GZ Bridge + Nav2 + RViz2)
source /opt/ros/jazzy/setup.bash
if [ -f "/home/tinle/DATN/robot_service/ROS2/install/setup.bash" ]; then
    source "/home/tinle/DATN/robot_service/ROS2/install/setup.bash"
fi

echo "=========================================================="
echo "    KHỞI ĐỘNG HỆ THỐNG ĐIỀU HƯỚNG TỰ HÀNH ROBOT ADAM     "
echo "=========================================================="
echo "   - Simulator: Gazebo Harmonic (adam_world.sdf)"
echo "   - Navigation: Nav2 Stack (DWB Local Planner, Costmap)"
echo "   - Visualizer: RViz2 (Nav2 Goal, Costmap, LaserScan)"
echo "=========================================================="
ros2 launch adam_bringup sim_navigation.launch.py
