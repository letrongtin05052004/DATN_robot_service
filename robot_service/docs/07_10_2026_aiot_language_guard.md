# Sửa lời từ chối chen trước câu trả lời AIoT — 07/10/2026

## Bằng chứng

- Video `lỗi_phạm vi.mp4`: khoảng 34–38 giây hiện lời từ chối đầu ra; khoảng 40–50 giây Adam trả lời đúng câu hỏi AI. Lời xin lỗi khoảng 68 giây là lượt input khác.
- Log `log/voice_listener.log` lúc 14:00:24/14:00:48 và 14:01:05/14:01:30: câu AIoT/AI thuộc phạm vi và assistant tạo đáp án đúng.
- Segment mở đầu `Có.` tách khỏi toàn câu không đủ tín hiệu Việt, khiến cả TTS lẫn phụ đề tự thay bằng `OUTPUT_LANGUAGE_FALLBACK`.

## Sửa và kiểm chứng

- Sau kiểm toàn câu, `robot_backend.py` chuyển `prevalidated=True` cho TTS và tagged caption của chính segment đó. `tts_stream.py` và `ws_server.py` vẫn kiểm ngôn ngữ mặc định với caller trực tiếp. Không đổi scope, STT, voice fallback, Pi hoặc Flutter.
- Test 4 file theo `.ai-flow/PLAN.md`: **251 passed, 3 subtests passed**; `git diff --check` sạch. Regression tái hiện câu `Có. Cơ điện tử học AI được và ứng dụng AIoT trong robot.`, kiểm hai segment, audio/caption cùng message ID và không có fallback chen vào. Test direct TTS, full output và input ngoại ngữ vẫn chặn.
- Chưa kiểm lại qua mic, loa Pi và tablet vì dịch vụ đang dừng theo yêu cầu trước. Khi cho phép chạy, phát lại câu AIoT/AI trong video và xác nhận chỉ có đáp án đúng, chữ/tiếng khớp từng segment.
