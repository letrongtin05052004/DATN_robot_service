# Kiểm lỗi fallback chen trước đáp án trên nhiều chủ đề — 07/10/2026

## Kết quả

- Cùng một pipeline `robot_backend.py:1170–1231` dùng cho đáp án mọi chủ đề. Sau kiểm ngôn ngữ toàn câu, các đoạn TTS/phụ đề gắn `prevalidated=True`; đoạn ngắn như `Có.`/`Dạ.` trong câu dài không bị xin lỗi sai. Provider dự phòng chỉ được thử ở đoạn đầu, sau đó pin một voice; caption và audio chia sẻ `message_id`.
- Kiểm rộng lộ thêm hai cạnh: câu tiếng Việt + câu ngoại ngữ riêng `Bonjour.` từng lọt guard; câu trả lời chỉ `Có.`/`Dạ.` từng bị guard từ chối. Đã sửa chốt `AI ADAM/src/language_policy.py`, không đổi phân loại phạm vi, STT, backend TTS/WS hoặc Pi/Flutter.
- Test fake-provider mới kiểm cơ khí chế tạo, PLC, danh sách CAD/CNC, chào hỏi, từ chối bằng tiếng Việt, câu chỉ một từ và mixed foreign; so từng đoạn TTS với phụ đề cùng ID audio. Test ngoại ngữ trực tiếp và full output vẫn từ chối đúng.

## Xác minh và giới hạn

- Toàn bộ backend: `venv/Scripts/python.exe -m pytest tests -q` tại `AI ADAM` → **526 passed, 2 skipped, 47 subtests passed**. Hai skip cũ thuộc helper wakeword chưa expose; 2 warning deprecation thư viện Python. `git diff --check` → sạch.
- Chưa bật backend/Pi/audio service và chưa thử thực tế qua mic, loa, tablet theo yêu cầu dừng tiến trình trước. Muốn nghiệm thu thực địa: sau khi được phép bật dịch vụ, hỏi lần lượt câu cơ khí, PLC, CAD/CNC, AIoT, câu chào và câu đáp `Có.`/`Dạ.`; đối chiếu từng audio, caption và nhép miệng trên tablet. Kết quả hiện tại chứng minh logic/fake-provider, không chứng minh đồng bộ phần cứng hoặc mọi câu ngoài tập kiểm thử.
