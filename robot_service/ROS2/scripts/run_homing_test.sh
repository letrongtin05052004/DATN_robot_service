#!/usr/bin/env bash
source /opt/ros/jazzy/setup.bash
if [ -f "/home/tinle/DATN/robot_service/ROS2/install/setup.bash" ]; then
    source "/home/tinle/DATN/robot_service/ROS2/install/setup.bash"
fi

export DISPLAY=:1
export ROS_AUTOMATIC_DISCOVERY_RANGE=SUBNET

echo "=========================================================="
echo "    KHỞI ĐỘNG KIỂM THỬ TỰ HÀNH & HOMING CHO ROBOT ADAM   "
echo "=========================================================="

# 1. Dọn dẹp tiến trình cũ
killall -9 ruby gz rviz2 parameter_bridge async_slam_toolbox_node 2>/dev/null
pkill -9 -f "gz sim" 2>/dev/null
pkill -9 -f "nav2" 2>/dev/null
pkill -9 -f "amcl" 2>/dev/null
pkill -9 -f "test_homing_cycle" 2>/dev/null
sleep 2

# 2. Khởi động Gazebo Sim 3D + Nav2 Stack + RViz2
ros2 launch adam_bringup sim_navigation.launch.py headless:=false rviz:=true &
SIM_PID=$!

echo "   Chờ 12 giây để hệ thống sẵn sàng..."
sleep 12

# 3. Chạy kiểm thử Homing Cycle
python3 /home/tinle/DATN/robot_service/ROS2/scripts/test_homing_cycle.py

echo ""
echo "=========================================================="
echo "    KIỂM THỬ HOÀN TẤT! Cửa sổ vẫn mở để bạn quan sát.    "
echo "=========================================================="
wait $SIM_PID
