# Đối chiếu Gemini — setup Ubuntu 26/10/2026

Codex ghi lại phạm vi trao đổi và kết quả kiểm chứng; đây không phải báo cáo Gemini đã thực thi shell.

- Gemini nhận track Audio/Vision/Flutter ban đầu nhưng runtime báo `unsupported call: functions`. Không có lệnh cài/test nào được tính là Gemini thực thi. Codex nhận lại phần chạy lệnh; Gemini review context/output được cung cấp.
- Review dependency nhận diện đúng facenet-pytorch 2.6 yêu cầu torch 2.2, torchvision 0.17, NumPy <2 và Pillow 10.2. Codex đối chiếu metadata PyPI rồi tạo constraints CPU riêng, giữ requirements gốc.
- Khuyến nghị Keras legacy được giữ là rủi ro cần kiểm import/model thật, chưa cài thêm tf-keras vì chưa có lỗi. MediaPipe 1.0.1 không có protobuf restriction trong metadata thực tế; không thêm pin protobuf suy đoán.
- Đề xuất pin OpenCV <4.10 không cần thiết: bộ được chọn là 4.11; 4.12 mới yêu cầu NumPy >=2 trên Python 3.12.
- Review ban đầu hiểu nhầm hai file được `cat` nối liền là constraints dính cuối Bash. Hai file thực tế tách riêng và `bash -n` PASS; không sửa theo finding này.
- Đề xuất chuyển Ollama pull sau giải nén không được chấp nhận như lỗi bắt buộc: đã tải được model khi chưa có inference libs; pull không cần runner. Inference chỉ chạy sau khi thư viện/model hoàn tất.
- aria2c và zstd đã được Codex chạy kiểm phiên bản; không thêm fallback cho dependency đang có. Đã thêm symlink Dart cùng SDK để dùng CLI thuận tiện.
- Các kết quả backend 2087 PASS/4 skip/132 subtest, Audio 124 PASS/6 subtest và MQTT QoS1 PASS là output Codex cung cấp, không phải Gemini chạy lại độc lập.
- Sửa thông tin stale trong review: SQLite ban đầu hash b93f..., sau full test thành a802...; integrity/count còn đúng, chưa chứng minh mọi giá trị bất biến. Flutter mới xác minh checksum kỳ vọng từ metadata, chưa xác minh archive đã tải xong. Vision chưa qua full import/test tại mốc kiểm kê.
- Kết luận phạm vi: **CHƯA DONE**. ROS2 bị chặn bởi sudo, archive/model/dependency còn tải, Chroma chưa build, Pi chưa truy cập được. MQTT localhost không phải nghiệm thu LAN; tablet dùng WebSocket.

Cập nhật Codex sau lượt review Gemini: backend dependency đã resolve chung, check PASS 135 packages; lượt regression cuối 2087 PASS/4 skip/132 subtest trong 92.64s, DB chính giữ hash a802... trong kiểm thử cách ly. Flutter cài xong SDK/checksum/pub get, analyze không có lỗi và 230 test PASS lúc 21:23:01. Đây là kiểm chứng mới của Codex, không gán là Gemini chạy độc lập. Hai job Vision/Ollama vẫn RUNNING.

Cập nhật 21:46: Gemini tiếp tục nhận kiểm kê Android nhưng xác nhận không có tool đọc/chạy lệnh. Codex cung cấp source thực tế: Flutter 3.35.7, compile/target SDK 36, NDK 27.0.12077973, AGP 8.9.1, Kotlin 2.1.0, Gradle 8.12, JVM target 11. Không áp dụng gợi ý SDK 33/34 và SDKMAN vì không đúng cấu hình dự án và không cần thêm trình quản lý JDK. JDK 17 được cài bằng apt; Android SDK rootless bằng tools chính thức.

Gemini sau đó cho rằng SDK 36 chỉ preview, AGP 8.9.1 chặn cứng compileSdk36, và đề xuất tham số Flutter chưa được kiểm chứng. Không áp dụng: metadata Google hiện có stable platform 36; sdkmanager mặc định đã nhận các package và bắt đầu cài. Chỉ sửa cấu hình build khi có lỗi thực tế; không tăng AGP hoặc suppress warning suy đoán. `flutter config --android-sdk` và `--jdk-dir` đã có trong script.

Codex kiểm chứng mới: pkexec xác thực thành công, gói native/JDK 17 đã cài apt; ROS2 Jazzy đang cài. Ollama Qwen inference, embedding 1024 chiều, Chroma 105 tài liệu PASS; backend startup, HTTP /status, WebSocket welcome, system MQTT QoS1 PASS trên SQLite snapshot, hash DB chính không đổi. Vision và APK còn chờ. Không coi các kết quả này là Gemini chạy độc lập.
