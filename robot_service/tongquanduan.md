# Tổng quan ADAM - 22/10/2026

> Entrypoint cho AI trước khi đọc sâu source. Tài liệu phân biệt **SOURCE**, **DESIGN**, **EVIDENCE có phạm vi** và **NOT VERIFIED**. Không phải PASS toàn robot.

## 1. Chốt ngữ cảnh

- Laptop là trung tâm AI, MQTT bridge, WebSocket và orchestration hội thoại.
- Pi thuộc tuyến âm thanh/camera; tablet hiển thị mặt, subtitle và gaze.
- Qwen local là mặc định source; DeepSeek cloud tùy chọn; STT/TTS hiện không hứa offline hoàn toàn.
- ROS2 Ubuntu 24.04 Jazzy đã có khung `adam_bringup`; bridge/SLAM/Nav2/motor driver runtime chưa triển khai.
- [nháp.svg](nháp.svg) mô tả ROS2 Bridge, SLAM, Nav2, LiDAR, ultrasonic và lệnh vận tốc. Đây là **DESIGN**.
- Sơ đồ không chứng minh Qwen/Chroma đang chạy; source bên dưới xác nhận các module Qwen router và Chroma index đã được triển khai.
- Không suy model live từ source label, process env cũ hoặc API key.
- Không suy phần cứng, broker hoặc navigation đang hoạt động từ sơ đồ.

### MQTT endpoint

- [AI ADAM/src/config.py](<AI ADAM/src/config.py>) mặc định MQTT_BROKER_IP=192.168.1.121.
- [start_backend_runner.bat](start_backend_runner.bat) override thành MQTT_BROKER_IP=192.168.1.175 rồi chạy venv Python robot_backend.py.
- Vì vậy broker175 không chỉ là checkpoint: launcher Windows hiện tại chủ động trỏ backend tới 192.168.1.175.
- Kiến trúc đích đặt MQTT broker trên laptop; launcher Windows hiện trỏ broker Pi `192.168.1.175`, nên chưa chứng minh broker đã chuyển hoặc đang live.
- Đây vẫn chỉ là source launcher; không chứng minh broker/service/network live.
- Các lần dừng backend/Pi trong evidence cũ là lịch sử thao tác, không phải trạng thái hiện tại.

### Evidence cũ

- .ai-flow/STATE.json ghi verification iteration 152.
- .ai-flow/REVIEW.md mới nhất là CHANGES_REQUIRED.
- G01-G12 vẫn OPEN; không kết luận PASS toàn robot.
- Không sửa hồ sơ cũ trong tài liệu này.

## 2. Kiến trúc hiện có

    Pi camera IMX500/CSI
        → ảnh capture
        → MediaPipe + FER trên CPU path
        → MQTT robot/vision/detections
        → camera_server → robot_backend → WebSocket tablet

    Pi mic INMP441 → VAD/WAV → MQTT robot/audio/input
        → camera_server → voice_listener → STT
        → scope/session/RAG/router → Qwen hoặc DeepSeek
        → TTS Azure/Edge → MQTT robot/audio/output
        → loa Pi → ACK/status về backend

    Tablet Flutter ↔ WebSocket 8765 ↔ robot_backend
    laptop ↔ Ollama ↔ SQLite/FTS5/BM25 + Chroma dẫn xuất

Native IMX500 on-sensor inference chưa được thiết lập. Source hiện tại capture ảnh rồi chạy MediaPipe/FER; hardware IMX500 không đồng nghĩa driver/model on-sensor đang hoạt động.

## 3. Source map

| Subsystem | Source chính |
| --- | --- |
| Backend orchestration | [robot_backend.py](<AI ADAM/robot_backend.py>) |
| Config | [config.py](<AI ADAM/src/config.py>) |
| MQTT/vision/audio bridge | [camera_server.py](<AI ADAM/src/camera_server.py>) |
| Local/cloud router | [llm_router.py](<AI ADAM/src/llm_router.py>) |
| Assistant/guard/fallback | [assistant.py](<AI ADAM/src/assistant.py>) |
| STT | [voice_listener.py](<AI ADAM/src/voice_listener.py>) |
| TTS | [tts_stream.py](<AI ADAM/src/tts_stream.py>) |
| SQLite schema/FTS | [database_schema.py](<AI ADAM/src/database_schema.py>) |
| Chroma index | [db_manager.py](<AI ADAM/src/db_manager.py>) |
| Hybrid retrieval | [retrieval.py](<AI ADAM/src/retrieval.py>) |
| Session RAM | [session_state.py](<AI ADAM/src/conversation/session_state.py>) |
| Session policy | [session_manager.py](<AI ADAM/src/conversation/session_manager.py>) |
| Pi audio service | [main.py](Audio_service/main.py) |
| Audio config | [config.py](Audio_service/config.py) |
| Vision main | [emotion_detection.py](<Computer_vision_1/emotion_detection.py>) |
| Tablet socket | [robot_socket_service.dart](<Adam_face_tablet/apptest/lib/services/robot_socket_service.dart>) |
| Tablet emotion | [adam_emotion.dart](<Adam_face_tablet/apptest/lib/adam/adam_emotion.dart>) |
| Tablet version | [pubspec.yaml](<Adam_face_tablet/apptest/pubspec.yaml>) |
| Legacy web avatar | [app.py](<AI ADAM/app.py>) |
| Windows launcher | [start_backend.ps1](start_backend.ps1) |

## 4. AI provider và tri thức

- Source mặc định Ollama qwen2.5:3b; embedding mxbai-embed-large.
- DeepSeek mặc định disabled; khi bật dùng DEEPSEEK_API_KEY, https://api.deepseek.com và deepseek-flash nếu không override.
- Routing mặc định local_first; cloud chỉ đi sau scope/guard hiện hữu.
- Candidate152 process env từng dùng cx/gpt-6.1-sol qua 9Router. Đây không phải proof model live.
- SQLite là nguồn có cấu trúc; Chroma là chỉ mục dẫn xuất từ dữ liệu APPROVED/verified.
- Hybrid retrieval kết hợp FTS5/BM25 với vector search.
- RetrievalGuard kiểm source type, URL và review status.
- Structured tool có thể trả lời trước LLM; thiếu evidence có nhánh từ chối.
- OutputGuard kiểm câu trả lời trước khi phát.
- Cloud path loại internal RAG/context và không gửi history có dấu hiệu dữ liệu nội bộ.
- Guard giảm grounding sai và rò dữ liệu; không cam kết zero hallucination.
- CSV tĩnh/tài liệu cũ không phải nguồn chuẩn hiện hành.
- Rebuild Chroma xóa/tạo lại thư mục vector; không chạy đồng thời với backend đang truy vấn.

## 5. Session, raw memory và scope

- SessionState chỉ nằm trong RAM.
- session_transcript giữ lượt trong phiên để recall/sửa lỗi.
- message_history giới hạn theo max_turns; mặc định 6 lượt.
- domain_history chỉ giữ cặp đã qua guard, tối đa 6 message.
- pending_clarification giữ ngữ cảnh sửa thuật ngữ trong cùng session.
- Scope Guard kiểm raw question, taxonomy, blocked topic và injection.
- Resolver có thể dùng active entity/nhánh đã xác minh nhưng raw guard vẫn chạy.
- Owner binding dựa trên vision metadata hợp lệ; owner vắng có policy timeout riêng.
- Kết thúc phiên có đường xóa memory nhạy cảm.

## 6. Audio end-to-end

1. Pi capture bằng INMP441, adaptive VAD tách phrase.
2. Pi publish WAV robot/audio/input QoS 1.
3. camera_server nhận packet; voice_listener chạy Google STT tiếng Việt.
4. Weak speech có retry; Azure STT là fallback có điều kiện.
5. Query đi qua scope, session, retrieval và router.
6. TTS tạo MP3 bằng Azure Speech nếu cấu hình hợp lệ; ngược lại Edge TTS.
7. Backend gán message_id, gửi subtitle để tablet buffer theo ID.
8. Backend publish JSON audio_b64 robot/audio/output QoS 1, chờ broker PUBACK và ACK queued.
9. Pi bỏ qua retained packet, validate format/base64, dedupe message_id và enqueue.
10. Pi gửi queued, mute mic, phát audio, gửi playing rồi played/failed.
11. ACK `playing` của đúng `message_id` hiện hành mở mouth, bật speaking và để tablet hiển thị subtitle đã buffer cùng ID; ACK terminal `played`/`failed` chốt hoặc clear segment, đóng mouth và tắt speaking khi không còn segment active.
12. Backend publish status thinking/speaking/idle; Pi dùng status để mute/resume mic.

Audio hiện tại: speaker gain 0.65, mic gain 1.1, adaptive VAD bật, noise reduction opt-in false. Queue có giới hạn; full queue trả failed. Retained audio bị bỏ để restart không phát lặp lệnh cũ.

ACK/status chứng minh protocol và playback state. queued không chứng minh đã ra loa; played không chứng minh chất lượng âm thanh. Chuỗi này không phải cam kết full-duplex hoặc perfect sync.

## 7. Vision

- Camera thử Picamera2, GStreamer libcamerasrc, rồi OpenCV VideoCapture.
- MediaPipe xử lý face/landmark/alignment/blendshape; FER CNN phân loại cảm xúc.
- Face identity dùng SFace ONNX khi module tương ứng được dùng.
- Gaze/gesture được xử lý và publish robot/vision/detections.
- camera_server làm sạch payload, ổn định affect và cập nhật STATE.
- robot_backend chuyển state thành emotion/gaze WebSocket.
- Không có IMX500 on-sensor inference driver được xác nhận.
- Vision CPU cạnh tranh tài nguyên với ROS2/Nav2/LLM; phải đo tải trước vận hành.

## 8. Tablet

- WebSocket endpoint là ws://host:8765; client auto-reconnect 2 giây.
- Action: wake_up, stop_speaking.
- Payload: state, emotion, emotion_cue, emotion_choreography, speaking, mouth, subtitle, gaze.
- Mouth/subtitle dùng message_id để tương quan với ACK audio.
- AdamEmotion enum có 50 cảm xúc.
- Tài liệu cũ ghi 19 emotion đã outdated.
- Pubspec source là 1.0.4+10; thiết bị từng được ghi nhận chạy 1.0.16+23.
- Đây là mismatch artifact/device, không phải cùng build.
- Streamlit/web avatar vẫn tồn tại trong app.py; sự tồn tại không chứng minh đường vận hành chính đã bị xóa.
- WebSocket/enum/subtitle buffer không chứng minh perfect sync.

## 9. Windows và Ubuntu Jazzy

- start_backend.ps1 dùng Win32_Process/wmiclass để chạy batch Windows.
- Runner set MQTT_BROKER_IP=192.168.1.175, cd vào AI ADAM và chạy venv Windows.
- Launcher kiểm tra port 8008 và 8765.
- Đây không phải migration script Ubuntu 24.04 và không chạy trực tiếp trên ROS2 host Linux.
- Tách venv AI khỏi Python hệ thống ROS2 để tránh xung đột interpreter/package.

## 10. ROS2 Jazzy

- ROS2 bridge tương lai là adapter giữa backend hiện tại và ROS2 graph.
- MQTT không thay thế DDS; contract và timeout phải rõ.
- Đã có khung ament_cmake `adam_bringup` và inspect launch chỉ mở RViz; chưa build ROS2 native.
- Bridge, SLAM, Nav2 và motor driver runtime chưa triển khai hoặc được nghiệm thu.
- LiDAR, ultrasonic, encoder, IMU, footprint, extrinsics và TF owner cần xác nhận.
- Không hardcode thông số vật lý như verified hardware.
- LLM không publish trực tiếp cmd_vel.
- Command tương lai cần version/id/timestamp/TTL/allowlist/cancel/status, chống lặp và retained command.
- Cancel không đồng nghĩa emergency stop; watchdog MCU và dừng khẩn phải độc lập.
- Broker tương lai cần ACL/TLS; source hiện tại không chứng minh các lớp đó đang bật.

Tài liệu ROS2:

- [ROS2/readme.md](ROS2/readme.md) - khung package, cài đặt và kiểm tra scaffold.
- [ROS2/docs/integration.md](ROS2/docs/integration.md) - hợp đồng tích hợp; bridge runtime chưa triển khai.

## 11. An toàn và hiệu năng

- Một owner ghi mỗi file; một broadcaster cho mỗi cạnh TF; một chuỗi trọng tài/arbitration duy nhất cho lệnh motor. ROS topics có thể có nhiều publisher.
- Không chạy hai bridge cùng publish robot/audio hoặc robot/vision.
- Không rebuild Chroma khi backend đang dùng index.
- Không dùng Stop-Process diện rộng trên host dùng chung.
- Không ghi đè runtime env/config/DB/checkpoint khi migration.
- Ưu tiên CPU/RAM cho control, SLAM và Nav2 trước LLM/vision.
- Đo CPU, RAM, nhiệt, latency trước khi chạy vision + LLM + ROS2.
- Không hứa fully offline STT/TTS.
- Không hứa zero hallucination.
- Không hứa perfect sync.
- Không hứa full-duplex.

## 12. Tài liệu cũ và giới hạn

- README cũ claim 19 emotion, full-duplex, perfect sync, zero hallucination và CSV tĩnh.
- Overview này loại các claim outdated khỏi mô tả hiện hành.
- Không xóa archive, source, README hoặc evidence lịch sử.
- Evidence 151/152 chỉ có phạm vi tương ứng; không dùng để PASS toàn robot.
- Source label không phải live model; sơ đồ không phải runtime graph.
- [PLAN.md](.ai-flow/ROS2_20261022/PLAN.md) là contract ownership cho scaffold ROS2.

Mọi kết luận phải giữ phân biệt SOURCE, DESIGN, EVIDENCE và NOT VERIFIED.
