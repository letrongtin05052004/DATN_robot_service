# Repair phiên/mặt và reminder — 2026-10-13

Request mới nhất supersedes mốc 30–40s: chỉ đóng phiên sau 45s liên tục KHÔNG thấy đúng mặt người giữ phiên. Mặt khác không reset timer. GPT review/Vision, Claude phương án, Gemini toàn bộ backend, DeepSeek tablet. Coding tuần tự; không Muse. Chỉ logic verification, không restart/deploy/live acoustic/E2E lượt này; giữ MQTT, GHIM human voice.

Evidence: artifacts/dialogue_mechatronics_automation_20261013_2203/REPORT.md. Phiên đóng 22:14:55 sau 45s tính từ answer, trong khoảng mất mặt quan sát ~0.345579s. SessionManager.is_expired dùng last_activity_at; robot_backend.step_run_loop đóng ngay khi expired && !face_detected && !busy. Voice listener có timer riêng no-face/no-speech reset khi busy/speech, không cùng semantics.

Tablet robot_socket_service.dart gaze false gọi _cancelInSessionReminder(revertSubtitle:true), restore _lastAnswerSubtitle; gaze true khởi timer 8s lại. User thấy hồng nháy về answer cũ 2–3 lần. Root branch rõ; phải giữ reminder đang hiện xuyên brief absence, vẫn kết thúc khi phiên đóng/disconnect/new answer. Timer chưa kích hoạt có thể tạm hủy khi owner absent, không restore answer khi reminder đã hiện.

Vision hiện MediaPipeFaceTracker + FaceTargetSelector chọn mặt theo vị trí/kích thước; KHÔNG có identity recognition. name='Khách' không phải ID. Landmark/center/track ID không đủ xác minh cùng người. Đã cài OpenCV/numpy, chưa thấy SFace weights. Cần native OpenCV SFace hoặc model xác minh thật, RAM-only template, opaque face ID/vision epoch, không publish embedding/crop, fail-closed khi model unavailable/ambiguous. Không thể khẳng định ai nói trong nhiều mặt vì không có speaker localization; chỉ khóa khi wake có duy nhất một mặt đủ chất lượng; nhiều mặt chưa bind thì unknown. Cần phân biệt presence thô với session-owner presence; chỉ owner presence reset timeout/reminder; restart epoch không tự bind lại trong phiên.

Phạm vi lượt này chỉ 2 bug + owner gating mới. Context drift D5 và missing completed marker giữ tồn đọng, không mở rộng sửa assistant.

Candidate source: Computer_vision_1/emotion_detection.py, gaze_tracking.py; AI ADAM/src/camera_server.py, src/voice_listener.py, src/conversation/session_manager.py, session_state.py, robot_backend.py; Adam_face_tablet/apptest/lib/services/robot_socket_service.dart, test/robot_socket_audio_events_test.dart.

Acceptance: brief0.35s/44.999s absence survives, exactly45s closes; owner returns resets; stranger doesn't reset; busy/speech not reset absence timer (defer close while busy only); no bind to stranger after lock; missing/stale/malformed identity fail closed, reset on new session; pink remains across short missing/stranger gaze, genuine new output/end/disconnect cancels; 8s timer remains idempotent. Logic mocks distinct from real identity/E2E accuracy. Small diffs, existing dependencies, tests runnable offline.
