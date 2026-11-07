# Báo cáo triển khai và kiểm thử Task D — SQLite và RAG

Ngày thực hiện: 26/09/2026  
Phạm vi: Task D trong `plan_development for ADAM version2.md`

## 1. Kết quả tổng quát

Task D đã được triển khai trong phân hệ `AI ADAM` mà không thay đổi lệnh hoặc trình tự vận hành hiện tại. Các lệnh khởi động vẫn giữ nguyên:

- Laptop: `python robot_backend.py` hoặc Streamlit theo tài liệu hiện hành.
- Raspberry Pi: chạy riêng `Audio_service/main.py` và `Computer_vision_1/emotion_detection.py` như trước.
- Không sửa `robot_backend.py`, `Audio_service`, `Computer_vision_1`, MQTT topic, WebSocket protocol hoặc ứng dụng Flutter.
- Không restart hoặc dừng bất kỳ module đang online nào trong lúc kiểm thử.

Pipeline mới phân biệt hai đường xử lý:

1. Câu hỏi cần dữ liệu chính xác như phòng, người, email, mã ngành và thời gian đào tạo được định tuyến tới SQLite tool.
2. Câu hỏi diễn đạt tự nhiên được truy xuất kết hợp FTS5/BM25 và Chroma vector, sau đó rerank, áp dụng relevance threshold và chỉ chuyển context đã có nguồn cho LLM.

Phản hồi từ LLM được gom hoàn chỉnh và kiểm tra grounding trước khi `stream_answer()` trả dữ liệu cho `robot_backend.py`; vì vậy nội dung không được context hỗ trợ sẽ bị chặn trước khi tải TTS/phát ra loa.

## 2. Thay đổi đã thực hiện

### 2.1. Schema và chuẩn hóa SQLite

Đã thêm migration idempotent, tương thích ngược tại `AI ADAM/src/database_schema.py`:

- Giữ nguyên ba bảng cũ: `phong_ban`, `nhan_su`, `nganh_dao_tao`.
- Thêm metadata `source_url`, `updated_at`, `review_status`, `is_verified`.
- Thêm bảng `bo_mon` và bảng liên kết nhiều-nhiều `nhan_su_nganh`.
- Thêm `bo_mon_id` và `phong_ban_id` vào `nhan_su`.
- Thêm unique/index cần thiết cho mã phòng, mã ngành, email và các khóa quan hệ.
- Bật kiểm tra khóa ngoại cho các connection do hệ thống tạo.
- Chuẩn hóa khoảng trắng, mã phòng, mã ngành và email.
- Chuyển bốn giá trị `Giáo sư thỉnh giảng` bị đặt nhầm trong cột email và một email rỗng thành `NULL`; không xóa bản ghi nhân sự.
- Tạo bản sao trước migration tại `AI ADAM/data/khoa_co_khi.pre_task_d_backup.db`.

Kết quả migration trên dữ liệu thật:

| Hạng mục | Kết quả |
| --- | ---: |
| `phong_ban` | 15 bản ghi |
| `nhan_su` | 86 bản ghi |
| `nganh_dao_tao` | 4 bản ghi |
| `bo_mon` | 7 bản ghi |
| Quan hệ `nhan_su_nganh` | 123 |
| Nhân sự liên kết bộ môn | 86/86 |
| Nhân sự liên kết được phòng cụ thể | 8/86 |
| Chunk trong `knowledge_fts` | 105 |
| `PRAGMA foreign_key_check` | Không có lỗi |
| `PRAGMA integrity_check` | `ok` |

Chỉ 8 nhân sự có mã phòng cụ thể trong dữ liệu nguồn nên chỉ các bản ghi đó được gắn `phong_ban_id`; hệ thống không tự suy đoán quan hệ cho các chuỗi chung như “Văn phòng Khoa Cơ khí”.

### 2.2. FTS5/BM25, Chroma và hybrid retrieval

Đã thêm `AI ADAM/src/retrieval.py`:

- FTS5 dùng tokenizer Unicode và `remove_diacritics=2`, hỗ trợ tiếng Việt có/không dấu.
- BM25 lấy candidate theo title, nội dung và aliases.
- Chroma vector search nằm trên pipeline trả lời chính, không còn chỉ là tool phụ.
- Hợp nhất FTS và vector bằng Reciprocal Rank Fusion, cộng lexical overlap để rerank.
- Loại mọi document không có `review_status=APPROVED` hoặc `is_verified=true`.
- Áp dụng `RETRIEVAL_RELEVANCE_THRESHOLD`; không đủ điểm thì trả lời thiếu bằng chứng thay vì suy đoán.
- Mỗi kết quả chứa `source_type`, `source_url`, `entity_type`, `entity_id`, title, ngày cập nhật và trạng thái xác minh.
- Giới hạn context theo `LOCAL_LLM_NUM_CTX`; mặc định model 2.048 token nhận tối đa khoảng 4.344 ký tự retrieval context để chừa chỗ cho prompt và output.

Chunk Chroma đã được chuẩn hóa thành một document cho mỗi phòng, nhân sự hoặc ngành, dùng ID ổn định dạng `entity_type:id`. Metadata vector gồm nguồn, thực thể, ngành, chủ đề, ngày cập nhật, content hash, trạng thái duyệt và xác minh.

### 2.3. Structured tool calling

Đã bổ sung deterministic tool router trong `db_tools.py`. Router gọi trực tiếp đúng LangChain tool thay vì phụ thuộc hoàn toàn vào khả năng phát sinh `tool_call` của model 3B:

- `tra_cuu_phong_ban`
- `tra_cuu_giang_vien`
- `tra_cuu_nganh_dao_tao`

Câu hỏi semantic không bị router này giữ lại mà được chuyển sang hybrid retrieval. Truy vấn nhân sự cũng được sửa để tên chính xác hoặc chức vụ “Trưởng khoa” không trả kèm người gần giống/Phó Trưởng khoa.

### 2.4. Grounding trước TTS

`AdmissionAssistant.stream_answer()` hiện:

- Chặn câu ngoài scope trước retrieval.
- Từ chối khi câu hỏi dữ liệu riêng/cập nhật của IUH không đủ bằng chứng; câu kỹ thuật hợp lệ chưa có trong DB được chuyển sang DeepSeek và fallback Qwen nếu API lỗi.
- Lưu danh sách nguồn vào `last_retrieval_sources` và session retrieval context.
- Kiểm tra mã phòng, mã ngành, email, số điện thoại và số liệu quan trọng trong câu trả lời có xuất hiện trong context.
- Kiểm tra lexical support tối thiểu cho toàn câu.
- Chỉ yield câu trả lời sau khi grounding pass; nếu fail thì thay bằng câu từ chối thiếu nguồn.

Do `robot_backend.py` chỉ bắt đầu tải/phát TTS sau khi nhận dữ liệu từ generator, kiểm tra này diễn ra trước TTS mà không cần sửa vòng đời backend.

## 3. Kiểm thử logic

### 3.1. Unit test tự động

File: `AI ADAM/tests/test_task_d_retrieval.py`

Lệnh:

```powershell
python -m unittest discover -s ".\AI ADAM\tests" -p "test_task_d_retrieval.py" -v
```

Kết quả ban đầu: **5/5 PASS**. Sau vòng sửa lỗi từ video kiểm thử, bộ test Task D được mở rộng và đạt **8/8 PASS**.

- Migration thêm quan hệ và metadata đúng.
- FTS5/BM25 tìm được câu diễn đạt tự nhiên khi không có vector.
- Câu không liên quan bị relevance threshold từ chối.
- Intent router tách đúng structured và semantic.
- Grounding chặn mã phòng không có trong nguồn.
- Grounding không còn bị header nguồn chiếm ngân sách token.
- Structured tool tạo direct answer có nguồn và vượt grounding.
- Dữ liệu IUH bắt buộc dùng nguồn xác minh, trong khi kiến thức kỹ thuật tổng quát được phép đi DeepSeek.

Toàn bộ file Python trong `AI ADAM/src` cũng đã qua `py_compile`, không có lỗi cú pháp.

### 3.2. Test tool trên cơ sở dữ liệu thật

Kết quả: **4/4 PASS**.

| Câu hỏi | Tuyến | Dữ liệu đúng được xác nhận |
| --- | --- | --- |
| Phòng thực hành Cơ điện tử ở đâu? | `tra_cuu_phong_ban` | X03.03 |
| Ai là Trưởng khoa Cơ khí? | `tra_cuu_giang_vien` | Nguyễn Đức Nam |
| Email của thầy Nguyễn Đức Nam là gì? | `tra_cuu_giang_vien` | `nguyenducnam@iuh.edu.vn` |
| Mã ngành Cơ điện tử là gì? | `tra_cuu_nganh_dao_tao` | 7510203 |

Câu “Ngành Cơ điện tử học những gì?” được xác nhận không đi qua structured tool và được chuyển đúng sang semantic hybrid retrieval.

### 3.3. Benchmark embedding và hybrid retrieval

File: `AI ADAM/tests/benchmark_task_d_retrieval.py`

Model embedding sẵn có trong Ollama: `mxbai-embed-large:latest`. Các model còn lại trên máy là model sinh văn bản, không phải embedding model, nên benchmark tập trung xác nhận chất lượng model embedding đang cấu hình thay vì so sánh không tương đương.

Lệnh:

```powershell
python ".\AI ADAM\tests\benchmark_task_d_retrieval.py"
```

Kết quả trên năm câu tiếng Việt/chuyên ngành:

- FTS5/BM25 Top-3: **4/5**.
- `mxbai-embed-large` Top-3: **5/5**.
- Hybrid Top-3: **5/5**.
- Vector bù đúng trường hợp semantic “Nơi thực hành cảm biến và cơ cấu chấp hành ở đâu?” mà keyword search riêng không đạt threshold.

## 4. Kiểm thử thực tế với hệ thống đang online

### 4.1. Trạng thái dịch vụ

Các cổng được xác nhận online trong lúc test:

| Dịch vụ | Cổng | Kết quả |
| --- | ---: | --- |
| Ollama | 11434 | Online |
| Avatar HTTP | 8008 | Online |
| WebSocket Tablet | 8765 | Online |
| MQTT | 1883 | Online |

Log backend tiếp tục nhận các gói audio thực tế từ Pi trong suốt quá trình kiểm thử. Không có module nào bị dừng hoặc restart.

### 4.2. MQTT trực tiếp tới Raspberry Pi 192.168.60.121

Đã mở một client MQTT chỉ đọc, kết nối trực tiếp tới broker trên Pi và subscribe `robot/vision/detections`:

- MQTT CONNACK: `20020000`, broker chấp nhận kết nối.
- MQTT SUBACK: `9003000100`, subscribe thành công QoS 0.
- Nhận gói vision 115 byte thực tế:

```json
{"face_detected": false, "face_x": 0.0, "face_y": 0.0, "name": "", "emotion": "neutral"}
```

Điều này xác nhận đường mạng Laptop ↔ Pi, broker và publisher vision đang vận hành. Test chỉ subscribe, không publish audio/lệnh và không ảnh hưởng robot.

### 4.3. Kiểm thử trực tiếp qua SSH

Sau khi được người quản trị cho phép, đã đăng nhập thành công bằng khóa SSH hiện có:

```text
Host: pi5
User: pi5
IP: 192.168.60.121
Python: 3.13.5
Uptime tại thời điểm kiểm tra: 56 phút
```

Kết quả kiểm tra không làm gián đoạn dịch vụ:

| Hạng mục | Kết quả |
| --- | --- |
| Audio Service | PID 1661, `python3 main.py`, cwd `/home/pi5/Audio_service`, CPU khoảng 1,6%, RAM 0,9% |
| Vision Service | PID 1686, `python emotion_detection.py`, cwd `/home/pi5/Computer_vision_1`, CPU khoảng 56,2%, RAM 16,0% |
| Mosquitto | `active`, `enabled`, PID 1598 |
| `alsa-mic-init.service` | `active` |
| MQTT listener | `0.0.0.0:1883` và `[::]:1883` |
| SSH listener | `0.0.0.0:22` và `[::]:22` |
| Kết nối Laptop → MQTT | `192.168.60.128` kết nối established tới Pi:1883 |
| RAM | 4,0 GiB tổng, khoảng 3,1 GiB available, swap chưa sử dụng |
| Lưu trữ | 117 GiB tổng, sử dụng 26%, còn 84 GiB |
| Nhiệt độ | 64,2°C |
| Micro I2S | Card 2 Google voiceHAT được ALSA nhận diện; capture đang được tiến trình sử dụng |
| Loa I2S | Card 2 Google voiceHAT được ALSA nhận diện |
| Camera | `/dev/media0..3` và các `/dev/video*` hiện diện |

Đã parse AST trực tiếp, không sinh `__pycache__`, cho bốn file đang chạy trên Pi; tất cả đều đạt:

- `/home/pi5/Audio_service/main.py`
- `/home/pi5/Audio_service/audio_hardware.py`
- `/home/pi5/Audio_service/config.py`
- `/home/pi5/Computer_vision_1/emotion_detection.py`

SHA-256 của bốn file trên Pi khớp hoàn toàn với bản trong workspace, xác nhận code đang triển khai không lệch source hiện tại.

Subscriber SSH nhận được vision event thực tế như mục 4.2. Trong cửa sổ chờ 12 giây, `robot/audio/input` không có gói mới do không có người nói. Không chạy lệnh ghi âm riêng vì micro đang được Audio Service giữ; cưỡng bức mở thiết bị có thể làm gián đoạn module đang online.

Không copy file, không sửa cấu hình, không restart/kill tiến trình và không phát thử âm thanh qua loa trong lượt kiểm tra SSH này.

## 5. Kích hoạt và lưu ý vận hành

Backend đang online được giữ nguyên, nên process hiện tại vẫn dùng code đã nạp trước khi Task D được sửa. Toàn bộ nâng cấp sẽ được nạp ở lần khởi động bình thường tiếp theo bằng đúng lệnh hiện có:

```powershell
cd "D:\robot_service\AI ADAM"
python robot_backend.py
```

Không cần thêm service, không đổi port và không đổi thứ tự bật module. Lần khởi động tiếp theo, hash SQLite đã thay đổi nên Chroma sẽ tự rebuild một lần với chunk/metadata mới; các lần sau tiếp tục dùng index đã lưu như trước.

Biến môi trường tùy chọn mới (đều có mặc định an toàn):

- `EMBEDDING_MODEL=mxbai-embed-large`
- `RETRIEVAL_RELEVANCE_THRESHOLD=0.20`
- `GROUNDING_MIN_TOKEN_OVERLAP=0.16`
- `RETRIEVAL_CONTEXT_MAX_CHARS` tự tính theo `LOCAL_LLM_NUM_CTX`

## 6. Danh sách file

File mới:

- `AI ADAM/src/database_schema.py`
- `AI ADAM/src/retrieval.py`
- `AI ADAM/tests/test_task_d_retrieval.py`
- `AI ADAM/tests/benchmark_task_d_retrieval.py`
- `AI ADAM/data/khoa_co_khi.pre_task_d_backup.db`
- `docs/TASK_D_IMPLEMENTATION_AND_TEST_REPORT.md`

File cập nhật:

- `AI ADAM/src/config.py`
- `AI ADAM/src/db_manager.py`
- `AI ADAM/src/db_tools.py`
- `AI ADAM/src/init_database.py`
- `AI ADAM/src/assistant.py`
- `AI ADAM/data/khoa_co_khi.db`
- `docs/plan_development for ADAM version2.md`

## 7. Sửa lỗi phát hiện từ video kiểm thử database

Video `video kiểm thử database.mp4` và log hội thoại lúc 18:17–18:19 cho thấy các câu đúng như “trưởng bộ môn cơ điện tử là ai”, “trưởng khoa cơ khí là ai” và câu phân tích DeepSeek đều bị thay bằng thông báo thiếu nguồn.

Đã xác định và sửa bốn nguyên nhân:

1. Grounding trước đây dùng hàm token dành cho query và chỉ giữ 12 token. Header `[NGUỒN S1]` chiếm hết phần này nên nội dung đúng phía sau bị coi là không liên quan. Grounding hiện xét toàn bộ token nội dung.
2. Pipeline chặn ngay khi RAG không có document, làm câu kỹ thuật hợp lệ chưa có trong DB không đến được DeepSeek. Luồng mới giữ nguyên quy tắc: dữ liệu riêng IUH phải có nguồn; kiến thức kỹ thuật thuộc taxonomy được chuyển sang DeepSeek, fallback Qwen khi API lỗi.
3. Qwen 3B đôi lúc bỏ qua kết quả SQLite chính xác và sinh câu fallback mặc dù tool trả đúng dữ liệu. Structured tool hiện tạo direct answer ngắn, deterministic và grounded; không cần LLM diễn đạt lại.
4. Scope Guard từng chạy trước structured tool nên câu tên riêng như “email thầy Nguyễn Đức Nam” bị chặn. Structured SQLite check hiện được phép chạy trước; chỉ bản ghi đã duyệt/xác minh mới được vượt qua guard.

Đã bổ sung cụm “khác nhau” và “phân biệt” vào router phức tạp để các câu so sánh tự nhiên đi DeepSeek trong chế độ `local_first`.

### 7.1. Hồi quy toàn pipeline với môi trường thật

Chạy bằng Python 3.12 trong venv dự án, process độc lập, không mở port và không ảnh hưởng backend online:

| Câu hỏi | Provider | Kết quả | Thời gian |
| --- | --- | --- | ---: |
| Trưởng bộ môn Cơ điện tử là ai? | `sqlite_tool` | Tiến sĩ Lê Ngọc Trân | 0,034 giây |
| Trưởng khoa Cơ khí là ai? | `sqlite_tool` | Phó Giáo sư Tiến sĩ Nguyễn Đức Nam | 0,022 giây |
| Email thầy Nguyễn Đức Nam là gì? | `sqlite_tool` | `nguyenducnam@iuh.edu.vn` | 0,026 giây |
| Phòng thực hành Cơ điện tử ở đâu? | `sqlite_tool` | X03.03, Nhà X, Lầu 3 | 0,018 giây |
| Bạn biết Sơn Tùng M-TP không? | `guard` | Bị chặn đúng, không gọi model/API | 0,009 giây |

Các direct answer trên đều vượt grounding trước khi được phép tới TTS.

### 7.2. Kiểm thử DeepSeek thực tế

Đã gọi trực tiếp đúng `DeepSeekClient` của dự án với câu hỏi kỹ thuật thuần túy “Cơ điện tử và tự động hóa khác nhau như thế nào?”, không đính kèm dữ liệu SQLite/IUH:

- `DEEPSEEK_OK=True`.
- Model: `deepseek-flash`.
- Thời gian phản hồi: 1,57 giây.
- Phản hồi phân biệt đúng trọng tâm tích hợp đa ngành của Cơ điện tử và trọng tâm điều khiển/quy trình của Tự động hóa.

Không chạy test gửi context SQLite nội bộ sang dịch vụ ngoài. Bộ test router đạt **8/8 PASS**, gồm cả câu tự nhiên có cụm “khác nhau” phải chọn DeepSeek.

### 7.3. Sửa nhánh context khớp một phần làm DeepSeek từ chối

Lần kiểm tra lúc 18:41 cho thấy câu “Cơ điện tử và tự động hóa khác nhau như thế nào?” vẫn trả về thông báo thiếu dữ liệu. Nguyên nhân cụ thể:

1. Hybrid Retrieval tìm thấy bốn tài liệu có từ khóa Cơ điện tử/Tự động hóa, với `top_score=0.266`.
2. Các tài liệu này chỉ là context khớp một phần, không chứa nội dung so sánh.
3. Do context không rỗng, DeepSeek trước đây nhận prompt zero-hallucination dành cho dữ liệu IUH và bị bắt buộc từ chối khi context không đủ.

Đã sửa luồng quyết định như sau:

- Câu hỏi dữ liệu riêng IUH vẫn bắt buộc bám SQLite/RAG và grounding như cũ.
- Câu chuyên môn tổng quát đã qua Scope Guard và được router chọn DeepSeek sẽ dùng prompt chuyên gia, kể cả khi retrieval có context khớp một phần.
- Nhánh tổng hợp chuyên môn **không gửi context nội bộ ra DeepSeek**; log ghi rõ `internal_context_sent=false`.
- Prompt DeepSeek yêu cầu không dùng Markdown/danh sách để TTS đọc tự nhiên.

Kiểm thử hồi quy bằng Python 3.12 trong venv dự án:

- **26/26 test PASS**: router, Scope Guard, hội thoại nhiều lượt, SQLite direct answer, hybrid retrieval và grounding.
- Test mới xác nhận khi có context khớp một phần, DeepSeek nhận `MECHANICAL_EXPERT_PROMPT` và không nhận chuỗi context nội bộ.
- Test lỗi mạng DeepSeek xác nhận hệ thống fallback về Qwen local chuyên môn.

Kiểm thử end-to-end thật qua `AdmissionAssistant` và DeepSeek API bằng đúng câu hỏi trên:

```text
[Retrieval] intent=semantic; accepted=True; sources=4; top_score=0.266
[Knowledge Route] mode=domain_synthesis; internal_context_sent=false
[LLM Router] provider=deepseek; reason=Câu hỏi cần phân tích hoặc tổng hợp.
[Grounding] provider=deepseek; passed=True; approved_domain_knowledge
```

Kết quả: provider thực tế là `deepseek`; câu trả lời phân biệt đúng Cơ điện tử là lĩnh vực tích hợp cơ khí, điện tử, điều khiển và lập trình, còn Tự động hóa tập trung điều khiển/vận hành quy trình. Không còn trả về câu thông báo thiếu nguồn.

### 7.4. Kiểm tra Pi qua SSH sau bản sửa

Đã SSH thành công tới `pi5@192.168.60.121` và chỉ chạy lệnh đọc trạng thái:

| Hạng mục | Kết quả lúc kiểm tra |
| --- | --- |
| Host | `pi5` |
| Uptime | 1 giờ 36 phút |
| Mosquitto | `active` |
| Cổng | SSH `22` và MQTT `1883` đang listen trên IPv4/IPv6 |
| Nhiệt độ | 53,8°C |
| Audio Service | Không thấy tiến trình `main.py` |
| Vision Service | Không thấy tiến trình `emotion_detection.py` |

Vì hai module Audio/Vision không còn online tại thời điểm SSH, không thể chạy lại câu hỏi qua micro và loa robot. Tuân thủ yêu cầu giữ nguyên cách vận hành, không tự khởi động, restart hoặc kill module nào trên Pi.
