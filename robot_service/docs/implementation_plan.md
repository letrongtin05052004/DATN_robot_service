# Kế hoạch phát triển: Kết nối Adam Face Tablet với AI Backend qua USB Tethering & WebSocket

Kế hoạch này mô tả chi tiết phương án chuyển đổi giao diện hiển thị của Robot ADAM sang ứng dụng Flutter native chạy trên Android Tablet (`Adam_face_tablet`), kết nối với "bộ não" AI (`AI ADAM/app.py`) qua cáp USB (USB Tethering / ADB Reverse) sử dụng giao thức truyền thông hai chiều thời gian thực **WebSocket**.

---

## 1. Kiến trúc hệ thống tổng quan (Architecture Overview)

```
┌─────────────────────────────────────────────────────────────┐
│                 BỘ NÃO AI (PC / Laptop / Pi 5)              │
│  - AdmissionAssistant (RAG + Ollama LLM qwen2.5:3b)         │
│  - WakeWordListener (Nhận diện "Adam ơi" & ASR)             │
│  - TTS Streamer (Edge-TTS tách câu thời gian thực)          │
│  - MQTT Client (Đồng bộ Loa MAX98375A & Mic INMP441)       │
│                                                             │
│  [+] THÀNH PHẦN MỚI: RobotWebSocketServer (Cổng 8765)       │
└──────────────────────────────┬──────────────────────────────┘
                               │
               (Cáp USB vật lý: USB Tethering / ADB)
               Truyền tải JSON Events: độ trễ < 1ms
                               │
┌──────────────────────────────▼──────────────────────────────┐
│             ANDROID TABLET (Adam_face_tablet - Flutter)     │
│  - WebSocketService (Client tự động kết nối lại)            │
│  - AdamFaceEngine:                                          │
│      + setEmotion("THINKING" | "HAPPY" | "NORMAL" ...)      │
│      + setSpeaking(true / false - đồng bộ nhịp đọc loa)     │
│  - SubtitleOverlayWidget (Phụ đề phát sáng Neon Cyberpunk)   │
│  - ConnectionStatusWidget (Chấm tín hiệu kết nối góc màn)   │
│  - Settings Modal (Tùy chỉnh IP WebSocket & chế độ)         │
└─────────────────────────────────────────────────────────────┘
```

---

## 2. Giao thức giao tiếp WebSocket (WebSocket Protocol Specification)

Tất cả các gói tin trao đổi dạng JSON utf-8:

### A. Backend -> Tablet (Server Events)
1. **Thay đổi biểu cảm khuôn mặt:**
   ```json
   {
     "type": "emotion",
     "value": "THINKING"  // NORMAL, HAPPY, ANGRY, THINKING, BUON NGU,...
   }
   ```
2. **Trạng thái nói chuyện (Khẩu hình Lip-sync):**
   ```json
   {
     "type": "speaking",
     "value": true  // true khi bắt đầu phát âm thanh câu, false khi hết câu
   }
   ```
3. **Phụ đề hiển thị (Subtitles):**
   ```json
   {
     "type": "subtitle",
     "text": "Dạ xin chào! Em là Adam, Trợ lý ảo...",
     "append": true,        // true: thêm từ vào câu đang nói; false: thay thế toàn bộ
     "color": "#00F3FF",    // Màu chữ neon: #00F3FF (đang tương tác), #FFA500 (chế độ chờ)
     "typing": true         // Hiển thị con trỏ nhấp nháy ▌
   }
   ```
4. **Trạng thái hoạt động (Robot State):**
   ```json
   {
     "type": "state",
     "listening": true,     // Đang chờ lệnh giọng nói
     "conversation_active": true
   }
   ```

### B. Tablet -> Backend (Client Actions - Tương tác chạm)
1. **Chạm vào mặt robot để đánh thức / bắt đầu trò chuyện:**
   ```json
   {
     "action": "wake_up"
   }
   ```
2. **Chạm để ngắt lời / dừng hội thoại:**
   ```json
   {
     "action": "stop_speaking"
   }
   ```

---

## 3. User Review Required

> [!IMPORTANT]
> **Xác định vị trí triển khai Backend:**
> Hiện tại `AI ADAM` đang chạy mô hình Ollama `qwen2.5:3b`. Bạn dự định:
> - **Phương án A (Phổ biến nhất):** Backend AI chạy trên Laptop/PC cấu hình mạnh, Pi 5 kết nối Laptop qua mạng LAN/Wi-Fi, Tablet cắm USB vào Pi 5 (Pi 5 sẽ chạy một WebSocket Relay bridge nhẹ).
> - **Phương án B:** Toàn bộ Backend AI và WebSocket Server chạy trực tiếp trên Raspberry Pi 5.
> *Kế hoạch dưới đây được thiết kế linh hoạt, hỗ trợ cả 2 phương án thông qua địa chỉ IP cấu hình.*

> [!TIP]
> **Về việc giữ lại `app.py`:**
> Chúng ta sẽ **không xóa hoặc làm hỏng** file `app.py` cũ của Streamlit. Chúng ta sẽ tạo một file backend mới độc lập (ví dụ `robot_backend.py`) tái sử dụng sạch sẽ các module trong thư mục `src/`. Bằng cách này, bạn vẫn có thể mở giao diện Streamlit cũ để kiểm tra bất cứ lúc nào!

---

## 4. Chi tiết các tệp thay đổi và thêm mới

### Phía Backend Python (`AI ADAM/`)

#### [NEW] [robot_backend.py](file:///d:/robot_service/AI%20ADAM/robot_backend.py)
- Thay thế hoàn toàn vòng lặp Streamlit bằng một Service nền asynchronous hướng sự kiện.
- Tích hợp `WebSocketServer` (chạy trên port `8765`, bind `0.0.0.0` để lắng nghe từ mọi card mạng bao gồm `usb0`).
- Quản lý danh sách kết nối WebSocket của Tablet, tự động broadcast trạng thái `emotion`, `speaking`, `subtitle`.
- Kết nối logic:
  - Khi `WakeWordListener` bắt được "Adam ơi" -> phát event `emotion: "HAPPY"` + `subtitle: "Chào bạn, Adam đang lắng nghe..."`.
  - Khi đang truy vấn RAG LLM -> phát event `emotion: "THINKING"` + `speaking: false`.
  - Khi có câu trả lời stream từ LLM + audio từ Edge-TTS -> phát event `speaking: true`, bắn phụ đề từng từ đồng bộ với thời gian phát ra loa Pi 5.
  - Khi nói xong câu -> phát event `speaking: false`, `emotion: "NORMAL"`.

#### [NEW] [src/ws_server.py](file:///d:/robot_service/AI%20ADAM/src/ws_server.py)
- Module quản lý WebSocket Server chuyên biệt sử dụng thư viện `websockets` (đã có sẵn trong môi trường ảo).
- Hỗ trợ ping/pong liveness check, broadcast tin nhắn luồng an toàn (thread-safe).

---

### Phía Frontend Flutter (`Adam_face_tablet/apptest/`)

#### [MODIFY] [pubspec.yaml](file:///d:/robot_service/Adam_face_tablet/apptest/pubspec.yaml)
- Thêm package `web_socket_channel: ^3.0.1` để quản lý kết nối socket ổn định và tự động reconnect.

#### [NEW] [lib/services/robot_socket_service.dart](file:///d:/robot_service/Adam_face_tablet/apptest/lib/services/robot_socket_service.dart)
- Lớp dịch vụ quản lý vòng đời WebSocket:
  - Tự động thử kết nối lại (Auto Reconnect) sau mỗi 2 giây nếu cáp USB bị rút ra cắm lại.
  - Phân tích cú pháp JSON và điều khiển `AdamFaceEngine` (`setEmotion`, `setSpeaking`).
  - Cung cấp `Stream<SubtitleEvent>` và `ValueNotifier<bool> isConnected`.

#### [NEW] [lib/widgets/subtitle_widget.dart](file:///d:/robot_service/Adam_face_tablet/apptest/lib/widgets/subtitle_widget.dart)
- Widget phụ đề nằm ở phần dưới màn hình (dưới mặt Adam):
  - Hiệu ứng chữ phát sáng Neon màu xanh Cyan (`#00F3FF`) hoặc Vàng cam (`#FFA500`).
  - Hỗ trợ hiệu ứng con trỏ nhấp nháy `▌` khi AI đang suy nghĩ / trả lời.
  - Tự động làm mờ (Fade out) khi cuộc hội thoại kết thúc.

#### [NEW] [lib/widgets/connection_badge.dart](file:///d:/robot_service/Adam_face_tablet/apptest/lib/widgets/connection_badge.dart)
- Chấm trạng thái tinh tế ở góc màn hình:
  - Xanh lá: Đã kết nối với bộ não Robot.
  - Đỏ / Nhấp nháy cam: Đang chờ cắm cáp USB / Mất kết nối tới Backend.

#### [MODIFY] [lib/screens/adam_screen.dart](file:///d:/robot_service/Adam_face_tablet/apptest/lib/screens/adam_screen.dart)
- Tích hợp `SubtitleWidget` và `ConnectionBadge` vào Stack màn hình.
- Cho phép người dùng chạm vào khuôn mặt để gửi tín hiệu đánh thức AI (`wake_up`).
- Bổ sung nút cài đặt nhanh IP WebSocket (mặc định sẵn `192.168.42.129`, `192.168.42.1` hoặc `10.42.0.1` tùy dòng máy Android).

---

## 5. Verification Plan

### A. Kiểm tra kết nối mạng USB Tethering
1. Cắm cáp USB giữa Tablet và Pi 5, bật *USB Tethering* trên Android.
2. Kiểm tra xem Pi 5 có nhận interface `usb0` và ping được tới IP của Tablet hay không:
   ```bash
   ip a show usb0
   ping 192.168.42.129 -c 3
   ```

### B. Kiểm tra WebSocket Server (Backend)
1. Khởi chạy `python robot_backend.py`.
2. Kiểm tra port 8765 đã lắng nghe:
   ```powershell
   netstat -ano | findstr 8765
   ```
3. Dùng script test Python giả lập gửi lệnh biểu cảm (`HAPPY`, `THINKING`) xem Tablet có đổi mặt ngay lập tức không.

### C. Kiểm tra đồng bộ thực tế (End-to-End Test)
1. Người dùng nói: *"Adam ơi"* -> Tablet lập tức chuyển sang mặt vui (`HAPPY`), phụ đề hiện dòng chào.
2. Hỏi: *"Khoa Cơ khí có những ngành nào?"* -> Tablet chuyển sang mặt suy nghĩ (`THINKING`), phụ đề hiện nội dung câu hỏi.
3. Loa Pi 5 bắt đầu đọc câu trả lời -> Môi của Adam trên Tablet cử động mấp máy (`isSpeaking = true`), phụ đề chạy từng từ nhịp nhàng theo giọng đọc.
4. Đọc xong -> Môi dừng, mặt chuyển về bình thường (`NORMAL`).
