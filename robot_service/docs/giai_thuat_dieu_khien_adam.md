# NGUYÊN LÝ GIẢI THUẬT ĐIỀU KHIỂN HỆ THỐNG ROBOT TRỢ LÝ THÔNG MINH ADAM

> Tài liệu mô tả chi tiết sơ đồ khối nguyên lý giải thuật điều khiển hệ thống, chuẩn hóa theo kiến trúc phân tán giữa Phần cứng nhúng Edge (Raspberry Pi 5), Bộ não AI Trung tâm (AI Server/Laptop) và Giao diện Biểu cảm Robot (Android Tablet).

---

## 1. BẢNG THÀNH PHẦN KIẾN TRÚC HỆ THỐNG

| Khối chức năng | Thành phần phần cứng / Môi trường | Các module con & Giải thuật chính |
| :--- | :--- | :--- |
| **Người dùng** | Khách tham quan / Sinh viên | Tương tác trực tiếp bằng giọng nói tự nhiên, khuôn mặt/hình ảnh và chạm màn hình Tablet. |
| **Khối thị giác (Pi 5)** | Raspberry Pi 5 + Camera AI (CSI / USB) | • **Camera AI**: Thu nhận hình ảnh trực tiếp.<br>• **Nhận diện khuôn mặt & Cảm xúc (FER)**: Phát hiện khuôn mặt, trích xuất tọa độ $x, y$ và nhận dạng cảm xúc. |
| **Khối thính giác (Pi 5)** | Raspberry Pi 5 + Micro I2S (INMP441) | • **Micro I2S**: Thu nhận âm thanh 24-bit 16kHz.<br>• **Xử lý âm thanh ALSA & Cắt khoảng lặng VAD**: Lọc nhiễu, cắt khoảng lặng và đóng gói WAV gửi về máy chủ AI. |
| **Khối điều phối trung tâm** | AI Server / Laptop | • **Theo dõi trạng thái**: Kích hoạt Wakeword ("Chào Adam"), quản lý trạng thái FSM (IDLE $\rightarrow$ LISTEN $\rightarrow$ THINK $\rightarrow$ SPEAK).<br>• **1. Model Qwen (Ollama Local)**: Tra cứu dữ liệu có sẵn của trường qua RAG ChromaDB (thông tin tuyển sinh, phòng ban X03/X05).<br>• **2. Model DeepSeek (Cloud AI)**: Tra cứu dữ liệu chuyên ngành kỹ thuật (Cơ điện tử, Ô tô, Chế tạo máy...).<br>• **Soạn phản hồi & Tổng hợp TTS**: Tối ưu câu trả lời ngắn gọn (25-30 từ), Emotion Fusion đồng cảm nét mặt, tổng hợp giọng nói TTS.<br>• **Điều phối kết nối**: MQTT Broker (:1883), WebSocket Server (:8765), dịch vụ `robot_backend.py`. |
| **Khối phát âm thanh (Pi 5)** | Raspberry Pi 5 + Mạch DAC & Loa I2S (3W) | Nhận luồng âm thanh TTS từ máy chủ AI, giải mã DAC và phát âm thanh câu trả lời trực tiếp ra loa. |
| **Khối hiển thị gương mặt (Tablet)** | Android Tablet (Flutter App WebSocket) | • **Màn hình biểu cảm**: Hiển thị 19 trạng thái cảm xúc & chớp mắt.<br>• **Cơ động môi**: Nhép môi Lip-sync khớp chính xác với âm thanh phát ra từ loa.<br>• **Phụ đề**: Hiển thị chữ phụ đề câu trả lời đồng bộ.<br>• **Cảm ứng chạm**: Chạm vào màn hình để kích hoạt đánh thức robot. |
| **Khối cơ cấu truyền động** | Vi điều khiển & 2 Động cơ Pan - Tilt | Điều khiển 2 góc quay (Pan - Tilt) để xoay đầu robot bám theo vị trí của người dùng $(x, y)$. |

---

## 2. QUY ƯỚC MÀU SẮC & CÁC ĐƯỜNG KẾT NỐI

* 🟩 **Màu xanh lá (`#4CAF50`)**: Khối `Người dùng` tương tác bên ngoài.
* 🟦 **Màu xanh dương (`#0288D1`)**: Tầng cảm biến đầu vào (`Khối thị giác`, `Khối thính giác`) và các luồng dữ liệu cảm biến gửi về trung tâm:
  * `Hình ảnh`, `Lời nói` (nét đứt từ Người dùng).
  * `Khuôn mặt & Cảm xúc`, `Giọng nói (WAV 16kHz)` (mũi tên xanh vào Khối trung tâm).
* 🟥 **Màu đỏ (`#D32F2F`)**: Khối quyết định AI và các khối chấp hành đầu ra:
  * `Tín hiệu Start/Stop VAD` (điều khiển thu âm).
  * `Luồng âm thanh TTS` (sang Khối phát âm thanh).
  * `Lệnh hiển thị (WebSocket :8765)` (sang Khối hiển thị Tablet).
  * `Chạm đánh thức (Touch Wake)` (từ Tablet về Khối trung tâm).
  * `Góc quay động cơ (x, y)` (sang Khối cơ cấu truyền động).
  * **Mũi tên 2 chiều ngoài cùng bên phải**: Đồng bộ thời gian thực giữa `Khối phát âm thanh (Pi 5)` và `Khối hiển thị gương mặt (Tablet)` (khớp cử động môi Lip-sync và phụ đề).

---

## 3. FILE LƯU TRỮ DRAW.IO

* File sơ đồ chính thức: [`docs/nguyen_ly_giai_thuat_dieu_khien_adam.drawio`](file:///d:/robot_service/docs/nguyen_ly_giai_thuat_dieu_khien_adam.drawio)
* File nháp làm việc: [`sdk/drawio_draft.drawio`](file:///d:/robot_service/sdk/drawio_draft.drawio) & [`sdk/drawio_draft.xml`](file:///d:/robot_service/sdk/drawio_draft.xml)
