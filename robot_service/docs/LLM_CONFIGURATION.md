# Cấu hình Qwen local và DeepSeek API

ADAM sử dụng Qwen 2.5:3B qua Ollama làm model mặc định. DeepSeek Flash là tuyến cloud tùy chọn cho các câu hỏi cần phân tích hoặc tổng hợp có dữ liệu SQLite/RAG, đồng thời là tuyến ưu tiên cho câu hỏi thuộc hệ sinh thái cơ khí nhưng chưa có trong cơ sở dữ liệu nội bộ.

## 1. Chuẩn bị Qwen local

```powershell
ollama pull qwen2.5:3b
```

Kiểm tra model:

```powershell
ollama list
```

## 2. Cấu hình DeepSeek

Sao chép `.env.example` thành `.env`, sau đó điền khóa mới do DeepSeek cấp:

```dotenv
DEEPSEEK_ENABLED=true
DEEPSEEK_API_KEY=YOUR_NEW_KEY_HERE
DEEPSEEK_MODEL=deepseek-flash
LLM_ROUTING_MODE=local_first
```

File `.env` đã được chặn trong `.gitignore`. Không ghi khóa vào `config.py`, tài liệu, log hoặc commit Git.

Khóa từng được chia sẻ qua chat nên được thu hồi và tạo lại trước khi vận hành chính thức.

## 3. Chế độ routing

- `local_first`: Qwen xử lý mặc định; DeepSeek xử lý câu cần phân tích/tổng hợp và câu chuyên môn cơ khí chưa có trong SQLite/RAG.
- `cloud_first`: ưu tiên DeepSeek cho mọi câu hợp lệ có context; tự fallback về Qwen khi cloud lỗi.
- `local_only`: chỉ dùng Qwen, không gọi DeepSeek.

Các từ khóa như “phân tích”, “so sánh”, “giải thích chi tiết”, “ưu nhược điểm”, “đề xuất”, “lộ trình”, “xu hướng”, “tổng hợp” và “đánh giá” có thể kích hoạt DeepSeek trong chế độ `local_first`.

Với câu hỏi chưa có context, `InputScopeGuard` phân loại độc lập bằng taxonomy Cơ khí, Chế tạo máy, Cơ điện tử, robot và tự động hóa công nghiệp. Câu đúng phạm vi được gửi tới DeepSeek bằng prompt chuyên môn riêng; câu ngoài phạm vi bị từ chối trước khi gọi API.

## 4. Nguyên tắc an toàn

- DeepSeek chỉ được gọi sau Scope Guard.
- DeepSeek chỉ nhận câu hỏi và context văn bản cần thiết.
- Không gửi hình ảnh khuôn mặt, âm thanh hoặc API key trong nội dung request.
- Thinking mode bị tắt để giảm độ trễ và không phát reasoning ra TTS.
- Khi API lỗi, timeout hoặc trả về rỗng, ADAM tự dùng Qwen local.
- Nếu chưa bật DeepSeek hoặc thiếu API key, robot vẫn hoạt động bình thường bằng Qwen.

## 5. Kiểm tra nhanh

Sau khi cấu hình, chạy backend và quan sát dòng trạng thái:

```text
[LLM Router] Local=qwen2.5:3b; DeepSeek=sẵn sàng; mode=local_first
```

Khi xử lý câu hỏi, log chỉ hiển thị provider và lý do routing, không hiển thị API key.
