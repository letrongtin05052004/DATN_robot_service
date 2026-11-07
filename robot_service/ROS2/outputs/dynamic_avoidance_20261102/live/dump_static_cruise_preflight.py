#!/usr/bin/env python3
import yaml, json, sys
from pathlib import Path

yaml_path = Path("/home/tinle/DATN/robot_service/ROS2/src/adam_bringup/config/nav2_iuh_centered.yaml")
with open(yaml_path) as f:
    cfg = yaml.safe_load(f)

ctrl = cfg["controller_server"]["ros__parameters"]["FollowPath"]
critics = ctrl["critics"]
cost_diag = ctrl.get("CostDiagCritic", {})

checks = {
    "regenerate_noises": ctrl.get("regenerate_noises"),
    "rotate_to_heading_once": ctrl.get("rotate_to_heading_once"),
    "vx_max": ctrl.get("vx_max"),
    "ax_max": ctrl.get("ax_max"),
    "model_dt": ctrl.get("model_dt"),
    "time_steps": ctrl.get("time_steps"),
    "critics": critics,
    "collision_cost": cost_diag.get("collision_cost")
}

print(json.dumps(checks, indent=2))

assert checks["regenerate_noises"] is False, "regenerate_noises must be False"
assert checks["rotate_to_heading_once"] is True, "rotate_to_heading_once must be True"
assert abs(checks["vx_max"] - 0.59) < 1e-4, "vx_max must be 0.59"
assert abs(checks["model_dt"] - 0.05) < 1e-4, "model_dt must be 0.05"
assert checks["time_steps"] == 48, "time_steps must be 48"
assert "AdamPredictiveCritic" in checks["critics"], "AdamPredictiveCritic must be in critics"
assert abs(checks["collision_cost"] - 1e9) < 1e-4, "collision_cost must be 1e9"

print("PREFLIGHT CONFIG: ALL PASS")
