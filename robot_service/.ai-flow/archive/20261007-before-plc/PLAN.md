# PLAN — đồng bộ phụ đề, loa Pi và miệng

## Bằng chứng và phạm vi

- Video `bug_phụ đề nhanh hơn âm thanh.mp4` 40,43 giây: caption dài xuất hiện ở đầu, đổi thành caption khác ở ~6 giây; các câu sau cũng đổi/reset trước khi âm thanh hoàn tất. Khung hình 1 giây lưu `artifacts/subtitle_video_review/`; chưa có đo lời nói theo waveform nên không tuyên bố độ lệch định lượng.
- `robot_backend.py:speak_text` gửi nguyên câu tagged trước publish, sau đó typing theo `len(audio_bytes)/6500`, kẹp 0,06–0,30 giây/từ; streaming cũng gửi nguyên câu tagged và phụ đề typing **không ID**; follow-up lặp tương tự. `robot_socket_service.dart` render tất cả `subtitle` ngay dù chỉ là caption chuẩn bị. Pi `playback_worker` ACK `playing` trước chuyển MP3 sang WAV, nên miệng/caption có thể đi trước loa.
- Chỉ sửa giao thức caption chuẩn bị và thời điểm playback, không đổi nội dung trả lời, TTS provider/fallback, STT, chính sách scope, emotion hoặc cơ chế chặn interrupt. Giữ các thay đổi người dùng chưa commit.

## Ownership và thứ tự

1. DeepSeek backend batch Pi: `Audio_service/audio_hardware.py`, `Audio_service/main.py`, `Audio_service/tests/test_audio_ack_protocol.py`, `Audio_service/tests/test_speaker_playback.py`. Dời ACK `playing` tới sát lệnh phát thực sau decode; gửi thời lượng WAV thực theo `message_id` trong ACK. Khi decode/phát lỗi chỉ `failed`, không báo `playing` sớm; giữ dedupe/queue.
2. DeepSeek backend batch bridge sau batch Pi: `AI ADAM/src/camera_server.py`, `AI ADAM/src/ws_server.py`, `AI ADAM/robot_backend.py`, `AI ADAM/tests/test_audio_delivery_reliability.py`, `AI ADAM/tests/test_mouth_sync_and_gesture_e2e.py`. Truyền duration ACK theo ID tới sự kiện mouth; full caption tagged trước publish chỉ để chuẩn bị, bỏ các cập nhật typing độc lập chạy theo byte và các final untagged đè caption trong direct/stream/follow-up. Giữ clear-on-fail và không mở miệng thiếu ACK hiện hành. Thêm test ordering/failure/interruption và callback compatibility.
3. Antigravity Flutter sau hai backend batch: `Adam_face_tablet/apptest/lib/services/robot_socket_service.dart`, `Adam_face_tablet/apptest/test/robot_socket_audio_events_test.dart`, nếu cần `Adam_face_tablet/apptest/lib/widgets/subtitle_widget.dart` và widget test. Buffer caption tagged trước publish, chỉ hiển thị khi mouth `playing` cùng ID; chữ tiến theo elapsed playback và duration từ Pi, không chạy trước mốc phát; khi `played` hoàn tất câu và đóng miệng, khi `failed` không hiện câu chưa phát; clear/interrupt hủy timer; bỏ qua typing không ID trong turn audio, bảo toàn trạng thái chờ và user question. Không điều khiển miệng từ text đơn lẻ.
4. Codex chỉ verification cuối, live test Pi `192.168.1.144` và tablet nếu sẵn; không sửa code app. Cập nhật `.ai-flow/REVIEW.md` và báo cáo `docs/FIX lỗi 22H27 06_10_2026.md` hoặc file riêng trong `docs/`.

## Acceptance và validation

- Caption chuẩn bị không hiện trước ACK phát thực; mọi caption phát có `message_id` trùng ACK/mouth. Không có nguyên câu chớp rồi gõ lại. Không caption segment B lấn audio segment A; callback terminal/interrupt hủy tiến độ cũ.
- Trong thời gian Pi phát, phụ đề tăng theo thời lượng audio đo từ WAV, không chạy hết quá sớm; mouth chỉ hoạt động khi audio `playing` và caption cùng ID, đóng ở `played/failed`. Không thể bảo đảm khớp từng âm tiết nếu TTS không cung cấp forced alignment; không tuyên bố đạt mức đó từ timer.
- `Audio_service`: `../AI ADAM/venv/Scripts/python.exe -m pytest tests/test_audio_ack_protocol.py tests/test_speaker_playback.py -q` (cwd `Audio_service`). `AI ADAM`: `venv/Scripts/python.exe -m pytest tests/test_audio_delivery_reliability.py tests/test_mouth_sync_and_gesture_e2e.py -q`. `Adam_face_tablet/apptest`: `flutter test test/robot_socket_audio_events_test.dart`, `flutter analyze`. Repo: `git diff --check`.
- Live: xác nhận duy nhất một backend/worker, Pi `.144` reachable, tablet nhận WS, ghi timeline ACK queued/playing/played, caption và frame miệng trong đoạn nói; chỉ gọi PASS nếu phát thực và clip cho thấy tiến độ đồng bộ. Dừng tác vụ test, giữ Mosquitto. Nếu không thể live, báo giới hạn thay vì khẳng định đã test thực tế.
