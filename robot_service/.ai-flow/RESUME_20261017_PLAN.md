# Resume repair56 — implementation contract

## Context và ownership

Brief `.ai-flow/RESUME_20261017_BRIEF.md`. DeepSeek advisor đã gọi API nhưng trả sai schema/truncation; không coi là tư vấn hợp lệ. GPT spot-check language_policy333 và speech_terms catalog xác nhận false refusal. Một coding agent mỗi lần.

1. DeepSeek executor: `AI ADAM/src/language_policy.py`, `AI ADAM/tests/test_technical_name_language_20261017.py`, `Audio_service/config.py`. Chỉ exception full-string technical names/list, sau foreign-script check, reuse lightweight catalog, cả package/top-level imports. Không nới ngưỡng chung hoặc guards. Chỉ đổi SPEAKER_VOLUME_BOOST1.0 thành0.6; MIC_GAIN1.1 giữ. Test positives/negatives và actual stream_answer với guards thật.
2. Gemini read-only review diff và tổng quát hóa, đưa counterexamples, không app edits khi chưa phân lại ownership. Handoff riêng `.ai-flow/GEMINI_RESUME_REVIEW.md`.
3. GPT tooling: physical_pair replay0.6 (nguồn nguyên gain), rig env IP. GPT độc lập chạy targeted/fullsuite/held-outs; sửa lỗi qua đúng owner, không tự code app.

## Acceptance / verification

Repair56b: DeepSeek đã áp 3 file nhưng executor không chạy test do executable relative trên Windows (WinError2). GPT chạy độc lập: 314PASS,2FAIL. Test stream dùng câu ngoài taxonomy; sửa câu test sang `Ngôn ngữ lập trình nào phổ biến trong AI và cơ điện tử?`, assert đúng Python. và len(fake.calls)==1, không introspection/collector boilerplate. Regression thứ hai: unvalidated typing prefix PLC không được ghi đè full caption cũ. Bổ sung ownership DeepSeek `AI ADAM/src/ws_server.py` chỉ guard typing cho technical_name_list chưa prevalidated; full name caption và prevalidated typing vẫn hợp lệ. Không sửa legacy tests. Rút exception về catalog + một fullmatch regex, không parser lặp/đoán kiểu catalog. Test commands argv dùng absolute Python path.

- Tên Python, AI, AIoT, IoT, PLC, SCADA và catalog kỹ thuật hợp lệ không bị từ chối ngôn ngữ. Unknown English, foreign script, URL/email/numeric/injection không được exemption; không thay source/safety guard.
- Session nguyên văn/correction giữ intent; không dùng topic cũ sai, không đổi đại từ ai/tên người. Full archive và reset kiểm logic; E2E xác nhận correction trong cùng sessionID thật.
- Âm lượng Adam0.6 tại playback, giọng hỏi0.6 tại một stage từ source nguyên gain; không double attenuation, mic/VAD/IPA/timer giữ.
- Matrix cơ bản: PLC/SCADA/Python/AI/IoT/AIoT + ai người; trung cấp: sensor/encoder/PID/Modbus; nâng cao: cascade PID/PLC scan/robot kinematics/vision latency. Thêm correction đổi thuật ngữ, topic return, an toàn liên động, IUH không nguồn. Không bịa curriculum.
- Nội dung gọn đủ ý, không yêu cầu gõ, caption/lips theo audio thật và played ACK từng gói. Không fake query/face/history/ACK.
- Cwd `AI ADAM`: `venv/Scripts/python.exe -X utf8 -m pytest tests/test_technical_name_language_20261017.py tests/test_vietnamese_language_policy.py tests/test_scope_routing.py tests/test_session_transport_20261017.py -q --tb=short`; sau đó `venv/Scripts/python.exe -X utf8 -m pytest tests -q --tb=short -rs`.
- Cwd root: `AI ADAM/venv/Scripts/python.exe -X utf8 -m pytest Audio_service/tests/test_systemd_service.py -q`; 5 GPT script checks trong brief và physical_pair `--self-check`.
- E2E Pi192.168.1.175/tablet thật; giữ failed trials; synthetic và recorded-human ghi riêng. Nếu fail quay repair/review/test. Không gọi complete bằng unit PASS.

## Không làm / rollout

GPT rollout ownership bổ sung `start_backend_runner.bat`: một biến môi trường MQTT_BROKER_IP=192.168.1.175, tránh sửa .env/keys hay sourceconfig và giữ lần khởi động sau đúng Pi. Runtime test mới dùng env cùng giá trị, logs mới riêng trong artifacts; không overwrite logs phiên cũ. Driver giọng hỏi chờ1.1s sau played, vượt MIC_RESUME_COOLDOWN1.0s giữ nguyên production; không sửa timer/microphone.

Repair57: DeepSeek được giao thêm `AI ADAM/src/voice_listener.py` chỉ khối chọn adjacent QA (khoảng1550–1628), cùng test mới hiện có. Nếu explicit last_assistant_answer mâu thuẫn latest historyassistant thì không mượn paired user cũ hoặc fallback last_query để tạo AI evidence. Không sửa alias/câu trả lời/ngưỡng. `language_policy.py` phải fullmatch catalog có số ESP32/STM32, không cho số rời hay suffix tùy ý; cho phép list liên từ Việt `và`/`hoặc`, không English `and`/`with`. Rút parser thành regex catalog stdlib nhỏ; giữ prior foreign checks và typing fix. Gemini đọc review57 sau DeepSeek xong.

Không đổi model training, OS, dependencies, VAD/micgain/timer, source/privacy, giọng IPA hay Flutter khi chưa có evidence. Không reset worktree. Rollout source đã kiểm và hash xác minh; stop chỉ runtime robot cần thay, giữ MQTTWindows4924/Pi1608. Network PC Wi-Fi deprecated phải xác minh route/backend/tablet trước phát. Không bảo đảm STT100% với mọi giọng chưa kiểm.
