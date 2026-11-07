#!/usr/bin/env bash
set -e

echo "=== [1/2] Cập nhật danh sách gói apt ==="
sudo apt update

echo "=== [2/2] Cài đặt Gazebo Harmonic, Nav2, SLAM và công cụ mô phỏng cho ROS 2 Jazzy ==="
sudo apt install -y \
  ros-jazzy-ros-gz \
  ros-jazzy-ros-gz-sim \
  ros-jazzy-ros-gz-bridge \
  ros-jazzy-navigation2 \
  ros-jazzy-nav2-bringup \
  ros-jazzy-slam-toolbox \
  ros-jazzy-xacro \
  ros-jazzy-joint-state-publisher \
  ros-jazzy-robot-state-publisher \
  ros-jazzy-teleop-twist-keyboard

echo ""
echo "=== HOÀN TẤT CÀI ĐẶT CÁC GÓI MÔ PHỎNG & TỰ HÀNH CHO ROS 2 JAZZY ==="
