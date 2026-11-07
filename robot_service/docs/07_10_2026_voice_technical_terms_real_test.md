# Kiểm tra thực tế thuật ngữ giọng nói — 07/10/2026

## Cách thử

- Dùng gTTS tiếng Việt tạo bốn câu AI, AIoT, ESP32, STM32. Phát qua loa Voice HAT Pi 192.168.1.144 ở 35% âm lượng; thu bằng `boosted_mic`, 16 kHz mono. AIoT/ESP32 thử thêm ở 60%; đỉnh thu khoảng 0,07–0,16, không clipping.
- Đưa WAV thực thu qua chính `recognize_google(..., language="vi-VN")` rồi `clean_voice_input`, language guard và scope guard của repo. Các mẫu ở `artifacts/verification_voice_terms_20261007/`. Không bật Pi audio-service hoặc phát yêu cầu qua MQTT.

| Ý định | STT từ mic Pi | Sau chuẩn hóa | Phạm vi | Kết luận |
| --- | --- | --- | --- | --- |
| AI | `ai trong cơ điện tử là gì` | Không thành `trí tuệ nhân tạo` | Cho qua nhờ `cơ điện tử` | Sai nghĩa |
| AIoT | `cây ớt trồng/trong cơ điện tử ứng dụng trong ngành nghề nào` | Không thành `AIoT` | Cho qua nhờ `cơ điện tử` | Sai nghĩa |
| ESP32 | `32 p Jetstar Tây Ban Nha là gì` | Không thành `ESP32` | Từ chối | Lỗi |
| STM32 | `stm 32 là gì` | `STM32 là gì` | Cho qua | Đạt |

`pytest tests/test_voice_technical_terms.py tests/test_plc_voice_terms.py tests/test_scope_routing.py -q`: 120 passed, 3 subtests passed. Test transcript thành công nhưng không bảo đảm Google STT hiểu tiếng nói. Tăng âm lượng AIoT/ESP32 không sửa được kết quả. `show_all=True` không trả phương án kỹ thuật cho hai trường hợp đó.

## Giới hạn và việc tiếp

- Đây là vòng âm học thật nhưng phát giọng **tổng hợp**, không phải giọng người dùng. Chưa kiểm bản cập nhật trên backend đang chạy: process khởi động trước thời điểm sửa source; Pi audio-service hiện dừng. Không khẳng định Adam đã xử lý đúng bốn từ trong vận hành thực.
- Cần clip người dùng nói bốn từ qua mic Pi để phân biệt lỗi phát âm gTTS với lỗi nhận giọng thật. Chỉ thêm rule có bằng chứng ngữ cảnh; ESP32 không còn dấu hiệu `esp` trong STT nên sửa regex mù sẽ gây nhận nhầm. Chi tiết và ownership: `.ai-flow/REVIEW.md`.
