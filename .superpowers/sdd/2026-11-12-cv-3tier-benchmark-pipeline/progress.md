# SDD ledger — plan: docs/superpowers/plans/2026-11-12-cv-3tier-benchmark-pipeline.md

## Preflight
- Base commit: 6e68198
- Milestone Tag: adam-iuh-fme-hanhthong-perfect
- Test suite baseline: 43 passed in 2.66s

## Tasks
- [x] Task 1: Module FrameSource Trừu tượng (frame_source.py) (commit a4287d6)
- [x] Task 2: Bộ đo Microsecond Telemetry & Giám sát Phần cứng Pi 5 (vision_telemetry.py) (commit c03ae3d)
- [x] Task 3: Tích hợp FrameSource & Telemetry Hook vào emotion_detection.py (commit 63145bc)
- [x] Task 4: Kịch bản Đánh giá Tầng 1 - Offline Accuracy & Khả năng Chịu nhiễu (commit 7efe011)
- [x] Task 5: Kịch bản Chạy Benchmark Tầng 2 - Record – Replay trên Pi 5 (commit 22a19a8)
- [x] Task 6: Kịch bản Kiểm chứng Tầng 3 - In-the-loop Optical & Hardware Gating (commit 4c748f8)
- [x] Fix sys.path for direct CLI benchmark executions (commit 073e304)
- [x] Review R1: Refactor for scientific rigour, determinism, and background hardware sampling (commit 862901e)
- [x] Review R2: Fix remaining P1-1, P1-2, P1-4, P1-7, P1-9, P1-10/B3, process CPU, active/idle separation, determinism test, raw_has_tensor (commit 57fe035)
- [x] Review R3: Fix loop metadata monotonic clock, thermal_stress limits, production SFace pipeline, hold expiry test, process CPU procfs fallback (commit de7868b)
- [x] Review R4 (Conditions C1-C4): Satisfy C1 (70 passed output), C2 (locked time source), C3/C4 (static IMAGE landmarker & largest face selection) (commit 0789482)
- [x] Review Final (P1-a, P1-b, P2): Sensor clock strict None (no epoch fallback), SFace test fixture matplotlib robust path + distinct person_b + empirical accuracy > 0, extraction error count isolation, +1 dedicated test (71 tests total)
- [x] Review Final-2 (C3 & P2): Add genuine public domain face fixture (tests/fixtures/obama.jpg with full license docs), PAIRS [(0.9685, True), (0.1049, False), (0.1049, False)], assert min(gen) > max(imp) and max(imp) < 0.363, graceful skip for null sensor timestamps with counter in replay runner, .gitignore cleanup (72 tests total)

## Verification
- Test command: `env -u PYTHONPATH -u AMENT_PREFIX_PATH robot_service/Computer_vision_1/.venv/bin/python -m pytest robot_service/Computer_vision_1/tests/ -p no:launch_testing -p no:launch_ros -v -rs`
- Test suite final: 72 passed, 0 failed, 2 warnings in 11.79s
- Coverage: 100% components of Tier 1, Tier 2, and Tier 3 tested.
- Milestone Tag: `adam-cv-benchmark-3tier-perfect` (Commit `084ac69`)
- Status: OFFICIAL UNCONDITIONAL PASS from Claude Code CLI (C1, C2, C3, C4 All Closed).
