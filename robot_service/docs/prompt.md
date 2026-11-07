# Prompt tiếp tục công việc — robot_service

Repo: `D:\robot_service`
Ngôn ngữ báo cáo: tiếng Việt.

## Mục tiêu

Tiếp tục repair và đóng closure plan. Không kết thúc chỉ vì unit tests PASS. Phải test vận hành thật, tìm lỗi, sửa đúng owner, build/deploy tablet, replay và ghi evidence. Chỉ ghi `PASS` khi live Pi/tablet/audio đạt đầy đủ.

## Quy tắc

- Đọc trước: `AGENTS.md`, `.ai-flow/REQUEST.md`, `.ai-flow/PLAN.md`, `.ai-flow/STATE.json`, `.ai-flow/REVIEW.md`, `.ai-flow/IMPLEMENTATION.md`, `docs/bangiao.md`.
- Không dùng Git destructive.
- Không xóa staged/untracked changes cũ.
- Không sửa `README.md`.
- Không giả evidence, không dùng artifact cũ thay evidence mới.
- Không hạ production VAD threshold khỏi `180 RMS`.
- Không đổi MQTT topic.
- Không đổi gain, ALSA channel/routing, mic placement hoặc phần cứng nếu chưa được người dùng phê duyệt rõ.
- Không ghi `PASS` khi raw Pi mic còn clipping hoặc thiếu live evidence.
- Mỗi coding agent chạy tuần tự, không chạy đồng thời trong workspace.
- Model AI do người dùng quyết định. Không tự ghi cứng model trong kế hoạch; nếu model được chọn hết capacity, tiếp tục bằng model khác theo quyền điều phối đã được người dùng cấp, không dừng toàn bộ công việc.

## Trạng thái hiện tại

- `phase=repair`.
- `iteration=20`.
- `status=in_progress`.
- `.ai-flow/REVIEW.md` bắt đầu bằng `CHANGES_REQUIRED`.
- Backend semantic/deictic tests đã đạt:
  - `1300 passed, 3 skipped, 109 subtests passed`.
- Audio suite đạt:
  - `114 passed, 6 subtests passed`.
- Flutter đạt:
  - `flutter analyze` PASS.
  - `flutter test`: `177 tests` PASS.
- Tablet đã cập nhật:
  - version `1.0.7`, versionCode `14`.
  - APK `artifacts/tablet_1.0.7+14_20261012.apk`.
  - Hash `21175EA377923A376E671461E4B0A16B082D61374E22F00455E31C32174A3E9E`.

## Blocker hiện tại

Raw I2S microphone clipping trước software pipeline:

- `hw:CARD=sndrpigooglevoi,DEV=0`, S32_LE, 48 kHz, stereo.
- Kênh 0 clipping `53.08%`.
- Kênh 1 clipping `17.24%`.
- `boosted_mic` sau reboot vẫn khoảng `53%` clipping.
- Calibration production khoảng `16311 RMS`, yêu cầu `180 RMS`.

Không chạy live voice E2E để tạo PASS khi Gate C chưa đạt. Cần xử lý audio path được phê duyệt, đo lại raw I2S, rồi mới replay 4 turn và negative deictic flow.

## Việc cần làm tiếp

1. Kiểm tra và sửa blocker audio bằng quyền được phê duyệt, không che lỗi bằng threshold/gain/routing.
2. Chạy lại raw capture và calibration.
3. Khi audio đạt, replay live 4 turn cùng session.
4. Replay `hướng đó cho tôi cách nấu phở`.
5. Kiểm ACK `queued`, `playing`, `played`, subtitle tablet, session memory và normalized metadata.
6. Chạy production smoke không loopback.
7. Nếu có lỗi code, sửa đúng owner, test regression, build APK nếu Flutter bị ảnh hưởng.
8. Cập nhật `.ai-flow/REVIEW.md`, `.ai-flow/STATE.json`, `docs/bangiao.md`.
9. Chỉ đổi state sang `complete` khi mọi acceptance đạt với evidence mới.
