#!/usr/bin/env bash
# Simulation navigation only; close any other launch in the same ROS domain.
set -e
adam_workspace_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
source /opt/ros/jazzy/setup.bash
if [[ ! -f "$adam_workspace_dir/install/setup.bash" ]]; then
  echo "Build workspace first: cd $adam_workspace_dir && colcon build --packages-up-to adam_bringup --symlink-install" >&2
  exit 1
fi
source "$adam_workspace_dir/install/setup.bash"
export FASTDDS_BUILTIN_TRANSPORTS="${FASTDDS_BUILTIN_TRANSPORTS:-UDPv4}"
case "${ADAM_GPU:-auto}" in
  auto)
    if command -v nvidia-smi >/dev/null && nvidia-smi -L >/dev/null 2>&1; then
      export __NV_PRIME_RENDER_OFFLOAD=1 __GLX_VENDOR_LIBRARY_NAME=nvidia
      export QT_XCB_GL_INTEGRATION=xcb_glx
      echo 'ADAM: requesting NVIDIA PRIME rendering for Gazebo/RViz.'
    fi
    ;;
  nvidia)
    export __NV_PRIME_RENDER_OFFLOAD=1 __GLX_VENDOR_LIBRARY_NAME=nvidia
    export QT_XCB_GL_INTEGRATION=xcb_glx
    ;;
  default) ;;
  *) echo 'ADAM_GPU must be auto, nvidia or default' >&2; exit 2 ;;
esac
exec ros2 launch adam_bringup centered_navigation.launch.py "$@"
