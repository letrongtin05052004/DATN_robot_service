#!/usr/bin/env bash
set -eo pipefail
adam_workspace_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
source /opt/ros/jazzy/setup.bash
source "$adam_workspace_dir/install/setup.bash"
export ROS_DOMAIN_ID="${ROS_DOMAIN_ID:-74}" FASTDDS_BUILTIN_TRANSPORTS="${FASTDDS_BUILTIN_TRANSPORTS:-UDPv4}"
adam_session="$(python3 "$adam_workspace_dir/scripts/manual_room_test.py" --detect-session)"
IFS=$'\t' read -r adam_mode adam_partition <<< "$adam_session"
if [[ "$adam_mode" != attach ]]; then echo 'Cần mở phiên Gazebo/Nav2 trước.' >&2; exit 2; fi
export GZ_PARTITION="$adam_partition"
cd "$adam_workspace_dir"
exec python3 scripts/dynamic_obstacle_demo.py "$@"
