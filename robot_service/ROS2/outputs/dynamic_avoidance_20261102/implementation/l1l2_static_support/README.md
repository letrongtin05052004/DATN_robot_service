# L1 + L2: chặn body giả từ vật tĩnh (Claude design, 2026-11-03)

Mọi lệnh chạy từ /home/tinle/DATN/robot_service/ROS2. D=outputs/dynamic_avoidance_20261102/implementation/l1l2_static_support

## Bước 0 — snapshot
cp scripts/dynamic_speed_guard.py $D/before_dynamic_speed_guard.py
cp src/adam_corridor_controller/src/prediction_layer.cpp $D/before_prediction_layer.cpp
cp src/adam_corridor_controller/test/test_prediction_layer.cpp $D/before_test_prediction_layer.cpp
cp src/adam_corridor_controller/CMakeLists.txt $D/before_CMakeLists.txt

## Bước 1 — RED trên source hiện tại (phải FAIL ở static fixtures)
python3 -I $D/check_l1_static_support_replay.py scripts/dynamic_speed_guard.py scripts/dynamic_speed_guard.py $D/fixtures outputs/dynamic_avoidance_20261102/implementation
(Kỳ vọng: KeyError 'StaticSupport' => RED, vì chưa có class.)

## Bước 2 — áp L1, kiểm thử offline
patch -p0 scripts/dynamic_speed_guard.py < $D/l1_dynamic_speed_guard.diff
python3 -I $D/test_l1_static_support.py scripts/dynamic_speed_guard.py                    # L1_UNIT_PASS
python3 -I $D/check_l1_static_support_replay.py $D/before_dynamic_speed_guard.py scripts/dynamic_speed_guard.py $D/fixtures outputs/dynamic_avoidance_20261102/implementation   # L1_REPLAY_PASS
python3 -I tests/check_dynamic_scenarios.py                                              # 146 OK
Mutation (bắt buộc RED): sed 's/CLEAN=.3;/CLEAN=.2;/' scripts/dynamic_speed_guard.py > /tmp/mut.py && python3 -I $D/check_l1_static_support_replay.py $D/before_dynamic_speed_guard.py /tmp/mut.py $D/fixtures outputs/dynamic_avoidance_20261102/implementation  # L1_REPLAY_FAIL

## Bước 3 — áp L2, build + gtest
(cd src/adam_corridor_controller && patch -p1 < ../../$D/l2_prediction_layer.diff)
colcon build --packages-select adam_corridor_controller
colcon test --packages-select adam_corridor_controller && colcon test-result --verbose     # 94 tests, 0 failures
Mutation (bắt buộc RED): xoá dòng `nearFootprint(wx,wy,footprint_` → build → ./build/adam_corridor_controller/test_prediction_layer
  => BodyNeverPaintsLethalUnderCurrentFootprint FAILED. Khôi phục, build lại.

## Bước 4 — trước sim
install hash của lib + scripts/dynamic_speed_guard.py đã install; full runtime param dump (giữ noise false/shim true/vx .59/collision 1e9).
Sim: cùng gate static_cruise_runtime_gate.md. Thêm tiêu chí: /dynamic_speed_guard/state không có observed_bodies gần thùng; log 'static_vetoed' > 0 khi đi qua thùng.

## Fixtures
fixtures/*.json.gz tạo bởi extract_bag_fixture.py từ các bag trong live/ (bag tĩnh có /map). Truth: chỉ có thùng tĩnh → mọi body là giả.
Fixtures người thật: stopped_scan / motion_opposing / motion_crossing (có truth) ở implementation/.
person_temporal_bag, stopped_body_bag không có /map → không trích được (stopped_body đã có stopped_scan_fixture).
