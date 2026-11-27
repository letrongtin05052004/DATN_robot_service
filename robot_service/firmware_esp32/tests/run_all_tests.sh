#!/usr/bin/env bash
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT

g++ -std=c++17 -O2 -DC8_REFERENCE_HEADER='"c8_reference_core.h"' "$SCRIPT_DIR/test_control_core.cpp" -o "$TMP_DIR/test_control_core"
"$TMP_DIR/test_control_core"

g++ -std=c++17 -O2 "$SCRIPT_DIR/test_turn_finish.cpp" -o "$TMP_DIR/test_turn_finish"
"$TMP_DIR/test_turn_finish"

g++ -std=c++17 -O2 "$SCRIPT_DIR/test_vel_mode.cpp" -o "$TMP_DIR/test_vel_mode"
"$TMP_DIR/test_vel_mode"

g++ -std=c++17 -O2 "$SCRIPT_DIR/test_battery_estimator.cpp" -o "$TMP_DIR/test_battery_estimator"
"$TMP_DIR/test_battery_estimator"

g++ -std=c++17 -O2 "$SCRIPT_DIR/test_charge_detector.cpp" -o "$TMP_DIR/test_charge_detector"
"$TMP_DIR/test_charge_detector"
