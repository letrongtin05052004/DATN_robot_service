#!/usr/bin/env python3
"""Kiểm tra tĩnh scaffold ROS2 bằng thư viện chuẩn Python."""

import ast
import math
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import unquote


SKIP_DIRS = {"build", "install", "log", "cache", "__pycache__", ".pytest_cache"}
LINK_RE = re.compile(r"!?\[[^\]]*\]\(\s*(?:<([^>]+)>|([^)\s]+))(?:\s+[\"'][^\"']*[\"'])?\s*\)")


def check_package_xml(pkg_path: Path):
    assert pkg_path.is_file(), f"Missing file: {pkg_path}"
    root = ET.parse(pkg_path).getroot()
    assert root.tag == "package", f"Root tag must be <package>, got: {root.tag}"

    name = root.findtext("name")
    assert name == "adam_bringup", f"Incorrect package name: {name}"
    assert root.findtext("buildtool_depend") == "ament_cmake", (
        "buildtool_depend must be ament_cmake"
    )

    maintainer = root.find("maintainer")
    assert maintainer is not None and (maintainer.text or "").strip(), (
        "Maintainer name must be non-empty"
    )
    assert "@" in maintainer.get("email", ""), (
        "Maintainer email must be non-empty and contain @"
    )
    assert root.findtext("license", "").strip(), "License must be non-empty"

    exec_depends = {node.text for node in root.findall("exec_depend")}
    assert {"launch", "launch_ros", "rviz2"} <= exec_depends, (
        "Missing direct launch/rviz2 exec_depend entries"
    )
    assert root.findtext("test_depend") == "python3", "Missing python3 test_depend"


def check_cmakelists(cmake_path: Path):
    assert cmake_path.is_file(), f"Missing file: {cmake_path}"
    content = cmake_path.read_text(encoding="utf-8")
    compact = " ".join(content.split())
    assert "project(adam_bringup)" in compact, "CMakeLists.txt missing project(adam_bringup)"
    assert "find_package(ament_cmake REQUIRED)" in compact, "Missing required ament_cmake"
    assert "if(BUILD_TESTING) enable_testing()" in compact, "Tests must be registered explicitly"
    assert "find_package(Python3 REQUIRED COMPONENTS Interpreter)" in compact, (
        "Python3 interpreter must be required when testing"
    )
    assert "add_test( NAME check_scaffold COMMAND ${Python3_EXECUTABLE}" in compact, (
        "check_scaffold test is not registered"
    )
    assert "ament_package()" in compact, "CMakeLists.txt missing ament_package()"


def check_launch_script(launch_path: Path):
    assert launch_path.is_file(), f"Missing file: {launch_path}"
    parsed = ast.parse(launch_path.read_text(encoding="utf-8"), filename=str(launch_path))
    node_calls = [
        node
        for node in ast.walk(parsed)
        if isinstance(node, ast.Call)
        and (
            (isinstance(node.func, ast.Name) and node.func.id == "Node")
            or (isinstance(node.func, ast.Attribute) and node.func.attr == "Node")
        )
    ]
    assert len(node_calls) == 1, f"Inspect launch must create exactly one Node, got {len(node_calls)}"
    keywords = {item.arg: item.value for item in node_calls[0].keywords}
    package = keywords.get("package")
    executable = keywords.get("executable")
    assert isinstance(package, ast.Constant) and package.value == "rviz2", (
        "Inspect launch Node package must be rviz2"
    )
    assert isinstance(executable, ast.Constant) and executable.value == "rviz2", (
        "Inspect launch Node executable must be rviz2"
    )


def check_markdown_links(ros2_root: Path):
    root = ros2_root.resolve()
    parent_doc = root.parent / "tongquanduan.md"
    for md_path in ros2_root.rglob("*.md"):
        relative = md_path.relative_to(ros2_root)
        if any(part.lower() in SKIP_DIRS for part in relative.parts[:-1]):
            continue
        content = md_path.read_text(encoding="utf-8")
        content = re.sub(r"```.*?```", "", content, flags=re.S)
        for match in LINK_RE.finditer(content):
            target = match.group(1) or match.group(2)
            if not target or target.startswith(("#", "//")):
                continue
            if re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", target):
                continue
            target = unquote(target.split("#", 1)[0].split("?", 1)[0])
            if not target:
                continue
            candidate = (md_path.parent / target).resolve()
            try:
                candidate.relative_to(root)
            except ValueError:
                if not parent_doc.is_file():
                    continue
            assert candidate.exists(), f"Broken local link in {md_path}: {target}"


def check_navigation_tuning(ros2_root: Path):
    import yaml

    config_path = ros2_root / "src" / "adam_bringup" / "config" / "nav2_iuh_centered.yaml"
    assert config_path.is_file(), f"Missing file: {config_path}"
    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))

    follow_path = config["controller_server"]["ros__parameters"]["FollowPath"]
    smoother = config["velocity_smoother"]["ros__parameters"]
    critic = follow_path["AdamPredictiveCritic"]

    assert 0.5 <= follow_path["vx_max"] <= 0.59, (
        f"FollowPath.vx_max must be in [0.5, 0.59], got {follow_path['vx_max']}"
    )
    assert 0.5 <= smoother["max_velocity"][0] <= 0.59, (
        f"velocity_smoother.max_velocity[0] must be in [0.5, 0.59], got {smoother['max_velocity'][0]}"
    )
    assert smoother["max_velocity"][2] == 0.6, (
        f"velocity_smoother.max_velocity[2] must stay 0.6, got {smoother['max_velocity'][2]}"
    )
    horizon = follow_path["time_steps"] * follow_path["model_dt"]
    assert horizon >= 2.4, f"MPPI horizon time_steps*model_dt must be >= 2.4 s, got {horizon}"
    assert critic["preferred_clearance"] >= 0.5, (
        f"preferred_clearance must be >= 0.5, got {critic['preferred_clearance']}"
    )
    assert critic["critical_clearance"] == 0.1, (
        f"critical_clearance must stay 0.1, got {critic['critical_clearance']}"
    )
    assert follow_path["vx_max"] == 0.59, (
        f"FollowPath.vx_max must stay 0.59, got {follow_path['vx_max']}"
    )
    critics = follow_path["critics"]
    assert "VelocityDeadbandCritic" not in critics, (
        f"VelocityDeadbandCritic must stay out of critics list (goal fighting), got {critics}"
    )
    assert "VelocityDeadbandCritic" not in follow_path, (
        "VelocityDeadbandCritic config block must be deleted, not disabled"
    )
    assert follow_path["angular_dist_threshold"] == 0.5, (
        f"RotationShim angular_dist_threshold must be 0.5, got {follow_path['angular_dist_threshold']}"
    )
    assert follow_path["angular_disengage_threshold"] == 0.15, (
        f"RotationShim angular_disengage_threshold must be 0.15, got {follow_path['angular_disengage_threshold']}"
    )
    assert follow_path["rotate_to_heading_once"] is True, (
        "RotationShim rotate_to_heading_once must stay true"
    )
    fixture_error = abs(math.pi - math.atan2(0.246, -0.25))
    assert (
        follow_path["angular_disengage_threshold"]
        < follow_path["angular_dist_threshold"]
        < fixture_error
    ), (
        "RotationShim thresholds must bracket initial fixture error "
        f"{fixture_error:.3f}: disengage < threshold < initial error"
    )
    footprint = config["local_costmap"]["local_costmap"]["ros__parameters"]["footprint"]
    assert "[0.26, 0.25]" in footprint and "[-0.26, -0.25]" in footprint, (
        f"local footprint must stay unchanged, got {footprint}"
    )


def main():
    ros2_root = Path(__file__).resolve().parent.parent
    package_root = ros2_root / "src" / "adam_bringup"
    check_package_xml(package_root / "package.xml")
    check_cmakelists(package_root / "CMakeLists.txt")
    check_launch_script(package_root / "launch" / "inspect.launch.py")
    check_navigation_tuning(ros2_root)
    check_markdown_links(ros2_root)
    print("PASS: ROS2 scaffold checks succeeded.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
