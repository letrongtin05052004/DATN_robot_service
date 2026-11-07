#!/usr/bin/env bash
# Điều khiển Robot ADAM bằng bàn phím
source /opt/ros/jazzy/setup.bash
if [ -f "/home/tinle/DATN/robot_service/ROS2/install/setup.bash" ]; then
    source "/home/tinle/DATN/robot_service/ROS2/install/setup.bash"
fi

echo "=========================================================="
echo "      BỘ ĐIỀU KHIỂN ROBOT ADAM QUA BÀN PHÍM (TELEOP)      "
echo "=========================================================="
echo "   [i] : Tiến tới"
echo "   [,] : Lùi lại"
echo "   [j] : Quay trái"
echo "   [l] : Quay phải"
echo "   [k] : Dừng xe"
echo "   [q/z] : Tăng/giảm tốc độ tối đa"
echo "=========================================================="
echo "Nhấn Ctrl+C để thoát."
echo ""

ros2 run teleop_twist_keyboard teleop_twist_keyboard
