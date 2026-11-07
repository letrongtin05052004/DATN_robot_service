# Kiến Trúc Thiết Kế Emotion Fusion & Choreography

Hệ thống Emotion Fusion & Choreography cho Robot ADAM - Khoa Công nghệ Cơ khí, Đại học Công nghiệp TP.HCM (IUH).

---

## 1. Mục tiêu và Nguyên tắc Thiết kế

1. **Catalog 50 cảm xúc chuẩn hóa**: Gồm 27 cảm xúc primitive và 23 cảm xúc blend phái sinh; toàn bộ 50 biểu cảm đều có hình thái parametric facial rig đầy đủ trên Flutter tablet và backend catalog đồng bộ.
2. **Hợp nhất đa kênh tín hiệu & Blend Fusion**: Thay thế cây quyết định cứng nhắc bằng bộ chấm điểm đa kênh độc lập, có trọng số ưu tiên rõ ràng kết hợp cơ chế tổng hợp điểm blend từ tối thiểu hai parent có bằng chứng dương.
3. **Phân soạn chuyển động (Composite Choreography)**: Hỗ trợ cấu trúc 3 pha: `lead` (anticipation / bắt nhịp) -> `primary` (cảm xúc trọng tâm) -> `settle` (hồi phục / cân bằng) với cường độ (`intensity`) và thời lượng (`duration_ms`) được kiểm soát nghiêm ngặt.
4. **Cơ chế an toàn & Restricted Policy**: Chính xác 5 cảm xúc restricted (`CRYING`, `ANGRY`, `SUPER_ANGRY`, `EYE_ROLL`, `DIZZY`) được bảo vệ bằng guard khắt khe tuyệt đối; không tham gia vào autonomous scoring, palette, starvation hay arc fallback, chỉ phát qua explicit/system-safe override.
5. **Cân bằng 3 nhóm tự chủ (Three-Group Blending)**: 45 cảm xúc tự chủ được chuẩn hóa vào ba nhóm `positive` (mục tiêu dài hạn 42%), `social_response` (38%), và `cognitive_conversation` (20%), ưu tiên tổng cộng 80% cho nhóm tích cực và phản ứng xã hội mà vẫn bảo đảm nhận thức không bị starvation.
6. **Universal Lip-Sync**: Khi robot đang nói (`isSpeaking=true`), toàn bộ 50 cảm xúc và 10 loại miệng (`MouthKind`) đều phản ứng động nhìn thấy được theo `mouthOpenness`, không để mouth pose tĩnh hay breathing ghi đè lip-sync.
7. **Tương thích ngược 100%**: Client cũ nhận tin nhắn `emotion` và `emotion_cue` vẫn hoạt động ổn định; client mới nhận thêm `emotion_choreography` và telemetry đầy đủ.

---

## 2. Mô hình 7 Kênh Tín hiệu Độc lập

| Kênh Tín Hiệu | Trọng Số ($w_i$) | Nguồn Dữ Liệu | Vai Trò & Tác Động |
|---|---|---|---|
| **Safety & System** | 2.5 | Camera/Pi safety context, System errors | Cảnh báo an toàn học đường, chống bạo lực, lỗi phần cứng |
| **Intent** | 2.0 | NLU / RAG Dialogue Intent | Ý định hội thoại có cấu trúc (chào hỏi, giải thích, làm rõ, chúc mừng) |
| **Answer Text** | 1.8 | LLM Response / Segment Text | Nội dung ngữ nghĩa phân tích từ văn bản phản hồi của robot |
| **Gesture** | 1.6 | Vision Camera Hand/Face Gestures | Cử chỉ tương tác người dùng (cười, nháy mắt, gật đầu) |
| **Observed Affect** | 1.5 | Face Emotion Detection | Sắc thái nét mặt người dùng (vui vẻ, buồn bã, lo âu, trung tính) |
| **Utterance Text** | 1.2 | ASR User Transcribed Query | Từ khóa và sắc thái trong câu nói của người dùng |
| **Context** | 1.0 | Engine Activity Context | Ngữ cảnh hoạt động hiện tại (idle, listening, thinking, speaking) |

### Công thức tính điểm tổng hợp:
$$S_{composite}(e) = \sum_{i=1}^{7} w_i \cdot S_i(e) + S_{compat}(e)$$

---

## 3. Semantic Compatibility & Conflict Resolution

- **Phản ứng trước chia sẻ tiêu cực của người dùng**:
  - Người dùng nói "tôi buồn / đau ốm / chóng mặt / tức giận": Robot **không được** phản chiếu tiêu cực theo (`CRYING`, `SAD`, `ANGRY`, `DIZZY`).
  - Hệ thống tự động chuyển sang `EMPATHETIC` (đồng cảm) hoặc `REASSURING` (trấn an).
- **Xử lý xung đột giữa các kênh**:
  - Nếu người dùng có nét mặt buồn nhưng câu trả lời của robot là trấn an/động viên: Giảm mạnh điểm `SAD` ($-8.0$), tăng điểm `REASSURING` ($+6.0$) và `EMPATHETIC` ($+5.0$).
  - Nếu không có tín hiệu ngữ nghĩa đặc biệt từ câu trả lời: Kích hoạt **Emotion Arc** linh hoạt theo phân đoạn lời nói (segment arc) để biểu cảm biến chuyển tự nhiên:
    - *Đầu câu*: `WELCOMING` / `EXPLAINING` / `ATTENTIVE`.
    - *Thân câu*: `FOCUSED` / `SCRUTINIZING` / `EXPLAINING`.
    - *Cuối câu*: `ENCOURAGING` / `HAPPY` / `REASSURING` / `WINKING`.

---

## 4. Starvation Bonus, Recency Penalty & Tie-Break

1. **Recency Penalty**:
   $$P_{recency}(e) = 2.5 \times \text{count}_{6}(e)$$
   Phạt điểm cảm xúc đã xuất hiện nhiều trong 6 lượt gần nhất, ngăn chặn tình trạng "kẹt" một biểu cảm lặp lại.
2. **Starvation Bonus**:
   $$B_{starvation}(e) = \max(0.0, 3.5 - 0.5 \times \text{usage}(e))$$
   Chỉ áp dụng cho các ứng viên **đã có điểm hợp lệ** ($S_{composite} > 0$) thuộc nhóm tự chủ (45 cảm xúc). Tuyệt đối **không** áp dụng cho 5 cảm xúc restricted (`CRYING`, `ANGRY`, `SUPER_ANGRY`, `EYE_ROLL`, `DIZZY`).
3. **Deterministic Tie-Break**:
   Sử dụng MD5 hash từ nội dung segment và metadata để phân xử trường hợp bằng điểm một cách tất định, không dùng random gây giật màn hình:
   $$H_{offset} = \frac{\text{MD5}(\text{seed}) \pmod{100}}{100.0} \times 0.25$$

---

## 5. Cấu trúc Composite Choreography & Pose Blending

Chuỗi chuyển động biểu cảm được cấu trúc theo 3 pha:
- **Lead (Anticipation)**: Thời lượng 200 - 450ms, chuẩn bị đón nhận thông tin (ví dụ: `ATTENTIVE`, `FOCUSED`).
- **Primary (Climax)**: Thời lượng 500 - 3000ms, cường độ $0.2 - 1.0$, thể hiện rõ nét cảm xúc chính.
- **Settle (Recovery)**: Thời lượng 300 - 1500ms, đưa khuôn mặt trở về trạng thái ổn định thân thiện (`NORMAL`, `HAPPY`, `REASSURING`).

### Pose Blending trên Flutter Tablet:
Sử dụng nội suy tuyến tính hình học parametric facial rig (`FacePose.lerp`):
$$\text{Pose}_{target} = \text{lerp}(\text{Pose}_{neutral}, \text{Pose}_{full}, \text{intensity})$$
Đảm bảo khuôn mặt cử động biểu cảm nhẹ nhàng hay sâu sắc mà không bị méo hình hoặc giật khung hình.

---

## 6. Giao thức WebSocket & Quản lý Generation Token

### JSON Schema `emotion_choreography`:
```json
{
  "type": "emotion_choreography",
  "version": "1.0",
  "turn_id": "turn_1790830123",
  "generation": 4,
  "primary_emotion": "CELEBRATING",
  "reason": "Chúc mừng kết quả học tập xuất sắc",
  "lead": {"emotion": "ATTENTIVE", "phase": "lead", "duration_ms": 400, "intensity": 0.8},
  "primary": {"emotion": "CELEBRATING", "phase": "primary", "duration_ms": 2500, "intensity": 1.0},
  "settle": {"emotion": "HAPPY", "phase": "settle", "duration_ms": 1200, "intensity": 0.75},
  "steps": [ ... ]
}
```

### JSON Schema `cancel_choreography`:
```json
{
  "type": "cancel_choreography",
  "turn_id": "turn_1790830123",
  "generation": 4
}
```
Gói tin `cancel_choreography` kèm generation token giúp hủy ngay lập tức sequence cũ khi người dùng ngắt lời (barge-in) hoặc khi lượt nói dừng lại, triệt tiêu race condition.
