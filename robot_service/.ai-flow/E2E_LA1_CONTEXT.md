# Technical Context Brief — sơ bộ

- Hệ thống: Python backend `AI ADAM`, Pi `Audio_service`, Flutter `Adam_face_tablet/apptest`, computer vision `Computer_vision_1`.
- Luồng: boosted_mic 16 kHz mono PCM16 → VAD → MQTT WAV → voice_listener STT/semantic/session → robot_backend/assistant retrieval, SQLite/LLM và guard → TTS MQTT → Pi queued/playing/played ACK → WebSocket tablet subtitle/mouth.
- Evidence S1: `log/voice_listener.log:68396`, session `session_20261013_102427_c495ed0e`, transcript đúng ý so sánh; guard `unsupported_institutional_claim`. Seed `AI ADAM/data/seeds/automation_vs_mechatronics.md` PENDING_REVIEW, không được tự nâng thành nguồn IUH chính thức.
- Evidence S2: `log/voice_listener.log:68420` turn chính; `:68426` từ chối “và vì sao” busy/pending ngay giây sau. Phải xác định cửa sổ ghép trước dispatch hoặc capture endpointing; không giả định đổi VAD threshold.
- S3: sqlite_tool địa chỉ X03.01A/Nhà X/Lầu 3 pass; giữ regression.
- Runtime read-only hiện tại: Pi `192.168.1.121`, SSH host-key pin `robot-pi5` qua `.ssh_known_hosts` thành công; audio-service/mosquitto active, Environment chỉ PYTHONUNBUFFERED=1. Backend PID 18700 listen 8008/8765. Tablet USB `5200488e4fd8b481` online.
- Python validation: `AI ADAM/venv/Scripts/python.exe`; adb `C:/Users/acer/AppData/Local/Android/Sdk/platform-tools/adb.exe`.
- Runner acoustic cũ `artifacts/deploy_20261008/communication_live_runner.py` mặc định nguồn volume 0.7, không pin SSH trong helper; không dùng nguyên trạng làm acceptance mới.
- GPT6 đã bàn giao map và spot-check S1. Log `backend_stdout_e2e_la1.log:336-338` xác nhận `domain_synthesis`, `sources_cleared=true` rồi guard từ chối `Ba ngành IUH xác minh:`. `_deepseek_messages` vẫn chèn số ngành IUH vào domain prompt từ `_major_cue`.
- Claude đề xuất gỡ injection định chế khỏi domain synthesis và ghép WAV bounded trước STT, không sửa guard/dispatch gates/VAD. Raw MQTT queue chỉ chứa bytes, chưa có session marker; cần cancellation dựa state trước dispatch, không giả định marker có sẵn.
- Baseline Codex tự chạy riêng suite: backend `1318 passed, 3 skipped, 109 subtests passed`; audio `120 passed, 6 subtests passed`; `git diff --check` exit 0. Chạy chung hai suite bị package `tests` collision; không dùng invocation đó.
- DeepSeek planning advisory LIVE thành công, model `deepseek-flash`, usage 3480 tokens, finish_reason stop, không truncation; file `DEEPSEEK_PLANNING_ADVISORY.json`.
- Gemini và Claude báo tool trong subagent trả `aborted`, chưa coding. Codex đang kiểm executor CLI Gemini read-only; không chuyển backend cho Codex/DeepSeek.

## Kết quả cuối — source/tests local, chưa live

- Fresh Gemini direct shell chạy được, đã sửa backend; không thay config/auth toàn cục. DeepSeek chỉ parser ngoài backend; coding tuần tự.
- S1 có hai cơ chế: prompt inject số ngành IUH và hậu xử lý `_verified_majors_correction` thay câu so sánh chung. Gemini sửa prompt và không dùng correction định chế trong domain knowledge; OutputGuard/approved source giữ nguyên.
- S2 root cause xác minh trực tiếp journal Pi 10:27:13: `Max speech duration reached (15.0s)`, packet473KB; tiếp ngay speech rồi 10:27:16 packet97KB/3.1s. Root là hard capture cap15, không phải giả thuyết pause. Bỏ queue coalescing/metadata, chỉ MAX_SPEECH_DURATION30 và tests.
- Codex final tự chạy: backend1321 passed/3 skipped/109 subtests; audio124 passed/6 subtests; targeted152 passed/1 skipped; Flutter audio-events33 tests pass; parser selfcheck pass, diffcheck exit0. In-memory mutation về15s làm regression18s fail đúng mong đợi.
- Production chưa đổi: Pi MAX15, localMAX30 (chỉ khác assignment này trong config); backend PID18700 chưa restart. Không có acoustic/human E2E mới. Overall CHANGES_REQUIRED, không complete.
