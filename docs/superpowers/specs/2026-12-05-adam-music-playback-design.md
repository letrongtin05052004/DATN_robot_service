# Thiết kế ngắn: Chức năng ADAM phát nhạc Việt qua iTunes Search API

- **Ngày:** 2026-12-05
- **Quy mô:** Thay đổi nhỏ (1 module mới + 1 nhánh định tuyến trong `robot_backend.py` + unit tests)

## 1. Mục tiêu & Lý do
Cho phép người dùng ra lệnh bằng giọng nói tiếng Việt để ADAM tìm và phát nhạc Việt trực tiếp ra loa Pi 5 (tăng tính thân thiện của robot dịch vụ thông minh mà vẫn giữ nguyên phạm vi hỏi đáp học thuật IUH).

## 2. Phạm vi
- **Làm:**
  - Nhận diện lệnh gọi hát/mở nhạc tiếng Việt (ví dụ: *"hát một bài đi"*, *"mở bài Nơi này có anh"*, *"hát nhạc Sơn Tùng"*, *"phát nhạc Việt đi"*).
  - Gọi **iTunes Search API** miễn phí (`country=VN`, `media=music`, không cần API key) để tìm bài hát khớp nhất có `previewUrl` (30 giây). Nếu người dùng chỉ nói chung chung *"hát một bài đi"*, chọn ngẫu nhiên 1 bài từ danh sách từ khóa nhạc Việt phổ biến.
  - Tải đoạn preview `.m4a` và chuyển sang **MP3** qua `ffmpeg` trên laptop (vì `Audio_service` trên Pi 5 kiểm tra header WAV/MP3).
  - ADAM nói câu giới thiệu ngắn bằng TTS (*"Dạ, em xin gửi đến bạn bài [Tên bài] của [Ca sĩ] ạ."*) rồi gửi MP3 sang loa Pi 5 qua `publish_audio_to_pi(...)`, dùng timeout riêng `45s` cho đoạn nhạc.
  - Hỗ trợ dừng nhạc giữa chừng bằng cơ chế chạm màn hình tablet hiện có (`_CURRENT_INTERRUPT` + `cancel_turn_audio()`), và tự mở lại micro ngay sau khi hát xong.
- **Không làm:** Không phát trọn bài 3–4 phút, không cài YouTube scraper, không lưu file nhạc lâu dài trên đĩa, không thay đổi logic `ScopeGuard` cho các câu hỏi ngoài phạm vi khác (chỉ bắt lệnh nhạc rõ ràng ở `robot_backend.py` trước khi gọi `assistant`, giống cơ chế dẫn đường).

## 3. Các phương án đã cân nhắc
1. **Phương án A — iTunes Search API (`country=VN`, preview 30s) [ĐÃ CHỌN]:** Miễn phí, không cần key, tìm tiếng Việt cực chuẩn, nhanh 1–2s, dung lượng nhỏ (~450 KB) hợp MQTT hiện tại, ổn định cao khi demo bảo vệ. Đánh đổi: chỉ phát đoạn 30 giây.
2. **Phương án B — `yt-dlp` tải từ YouTube:** Có full bài nhưng chậm (4–8s), dễ bị YouTube chặn IP/bot khi demo, cần chunking lớn qua MQTT.
3. **Phương án C — iTunes API + kho nhạc local dự phòng:** Giống A nhưng thêm bước chuẩn bị/đóng gói file nhạc local.

## 4. Thiết kế kỹ thuật tóm tắt
- **File mới:** `robot_service/AI ADAM/src/music_player.py`
  - `parse_music_request(text: str) -> Optional[MusicRequest]`: Tách intent phát nhạc và trích tên bài/ca sĩ (bỏ qua nếu có từ khóa điều khiển/học thuật hoặc phủ định kiểu *"đừng hát"*).
  - `search_vietnamese_song(query: str, timeout_s: float = 5.0) -> Optional[SongTrack]`: Gọi `https://itunes.apple.com/search` (`country=VN`, `media=music`, `limit=5`), chọn bản ghi đầu tiên có `previewUrl`.
  - `fetch_song_mp3(preview_url: str, timeout_s: float = 10.0) -> Optional[bytes]`: Tải `.m4a` và convert sang MP3 (128kbps) bằng `ffmpeg` (chạy hoàn toàn trong bộ nhớ qua pipe, không rác file tạm).
- **Cập nhật:** `robot_service/AI ADAM/robot_backend.py`
  - Trong `process_question(...)`, sau kiểm tra navigation và trước `assistant.stream_answer(...)`, kiểm tra `parse_music_request(...)`.
  - Nếu khớp: tìm bài → phát câu giới thiệu TTS → gửi MP3 nhạc sang Pi 5 → chờ `wait_for_turn_audio_playback(timeout_per_segment=45.0)` → mở lại micro + cập nhật `listening=True`.
  - Nếu không tìm thấy hoặc mất mạng: ADAM trả lời lịch sự bằng TTS (*"Dạ em chưa tìm thấy bài hát phù hợp lúc này..."*).
- **Kiểm thử:** `robot_service/AI ADAM/tests/test_music_player.py` (unit test parser, mock iTunes API, mock ffmpeg, negative cases không bắt nhầm câu hỏi học thuật).
