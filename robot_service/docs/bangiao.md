# Bàn giao robot_service — 2026-10-12

## Đã làm được

- Đọc và tiếp tục closure plan tại `.ai-flow/PLAN.md`.
- Backend semantic/deictic repair đã bàn giao:
  - Deictic reject có trạng thái terminal, không rơi vào fallback resolver.
  - Raw off-topic không tự seed profile/entity/context.
  - Chặn same-turn self-seeding.
  - Context stale/expired không được đoán lại.
  - Giữ `raw_stt`, `alternatives`, `confidence`, `normalized_query` và metadata envelope.
- Backend validation:
  - Targeted: `633 passed, 1 skipped, 77 subtests passed`.
  - Full `AI ADAM/tests`: `1300 passed, 3 skipped, 109 subtests passed`.
  - `Audio_service/tests`: `114 passed, 6 subtests passed`.
  - `git diff --check`: PASS.
- Pi vận hành:
  - SSH host-key pin tới `pi5@192.168.1.231`: PASS.
  - `audio-service`: active.
  - `mosquitto`: active.
  - Production config vẫn `SILENCE_THRESHOLD = 180`.
  - Không có `ADAM_AUDIO_LOOPBACK_TEST`.
  - Đã thử stop/start service và reboot Pi.
- Flutter tablet:
  - `flutter analyze`: PASS.
  - `flutter test`: `177 tests` PASS.
  - Đã build và cài APK mới, giữ dữ liệu người dùng.
  - Tablet đang chạy `com.example.apptest` version `1.0.7`, versionCode `14`.
  - APK: `artifacts/tablet_1.0.7+14_20261012.apk`.
  - SHA-256: `21175EA377923A376E671461E4B0A16B082D61374E22F00455E31C32174A3E9E`.
  - APK kéo ngược từ tablet trùng hash.
  - App foreground: `com.example.apptest/.MainActivity`.
  - Screenshot: `artifacts/tablet_1.0.7_live_20261012.png`.

## Chưa làm được

- Chưa đạt live voice E2E 4 turn sau repair.
- Chưa có evidence mới đủ cho:
  - STT người thật qua Pi mic.
  - ACK audio `queued` → `playing` → `played` cho flow mới.
  - Subtitle hoàn chỉnh theo live voice flow.
  - Negative live case `hướng đó cho tôi cách nấu phở`.
  - Production smoke cuối sau khi Gate C đạt.
- Chưa ghi `PASS`; trạng thái vẫn `CHANGES_REQUIRED`.

## Lỗi còn lại

### Pi mic/I2S clipping

Raw capture vẫn bão hòa trước pipeline software:

- Thiết bị: `hw:CARD=sndrpigooglevoi,DEV=0`.
- Capture: 48 kHz, stereo, S32_LE, 3 giây, khi `audio-service` đã dừng.
- Kênh 0: RMS `1576345859.1`, peak `2147483647`, clipping `53.08%`.
- Kênh 1: RMS `921610541.61`, peak `2147483648`, clipping `17.24%`.
- Sau reboot và stop/start, `boosted_mic` vẫn khoảng `53%` clipping.
- Calibration production vẫn khoảng `16311 RMS`, không đạt yêu cầu `180 RMS`.

Kết luận: lỗi nằm ở raw I2S/microphone/audio path, không nằm ở semantic backend hoặc Flutter. Không hạ threshold, không đổi gain/channel/routing để che lỗi.

## Kế hoạch fix

1. Người có quyền phần cứng/audio xác minh microphone INMP441, dây, nguồn, board và đường I2S.
2. Giữ nguyên MQTT topic, production VAD threshold `180 RMS`, format/channels/routing hiện tại cho tới khi có phê duyệt thay đổi.
3. Đo lại raw I2S khi `audio-service` dừng.
4. Chỉ xem Gate C đạt khi raw capture hết clipping liên tục và calibration production thật sự hiển thị `180 RMS`.
5. Nếu Gate C đạt, không sửa lại backend semantic đã PASS; chuyển sang replay live.
6. Nếu phát hiện lỗi code mới trong live replay, sửa đúng owner, chạy regression, rồi build/deploy lại.

## Kế hoạch test

1. Kiểm tra Pi:
   - SSH pinned host key.
   - `audio-service` active.
   - `mosquitto` active.
   - Không có loopback override.
2. Raw audio:
   - Capture độc quyền khi service dừng.
   - Ghi RMS, peak, clipping, rate, channels, device, timestamp.
3. Backend:
   - Chạy targeted semantic/deictic/session tests.
   - Chạy full `AI ADAM/tests`.
   - Chạy `git diff --check`.
4. Flutter:
   - `flutter analyze`.
   - `flutter test`.
   - Build APK.
   - Cài `adb install -r`, giữ data.
   - Đối chiếu versionCode, foreground app, APK hash.
5. Live E2E sau khi audio đạt:
   - 4 turn cùng `session_id`.
   - Turn 1: tên + `robot tự hành`.
   - Turn 2: câu hỏi kỹ thuật.
   - Turn 3: follow-up deictic hợp lệ.
   - Turn 4: hỏi lại tên + mục tiêu.
   - Replay negative: `hướng đó cho tôi cách nấu phở`.
   - Thu raw STT, alternatives, confidence, normalized metadata, answer/clarify, ACK audio, subtitle tablet.
6. Production smoke:
   - Tắt loopback.
   - Restart backend và Audio_service.
   - Xác nhận `180 RMS`.
   - Chỉ ghi `PASS` khi mọi gate có evidence mới.

## File trạng thái

- `.ai-flow/STATE.json`: `phase=repair`, `iteration=20`, `status=in_progress`.
- `.ai-flow/REVIEW.md`: dòng đầu `CHANGES_REQUIRED`.

## Cập nhật sau mẫu thủ công — 2026-10-12

- Người dùng xác nhận `test_record.wav` từ `boosted_mic` nghe rõ, không nhiễu nền; mẫu lưu `artifacts/test_record_pi_manual_20261012.wav`, 16 kHz mono PCM16, RMS `914.6`, peak `5043`, clipping `0%`. Direct STT nhận `alo alo 1234...` (confidence `0.94535112`).
- Theo quyền format mới, raw stereo channel 1 không dùng không còn tự động chặn Gate C; chưa kết luận nguyên nhân phần cứng. Gemini 3.8 Flash High đã sửa lọc burst ngắn và test biên, deploy Pi; production base VAD `180 RMS`, gain loa `0.7`, loopback off.
- Codex xác nhận `Audio_service/tests`: `120 passed, 6 subtests passed`; full `AI ADAM/tests`: `1300 passed, 3 skipped, 109 subtests passed`; Pi `audio-service`/`mosquitto` active, backend listen `8008/8765`, tablet kết nối WS.
- Vẫn thiếu live 4-turn và ACK/subtitle evidence. Acoustic playback mẫu không tạo turn STT đáng tin; giữ `CHANGES_REQUIRED`, không dùng mẫu thủ công để thay live E2E.

## Acoustic unclipping — 2026-10-12/13

- Codex tự phát giọng tổng hợp qua loa Pi và thu MQTT WAV thật sáu lượt. Báo cáo đầy đủ: `docs/unclipping.md`; log gộp: `log/unclipping_20261012.log`.
- TTS→mic raw `101–111 RMS`, clipping `0%`, thấp hơn mẫu trực tiếp `914.6 RMS`. Hiệu chuẩn first-pass thử rồi hoàn tác vì live mất wake/không ổn định; giữ raw first-pass và bounded weak retry. Run6 nhận wake, 2 segment Pi ACK `played`.
- Tests cuối: backend `1318 passed, 3 skipped`, audio `120 passed, 6 subtests passed`. Vẫn `CHANGES_REQUIRED` cho 4-turn/subtitle và output guard fallback.

## Verification mới — 2026-10-12, IP Pi 192.168.1.121

- Đã bật/vận hành: `audio-service=active`, `mosquitto=active`; backend PC listen `8008/8765`; tablet `com.example.apptest` foreground, `1.0.7`, versionCode `14`.
- Raw capture mới độc quyền khi dừng `audio-service`: `artifacts/adam_raw_gatec_a_20261012.wav`, `artifacts/adam_raw_gatec_b_20261012.wav`.
- Kênh 0: RMS `12,267,674.2` / `13,106,745.9`, clipping `0%`; kênh 1: RMS `488,275,298.7` / `887,944,341.0`, clipping `11.40%` / `54.23%`.
- Production giữ `SILENCE_THRESHOLD=180`, loa `0.7`, `boosted_mic`, không loopback; calibration log `Noise Floor=26 RMS`, `VAD threshold=180 RMS`.
- Test mới: semantic `71 passed`; audio system/VAD `74 passed, 6 subtests passed`.
- Artifact: `artifacts/gatec_live_20261012.json`.
- Kết luận: `CHANGES_REQUIRED`. Kênh 1 còn saturation; chưa chạy live 4-turn để tạo evidence giả. Cần phê duyệt xử lý phần cứng/audio path hoặc xác minh nguồn tín hiệu kênh 1 trước khi đóng Gate C.
