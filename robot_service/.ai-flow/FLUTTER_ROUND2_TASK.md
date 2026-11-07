# Antigravity E — chỉ nhận sau backend handoff tổng hợp

Đọc `.ai-flow/ROUND2_PLAN.md`, `.ai-flow/DEEPSEEK_IMPLEMENTATION.md` và timing schema thực từ `AI ADAM/src/speech_timeline.py`. Không sửa backend. Hợp đồng cũ full-caption đã bị thay thế.

- Timeline optional trong subtitle JSON, `version:1`, `source:azure`, `words:[{offset_ms,end}]` (end UTF16), `visemes:[{offset_ms,id}]`, `duration_ms`, `audio_sha256`. Validate toàn packet: số hữu hạn, không âm, monotonic, index không cắt surrogate pair, end không vượt text, giới hạn4096words/20000visemes/300000ms, hash64hex. Sai thì fallback có log, không crash.
- Buffer timeline theo message_id như caption. ACK playing bắt đầu đồng hồ monotonic duy nhất cho cả prefix chữ và viseme. Timer20ms đọc elapsed, không tăng giả elapsed bằng tick. Có thể thêm một callback clock nhỏ trong constructor để test điều khiển thời gian; mặc định Stopwatch. Không thêm dependency hay lớp clock abstraction.
- Trước word boundary đầu tiên: caption rỗng, typing=true. Đến boundary mới hiện prefix tới end. Không hiện toàn đoạn ngay playing. Viseme0 đóng miệng, các ID khác ánh xạ openness bounded; engine timed-mouth phải hủy random mouth timer, giữ blink/emotion/gaze.
- Late caption dùng elapsed từ ACK trước đó, duplicate playing không restart. B đang buffer không đè A đang phát; stale A không đè B. played mới completion, đúng một lần. clear/stop/fail/dispose/disconnect hủy timer và đóng miệng. Đến cuối timeline nhưng chưa played không tự complete.
- Legacy/malformed timing: ước lượng theo duration ACK khi có, không full flash; log rõ fallback ước lượng. Không gọi fallback là native synchronized. Giữ timer nhắc5s/45s, màu và quyền sở hữu phiên.
- Thay test cũ kỳ vọng fullcaption theo yêu cầu mới; không bỏ assertions cancellation/reminder/completion. Thêm `test/speech_timeline_test.dart` với clock điều khiển để kiểm prefix/viseme/silence/late/duplicate/stale/multisegment/Unicode/invalid/dispose. Test tháo widget cần drain160ms blink như trước.

Validation: `flutter analyze --no-pub`, `flutter test --no-pub` ba lần. Flutter executable `C:/src/flutter/flutter/bin/flutter.bat`. Không build/deploy/phát loa trong track E. Bàn giao tiếng Việt và phase verification sau mọi test đạt.
