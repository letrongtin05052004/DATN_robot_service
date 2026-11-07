# KẾ HOẠCH PHÁT TRIỂN ROBOT ADAM VERSION 2

## 1. Mục đích tài liệu

Tài liệu này tổng hợp định hướng phát triển Robot ADAM Version 2 dựa trên kiến trúc hiện tại và các nội dung đã thảo luận. Đây là tài liệu định hướng, chưa bao gồm việc sửa đổi hay triển khai mã nguồn.

Mục tiêu chính của ADAM Version 2:

- Duy trì khả năng vận hành cục bộ ngay cả khi không có Internet.
- Nâng cao chất lượng trả lời bằng cách cải tiến pipeline SQLite và RAG.
- Cho phép lựa chọn linh hoạt giữa mô hình AI local và API.
- Tăng độ tự nhiên của khuôn mặt, biểu cảm và chuyển động mắt trên tablet.
- Kết hợp CNN FER hiện có với MediaPipe để theo dõi khuôn mặt và nhận diện cảm xúc ổn định hơn.
- Mở rộng kiến thức có chọn lọc cho ba ngành đào tạo của Khoa Công nghệ Cơ khí.
- Tự động cập nhật thông tin từ website chính thức của Khoa Công nghệ Cơ khí IUH.
- Từ chối các câu hỏi và nguồn thông tin nằm ngoài phạm vi được cho phép.

---

## 2. Kiến trúc hiện tại

Hệ thống hiện được chia thành bốn phân hệ:

### 2.1. AI ADAM

- Chạy trên laptop.
- Sử dụng Ollama và LangChain.
- Model được cấu hình trong mã hiện tại là `qwen2.5:3b`.
- Sử dụng SQLite làm cơ sở dữ liệu nguồn.
- Sử dụng ChromaDB làm cơ sở dữ liệu vector.
- Nhận dữ liệu camera và âm thanh từ Raspberry Pi 5 qua MQTT.
- Gửi biểu cảm, trạng thái nói và phụ đề tới tablet qua WebSocket.

### 2.2. Computer_vision_1

- Chạy trên Raspberry Pi 5.
- Nhận hình ảnh từ camera CSI hoặc USB.
- Phát hiện khuôn mặt và phân loại cảm xúc.
- Tính tọa độ chuẩn hóa `face_x`, `face_y`.
- Gửi dữ liệu khuôn mặt và cảm xúc qua MQTT.

### 2.3. Audio_service

- Chạy trên Raspberry Pi 5.
- Thu âm từ micro I2S.
- Phát âm thanh TTS qua loa I2S.
- Trao đổi dữ liệu âm thanh với laptop qua MQTT.

### 2.4. Adam_face_tablet

- Ứng dụng Flutter chạy trên tablet Android.
- Hiển thị khuôn mặt và các biểu cảm của ADAM.
- Nhận trạng thái qua WebSocket.
- Hiện đã hỗ trợ biểu cảm, chớp mắt, khẩu hình nói và phụ đề.
- Chưa nhận tọa độ khuôn mặt để điều khiển mắt nhìn theo người dùng.

---

## 3. Kiến trúc mục tiêu của ADAM Version 2

```text
Camera và micro trên Raspberry Pi 5
              |
              v
  MediaPipe + CNN FER + Audio Service
              |
              v
            MQTT
              |
              v
       ADAM Orchestrator trên laptop
       |          |             |
       |          |             +--> Scope Guard và Output Guard
       |          |
       |          +--> SQLite + Hybrid RAG + Web Knowledge
       |
       +--> Local LLM / API LLM
              |
              v
       WebSocket + MQTT Output
          |              |
          v              v
       Tablet          Loa Pi 5
```

ADAM Orchestrator sẽ chịu trách nhiệm:

- Quản lý trạng thái hội thoại.
- Phân loại phạm vi câu hỏi.
- Chọn nguồn dữ liệu phù hợp.
- Chọn local LLM hoặc API LLM.
- Điều phối cảm xúc và hành vi khuôn mặt.
- Kiểm tra câu trả lời trước khi gửi tới tablet và TTS.

---

## 4. Kế hoạch lựa chọn mô hình AI

### 4.1. Hiện trạng

Model hiện tại trong mã nguồn là `qwen2.5:3b`, không phải Qwen 3:4B. ADAM đang gọi model local qua Ollama.

### 4.2. Các phương án sử dụng DeepSeek

#### Phương án A: DeepSeek local qua Ollama

Ưu điểm:

- Dữ liệu không phải gửi ra bên ngoài.
- ADAM vẫn hoạt động khi mất Internet.
- Không phát sinh chi phí theo token.
- Có thể giữ gần như nguyên kiến trúc hiện tại.

Nhược điểm:

- Phụ thuộc cấu hình RAM, GPU và VRAM của laptop.
- Model reasoning có thể phản hồi chậm hơn.
- DeepSeek-R1 có thể sinh phần suy luận dài, không phù hợp trực tiếp với robot cần trả lời ngắn.

Model có thể thử nghiệm:

- `deepseek-r1:1.5b` cho máy cấu hình thấp.
- `deepseek-r1:7b` hoặc `deepseek-r1:8b` cho máy có đủ RAM hoặc GPU.
- Không nên chọn model 14B trở lên trước khi đo tài nguyên và tốc độ thực tế.

#### Phương án B: DeepSeek API

Ưu điểm:

- Chất lượng suy luận tốt hơn model local nhỏ.
- Không cần GPU mạnh trên laptop.
- Dễ thay đổi hoặc nâng cấp model.

Nhược điểm:

- Phụ thuộc Internet và tình trạng dịch vụ.
- Có chi phí vận hành.
- Có độ trễ mạng.
- Cần xem xét dữ liệu được gửi ra ngoài.

#### Phương án C: Kiến trúc hybrid được khuyến nghị

- Local LLM là đường xử lý chính.
- API LLM chỉ được dùng cho câu hỏi chuyên môn phức tạp hoặc tổng hợp xu hướng mới.
- Khi mất Internet, ADAM vẫn sử dụng local LLM và kho dữ liệu đã được đồng bộ.
- Dữ liệu hành chính hoặc thông tin cá nhân không được gửi đến API nếu không cần thiết.

### 4.3. Lớp LLM Provider

ADAM Version 2 nên có một lớp trừu tượng để lựa chọn model bằng cấu hình:

```text
LLMProvider
├── OllamaQwenProvider
├── OllamaDeepSeekProvider
└── DeepSeekAPIProvider
```

Việc lựa chọn model không nên gắn cứng vào pipeline RAG hoặc logic hội thoại.

### 4.4. Cách đánh giá model

Chuẩn bị bộ kiểm thử khoảng 100 đến 300 câu hỏi tiếng Việt, gồm:

- Câu hỏi về phòng ban.
- Câu hỏi về giảng viên.
- Câu hỏi về ba ngành đào tạo.
- Câu hỏi chuyên môn ở nhiều mức độ.
- Câu hỏi mơ hồ hoặc sai chính tả từ nhận dạng giọng nói.
- Câu hỏi ngoài phạm vi.
- Câu hỏi yêu cầu dữ liệu mới nhất.

Chỉ số cần đo:

- Độ chính xác theo nguồn.
- Khả năng trả lời tiếng Việt tự nhiên.
- Tỷ lệ từ chối đúng câu hỏi ngoài phạm vi.
- Tỷ lệ bịa thông tin.
- Time to First Token.
- Tổng thời gian hoàn thành câu trả lời.
- Mức sử dụng RAM, CPU, GPU và VRAM.

---

## 5. Kết hợp CNN FER với MediaPipe

### 5.1. Nguyên tắc

CNN FER hiện có vẫn được giữ làm model chính để phân loại cảm xúc. MediaPipe được dùng để nâng cao chất lượng phát hiện, theo dõi và chuẩn hóa khuôn mặt.

```text
Camera
  |
  v
MediaPipe Face Detection / Face Landmarker
  |
  +--> Tọa độ khuôn mặt và head pose
  |
  +--> Landmark để căn chỉnh khuôn mặt
  |
  v
Cắt, xoay và chuẩn hóa ảnh khuôn mặt
  |
  v
CNN FER
  |
  v
Bộ lọc cảm xúc theo thời gian
  |
  v
MQTT
```

### 5.2. Nhiệm vụ của MediaPipe

- Phát hiện khuôn mặt.
- Theo dõi khuôn mặt liên tục.
- Cung cấp landmark để căn chỉnh khuôn mặt bị nghiêng.
- Tính `face_x`, `face_y` cho chuyển động mắt.
- Ước lượng hướng đầu nếu cần.
- Cung cấp blendshape làm tín hiệu phụ cho FER.

### 5.3. Nhiệm vụ của CNN FER

- Phân loại các cảm xúc như `happy`, `sad`, `angry`, `surprise`, `neutral` và các nhãn khác nếu model hỗ trợ.
- Trả về toàn bộ phân phối xác suất thay vì chỉ nhãn cao nhất.
- Giữ đúng quy trình tiền xử lý đã sử dụng khi huấn luyện: kích thước ảnh, RGB hoặc grayscale và cách chuẩn hóa pixel.

### 5.4. Tối ưu hiệu năng trên Raspberry Pi 5

- MediaPipe tracking có thể chạy với tần suất camera cao hơn.
- CNN FER chỉ cần chạy khoảng 5 đến 10 lần mỗi giây.
- Các frame nằm giữa giữ kết quả gần nhất đã được làm mượt.
- Chỉ xử lý vùng khuôn mặt thay vì toàn bộ frame.
- Có thể chuyển model CNN sang TensorFlow Lite hoặc ONNX nếu cần tối ưu thêm.

### 5.5. Làm mượt cảm xúc

Không đổi cảm xúc robot theo từng frame. Sử dụng một trong các phương pháp:

- Exponential Moving Average.
- Trung bình cửa sổ trượt.
- Majority voting trong nhiều frame.
- State machine có ngưỡng confidence và thời gian giữ trạng thái.

Quy tắc khởi đầu đề xuất:

- Chỉ nhận cảm xúc mới khi confidence vượt ngưỡng.
- Cảm xúc mới phải ổn định trong 3 đến 5 lần suy luận.
- Nếu confidence thấp, giữ trạng thái trước đó hoặc chuyển về `neutral`.
- Không để một frame sai làm thay đổi ngay khuôn mặt robot.

### 5.6. Fusion CNN và MediaPipe blendshape

Giai đoạn đầu:

- MediaPipe chỉ chịu trách nhiệm detect, track và align.
- CNN FER quyết định cảm xúc cuối cùng.

Giai đoạn sau có thể thử nghiệm:

```text
final_score = 0.8 * CNN_probability + 0.2 * MediaPipe_rule_score
```

Tỷ lệ trên chỉ là điểm khởi đầu và phải được hiệu chỉnh bằng dữ liệu thực tế. Blendshape mô tả chuyển động cơ mặt, không được xem là bằng chứng tuyệt đối về trạng thái tâm lý.

---

## 6. Kế hoạch eye-follow và tăng độ tự nhiên của khuôn mặt

### 6.1. Hiện trạng

Raspberry Pi đã tính `face_x`, `face_y`, và laptop đã nhận được các giá trị này. Tuy nhiên WebSocket chưa gửi tọa độ đó đến tablet, trong khi Flutter Face Engine chưa có trạng thái gaze.

### 6.2. Luồng eye-follow mục tiêu

```text
MediaPipe trên Pi 5
  → chọn khuôn mặt mục tiêu
  → tính face_x, face_y
  → làm mượt tọa độ
  → MQTT
  → Laptop
  → WebSocket gaze event
  → Tablet Face Engine
  → EyePainter dịch chuyển vùng nhìn
```

Định dạng sự kiện dự kiến:

```json
{
  "type": "gaze",
  "x": 0.35,
  "y": -0.12,
  "confidence": 0.91,
  "face_detected": true
}
```

### 6.3. Chọn người cần nhìn theo

Nếu có nhiều khuôn mặt, ưu tiên theo thứ tự:

1. Người đang nói nếu xác định được hướng âm thanh.
2. Khuôn mặt có kích thước lớn nhất.
3. Khuôn mặt gần trung tâm camera nhất.
4. Giữ người đang được theo dõi để tránh chuyển mục tiêu liên tục.

### 6.4. Làm mượt chuyển động mắt

- Sử dụng EMA hoặc Kalman Filter.
- Có dead-zone quanh trung tâm.
- Giới hạn tọa độ mắt trong phạm vi an toàn.
- Chỉ gửi 10 đến 15 cập nhật mỗi giây.
- Khi mất mặt, giữ vị trí cuối trong thời gian ngắn rồi quay từ từ về giữa.
- Khi không có người, tạo chuyển động chớp mắt hoặc đảo mắt nhẹ theo lịch ngẫu nhiên.

### 6.5. Phân biệt ba loại trạng thái

- Cảm xúc người dùng: nhận từ CNN FER.
- Trạng thái hội thoại của robot: listening, thinking, speaking, idle.
- Biểu cảm robot: normal, happy, concerned, thinking, curious và các biểu cảm khác.

Robot không nên sao chép trực tiếp mọi cảm xúc của người dùng. Ví dụ, khi người dùng buồn, ADAM nên thể hiện quan tâm và nói nhẹ nhàng thay vì chỉ hiển thị khuôn mặt buồn.

### 6.6. Mở rộng phần cứng trong tương lai

- Eye-follow trên tablet chỉ cần tọa độ khuôn mặt.
- Theo dõi hướng nhìn thật của mắt người dùng cần thêm iris landmark.
- Nếu muốn đầu robot quay theo người, phải bổ sung cơ cấu pan-tilt, servo controller, giới hạn góc và cơ chế an toàn riêng.

---

## 7. Cải tiến SQLite và RAG

### 7.1. Những hạn chế hiện tại

- SQLite đã chứa dữ liệu phòng ban, nhân sự và ngành đào tạo.
- Pipeline chính ưu tiên luật từ khóa và truy vấn thủ công.
- Chroma retriever đã được xây dựng nhưng chưa tham gia đầy đủ vào mọi câu hỏi.
- Tool calling đã được khai báo nhưng chưa phải đường xử lý chính của chain trả lời.
- Tìm kiếm semantic hiện còn phụ thuộc vào danh sách từ khóa giới hạn.
- Chưa có score threshold và chưa trả về nguồn rõ ràng.

### 7.2. Phân loại kiểu dữ liệu

#### Dữ liệu có cấu trúc

Ví dụ:

- Phòng ở đâu?
- Trưởng khoa là ai?
- Email của giảng viên là gì?
- Ngành có mã gì?
- Thời gian đào tạo bao lâu?

Nhóm này phải ưu tiên SQL hoặc tool có tham số để bảo đảm chính xác.

#### Dữ liệu ngữ nghĩa

Ví dụ:

- Ngành Cơ điện tử học gì?
- Ngành nào phù hợp với robot?
- Học Chế tạo máy có thể làm công việc gì?
- Phòng nào phù hợp để thực hành CNC?

Nhóm này sử dụng hybrid retrieval.

### 7.3. Pipeline RAG mục tiêu

```text
Câu hỏi người dùng
  |
  v
Chuẩn hóa tiếng Việt và sửa lỗi ASR
  |
  v
Scope classification + intent classification
  |
  +--> Structured query: SQLite Tool
  |
  +--> Semantic query: FTS5/BM25 + Vector Search
  |
  v
Reranking và relevance threshold
  |
  v
Context có nguồn và metadata
  |
  v
LLM diễn đạt câu trả lời
  |
  v
Grounding check và Output Guard
```

### 7.4. Hybrid retrieval

Kết hợp:

- SQLite query cho trường dữ liệu chính xác.
- SQLite FTS5 hoặc BM25 cho tìm kiếm từ khóa.
- Vector search cho câu hỏi diễn đạt tự nhiên.
- Metadata filtering theo ngành và loại dữ liệu.
- Reranker để sắp xếp kết quả cuối cùng.
- Relevance threshold để từ chối khi không có bằng chứng phù hợp.

### 7.5. Nguyên tắc chunk dữ liệu

- Mỗi phòng là một document riêng.
- Mỗi giảng viên là một document riêng.
- Mỗi ngành là một document riêng.
- Mỗi bài viết hoặc thông báo là một document riêng.
- Không ghép các thực thể không liên quan vào cùng một chunk.
- Các đoạn dài được chia theo tiêu đề và ý nghĩa, không chỉ theo số ký tự.

### 7.6. Metadata bắt buộc

```text
source_type
source_url
entity_type
entity_id
major
topic
published_at
updated_at
fetched_at
content_hash
review_status
is_verified
```

### 7.7. Trích dẫn nguồn

Câu trả lời cần phân biệt rõ:

- Dữ liệu chính thức từ SQLite.
- Dữ liệu từ website Khoa hoặc IUH.
- Kiến thức kỹ thuật từ tài liệu bên ngoài đã được duyệt.
- Suy luận hoặc tổng hợp dựa trên nhiều nguồn.

Nếu không có nguồn đủ tin cậy, ADAM phải nói rằng chưa có dữ liệu thay vì tự suy đoán.

---

## 8. Phạm vi kiến thức mở rộng

ADAM Version 2 được phép tiếp thu kiến thức thuộc ba ngành đại học của Khoa Công nghệ Cơ khí:

1. Công nghệ Kỹ thuật Cơ điện tử.
2. Công nghệ Kỹ thuật Cơ khí.
3. Công nghệ Chế tạo máy.

### 8.1. Taxonomy ngành Cơ điện tử

- Cơ khí và thiết kế máy.
- Điện và điện tử.
- Cảm biến và cơ cấu chấp hành.
- Vi điều khiển và hệ thống nhúng.
- PLC và điều khiển công nghiệp.
- Điều khiển và tự động hóa.
- Robot công nghiệp và robot dịch vụ.
- Thị giác máy tính.
- IoT công nghiệp.
- Digital Twin và nhà máy thông minh.
- CAD/CAM/CAE.
- Kỹ năng và cơ hội nghề nghiệp.

### 8.2. Taxonomy ngành Công nghệ Kỹ thuật Cơ khí

- Cơ học kỹ thuật.
- Sức bền vật liệu.
- Nguyên lý máy và chi tiết máy.
- Thiết kế cơ khí.
- Vật liệu kỹ thuật.
- Nhiệt kỹ thuật.
- Thủy lực và khí nén.
- Mô phỏng CAE.
- Bảo trì và vận hành máy.
- Quản lý kỹ thuật.
- Kỹ năng và cơ hội nghề nghiệp.

### 8.3. Taxonomy ngành Công nghệ Chế tạo máy

- Công nghệ gia công.
- Tiện, phay và mài.
- CNC 3 trục, 4 trục và 5 trục.
- CAD/CAM.
- Dung sai và đo lường.
- Khuôn mẫu.
- Thiết kế đồ gá.
- EDM và các phương pháp gia công đặc biệt.
- In 3D và sản xuất bồi đắp.
- Tự động hóa sản xuất.
- Lean Manufacturing và kiểm soát chất lượng.
- Kỹ năng và cơ hội nghề nghiệp.

---

## 9. Cơ chế học có chọn lọc từ Internet

### 9.1. Nguyên tắc

ADAM không được tự do truy cập toàn bộ Internet và tự ghi nhớ nội dung. Mọi kiến thức mới phải đi qua pipeline kiểm soát.

```text
Nguồn được cho phép
  |
  v
Crawler hoặc công cụ nhập tài liệu
  |
  v
Kiểm tra domain và bảo mật
  |
  v
Phân loại ngành và chủ đề
  |
  v
Đánh giá độ tin cậy, trùng lặp, xung đột
  |
  v
PENDING_REVIEW
  |
  v
Người quản trị duyệt hoặc từ chối
  |
  v
APPROVED documents
  |
  v
Vector index và RAG
```

### 9.2. Trạng thái tài liệu

- `PENDING_REVIEW`: chờ người quản trị duyệt.
- `APPROVED`: được phép sử dụng khi trả lời.
- `REJECTED`: ngoài phạm vi hoặc không đáng tin.
- `EXPIRED`: đã cũ và cần xác minh lại.
- `CONFLICTED`: mâu thuẫn với nguồn khác hoặc nguồn chính thức.

Chỉ tài liệu `APPROVED` được đưa vào index phục vụ RAG.

### 9.3. Đánh giá tài liệu

Mỗi tài liệu cần được đánh giá theo:

- Uy tín của tổ chức phát hành.
- Mức độ liên quan đến ba ngành.
- Ngày xuất bản và tính cập nhật.
- Tác giả và khả năng kiểm chứng.
- Mức độ kỹ thuật.
- Mức quảng cáo hoặc nội dung tiếp thị.
- Khả năng mâu thuẫn với nguồn chính thức.

### 9.4. Hai chế độ tiếp thu kiến thức

#### ADAM tự đề xuất

- Theo lịch, hệ thống kiểm tra các nguồn đã duyệt.
- Phát hiện bài viết hoặc tài liệu mới.
- Tóm tắt, phân loại và đưa vào danh sách chờ.
- Người quản trị duyệt trước khi index.

#### Người quản trị dạy ADAM

Người quản trị có thể cung cấp:

- URL.
- File PDF.
- Giáo trình.
- Slide.
- Ghi chú học tập.
- Tài liệu doanh nghiệp.

Hệ thống phân loại, chia chunk, phát hiện nội dung ngoài phạm vi và tạo bản xem trước để duyệt.

### 9.5. RAG thay cho fine-tuning kiến thức

RAG được dùng để cập nhật:

- Kiến thức chuyên ngành.
- Công nghệ mới.
- Xu hướng nghề nghiệp.
- Phần mềm và thiết bị mới.
- Thông báo mới của khoa.

Fine-tuning chỉ nên được cân nhắc để dạy:

- Phong cách giao tiếp.
- Cách xưng hô.
- Định dạng câu trả lời.
- Cách từ chối.
- Cách giải thích phù hợp với sinh viên và tân sinh viên.

---

## 10. Danh sách nguồn được phép

### 10.1. Nguồn chính thức ưu tiên cao nhất

- Website Khoa Công nghệ Cơ khí IUH: `fme.iuh.edu.vn`.
- Website Trường Đại học Công nghiệp Thành phố Hồ Chí Minh: `iuh.edu.vn`.
- Các trang chính thức khác của IUH được phê duyệt.
- Bộ Giáo dục và Đào tạo.
- Cơ quan nhà nước về giáo dục, lao động và việc làm.

### 10.2. Tài liệu kỹ thuật gốc có thể phê duyệt

- Siemens.
- Mitsubishi Electric.
- Rockwell Automation.
- Omron.
- FANUC.
- ABB.
- KUKA.
- ROS và ROS 2.
- Arduino.
- Raspberry Pi.
- STMicroelectronics.
- MATLAB và Simulink.
- Autodesk.
- SolidWorks.
- PTC.
- Các tiêu chuẩn hoặc tổ chức kỹ thuật phù hợp.

Danh sách cụ thể phải được lưu dưới dạng allowlist và có thể thay đổi qua giao diện quản trị.

### 10.3. Nguồn không tự động tiếp thu

- Mạng xã hội.
- Diễn đàn không kiểm chứng.
- Blog không rõ tác giả.
- Nội dung SEO hoặc quảng cáo.
- Nội dung do AI tạo mà không có nguồn.
- Website hoặc file không rõ tổ chức phát hành.
- Link rút gọn hoặc redirect sang domain chưa được duyệt.

---

## 11. Cập nhật website chính thức của Khoa Cơ khí

### 11.1. Phương án đề xuất

Không để LLM trực tiếp truy cập website mỗi khi có câu hỏi. Sử dụng crawler có kiểm soát để đồng bộ dữ liệu trước.

```text
fme.iuh.edu.vn
  |
  v
Sitemap / RSS / Danh mục được cho phép
  |
  v
Thu thập và làm sạch nội dung
  |
  v
Lưu URL, ngày đăng, ngày thu thập và hash
  |
  v
Kiểm duyệt hoặc tự động duyệt theo luật
  |
  v
Index vào faculty_web knowledge base
```

### 11.2. Nội dung cần ưu tiên

- Thông báo của khoa.
- Tuyển sinh.
- Chương trình đào tạo.
- Lịch học và lịch thi khi được công khai.
- Hội thảo và hoạt động học thuật.
- Học bổng.
- Tuyển dụng và thực tập.
- Thành tựu nghiên cứu.
- Thông tin phòng thí nghiệm và xưởng thực hành.

### 11.3. Phát hiện thay đổi

- Ưu tiên Sitemap hoặc RSS nếu có.
- Kiểm tra `ETag` và `Last-Modified` nếu server hỗ trợ.
- Dùng hash nội dung để tránh index lại dữ liệu không thay đổi.
- Lưu phiên bản cũ của nội dung quan trọng.
- Đánh dấu thông báo hết hạn.

### 11.4. An toàn crawler

- Chỉ truy cập domain được allowlist.
- Kiểm tra lại domain sau redirect.
- Không truy cập địa chỉ IP nội bộ hoặc localhost.
- Không thu thập trang đăng nhập hoặc dữ liệu cá nhân.
- Giới hạn kích thước file và thời gian tải.
- Chỉ cho phép loại file đã quy định.
- Tôn trọng tốc độ truy cập và quy định của website.

### 11.5. Hiển thị thông tin cập nhật

Khi trả lời nội dung mới, ADAM cần nói rõ nguồn và thời điểm, ví dụ:

> Theo thông báo của Khoa Công nghệ Cơ khí ngày ..., dữ liệu được ADAM cập nhật lúc ...

Các nội dung quan trọng như học phí, lịch thi, tuyển sinh và hạn nộp hồ sơ phải kèm link chính thức để người dùng xác nhận.

---

## 12. Cơ chế giới hạn phạm vi và “Say No”

System prompt không đủ để bảo đảm phạm vi. ADAM Version 2 cần ít nhất ba lớp kiểm soát.

### 12.1. Input Scope Guard

Phân loại câu hỏi trước khi truy xuất dữ liệu:

- Thông tin Khoa Công nghệ Cơ khí IUH.
- Tuyển sinh và hỗ trợ tân sinh viên.
- Kiến thức Cơ điện tử.
- Kiến thức Cơ khí.
- Kiến thức Chế tạo máy.
- Cơ hội nghề nghiệp thuộc ba ngành.
- Xu hướng công nghệ thuộc ba ngành.
- Ngoài phạm vi.

### 12.2. Retrieval Guard

- Chỉ truy vấn nguồn thuộc allowlist.
- Chỉ sử dụng chunk đã được duyệt.
- Lọc theo ngành và taxonomy.
- Không cho LLM tự mở URL tùy ý.
- Không theo link sang lĩnh vực khác.

### 12.3. Output Guard

Trước khi gửi kết quả tới tablet và TTS, kiểm tra:

- Câu trả lời có còn nằm trong phạm vi không.
- Các khẳng định cập nhật có nguồn không.
- Có URL ngoài allowlist không.
- Có nội dung bịa đặt hoặc không được context hỗ trợ không.
- Có lộ dữ liệu cá nhân không.

### 12.4. Nội dung được phép

Ví dụ:

- PLC hoạt động như thế nào?
- Kỹ sư Cơ điện tử cần học phần mềm gì?
- CNC 5 trục khác CNC 3 trục như thế nào?
- Công nghệ Chế tạo máy có thể làm công việc gì?
- Digital Twin được dùng trong nhà máy ra sao?

### 12.5. Nội dung phải từ chối

- Chính trị.
- Tin người nổi tiếng.
- Bóng đá và giải trí.
- Tài chính, chứng khoán và tiền số.
- Y tế.
- Luật.
- Các chủ đề xã hội không liên quan đến mục tiêu hỗ trợ sinh viên Khoa Cơ khí.
- Yêu cầu tìm kiếm Internet tổng quát ngoài ba ngành.

Mẫu câu từ chối:

> Dạ, nội dung này nằm ngoài phạm vi hỗ trợ của Adam. Em chỉ hỗ trợ kiến thức, học tập, công nghệ và nghề nghiệp thuộc Cơ điện tử, Cơ khí và Chế tạo máy ạ.

Nếu câu hỏi đúng phạm vi nhưng không có nguồn đủ tin cậy:

> Dạ, em chưa có nguồn chuyên ngành đủ tin cậy để trả lời nội dung này. Em sẽ không tự suy đoán ạ.

---

## 13. Thiết kế dữ liệu đề xuất

Không trộn trực tiếp toàn bộ nội dung Internet vào các bảng hiện có.

```text
SQLite
├── Dữ liệu chính thức hiện có
│   ├── phong_ban
│   ├── nhan_su
│   └── nganh_dao_tao
│
├── Quản lý phạm vi
│   ├── knowledge_domains
│   ├── knowledge_topics
│   ├── approved_sources
│   └── blocked_topics
│
├── Quản lý thu thập
│   ├── crawl_jobs
│   ├── web_documents
│   └── source_versions
│
└── Quản lý tri thức
    ├── knowledge_chunks
    ├── document_reviews
    └── retrieval_audit

Vector Database
└── Chỉ index knowledge_chunks có trạng thái APPROVED
```

Mỗi tài liệu cần lưu:

- Ngành liên quan.
- Chủ đề.
- Mức độ: nhập môn, trung cấp hoặc nâng cao.
- URL nguồn.
- Tác giả hoặc tổ chức.
- Ngày xuất bản.
- Ngày thu thập.
- Ngày kiểm duyệt.
- Người kiểm duyệt.
- Trạng thái.
- Phiên bản.
- Content hash.
- Điểm tin cậy.

---

## 14. Giao diện quản trị tri thức

ADAM Version 2 nên có giao diện quản trị tối thiểu để:

- Xem tài liệu mới đang chờ duyệt.
- Xem nguồn và nội dung gốc.
- Xem bản tóm tắt do AI đề xuất.
- Chọn ngành và chủ đề.
- Duyệt, từ chối hoặc yêu cầu sửa.
- Đánh dấu tài liệu hết hạn.
- Xử lý tài liệu mâu thuẫn.
- Quản lý allowlist domain.
- Nhập URL hoặc tải lên tài liệu.
- Re-index tài liệu đã duyệt.
- Xem lịch sử ADAM đã dùng nguồn nào để trả lời.

---

## 15. Logging, đánh giá và khả năng kiểm chứng

Mỗi lượt trả lời nên ghi lại:

- Câu hỏi đã chuẩn hóa.
- Kết quả scope classification.
- Intent đã chọn.
- Local LLM hoặc API LLM được sử dụng.
- Các document đã retrieve.
- Relevance score.
- Nguồn được đưa vào prompt.
- Câu trả lời cuối cùng.
- Kết quả Output Guard.
- Thời gian xử lý từng bước.
- Phản hồi của người dùng nếu có.

Không nên ghi âm hoặc lưu dữ liệu cá nhân dài hạn nếu chưa có chính sách đồng ý và bảo vệ dữ liệu phù hợp.

---

## 16. Lộ trình triển khai đề xuất

### Giai đoạn 1: Chuẩn hóa và đo hiện trạng

- Xác nhận cấu hình phần cứng laptop và Raspberry Pi 5.
- Xây dựng bộ câu hỏi kiểm thử chuẩn.
- Đo chất lượng và tốc độ của pipeline hiện tại.
- Đồng bộ tài liệu kiến trúc với mã nguồn thực tế.
- Xác định taxonomy chính thức cho ba ngành.

Kết quả mong đợi:

- Có baseline để so sánh mọi thay đổi sau này.

### Giai đoạn 2: Cải tiến SQLite và RAG

- Tách structured query và semantic query.
- Hoàn thiện tool calling.
- Xây dựng Session Manager và bộ nhớ hội thoại ngắn hạn.
- Lưu thực thể, chủ đề và intent trong từng phiên.
- Bổ sung Context Resolver để hiểu câu hỏi tiếp nối.
- Kết nối việc làm sạch bộ nhớ với vòng đời `conversation_active` và trạng thái `idle`.
- Bổ sung FTS5/BM25.
- Kết nối vector retriever vào pipeline chính.
- Thêm metadata, reranking và relevance threshold.
- Trả lời có nguồn.

Kết quả mong đợi:

- Câu trả lời từ database chính xác và ổn định hơn.

### Giai đoạn 3: MediaPipe, CNN FER và eye-follow

- Thay hoặc bổ sung phần detect/track bằng MediaPipe.
- Căn chỉnh khuôn mặt trước CNN FER.
- Làm mượt cảm xúc.
- Chọn khuôn mặt mục tiêu.
- Gửi gaze event tới tablet.
- Thêm gaze state vào Flutter Face Engine.

Kết quả mong đợi:

- Mắt nhìn theo người dùng mượt hơn.
- Biểu cảm ít nhảy và đáng tin cậy hơn.

### Giai đoạn 4: Scope Guard và Knowledge Governance

- Xây taxonomy ba ngành.
- Xây Input Scope Guard.
- Xây Retrieval Guard.
- Xây Output Guard.
- Tạo danh sách nguồn được phép và chủ đề bị chặn.

Kết quả mong đợi:

- ADAM trả lời đúng phạm vi và từ chối ổn định câu hỏi ngoài luồng.

### Giai đoạn 5: Website Khoa và kho tri thức kiểm duyệt

- Tạo crawler cho `fme.iuh.edu.vn` và các trang IUH được duyệt.
- Thêm versioning và phát hiện thay đổi.
- Tạo trạng thái tài liệu chờ duyệt.
- Tạo giao diện quản trị cơ bản.
- Index nội dung đã duyệt vào RAG.

Kết quả mong đợi:

- ADAM cập nhật được thông tin mới của khoa và luôn cung cấp nguồn.

### Giai đoạn 6: Mở rộng kiến thức chuyên ngành

- Thêm các nguồn kỹ thuật chính thức theo allowlist.
- Bổ sung chế độ người quản trị gửi URL hoặc tài liệu.
- Phân loại mức độ kiến thức.
- Bổ sung kiến thức nghề nghiệp và xu hướng công nghệ.

Kết quả mong đợi:

- ADAM có thể tiếp thu có chọn lọc giống một sinh viên tự học, nhưng chỉ trong ba ngành được phép.

### Giai đoạn 7: Model routing và hybrid LLM

- Benchmark Qwen và DeepSeek local.
- Thử nghiệm DeepSeek API.
- Xây lớp LLM Provider.
- Định nghĩa quy tắc khi nào dùng local và khi nào dùng API.
- Thêm fallback khi mạng hoặc API lỗi.

Kết quả mong đợi:

- Cân bằng được chất lượng, tốc độ, chi phí và khả năng hoạt động offline.

---

## 17. Tiêu chí hoàn thành ADAM Version 2

ADAM Version 2 được xem là đạt mục tiêu khi:

- Trả lời chính xác câu hỏi có cấu trúc từ SQLite.
- Tìm được câu hỏi diễn đạt tự nhiên bằng hybrid RAG.
- Hiểu được câu hỏi tiếp nối như “người đó”, “phòng đó”, “ngành này” trong cùng một phiên.
- Truy vấn lại SQLite/RAG sau khi phân giải câu hỏi, không trả lời chỉ dựa trên trí nhớ của LLM.
- Xóa hoàn toàn bộ nhớ ngắn hạn khi phiên kết thúc và không truyền dữ liệu sang người dùng tiếp theo.
- Hiển thị hoặc lưu được nguồn cho các thông tin cập nhật.
- Từ chối đúng các câu hỏi ngoài phạm vi.
- Không dùng tài liệu chưa được phê duyệt.
- Vẫn trả lời được dữ liệu nội bộ khi mất Internet.
- Mắt trên tablet nhìn theo khuôn mặt mượt và không rung mạnh.
- Cảm xúc không thay đổi chỉ vì một frame dự đoán sai.
- CNN FER và MediaPipe vận hành trong giới hạn hiệu năng của Pi 5.
- Website Khoa được cập nhật theo lịch và có lịch sử phiên bản.
- Người quản trị có thể duyệt hoặc từ chối kiến thức mới.
- Có bộ kiểm thử và log đủ để xác định vì sao ADAM tạo ra câu trả lời.

---

## 18. Bộ nhớ hội thoại ngắn hạn theo phiên

### 18.1. Mục tiêu

Trong một phiên trò chuyện, ADAM phải hiểu được các câu hỏi tiếp nối và các từ tham chiếu như:

- Người đó.
- Thầy hoặc cô đó.
- Phòng đó.
- Bộ môn đó.
- Ngành này.
- Ở đâu.
- Còn người kia thì sao.

Khi phiên kết thúc và robot quay lại chế độ chờ, toàn bộ bộ nhớ hội thoại ngắn hạn phải được làm sạch. Người dùng tiếp theo bắt đầu bằng một phiên hoàn toàn mới và không nhận dữ liệu của người trước.

### 18.2. Ví dụ hành vi mong muốn

```text
Người dùng: Trưởng bộ môn Cơ điện tử là ai?

ADAM: Dạ, là Tiến sĩ Lê Ngọc Trân ạ.

Người dùng: Phòng đó ở đâu?

ADAM phân giải câu hỏi thành một trong hai ý:
- Phòng làm việc của Tiến sĩ Lê Ngọc Trân ở đâu?
- Phòng của Bộ môn Cơ điện tử ở đâu?

ADAM tra lại SQLite và trả lời theo dữ liệu có thật.
```

ADAM không được tạo số phòng từ lịch sử hội thoại hoặc kiến thức nội tại của LLM. Sau khi hiểu câu hỏi tiếp nối, hệ thống phải truy vấn lại SQLite hoặc RAG.

### 18.3. Hai lớp bộ nhớ

#### Lịch sử hội thoại ngắn

Lưu một số lượt gần nhất để bảo toàn mạch hội thoại:

```json
[
  {
    "role": "user",
    "content": "Trưởng bộ môn Cơ điện tử là ai?"
  },
  {
    "role": "assistant",
    "content": "Dạ, là Tiến sĩ Lê Ngọc Trân ạ."
  }
]
```

Lịch sử văn bản giúp LLM hiểu ngữ cảnh nhưng không phải nguồn dữ liệu chính xác duy nhất.

#### Bộ nhớ thực thể có cấu trúc

```json
{
  "session_id": "session_20260925_001",
  "active_major": "Cơ điện tử",
  "active_department": {
    "id": "department_id",
    "name": "Bộ môn Cơ điện tử"
  },
  "active_person": {
    "id": "staff_id",
    "name": "Lê Ngọc Trân",
    "role": "Trưởng bộ môn",
    "department": "Cơ điện tử",
    "office": "Giá trị lấy từ SQLite"
  },
  "last_intent": "lookup_department_head",
  "last_topic": "nhân sự",
  "last_activity": "timestamp"
}
```

Bộ nhớ có cấu trúc phải ưu tiên lưu ID của thực thể trong database, không chỉ lưu tên dạng văn bản. Điều này giúp truy vấn tiếp nối chính xác và tránh nhầm người trùng tên.

### 18.4. Context Resolver

Trước khi gọi SQLite, RAG hoặc LLM, câu hỏi mới đi qua Context Resolver:

```text
Câu hỏi mới
  |
  v
Phát hiện câu hỏi độc lập hay câu hỏi tiếp nối
  |
  v
Nhận diện từ tham chiếu
  |
  v
Đối chiếu active_person, active_department, active_major và last_topic
  |
  v
Tạo câu hỏi đầy đủ đã phân giải
  |
  v
Truy vấn lại SQLite hoặc RAG
```

Ví dụ:

```text
Câu gốc:
“Phòng đó ở đâu?”

Câu đã phân giải:
“Phòng làm việc của Tiến sĩ Lê Ngọc Trân, Trưởng bộ môn Cơ điện tử, ở đâu?”
```

Cả câu gốc và câu đã phân giải nên được giữ trong log debug để có thể kiểm tra nguyên nhân ADAM hiểu đúng hoặc sai.

### 18.5. Quy tắc xử lý mơ hồ

Từ “phòng đó” trong ví dụ có thể chỉ phòng làm việc của giảng viên hoặc phòng của bộ môn. Quy tắc xử lý:

1. Nếu lượt trước tập trung vào một người và người đó có trường `phong_lam_viec`, ưu tiên hiểu là phòng làm việc của người đó.
2. Nếu lượt trước tập trung vào bộ môn, phòng thí nghiệm hoặc phòng thực hành, ưu tiên thực thể phòng hoặc bộ môn.
3. Nếu hai cách hiểu có độ tin cậy gần nhau, không tự chọn.
4. ADAM phải hỏi lại để xác nhận.

Mẫu hỏi lại:

> Dạ, anh/chị muốn hỏi phòng làm việc của Tiến sĩ Lê Ngọc Trân hay phòng Bộ môn Cơ điện tử ạ?

### 18.6. Dữ liệu của một Conversation Session

Mỗi phiên nên quản lý tối thiểu:

```text
session_id
started_at
last_activity_at
last_face_seen_at
message_history
conversation_summary
active_person
active_department
active_major
active_room
last_intent
last_topic
last_query
last_resolved_query
last_retrieved_documents
conversation_active
```

Trong giai đoạn đầu, bộ nhớ phiên chỉ cần tồn tại trong RAM. Không ghi xuống database lâu dài nếu chưa có yêu cầu phân tích và chính sách bảo vệ dữ liệu rõ ràng.

### 18.7. Bắt đầu phiên

Một phiên mới bắt đầu khi:

- Người dùng nói wake word.
- Người dùng chạm màn hình để đánh thức robot.
- Backend chuyển từ `idle` sang `conversation_active`.

Khi bắt đầu phiên mới:

- Tạo `session_id` mới.
- Khởi tạo lịch sử rỗng.
- Xóa mọi active entity cũ.
- Đặt thời điểm hoạt động gần nhất.

### 18.8. Duy trì phiên

Phiên tiếp tục khi:

- Người dùng hỏi tiếp trong khoảng timeout.
- Robot đang listening, thinking hoặc speaking.
- Khuôn mặt biến mất trong thời gian ngắn nhưng chưa vượt `FACE_TIMEOUT`.
- ASR tạm thời chưa nhận được giọng nói.

Không được xóa phiên chỉ vì:

- Người dùng dừng nói 2 đến 3 giây.
- Camera mất mặt trong một vài frame.
- Robot đang phát TTS.
- RAG hoặc LLM đang xử lý.

### 18.9. Kết thúc và làm sạch phiên

Phiên kết thúc khi:

- Người dùng nói “cảm ơn”, “tạm biệt”, “kết thúc” hoặc lệnh tương đương.
- Không có hoạt động vượt quá `SESSION_IDLE_TIMEOUT`.
- Không thấy khuôn mặt đủ lâu, robot không nghe, không nghĩ và không nói.
- Người quản trị gửi lệnh reset.
- Backend khởi động lại.

Khi kết thúc phải xóa:

```text
message_history
conversation_summary
active_person
active_department
active_major
active_room
last_intent
last_topic
last_query
last_resolved_query
last_retrieved_documents
```

Sau đó đặt `conversation_active = false` và chuyển robot về trạng thái `idle`.

### 18.10. Session timeout

Nên phân biệt:

- `TURN_SILENCE_TIMEOUT`: thời gian chờ người dùng nói hết một lượt.
- `FACE_TIMEOUT`: thời gian cho phép mất khuôn mặt tạm thời.
- `SESSION_IDLE_TIMEOUT`: thời gian không có hoạt động trước khi kết thúc toàn bộ phiên.

Không nên dùng một biến timeout duy nhất cho cả ba mục đích. Giá trị ban đầu có thể thử nghiệm:

- `TURN_SILENCE_TIMEOUT`: 2 đến 4 giây.
- `FACE_TIMEOUT`: 10 đến 15 giây.
- `SESSION_IDLE_TIMEOUT`: 20 đến 45 giây.

Các giá trị phải được đánh giá trong môi trường thực tế vì không gian ồn và tốc độ nói của người dùng có thể khác nhau.

### 18.11. Tích hợp với Model Router

Cả Qwen local và DeepSeek API phải sử dụng chung Session Manager:

```text
Session Manager
  |
  v
Context Resolver
  |
  v
Scope Guard
  |
  v
SQLite / Hybrid RAG
  |
  v
Model Router
  ├── Qwen local
  └── DeepSeek API
  |
  v
Output Guard
```

Khi gọi DeepSeek API, không gửi toàn bộ lịch sử một cách mặc định. Chỉ gửi:

- Bản tóm tắt ngắn cần thiết.
- Thực thể đang được tham chiếu.
- Câu hỏi đã phân giải.
- Context RAG đã được phê duyệt.

Không gửi dữ liệu khuôn mặt, âm thanh, API key hoặc thông tin cá nhân không cần thiết.

### 18.12. Cấu trúc module dự kiến

```text
AI ADAM/src/
├── conversation/
│   ├── session_manager.py
│   ├── session_state.py
│   ├── entity_memory.py
│   ├── context_resolver.py
│   └── conversation_summarizer.py
│
└── llm/
    ├── base_provider.py
    ├── ollama_provider.py
    ├── deepseek_provider.py
    └── model_router.py
```

### 18.13. Kiểm thử bộ nhớ phiên

Bộ kiểm thử phải bao gồm:

- Tham chiếu đến người vừa được nhắc đến.
- Tham chiếu đến ngành hoặc bộ môn vừa được nhắc đến.
- Chuyển chủ đề giữa chừng.
- Câu hỏi mơ hồ có hai cách hiểu.
- Người dùng sửa lại thông tin hoặc ý định.
- Kết thúc phiên bằng lời nói.
- Kết thúc phiên do timeout.
- Mất khuôn mặt tạm thời rồi quay lại.
- Người dùng mới xuất hiện sau khi phiên cũ kết thúc.
- Xác nhận người dùng mới không nhận được thực thể hoặc lịch sử của phiên cũ.

Ví dụ chuỗi kiểm thử:

```text
1. “Trưởng bộ môn Cơ điện tử là ai?”
2. “Phòng thầy đó ở đâu?”
3. “Thầy phụ trách lĩnh vực gì?”
4. Kết thúc phiên.
5. Người dùng mới hỏi: “Phòng thầy đó ở đâu?”
```

Ở bước 5, ADAM không được sử dụng thông tin về người ở phiên trước. Robot phải hỏi người dùng đang muốn tìm giảng viên nào.

---

## 19. Kết luận

Trọng tâm của ADAM Version 2 không chỉ là thay model Qwen bằng DeepSeek. Giá trị lớn nhất đến từ việc xây dựng một hệ thống có kiến trúc rõ ràng:

- Local-first và có API fallback.
- SQLite chính xác cho dữ liệu cấu trúc.
- Hybrid RAG cho câu hỏi ngữ nghĩa.
- MediaPipe hỗ trợ CNN FER thay vì thay thế công trình FER hiện có.
- Eye-follow được truyền xuyên suốt từ Pi 5 đến tablet.
- Kiến thức Internet chỉ được tiếp thu qua allowlist và kiểm duyệt.
- Phạm vi trả lời giới hạn trong Khoa Công nghệ Cơ khí, ba ngành đào tạo và nhu cầu của sinh viên/tân sinh viên.
- Mọi thông tin mới phải có nguồn, ngày cập nhật và khả năng kiểm chứng.

Nguyên tắc cốt lõi của hệ thống:

> LLM không tự quyết định kiến thức nào là sự thật. LLM chỉ diễn đạt những kiến thức đã được phạm vi, nguồn tin cậy và người quản trị cho phép.

---

## 20. Checklist nâng cấp ADAM Version 2

Checklist dưới đây là danh sách đầu việc rút gọn để triển khai dự án. Nên thực hiện theo thứ tự từ trên xuống vì các giai đoạn sau phụ thuộc vào nền tảng của giai đoạn trước.

### A. Chốt yêu cầu và đo hệ thống hiện tại

- [x] Xác nhận model local chính thức: `qwen2.5:3b` qua Ollama.
- [ ] Xác nhận model DeepSeek API và giới hạn ngân sách sử dụng.
- [ ] Ghi nhận cấu hình CPU, RAM, GPU và VRAM của laptop.
- [ ] Đo CPU, RAM, nhiệt độ và FPS thực tế của Raspberry Pi 5.
- [ ] Lập danh sách chính thức ba ngành và taxonomy của từng ngành.
- [ ] Chuẩn bị bộ câu hỏi kiểm thử tiếng Việt cho SQLite, RAG, hội thoại tiếp nối và câu hỏi ngoài phạm vi.
- [ ] Đo baseline về độ chính xác, tốc độ, tài nguyên và tỷ lệ bịa thông tin của phiên bản hiện tại.

**Hoàn thành khi:** có tài liệu cấu hình được chốt, bộ test chuẩn và kết quả baseline để so sánh.

### B. Tách hệ thống model LLM

- [x] Tạo cấu hình model bằng biến môi trường, không hard-code API key.
- [ ] Tạo `BaseLLMProvider`.
- [ ] Tạo `OllamaProvider` cho Qwen local.
- [x] Tạo DeepSeek API client/provider theo giao thức OpenAI-compatible.
- [x] Tạo `ModelRouter` để quyết định dùng local hay cloud.
- [x] Quy định Qwen local là tuyến mặc định.
- [x] Chỉ gọi DeepSeek sau khi câu hỏi vượt qua Scope Guard.
- [ ] Thêm timeout, retry có giới hạn và circuit breaker cho API.
- [x] Tự động fallback về Qwen local khi API lỗi hoặc mất mạng.
- [x] Giới hạn số token đầu ra theo cấu hình cho cả local và cloud.
- [ ] Theo dõi token, chi phí và số lần gọi API.
- [x] Chỉ gửi câu hỏi và context văn bản cần thiết; không gửi dữ liệu khuôn mặt hoặc âm thanh lên cloud.
- [] Benchmark Qwen local và DeepSeek API bằng cùng một bộ test.

**Hoàn thành khi:** ADAM hoạt động offline bằng Qwen, gọi được DeepSeek đúng trường hợp và tự fallback khi API không khả dụng.

### C. Bộ nhớ hội thoại theo phiên

- [x] Tạo `SessionState` và sinh `session_id` mới cho mỗi phiên.
- [x] Tạo `SessionManager` quản lý bắt đầu, duy trì, kết thúc và reset phiên.
- [x] Lưu một số lượt hội thoại gần nhất trong RAM.
- [x] Lưu thực thể có cấu trúc: người, phòng, bộ môn, ngành và chủ đề.
- [x] Ưu tiên lưu ID SQLite của thực thể thay vì chỉ lưu tên.
- [x] Tạo `ContextResolver` nhận biết câu hỏi tiếp nối.
- [x] Viết lại câu hỏi mơ hồ thành câu đầy đủ trước khi retrieval.
- [x] Truy vấn lại SQLite/RAG sau khi phân giải, không dùng lịch sử làm nguồn sự thật.
- [x] Thêm cơ chế hỏi lại khi có nhiều cách hiểu hợp lý.
- [x] Tách `TURN_SILENCE_TIMEOUT`, `FACE_TIMEOUT` và `SESSION_IDLE_TIMEOUT`.
- [x] Kết nối reset session với trạng thái `conversation_active = false` và `idle`.
- [x] Xóa lịch sử, summary, active entities và retrieval context khi kết thúc phiên.
- [x] Kiểm thử người dùng mới không nhận dữ liệu của phiên trước.

**Hoàn thành khi:** ADAM hiểu “người đó”, “phòng đó”, “ngành này” trong cùng phiên và quên hoàn toàn khi quay lại chế độ chờ.

### D. Nâng cấp SQLite và RAG

**Trạng thái: ĐÃ HOÀN THÀNH VÀ KIỂM THỬ.**

- [x] Kiểm tra và chuẩn hóa dữ liệu trong `phong_ban`, `nhan_su`, `nganh_dao_tao`.
- [x] Bổ sung ID và quan hệ rõ ràng giữa nhân sự, bộ môn, phòng và ngành.
- [x] Tách truy vấn dữ liệu cấu trúc khỏi truy vấn kiến thức ngữ nghĩa.
- [x] Hoàn thiện tool calling cho truy vấn SQLite.
- [x] Bổ sung SQLite FTS5/BM25.
- [x] Kết nối Chroma retriever vào pipeline trả lời chính.
- [x] Chuẩn hóa chunk theo từng thực thể hoặc tài liệu.
- [x] Bổ sung metadata nguồn, ngành, chủ đề, ngày cập nhật và trạng thái kiểm duyệt.
- [x] Kết hợp SQL, keyword search và vector search thành hybrid retrieval.
- [x] Thêm reranking.
- [x] Thêm relevance threshold và từ chối khi không đủ bằng chứng.
- [x] Trả về nguồn cùng mỗi kết quả retrieval.
- [x] Kiểm tra câu trả lời có được context hỗ trợ trước khi phát TTS.
- [x] Đánh giá lại embedding model cho tiếng Việt và tài liệu kỹ thuật.
- [x] Điều chỉnh context window theo model và tài nguyên thực tế.

**Hoàn thành khi:** câu hỏi chính xác đi qua SQL, câu hỏi diễn đạt tự nhiên đi qua hybrid RAG và mọi thông tin quan trọng đều truy vết được nguồn.

### E. Scope Guard và cơ chế “Say No”

**Trạng thái: ĐÃ HOÀN THÀNH VÀ KIỂM THỬ.**

- [x] Xây taxonomy cho Cơ điện tử, Cơ khí và Chế tạo máy.
- [x] Tạo `InputScopeGuard` phân loại câu hỏi trước retrieval.
- [x] Tạo danh sách chủ đề được phép.
- [x] Tạo danh sách chủ đề bị từ chối.
- [x] Tạo `RetrievalGuard` chỉ dùng nguồn và chunk được phê duyệt.
- [x] Tạo `OutputGuard` kiểm tra câu trả lời cuối cùng.
- [x] Viết mẫu từ chối thống nhất, thân thiện và ngắn gọn.
- [x] Không gọi DeepSeek hoặc Internet đối với câu hỏi ngoài phạm vi.
- [x] Kiểm thử prompt injection và yêu cầu cố tình vượt giới hạn.
- [x] Ghi log lý do cho phép hoặc từ chối mà không lưu dữ liệu nhạy cảm.

**Hoàn thành khi:** ADAM trả lời đúng ba ngành và nhu cầu của sinh viên Khoa Cơ khí, đồng thời từ chối ổn định kiến thức ngoài luồng.

### F. CNN FER kết hợp MediaPipe

- [x] Đo độ chính xác và tốc độ CNN FER hiện tại.
- [x] Tích hợp MediaPipe Face Detection hoặc Face Landmarker.
- [x] Dùng MediaPipe để detect và track thay cho việc chạy nhiều detector song song.
- [x] Dùng landmark để xoay và căn chỉnh khuôn mặt.
- [x] Giữ đúng preprocessing của CNN FER khi crop và resize ảnh.
- [x] Cho CNN trả về toàn bộ xác suất cảm xúc.
- [x] Chạy tracking nhanh hơn và CNN FER khoảng 5 đến 10 lần mỗi giây.
- [x] Làm mượt xác suất bằng EMA, cửa sổ trượt hoặc voting.
- [x] Thêm confidence threshold và thời gian giữ cảm xúc.
- [x] Dùng `neutral` hoặc giữ trạng thái trước khi confidence thấp.
- [x] Chỉ thử fusion với blendshape sau khi có dữ liệu đánh giá.
- [x] Tối ưu model bằng TensorFlow Lite hoặc ONNX nếu Pi 5 chưa đạt hiệu năng.

**Hoàn thành khi:** cảm xúc ổn định, ít nhảy sai và pipeline chạy trong giới hạn tài nguyên của Pi 5.

### G. Eye-follow trên tablet

**Trạng thái: ĐÃ HOÀN THÀNH VÀ KIỂM THỬ.**

- [x] Chọn khuôn mặt mục tiêu khi có nhiều người.
- [x] Ưu tiên người đang nói nếu sau này có xác định hướng âm thanh.
- [x] Làm mượt `face_x`, `face_y` bằng EMA hoặc Kalman Filter.
- [x] Thêm dead-zone và giới hạn biên độ.
- [x] Giới hạn tần suất gửi gaze khoảng 10 đến 15 Hz.
- [x] Thêm sự kiện WebSocket `gaze` ở backend.
- [x] Thêm gaze state vào Flutter `AdamFaceEngine`.
- [x] Sửa `EyePainter` để mắt dịch chuyển theo gaze state.
- [x] Giữ vị trí ngắn hạn rồi quay về giữa khi mất mặt.
- [x] Tạo chuyển động chớp mắt và nhìn nhẹ khi idle.
- [x] Tách cảm xúc người dùng, trạng thái hội thoại và biểu cảm robot.
- [x] Kiểm thử độ trễ từ camera Pi 5 tới tablet.

**Hoàn thành khi:** mắt nhìn theo người dùng mượt, không rung mạnh và trở về trạng thái tự nhiên khi không thấy mặt.

### H. Kho kiến thức Internet có kiểm duyệt

**Trạng thái: ĐÃ HOÀN THÀNH VÀ KIỂM THỬ.**

- [x] Tạo bảng `knowledge_domains` và `knowledge_topics`.
- [x] Tạo bảng `approved_sources` và `blocked_topics`.
- [x] Tạo bảng `web_documents`, `knowledge_chunks`, `source_versions` và `document_reviews`.
- [x] Hỗ trợ các trạng thái `PENDING_REVIEW`, `APPROVED`, `REJECTED`, `EXPIRED`, `CONFLICTED`.
- [x] Chỉ index tài liệu `APPROVED`.
- [x] Tạo crawler chỉ truy cập domain trong allowlist.
- [x] Kiểm tra redirect, loại file, dung lượng và thời gian tải.
- [x] Chặn localhost, IP nội bộ, trang đăng nhập và nguồn không an toàn.
- [x] Trích xuất URL, tiêu đề, tác giả, ngày đăng, ngày tải và content hash.
- [x] Phát hiện tài liệu trùng lặp và nội dung thay đổi.
- [x] Tự động phân loại tài liệu theo ba ngành và taxonomy.
- [x] Tạo chế độ người quản trị nhập URL, PDF, slide hoặc ghi chú.
- [x] Tạo bản tóm tắt xem trước trước khi duyệt.
- [x] Lưu phiên bản cũ của tài liệu quan trọng.
- [x] Tạo lịch kiểm tra lại tài liệu hết hạn.

**Hoàn thành khi:** ADAM có thể tiếp thu kiến thức mới nhưng chỉ sử dụng nội dung đúng phạm vi và đã được phê duyệt.

### I. Đồng bộ website Khoa Công nghệ Cơ khí

- [ ] Xác định Sitemap, RSS và các chuyên mục của `fme.iuh.edu.vn` cần thu thập.
- [ ] Allowlist các trang IUH chính thức liên quan.
- [ ] Thu thập thông báo, tuyển sinh, đào tạo, hội thảo, học bổng, tuyển dụng và phòng thí nghiệm.
- [ ] Loại bỏ menu, footer, nội dung trùng và thành phần không liên quan.
- [ ] Dùng `ETag`, `Last-Modified` hoặc content hash để phát hiện thay đổi.
- [ ] Đánh dấu thông báo đã hết hạn.
- [ ] Lưu ngày xuất bản và ngày ADAM cập nhật.
- [ ] Yêu cầu link chính thức cho học phí, lịch thi, tuyển sinh và hạn hồ sơ.
- [ ] Kiểm thử website lỗi, timeout hoặc thay đổi giao diện.

**Hoàn thành khi:** ADAM trả lời được thông tin mới của khoa, kèm nguồn chính thức và ngày cập nhật.

### J. Giao diện quản trị

- [ ] Hiển thị tài liệu đang chờ duyệt.
- [ ] Hiển thị nguồn gốc và nội dung đã trích xuất.
- [ ] Cho phép sửa ngành, chủ đề và mức độ kiến thức.
- [ ] Cho phép duyệt, từ chối, đánh dấu hết hạn hoặc mâu thuẫn.
- [ ] Quản lý allowlist domain.
- [ ] Cho phép nhập URL và tải tài liệu.
- [ ] Cho phép re-index tài liệu đã duyệt.
- [ ] Hiển thị lịch sử phiên bản tài liệu.
- [ ] Hiển thị nguồn ADAM đã dùng cho từng câu trả lời debug.

**Hoàn thành khi:** người quản trị kiểm soát được toàn bộ quá trình đưa kiến thức mới vào hệ thống mà không phải thao tác trực tiếp với database.

### K. Logging, bảo mật và quyền riêng tư

- [x] Không ghi API key vào source code hoặc log.
- [x] Tạo `.env.example` không chứa secret.
- [x] Thêm `.env` vào `.gitignore` để ngăn commit secret.
- [x] Tạo thư mục log tập trung tại `D:\robot_service\log` và chuyển log runtime vào đúng thư mục.
- [x] Cập nhật `voice_listener.py` và `monitor_chat.ps1` sử dụng đường dẫn log tập trung.
- [ ] Ẩn hoặc loại bỏ dữ liệu cá nhân trước khi gọi API cloud.
- [ ] Chỉ lưu transcript khi có mục đích và chính sách rõ ràng.
- [ ] Không lưu hình ảnh khuôn mặt hoặc âm thanh mặc định.
- [ ] Ghi model, nguồn, latency, token và quyết định routing cho mục đích debug.
- [ ] Giới hạn dung lượng và thời gian lưu log.
- [ ] Thêm cơ chế xóa log theo lịch.
- [ ] Kiểm tra lỗi mạng, MQTT, WebSocket, Ollama và DeepSeek API.

**Hoàn thành khi:** hệ thống đủ khả năng kiểm tra lỗi và truy vết câu trả lời mà không làm lộ secret hoặc dữ liệu không cần thiết.

### L. Kiểm thử tích hợp toàn hệ thống

- [x] Unit test cho Session Manager và Context Resolver.
- [ ] Unit test cho Scope Guard và Output Guard.
- [ ] Unit test cho SQLite tools và hybrid retrieval.
- [x] Test model routing local/cloud/fallback.
- [ ] Test Internet bị ngắt trong lúc hội thoại.
- [ ] Test MQTT mất kết nối và tự kết nối lại.
- [ ] Test WebSocket tablet mất kết nối và tự kết nối lại.
- [ ] Test FER và eye-follow trong nhiều điều kiện ánh sáng.
- [ ] Test nhiều khuôn mặt trước camera.
- [ ] Test mất mặt tạm thời và kết thúc phiên.
- [x] Test ít nhất hai người dùng liên tiếp để xác nhận session isolation.
- [x] Test câu hỏi ngoài phạm vi và prompt injection.
- [ ] Test thông tin mới từ website có nguồn và ngày cập nhật.
- [ ] So sánh kết quả với baseline của phiên bản hiện tại.

**Hoàn thành khi:** các luồng chính chạy end-to-end, không rò rỉ phiên, có fallback và đạt chỉ số chất lượng đã đặt ra.

### M. Đóng gói và triển khai

- [ ] Tách cấu hình development, testing và production.
- [ ] Chuẩn hóa file requirements và phiên bản thư viện.
- [x] Xác nhận và khôi phục môi trường chạy dự án bằng Python 3.12.
- [x] Tạo quy trình cài đặt Ollama và tải model hợp lệ.
- [ ] Tạo service tự khởi động cho Pi 5.
- [x] Tạo cơ chế khởi động backend trên laptop bằng một lệnh `python robot_backend.py`.
- [x] Tự chuyển từ Python hệ thống sang Python 3.12 trong `venv` khi khởi động backend.
- [x] Tự kiểm tra, khởi động và chờ Ollama sẵn sàng trước khi nạp Qwen/RAG.
- [x] Kiểm thử khởi động end-to-end: Ollama `11434`, Avatar HTTP `8008` và WebSocket `8765`.
- [ ] Kiểm tra thứ tự khởi động MQTT, audio, vision, backend và tablet.
- [ ] Thêm health check cho từng phân hệ.
- [ ] Chuẩn bị cơ chế backup SQLite và kho tri thức.
- [ ] Chuẩn bị phương án rollback khi bản nâng cấp lỗi.
- [x] Viết hướng dẫn vận hành và xử lý sự cố trong `README.md`.
- [ ] Viết hướng dẫn cập nhật và kiểm duyệt kiến thức.
- [ ] Chạy thử nghiệm thực tế với sinh viên trước khi phát hành chính thức.

**Hoàn thành khi:** ADAM Version 2 có thể cài đặt lại, khởi động ổn định, giám sát được và quay về phiên bản an toàn khi gặp lỗi.

### N. Điều kiện nghiệm thu cuối cùng

- [ ] ADAM chạy được khi không có Internet.
- [ ] ADAM sử dụng DeepSeek API đúng chính sách và ngân sách.
- [x] ADAM hiểu câu hỏi tiếp nối trong cùng phiên.
- [x] ADAM xóa bộ nhớ khi quay lại chế độ chờ.
- [x] Người dùng sau không nhận ngữ cảnh của người dùng trước.
- [ ] Dữ liệu cấu trúc được trả lời từ SQLite.
- [ ] Kiến thức ngữ nghĩa được trả lời từ hybrid RAG.
- [ ] Thông tin cập nhật có nguồn và ngày cập nhật.
- [ ] Câu hỏi ngoài ba ngành và phạm vi Khoa Cơ khí được từ chối.
- [x] CNN FER kết hợp MediaPipe hoạt động ổn định trên Pi 5.
- [x] Mắt tablet nhìn theo người dùng tự nhiên.
- [ ] Website khoa được đồng bộ an toàn.
- [ ] Chỉ tài liệu đã duyệt được dùng để trả lời.
- [ ] Không có API key hoặc secret trong repository.
- [ ] Có log, bộ test, tài liệu vận hành và phương án rollback.
