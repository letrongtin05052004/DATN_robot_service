> Cập nhật yêu cầu: mức tone/giới hạn bên dưới đã được thay bằng `TTS_V2_TONE_PLAN.md`; giữ nguyên ràng buộc một giọng NamMinh.

# TTS một giọng — hợp đồng 27/10/2026

User: GPT, Gemini, DeepSeek cùng sửa; chỉ kiểm logic, chưa live/deploy/restart/phát âm.
Task độc lập với STATE/PLAN repair hiện tại; không thay các gate lịch sử.

Technical Context Brief: backend chọn VoiceStyle theo emotion segment + user affect;
Edge và Azure hiện đã dùng NamMinh, Azure giữ IPA thuật ngữ; Edge từ chối EN cần IPA.
Lỗi: volume +100% đổi +0% qua retry; style tùy biến không giới hạn; constant EN chết.

## Ownership
GPT: hợp đồng, kiểm evidence, guarded executor, test cuối. Gemini: phản biện read-only.
DeepSeek: duy nhất đề xuất code/tests qua structured edits, áp dụng tuần tự bằng
native Python engine deepseek_executor.py (máy Linux không có pwsh).
Không coding agent thứ hai. Giữ dirty edits, hash baseline; không sửa Flutter/audio gain.

## Acceptance
- Chính xác vi-VN-NamMinhNeural ở mọi Edge/Azure REST/native timing/retry/fallback.
  Không voice theo lang/env/text/style. Bỏ constant EN chết; giữ IPA/fail-closed hiện có.
- Volume trung tính: +0% Edge, default Azure. Mọi profile/caller nhất quán,
  không đổi âm lượng khi retry và không chỉnh software/hardware gain.
- Giới hạn rate [-10,+10]%, pitch [-4,+4]Hz cả input custom ở adapter.
  Sai kiểu/đơn vị/cú pháp về trung tính; clamp giá trị hợp lệ vượt ngưỡng.
- Happy giữ +6%,+3Hz; sad -8%,-2Hz; surprise +2%,+4Hz và SURPRISED/AMAZED
  đồng bộ. Không viết lại lời thoại, không hứa phân biệt nghe thật từ logic tests.
- Test mock cùng câu/âm lượng, cả 7 affects/50 robot emotions, duck custom invalid/extreme,
  Azure SSML escaped/1 voice, timing, retries, fallback hai chiều, mixed EN fail closed.
- Không thêm dependency/provider/model. Chỉ kiểm logic offline; không tạo audio mới.

## Batches
A: src/user_affect.py; tests/test_user_affect.py; tests/test_scenario_distribution_and_voice.py.
B: src/tts_stream.py; tests/test_affect_tts.py (thêm test tại đây, ít file).
Validation: AI ADAM/.venv/bin/python -m pytest tests liên quan; rồi backend suite nếu cần
để rà volume/profile regressions. Mọi test chặn network thật. GPT ghi review task riêng.
