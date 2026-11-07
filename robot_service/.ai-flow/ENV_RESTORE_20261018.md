# Khôi phục môi trường Python — 18/10/2026

User cho phép cài lại toàn bộ môi trường Python liên quan dự án và tiếp tục task. Quyền này gỡ yêu cầu chờ xác nhận trong ENV_BLOCKER_20261018_1912.md.

- Codex sở hữu environment/runtime/test tooling; không sửa app. Gemini review read-only; DeepSeek vẫn là app coding owner.
- Backend `AI ADAM/venv` hỏng; giữ nguyên bằng cách chuyển sang tên backup cùng thư mục đã kiểm tra. Khôi phục đường dẫn cũ bằng CPython3.12.10, không dùng Python3.14 mặc định.
- `AI ADAM/.venv` là môi trường3.14 cũ, không phải runtime131. Vision `.venv` local là bản Linux3.13, không chạy trên Windows. Training `.train-venv`3.12.13 còn inventory.
- Khóa dependency trước cài; lưu inventory/lock để tái lập. Không giả có lock gốc của backend đã mất.
- Kiểm tra riêng Pi runtime thực sự dùng `/usr/bin/python3`; không sửa Python hệ thống/MQTT hoặc các backup Linux không chạy được khi chưa xác định dependency cần thiết.
- `pip check`, import native, hash source131, full regression backend OFF; sau đó mới reload broker192.168.1.175 và physical gain0.65 hai phía.
- Mọi gate E2E/memory/knowledge/sync còn OPEN. Khôi phục môi trường không đồng nghĩa complete.

## Kết quả kiểm chứng

- `AI ADAM/venv` và `AI ADAM/.venv`: cài mới CPython3.12.10, cùng freeze138packages gồm pip; cả hai pip check PASS. `.venv`3.14 cũ giữ tại `.venv.backup314_20261018`.
- Backend full regression: **2705 PASS,132subtests PASS,4skip cũ,263.76s**; XML `artifacts/session_context_20261018/pytest_ENVRESTORE_full.xml`. Bốn hash app131 giữ nguyên. AzureSpeech1.52.0/WebSocket16.1.1/PyAudio imports PASS.
- `Computer_vision_1/.venv`: thay bản Linux chép sang Windows bằng CPython3.12.10; bản cũ giữ `.venv.backup_linux_20261018`. pip check và cv2/mediapipe1.0.1/tensorflow2.21.0/fer imports PASS; tests22PASS.
- `Computer_vision_1/.train-venv`: reinstall đúng39pins từ inventory gốc; uv pip check và TensorFlow2.21.0/sklearn1.9.1 imports PASS. Không train lại model.
- `Audio_service/.venv` Windows: cài mới3.12.10; pip check và imports PASS; tests124PASS/6subtests.
- Pi: `/usr/bin/python3`3.13.5 vẫn là audio-service interpreter, audio imports PASS. Hai `.venv/bin/python` ARM64 cũ chỉ thiếu quyền chạy; sửa `u+x` đúng hai file, cả audio/vision imports PASS, không reinstall Python hệ thống. MQTT/audio-service vẫn active. System pip check có lỗi package OS/type-stubs/CUDA ngoài scope, không tự sửa.
- Lock resolution mới khác một số phiên bản unpinned cũ; không có đủ freeze131 trước mất venv để khẳng định tái lập bit-for-bit. Đã lưu lock + installed freeze cho backend/vision/audio và training original freeze; regression không đổi oracle.
- Tooling G09: correlate_multi130/probe_visual114 self-check PASS sau restore, chưa có verdict p95.
- Reload backend131: `live131_envrestore/backend.stdout.log`; MQTT192.168.1.175, tablet nối lại, /status idle/inactive trước physical; PIDs26200/5920 tại19:34, không dùng làm PID cố định.
