#!/usr/bin/env bash
# ==============================================================================
# KHỞI ĐỘNG ĐIỀU HƯỚNG TỰ HÀNH VÀ NÉ CHƯỚNG NGẠI VẬT (NAV2) - ROBOT ADAM
# Mở đồng thời cả Gazebo Sim 3D và RViz2 Nav2 để người dùng theo dõi trực quan
# ==============================================================================

source /opt/ros/jazzy/setup.bash
if [ -f "/home/tinle/DATN/robot_service/ROS2/install/setup.bash" ]; then
    source "/home/tinle/DATN/robot_service/ROS2/install/setup.bash"
fi

export DISPLAY=:1
export ROS_AUTOMATIC_DISCOVERY_RANGE=SUBNET

echo "=========================================================="
echo "    QUY TRÌNH KIỂM THỬ ĐIỀU HƯỚNG TỰ HÀNH NÉ VẬT CẢN NAV2 "
echo "=========================================================="
echo "   - Bản đồ tĩnh: iuh_x03_map (Tầng 3 Nhà X IUH)"
echo "   - Giao diện trực quan: Gazebo Sim 3D và RViz2 Nav2"
echo "   - Vật cản: Hộp cam (x=3.5m) và Trụ đỏ (x=7.0m)"
echo "   - Mục tiêu: Tự hành né vật cản đến đích x=9.5m"
echo "=========================================================="

# 1. Dọn dẹp tiến trình cũ nếu có
echo "1. Đang dọn dẹp các tiến trình mô phỏng cũ..."
killall -9 ruby gz rviz2 parameter_bridge async_slam_toolbox_node 2>/dev/null
pkill -9 -f "gz sim" 2>/dev/null
pkill -9 -f "nav2" 2>/dev/null
pkill -9 -f "amcl" 2>/dev/null
pkill -9 -f "bt_navigator" 2>/dev/null
pkill -9 -f "controller_server" 2>/dev/null
pkill -9 -f "planner_server" 2>/dev/null
pkill -9 -f "iuh_nav_obstacle_test" 2>/dev/null
sleep 2

# 2. Khởi động Gazebo Sim 3D + Nav2 Stack + RViz2 Nav2
echo "2. Đang khởi động Gazebo Sim (3D) và RViz2 Nav2..."
ros2 launch adam_bringup sim_navigation.launch.py headless:=false rviz:=true &
SIM_NAV_PID=$!

echo "   Chờ 12 giây để Gazebo, cảm biến LiDAR và Nav2 Lifecycle nodes sẵn sàng..."
sleep 12

# 3. Chạy chương trình điều hướng né chướng ngại vật
echo "3. Bắt đầu chương trình tự hành né chướng ngại vật..."
python3 /home/tinle/DATN/robot_service/ROS2/scripts/iuh_nav_obstacle_test.py

echo ""
echo "=========================================================="
echo "    KIỂM THỬ ĐIỀU HƯỚNG TỰ HÀNH NAV2 HOÀN TẤT!           "
echo "    Cửa sổ Gazebo và RViz2 vẫn mở để bạn quan sát.        "
echo "    Nhấn [Ctrl+C] để kết thúc phiên làm việc khi xong.    "
echo "=========================================================="

wait $SIM_NAV_PID
