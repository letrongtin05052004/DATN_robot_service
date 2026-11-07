#!/usr/bin/env bash
set -eo pipefail
adam_workspace_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
source /opt/ros/jazzy/setup.bash
if [[ ! -f "$adam_workspace_dir/install/setup.bash" ]]; then
 echo "Cần build trước: cd $adam_workspace_dir && colcon build --packages-up-to adam_bringup --symlink-install" >&2
 exit 1
fi
source "$adam_workspace_dir/install/setup.bash"
export ROS_DOMAIN_ID="${ROS_DOMAIN_ID:-74}"
export FASTDDS_BUILTIN_TRANSPORTS="${FASTDDS_BUILTIN_TRANSPORTS:-UDPv4}"
export GZ_SIM_RESOURCE_PATH="$adam_workspace_dir/install/adam_bringup/share:$adam_workspace_dir/install/adam_description/share:${GZ_SIM_RESOURCE_PATH:-}"
adam_session="$(python3 "$adam_workspace_dir/scripts/manual_room_test.py" --detect-session)"
IFS=$'\t' read -r adam_mode adam_partition <<< "$adam_session"
export GZ_PARTITION="$adam_partition"
if command -v nvidia-smi >/dev/null && nvidia-smi -L >/dev/null 2>&1; then
 export __NV_PRIME_RENDER_OFFLOAD=1 __GLX_VENDOR_LIBRARY_NAME=nvidia QT_XCB_GL_INTEGRATION=xcb_glx
fi
adam_start_sim=true
if [[ "$adam_mode" == attach ]]; then adam_start_sim=false; fi
cd "$adam_workspace_dir"
exec ros2 launch adam_bringup manual_room_test.launch.py start_sim:="$adam_start_sim" output_root:="$adam_workspace_dir/outputs/manual_room_tests" "$@"
