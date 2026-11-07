source /opt/ros/jazzy/setup.bash
source /home/tinle/DATN/robot_service/ROS2/install/setup.bash
export DISPLAY=:1 ROS_DOMAIN_ID=82 GZ_PARTITION=adam_static_cruise_20261103 ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
export FASTDDS_BUILTIN_TRANSPORTS=UDPv4
export GZ_SIM_RESOURCE_PATH="/home/tinle/DATN/robot_service/ROS2/install/adam_bringup/share:/home/tinle/DATN/robot_service/ROS2/install/adam_description/share:${GZ_SIM_RESOURCE_PATH:-}"
export __NV_PRIME_RENDER_OFFLOAD=1 __GLX_VENDOR_LIBRARY_NAME=nvidia QT_XCB_GL_INTEGRATION=xcb_glx
