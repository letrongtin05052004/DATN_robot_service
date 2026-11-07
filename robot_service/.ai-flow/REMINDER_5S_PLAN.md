# implementation — reminder5s không phụ thuộc mặt, 14/10/2026

User đổi contract rõ ràng: sau khi Adam phát xong toàn bộ audio cuối của lượt, đủ5s tự hiện lời nhắc hồng dù chủ phiên vắng/chưa xác minh hoặc có người khác. Đây chỉ hiển thị trạng thái đang lắng nghe trong phiên còn active; KHÔNG nới identity/gaze/gesture/backend session guards. Timeout45s đúng chủ phiên giữ nguyên.

Contract này ưu tiên hơn CAFE_REMINDER_REPAIR_PLAN.md và mọi yêu cầu8s/owner-display gate cũ. Pending/new audio/subtitle/speech, sessionend/rollover/disconnect/dispose vẫn cancel đúng như trước. DuplicateACK/gaze/state không dời deadline. Không hiện sớm ở4.999s; hiện tại5.000s dù chưa từng nhận gaze hoặc ownerfalse. Sessionend trước5s không hiện lại.

Owner DeepSeek: `Adam_face_tablet/apptest/lib/services/robot_socket_service.dart`, `test/robot_socket_audio_events_test.dart`, `test/continuous_gaze_reminder_diagnostic_test.dart`, `.ai-flow/DEEPSEEK_REMINDER_5S_IMPLEMENTATION.md`. Chỉ đổi duration và bỏ gate owner cho display, cập nhật comments/tests contract cũ; không refactor hoặc thêmdependency. Preserve dirtyedits. Một codingagent.

GPT review/validation: Fluttercwd `C:/src/flutter/flutter/bin/flutter.bat test --no-pub --reporter json`, `C:/src/flutter/flutter/bin/flutter.bat analyze --no-pub`, `C:/src/flutter/flutter/bin/flutter.bat build apk --release --no-pub --build-name=1.0.12 --build-number=19`. Repo scoped gitdiffcheck. Targeted gồm2testfile trên. Giữ assertions ownerstate/stalegaze/identity, nhưng không còn kỳ vọng các trạng thái đó chặn pink sau5s. Regression4.999/5.000 vớiownerabsent vànogaze, pendingsegments cancel và sessionend/disconnect trướcdeadline.

Rollout install-r giữdata, backup APK18 trướcbuild; verify installedversion/hash, reverse8765/Online. Không restart backend/MQTT/Vision/audio; gain0.5/0.7 giữ nguyên. Logic/simulated và liveE2E phân biệt rõ; không kế thừa live8s thành live5sPASS.
