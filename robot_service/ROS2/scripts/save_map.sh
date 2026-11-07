#!/usr/bin/env bash
# Lưu bản đồ hiện tại từ SLAM vào thư mục maps/adam_map
source /opt/ros/jazzy/setup.bash

MAP_DIR="/home/tinle/DATN/robot_service/ROS2/maps"
MAP_NAME="${1:-adam_map}"
MAP_PATH="${MAP_DIR}/${MAP_NAME}"

echo "=========================================================="
echo "          LƯU BẢN ĐỒ 2D ROBOT ADAM                       "
echo "=========================================================="
echo "Đường dẫn file đích: ${MAP_PATH}"
mkdir -p "${MAP_DIR}"
ros2 run nav2_map_server map_saver_cli -f "${MAP_PATH}" --ros-args -p use_sim_time:=true
echo "=========================================================="
echo "Hoàn tất lưu bản đồ vào ${MAP_PATH}.yaml và .pgm!"
