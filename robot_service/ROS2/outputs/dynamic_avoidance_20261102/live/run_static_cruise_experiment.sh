#!/usr/bin/env bash
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROS2_ROOT="/home/tinle/DATN/robot_service/ROS2"
RUN_ID="${1:-run1}"
OUT_DIR="${SCRIPT_DIR}"

source "${SCRIPT_DIR}/environment_static_cruise.sh"
export PYTHONPATH="${ROS2_ROOT}/scripts:${PYTHONPATH}"

echo "=== [1/8] Cleaning old processes on domain ${ROS_DOMAIN_ID} ==="
python3 "${SCRIPT_DIR}/manage_static_cruise_sim.py" stop || true

echo "=== [2/8] Launching Gazebo + Nav2 stack ==="
cd "${ROS2_ROOT}"
ros2 launch adam_bringup centered_navigation.launch.py headless:=false rviz:=true > "${OUT_DIR}/static_cruise_${RUN_ID}_sim.log" 2>&1 &
SIM_LAUNCH_PID=$!
echo "Simulation launched with PID ${SIM_LAUNCH_PID}"

# Wait for Nav2 readiness
echo "=== [3/8] Waiting for Nav2 stack readiness ==="
READY=0
for i in $(seq 1 60); do
    if ros2 lifecycle get /controller_server 2>/dev/null | grep -q "active"; then
        READY=1
        echo "Nav2 controller_server is active after ${i}s."
        break
    fi
    sleep 1
done

if [ $READY -ne 1 ]; then
    echo "ERROR: Nav2 controller_server failed to become active within 60 seconds!"
    python3 "${SCRIPT_DIR}/manage_static_cruise_sim.py" stop || true
    exit 1
fi

# Extra settle time for costmap and localization
sleep 5

echo "=== [4/8] Spawning static obstacle ==="
python3 "${SCRIPT_DIR}/obstacle_control.py" spawn > "${OUT_DIR}/static_cruise_${RUN_ID}_spawn.json"
cat "${OUT_DIR}/static_cruise_${RUN_ID}_spawn.json"

# Wait for costmap perception to register obstacle
echo "Waiting 8s for costmap to incorporate obstacle..."
sleep 8

echo "=== [5/8] Dumping runtime parameters ==="
ros2 param dump /controller_server > "${OUT_DIR}/static_cruise_${RUN_ID}_controller.yaml" || true

echo "=== [6/8] Starting rosbag recording ==="
rm -rf "${OUT_DIR}/static_cruise_${RUN_ID}_bag"
ros2 bag record -o "${OUT_DIR}/static_cruise_${RUN_ID}_bag" \
    /cmd_vel /cmd_vel_nav /clock /tf /global_costmap/costmap_raw /plan /scan \
    /cmd_vel_smoothed /tf_static /dynamic_obstacle_tracks /dynamic_obstacle_bodies \
    /dynamic_speed_guard/state /speed_limit /local_costmap/costmap_raw /map /odom \
    > "${OUT_DIR}/static_cruise_${RUN_ID}_bag.log" 2>&1 &
BAG_PID=$!
echo "Rosbag recording started (PID ${BAG_PID})"
sleep 2

echo "=== [7/8] Running static speed runner ==="
set +e
python3 "${ROS2_ROOT}/outputs/dynamic_avoidance_20261102/implementation/static_speed_runner.py" \
    --run --output "${OUT_DIR}/static_cruise_${RUN_ID}.json" \
    > "${OUT_DIR}/static_cruise_${RUN_ID}.log" 2>&1
RUNNER_EXIT=$?
set -e
echo "Runner exited with code ${RUNNER_EXIT}"

echo "=== [8/8] Stopping bag, cleaning obstacle and shutting down ==="
kill -2 ${BAG_PID} 2>/dev/null || true
sleep 3

python3 "${SCRIPT_DIR}/obstacle_control.py" remove > "${OUT_DIR}/static_cruise_${RUN_ID}_remove.json" || true
grep -c "Control loop missed its desired rate" "${OUT_DIR}/static_cruise_${RUN_ID}_sim.log" > "${OUT_DIR}/static_cruise_${RUN_ID}_loop_misses.txt" || true

python3 "${SCRIPT_DIR}/manage_static_cruise_sim.py" stop > "${OUT_DIR}/static_cruise_${RUN_ID}_stop.json" || true

echo "=== Completed static cruise ${RUN_ID} ==="
exit ${RUNNER_EXIT}
