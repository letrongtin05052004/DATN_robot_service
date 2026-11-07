# repair — sau baseline acoustic14/10/2026

## Kế hoạch test hiện hành

Checklist tiếp theo: `docs/test_E2E_tiep_theo.md`. Đây là kế hoạch ưu tiên cho lượt E2E sau sửa backend: 6 mục T1–T6, có regression timer5s/owner45s khi người dùng phối hợp; loại test độ ồn và giọng người thật. Gemini đã kết nối và chạy kiểm local thành công; blocker aborted bên dưới là lịch sử, không còn là trạng thái hiện hành. Backend local cuối1408PASS/3skip, Audio124PASS, Flutter197PASS; chưa rollout/E2E bản sửa. Nội dung bên dưới giữ làm lịch sử repair, không dùng giới hạn cũ “không mở lại timer5s” để bỏ T6.

Context/evidence: `artifacts/e2e_checklist_20261014_1254/REPORT.md`. Claude tư vấn qua context; GPT kiểm source/evidence. User override: Gemini backend, DeepSeek tablet/tooling, GPT Vision/verification; không Muse. Coding tuần tự, không tự chuyển owner khi Gemini tool lỗi.

## Phạm vi và ownership

1. Gemini sửa fixture `AI ADAM/tests/test_clarify_delivery.py`: khởi tạo `_playing_segments`, `query_queue` đúng production và mock `is_owner_absent_expired=False`; đối chiếu cả mock pending/claim. Không nới assert, skip test hay thêm production getattr để che fixture lỗi. Chạy riêng rồi full backend; báo lỗi tiếp nếu phát sinh.
2. Gemini: `AI ADAM/src/voice_listener.py` và test voice listener hiện có. Bắt xung đột thực thể ngắn cân/cơ trong alternatives; không hạ ngưỡng cho mọi từ đệm, không ép ngành từ riêng PLC/active_major. Chỉ chuẩn hóa khi alternative và ngữ cảnh tư vấn ngành hỗ trợ duy nhất; không chắc thì clarify. Giữ raw/alternatives/reason. Negative: “mua cân điện tử5kg”, cân dùng trong dây chuyền tự động, câu có phủ định/số và chuyển chủ đề phải giữ ý gốc.
3. Gemini: `AI ADAM/src/conversation/context_resolver.py` và regression hiện có; đọc history/session/entity_memory trước sửa. Resolve tham chiếu rõ “ngành bạn vừa khuyên” trước technical bypass, lấy khuyến nghị rõ duy nhất từ assistant history; không dùng active_major của câu so sánh nhiều ngành để đoán. Không tìm được tiền ngữ duy nhất thì clarify; không thêm state/abstraction nếu history đủ. Test recommendation khác ngành nhắc cuối, cue cùngPLC, cue khôngPLC, câu kỹ thuật độc lập, câu ngoài phạm vi, đổi phiên.
4. DeepSeek chỉ sau backend handoff: tablet `robot_socket_service.dart` và audio-events test nếu cần thêm diagnostic event theo message_id cho terminal/clear. Chưa có bằng chứng cần đổi render hay completion semantics; KHÔNG thêm completedCandidateId hoặc làm yếu evidence checker. Trước hết test tái hiện fulltext/no marker với mouthfalse thiếuID và speakingfalse trước terminal; phân biệt lỗi log với lỗi UI.
5. GPT Vision chỉ điều tra false match nếu user xác nhận owner ở ngoài xuyên suốt khi log ownertrue. Không nới identity threshold, không thay nhận diện thật bằng injected IDs.

Không làm: giọng người thật, OS/dependency update, gain/VAD/guard/source policy changes, restart MQTT; không mở lại timer5s đã có evidence đạt. Marker8.04s thuộc13/10/hợp đồng8s, không phải lệch bản5s.

## Validation

Từ repo root, lần lượt (PYTHONPATH bên dưới):

```powershell
$env:PYTHONPATH='D:\robot_service\AI ADAM;D:\robot_service\AI ADAM\src'
& './AI ADAM/venv/Scripts/python.exe' -m pytest 'AI ADAM/tests/test_clarify_delivery.py' -q
& './AI ADAM/venv/Scripts/python.exe' -m pytest 'AI ADAM/tests/test_voice_listener.py' -q
& './AI ADAM/venv/Scripts/python.exe' -m pytest 'AI ADAM/tests' -q
git diff --check
```

Nếu sửa tablet, từ `Adam_face_tablet/apptest`:

```powershell
& 'C:/src/flutter/flutter/bin/flutter.bat' test --no-pub --reporter json
& 'C:/src/flutter/flutter/bin/flutter.bat' analyze --no-pub
```

GPT tự validation cuối; Gemini review backend theo khả năng công cụ, không ghi agent đã chạy khi aborted. Backend0fail, tests mới không làm yếu guard, không thay semantics ngoài scope; tablet không regression. Sau sửa mới rollout đúng component khi idle và chạy acoustic lại; chỉ dùng giọng mô phỏng. Owner/stranger live cần user xác nhận thực tế. Overall CHANGES_REQUIRED khi fixture/triage/identity gate chưa đóng.

Blocker hiện tại: Gemini công cụ aborted. Giữ runtime đang chạy, chưa app patch/deploy mới. Cần khôi phục tool Gemini hoặc user cho đổi owner backend trước implementation.
