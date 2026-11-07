#!/usr/bin/env bash
# Khởi động mô phỏng Robot ADAM trong Thế giới Thực tế: Tầng 3 Nhà X - Khoa Cơ Khí (IUH)
source /opt/ros/jazzy/setup.bash
if [ -f "/home/tinle/DATN/robot_service/ROS2/install/setup.bash" ]; then
    source "/home/tinle/DATN/robot_service/ROS2/install/setup.bash"
fi

echo "=========================================================="
echo "    KHỞI ĐỘNG MÔ PHỎNG TẦNG 3 NHÀ X - KHOA CƠ KHÍ (IUH) "
echo "=========================================================="
echo "   - Kích thước: ~30m x 22m (Hành lang khép kín rộng 1.5m)"
echo "   - Cụm phòng: 4 phòng BCN Khoa, 4 PTN phía Tây, 3 PTN phía Đông, 3 PTN Trung tâm"
echo "   - Homing Adam: (8.0, 10.5) tại Hành lang Bắc (Tâm toà nhà căn tại 0, 0)"
echo "=========================================================="

ros2 launch adam_bringup sim.launch.py world:=iuh_x03_world.sdf
