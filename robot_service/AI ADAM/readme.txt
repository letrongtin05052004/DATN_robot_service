================================================================================
          HƯỚNG DẪN TỪ A - Z VẬN HÀNH HỆ THỐNG ROBOT TRỢ LÝ AI ADAM
================================================================================

1. TỔNG QUAN KIẾN TRÚC HỆ THỐNG
--------------------------------------------------------------------------------
Hệ thống gồm 2 thành phần chính kết nối qua mạng WiFi nội bộ (Cùng lớp mạng LAN):
- [1] RASPBERRY PI 5 (Phần cứng Robot):
     + Chạy MQTT Broker (Mosquitto port 1883).
     + Micro I2S (INMP441) thu âm -> gửi gói WAV lên MQTT topic "robot/audio/input".
     + Loa I2S (MAX98357A) nhận âm thanh TTS từ topic "robot/audio/output" để phát.
     + Camera AI (CSI) nhận diện mặt/cảm xúc -> gửi MQTT topic "robot/vision/detections".
- [2] LAPTOP / MÁY TÍNH AI (Bộ não xử lý trung tâm):
     + Dịch vụ Ollama: Chạy LLM (llama3.2) và Vector Embeddings (mxbai-embed-large).
     + Ứng dụng AI ADAM (Streamlit): Quản lý Avatar, RAG tuyển sinh, STT, TTS và hiển thị.


================================================================================
2. BƯỚC 1: KHỞI ĐỘNG CÁC DỊCH VỤ TRÊN RASPBERRY PI 5
================================================================================
Đăng nhập vào Raspberry Pi 5 qua SSH hoặc màn hình trực tiếp.

1.1. Kiểm tra IP của Raspberry Pi 5:
     $ hostname -I
     (Ví dụ: 192.168.1.114 -> Hãy nhớ IP này để điền vào cấu hình trên Laptop)

1.2. Đảm bảo MQTT Mosquitto đang chạy:
     $ sudo systemctl status mosquitto
     (Nếu chưa chạy: sudo systemctl start mosquitto)

1.3. Khởi chạy Dịch vụ Âm thanh (Micro INMP441 & Loa MAX98357A):
     $ cd ~/robot_service/Audio_service
     $ source venv/bin/activate
     $ python main.py
     => Khi có tiếng nói, chương trình sẽ tự động cắt gói âm thanh gửi lên MQTT.

1.4. Khởi chạy Dịch vụ Camera AI (Nhận diện khuôn mặt & Cảm xúc):
     Mở terminal thứ 2 trên Pi 5:
     $ cd ~/robot_service/Computer_vision_1
     $ source .venv/bin/activate
     $ python emotion_detection.py
     => Camera sẽ bắt đầu quét và truyền tọa độ mặt, cảm xúc lên MQTT.


================================================================================
3. BƯỚC 2: CẤU HÌNH VÀ BẬT DỊCH VỤ TRÊN LAPTOP AI
================================================================================

3.1. Cấu hình IP Raspberry Pi 5 trong AI ADAM:
     Mở file: "AI ADAM/src/config.py"
     - Sửa biến MQTT_BROKER_IP thành IP của Pi 5 vừa lấy ở Bước 1.1:
       MQTT_BROKER_IP = "192.168.1.114"   # (Thay bằng IP thực tế của Pi 5)
     - (Tùy chọn) REQUIRE_FACE_FOR_WAKEUP = False (Thức dậy ngay khi nghe Wake Word)

3.2. Khởi động Dịch vụ Ollama (Bộ não LLM):
     Mở một cửa sổ PowerShell hoặc CMD trên Laptop:
     $ ollama serve
     
     Kiểm tra các model đã sẵn sàng:
     $ ollama list
     (Phải có 2 model: llama3.2 và mxbai-embed-large)


================================================================================
4. BƯỚC 3: KHỞI CHẠY ỨNG DỤNG AI ADAM TRÊN LAPTOP
================================================================================

4.1. Mở PowerShell tại thư mục "AI ADAM":
     cd "d:\robot_service\AI ADAM"

4.2. Chạy ứng dụng giao diện Avatar & Trợ lý thông minh:
     .\venv\Scripts\streamlit.exe run app.py

     Trình duyệt web sẽ tự động mở trang giao diện tương tác Avatar tại:
     http://localhost:8501 (hoặc http://<IP_Laptop>:8501)


================================================================================
5. BƯỚC 4: QUY TRÌNH TƯƠNG TÁC VỚI ROBOT ADAM
================================================================================

5.1. ĐÁNH THỨC ROBOT (Wake Word):
     Đứng trước robot và nói một trong các từ khóa đánh thức:
     - "Chào Adam"
     - "Adam ơi"
     - "Xin chào"
     - "Hey Adam" / "Adam" / "Chào bạn" / "Chào robot"
     => Adam sẽ thức dậy, mắt mở to, hiển thị phụ đề và phát lời chào:
        "Dạ, Adam nghe đây ạ! Em có thể giúp gì cho anh/chị hôm nay ạ?"

5.2. ĐẶT CÂU HỎI TƯ VẤN TUYỂN SINH:
     Sau khi Adam chào xong, hãy đặt câu hỏi:
     - "Ngành Công nghệ Kỹ thuật Cơ điện tử học những gì?"
     - "Phòng giáo vụ khoa Cơ khí nằm ở đâu?"
     - "Điểm chuẩn ngành Kỹ thuật Cơ khí năm ngoái là bao nhiêu?"
     - "Phòng thí nghiệm Nhà máy thông minh ở phòng nào?"
     => Adam sẽ chuyển sang trạng thái suy nghĩ (Thinking), tra cứu cơ sở tri thức
        và trả lời cực kỳ ngắn gọn, hiển thị phụ đề và phát giọng nói ra Loa.

5.3. KẾT THÚC PHIÊN HỘI THOẠI:
     Nói một trong các câu kết thúc:
     - "Cảm ơn Adam"
     - "Tạm biệt"
     - "Hẹn gặp lại" / "Kết thúc"
     => Adam sẽ phát lời tạm biệt và tự động quay về chế độ chờ (Idle/Waiting).


================================================================================
6. BƯỚC 5: CÔNG CỤ GIÁM SÁT THỜI GIAN THỰC (MONITOR)
================================================================================
Để xem toàn bộ quá trình STT nhận dạng giọng nói và câu trả lời của AI trong lúc chạy:

Mở một cửa sổ PowerShell riêng biệt và chạy:
$ powershell -ExecutionPolicy Bypass -File "d:\robot_service\AI ADAM\monitor_chat.ps1"

Bảng màu giám sát:
- Vàng (Yellow)  : Kích hoạt Wake Word / Đánh thức Adam.
- Xanh Cyan      : Nhận diện giọng nói người dùng (STT) từ Micro.
- Xanh Lá (Green): Câu trả lời của Robot AI.
- Tím (Magenta)  : Tạm biệt / Ngắt phiên hội thoại.


================================================================================
7. BẢNG XỬ LÝ SỰ CỐ NHANH (TROUBLESHOOTING)
================================================================================
1. Lỗi không thức dậy khi nói Wake Word:
   -> Kiểm tra Micro Pi 5 đang chạy và gửi data MQTT.
   -> Đảm bảo IP Pi 5 trong config.py đã đúng.
   -> Chạy script monitor_chat.ps1 để xem Micro có thu được giọng không.

2. Lỗi nhận được câu hỏi nhưng Adam im lặng:
   -> Kiểm tra dịch vụ Ollama đã bật chưa bằng lệnh `ollama list`.
   -> Nếu Ollama chưa bật, chạy lệnh `ollama serve`.

3. Muốn tắt sạch toàn bộ tiến trình cũ để khởi động lại từ đầu:
   -> Mở PowerShell chạy: Stop-Process -Name "python" -Force -ErrorAction SilentlyContinue

================================================================================
8. QUẢN TRỊ KHO KIẾN THỨC CÓ KIỂM DUYỆT (TASK H)
================================================================================
Kho kiến thức hỗ trợ thu thập URL, nhập file/ghi chú, tự động phân loại theo taxonomy,
nhưng chỉ tài liệu đã qua người quản trị phê duyệt (APPROVED) mới được đưa vào FTS/Chroma.

8.1. Các lệnh quản trị CLI chính (chạy từ thư mục "AI ADAM"):
- Khởi tạo schema và seed taxonomy:
  .\venv\Scripts\python.exe -m src.knowledge_admin init

- Xem danh mục miền và chủ đề kiến thức:
  .\venv\Scripts\python.exe -m src.knowledge_admin list-topics

- Thêm nguồn tên miền được phép (Allowlist):
  .\venv\Scripts\python.exe -m src.knowledge_admin add-source --hostname iuh.edu.vn --allow-subdomains

- Xem danh sách nguồn allowlist:
  .\venv\Scripts\python.exe -m src.knowledge_admin list-sources

- Thu thập dữ liệu từ URL an toàn (chống SSRF, redirect, MIME allowlist):
  .\venv\Scripts\python.exe -m src.knowledge_admin ingest-url --url "https://iuh.edu.vn/gioi-thieu"

- Nạp tài liệu từ file cục bộ (HTML/PDF/PPTX/TXT/Markdown):
  .\venv\Scripts\python.exe -m src.knowledge_admin ingest-file --file "path/to/tailieu.pdf"

- Nạp ghi chú quản trị trực tiếp:
  .\venv\Scripts\python.exe -m src.knowledge_admin ingest-note --title "Ghi chú tuyển sinh" --text "Nội dung ghi chú"

- Xem danh sách phiên bản chờ phê duyệt (PENDING_REVIEW):
  .\venv\Scripts\python.exe -m src.knowledge_admin list-pending

- Xem chi tiết tài liệu và audit trail:
  .\venv\Scripts\python.exe -m src.knowledge_admin show --document-id 1

- Phê duyệt đưa vào kho truy vấn chính thức:
  .\venv\Scripts\python.exe -m src.knowledge_admin approve --version-id 1 --reviewer "Admin" --reason "Duyệt nội dung chuẩn"

- Từ chối phiên bản:
  .\venv\Scripts\python.exe -m src.knowledge_admin reject --version-id 1 --reviewer "Admin" --reason "Nội dung không phù hợp"

- Đánh dấu hết hạn tài liệu:
  .\venv\Scripts\python.exe -m src.knowledge_admin mark-expired --document-id 1 --reviewer "Admin" --reason "Đã hết hiệu lực"

- Kiểm tra tài liệu đến hạn kiểm tra lại:
  .\venv\Scripts\python.exe -m src.knowledge_admin check-due

- Tái chỉ mục toàn bộ kho đã duyệt (FTS5 & Vector DB):
  .\venv\Scripts\python.exe -m src.knowledge_admin reindex

8.2. Thiết lập Windows Task Scheduler kiểm tra tài liệu đến hạn:
- Mở Task Scheduler trên Windows và tạo Basic Task:
  Action: Start a program
  Program/script: D:\robot_service\AI ADAM\venv\Scripts\python.exe
  Add arguments: -m src.knowledge_admin refresh-due --once
  Start in: D:\robot_service\AI ADAM
- Thiết lập lịch chạy định kỳ (ví dụ: hàng ngày hoặc hàng tuần lúc 02:00 sáng).

================================================================================
CHÚC BẠN VẬN HÀNH HỆ THỐNG ROBOT AI ADAM THÀNH CÔNG RỰC RỠ!
================================================================================
