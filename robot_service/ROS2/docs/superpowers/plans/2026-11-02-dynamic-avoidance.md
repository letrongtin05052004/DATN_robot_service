# Dynamic avoidance Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development. Execute continuously; user approved design and implementation plus visible Gazebo/RViz.

**Goal:** Chủ động né người trong Gazebo, không kẹt sau remove, giữ thuật toán và tốc độ đã duyệt.
**Architecture:** Giữ SmacPlanner2D/MPPI/RotationShim và chuỗi smoother/collision monitor. Sửa critic trước, đo runtime, chỉ sửa lớp khác khi có tái hiện.
**Tech Stack:** ROS2 Jazzy, C++17/gtest, Python3.12/unittest, Gazebo Harmonic/RViz.
**Spec:** docs/superpowers/specs/2026-11-02-dynamic-avoidance-design.md

## Global Constraints
- Chỉ ROS2/**; không ghi .ai-flow cũ, không đụng robot thật.
- Tốc độ steady tiến 0,3–0,6 m/s; thẳng 0,5–0,6. User duyệt ngoại lệ start/brake/stop/turn/goal approach.
- Không force vx_min .3, không tăng watchdog, không xóa observed body hay thu footprint để tạo PASS.
- Một coding agent tại một thời điểm. Không commit source nền chưa tracked của user; lưu before/diff/hash trong outputs riêng.
- Native subagents không nhận đúng task thì dùng trực tiếp 9Router với context/tool loop giới hạn ownership; không coi lời xác nhận là thực thi.

## Review Focus
- Track đứng yên vẫn giữ body; axis noise không đảo phía (Task1).
- Commit không sống qua rewind/track loss/goal đổi và không mất do replan cùng goal (Task1).
- Lane đã chọn bị chặn: chọn lại hoặc dừng, không áp preference sai (Task1).
- Người tự rời đường không tính proactive PASS; data thiếu không PASS (Task2).
- LiDAR/TF mất vẫn fail-safe; Home không trùng action; exception speed không suy từ speed thấp (Task3).

### Task 1: Stable passing decision
**Owner:** DeepSeek; **Reviewer:** Claude, GPT verifies.
**Files:** src/adam_corridor_controller/include/adam_corridor_controller/predictive_gap.hpp; src/adam_corridor_controller/src/predictive_critic.cpp; src/adam_corridor_controller/test/test_predictive_gap.cpp. CMakeLists.txt chỉ nếu test integration cần.
**Interfaces:** Giữ predictedGap/predictivePenalty; corridorAxis thêm fallback hoặc helper tối thiểu khi speed<.15, confirmation age hiện.45. Dùng data.path làm trục path (hướng tiến), ưu tiên committed axis; không dùng yaw robot đang quay thay corridor. Passing side giữ bằng track born, TTL hiện.6, kiểm tra lại lane.
- [ ] Viết regression FAIL: tiny velocity không sinh axis; stopped body trước robot được tránh, sau robot không kéo quay; revalidate committed lane; clock rewind/expired track clears state; same-goal replans giữ state, goal endpoint đổi reset state.
- [ ] Build/run để chứng minh RED: source /opt/ros/jazzy/setup.bash; source install/setup.bash; colcon build --packages-select adam_corridor_controller; colcon test --packages-select adam_corridor_controller --event-handlers console_direct+; colcon test-result --verbose.
- [ ] Sửa tối thiểu; giữ physical collision scoring và observed bodies. Không bypass freshness hay sửa YAML lúc này.
- [ ] GREEN + self-review. Báo before diff, lệnh/output RED/GREEN tại outputs/dynamic_avoidance_20261102/implementation/task1.md. Không commit hoặc spawn reviewers.
- [ ] Claude review source/diff, fix loop nếu có, GPT kiểm lại.

### Task 2: Proactive and speed measurements
**Owner:** DeepSeek task mới; **Reviewer:** GPT; Gemini tư vấn context read-only.
**Files:** scripts/test_dynamic_navigation.py, scripts/dynamic_scenarios.py, tests/check_dynamic_scenarios.py; scripts/analyze_avoidance_trial.py nếu đã có metric phù hợp. Không tạo framework.
**Interfaces:** Giữ RPC motion and Backend action ownership; mở rộng scenario person ngược chiều, dừng và remove; fixtures vật tĩnh/sudden intrusion dùng scene/harness có sẵn. Audit reference path before encounter, signed lateral shift/time of pass, phases identified before run. controller metric dùng FollowPath thay DynamicAvoidance.
- [ ] Regression FAIL cho metric: đứng chờ người rời đường FAIL; lệch ngang>=.20 trong3s khi người vẫn phía trước đủ tiêu chí onset; vượt người<=30s scene opposing/stationary. Không có contact telemetry/data thiếu => không PASS.
- [ ] Regression FAIL speed: phase labels từ events/state, start1.5s và goal distance<=.6 là ngoại lệ; crawl ngoài ngoại lệ FAIL, overspeed>.6 FAIL; straight1.5m/chord dev<=.05/yaw<=.1, không projected conflict2.5s; >=3s continuous coverage.
- [ ] Sửa audit tối thiểu và test GREEN. Lưu report task2.md, review.

### Task 3: Simulation verification, scoped repairs and visible demo
**Owner code repairs:** DeepSeek, chỉ file chứng minh lỗi; **Owner runtime:** GPT, **Reviewer:** Claude whole-change.
**Files candidates:** scripts/dynamic_speed_guard.py, src/adam_corridor_controller/src/prediction_layer.cpp, scripts/manual_room_test.py và tests hiện hữu; src/adam_bringup/config/nav2_iuh_centered.yaml chỉ tune có bằng chứng.
- [ ] Build mới packages-up-to adam_bringup; unit suites Python + colcon packages controller/dynamic.
- [ ] ROS_DOMAIN_ID=76, GZ_PARTITION=adam_avoidance_20261102, local discovery. Mở centered_navigation headless:=false rviz:=true trên DISPLAY=:1, log vào outputs riêng. Không chạy đồng thời localization và SLAM.
- [ ] Chạy fixture static, opposing moving + stopped + person legs, crossing proactive, sudden collision/blocked escape, remove->Home, stale advisory/scan và rewind có thể bằng isolated tests. Không gửi cmd_vel trực tiếp.
- [ ] Nếu fail: log/timeline -> test RED -> DeepSeek sửa nhỏ -> review -> retest ảnh hưởng. Không nới acceptance để đạt.
- [ ] Kiểm tốc độ từ odom và cmd streams; không che 0.601 overshoot bằng tolerance ngầm. Nếu cần giới hạn target dưới.6 có headroom có căn cứ từ simulation và test config.
- [ ] Giữ Gazebo/RViz và panel mở cho user, robot cuối về Home không goal vô hạn. Lưu report cuối, thiếu ca nào ghi rõ CHANGES_REQUIRED.
