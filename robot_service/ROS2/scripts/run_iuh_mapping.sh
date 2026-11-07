#!/usr/bin/env bash
# Scan via Nav2 actions; no broad process kills or direct velocity commands.
set -eo pipefail
mapping_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
source /opt/ros/jazzy/setup.bash
source "$mapping_root/install/setup.bash"
mapping_stamp="$(date +%Y%m%d_%H%M%S)"
mapping_output="$mapping_root/maps/iuh_x03_clean_slam_$mapping_stamp"
mapping_state="$mapping_root/log/clean_mapping_$mapping_stamp.json"
export FASTDDS_BUILTIN_TRANSPORTS="${FASTDDS_BUILTIN_TRANSPORTS:-UDPv4}"
export GZ_PARTITION="${GZ_PARTITION:-adam_clean_mapping_$mapping_stamp}"
export ROS_DOMAIN_ID="${ROS_DOMAIN_ID:-70}"
ros2 launch adam_bringup clean_mapping.launch.py &
mapping_launch_pid=$!
trap 'kill -INT "$mapping_launch_pid" 2>/dev/null || true; wait "$mapping_launch_pid" 2>/dev/null || true' EXIT
python3 "$mapping_root/scripts/scan_iuh_clean_map.py" --run --verify-physical-home --output "$mapping_output" --state "$mapping_state"
echo "SLAM map saved: $mapping_output.yaml"
