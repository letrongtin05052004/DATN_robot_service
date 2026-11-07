PASS

Yêu cầu hiện hành: đúng thông số adam-tone-demo-v2; thay trần/tone nhẹ ở task trước.

- Vui: +16%, +12Hz. Buồn: -18%, -10Hz. Ngạc nhiên: +4%, +22Hz.
- Clamp mới rate [-18,+16]%, pitch [-10,+22]Hz, giữ kiểm kiểu/ASCII/32 ký tự,
  malformed =>neutral. Trần cũ không còn cắt profile V2.
- Đồng bộ HAPPY/BIG_SMILE/CELEBRATING, SAD, SURPRISED/AMAZED và runtime guards.
  Sad với EMPATHETIC/REASSURING/SAD giữ đúng V2; fear vẫn -7%,-2Hz.
- Chỉ NamMinh vi-VN-NamMinhNeural; Edgevolume+0%/Azuredefault; adapter,
  retry/fallback/timing/IPA/escaping giữ nguyên. Không đổi phần cứng/audio gain.
- Không chèn lời thoại mẫu V2 vào hội thoại thực; chỉ đổi profile và lựa chọn tone.

GPT khảo sát/contract/kiểm cuối; Gemini phản biện read-only; DeepSeek coding qua
9Router + native guarded executor, hai batch tuần tự. Bảo toàn snapshot và dirty changes.
Thay đúng 4 file ứng dụng/tests trong final_hashes.json; task.diff so baseline đầu task.
TTS_SINGLE_VOICE_PLAN.md có chỉ dẫn rằng yêu cầu tone mới thay hợp đồng cũ.
Không đổi STATE/PLAN/REVIEW của task khác, Flutter, Audio_service hoặc providers.

Validation cuối: 14 modules, 265 passed, 27 subtests passed, 2 warnings, 6.12s.
Chi tiết verification_command.json, verification.log, verification_result.json.
Test hard-coded golden3pairs tại cả2adapters; cả3profiles qua fallback hai chiều
kiểm payload gửi Edge và Azure thực tế bằng mock transports. Singlevoice, injection,
neutralvolume, native timing và mixed IPA regressions đều PASS.
Hai warnings PytestAssertRewriteWarning anyio/langsmith từ harness import trước pytest.
Offline harness chặn socket connect/connect_ex/create_connection; chỉ bỏ2bootstrapcalls
khi import robot_backend, giữ định nghĩa/source production để không khởi động dịch vụ.
Diff whitespace check trên4file đạt.

Chưa tạo audio mới, chưa deploy/restart/phát thử robot trong task này.
Mẫu adam-tone-demo-v2 cũ giữ nguyên làm tham chiếu; chất lượng nghe thực tế vẫn cần
nghe sau, không suy từ test logic rằng mọi câu đều nghe giống hệt các câu demo.
