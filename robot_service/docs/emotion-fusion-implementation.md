# Báo Cáo Triển Khai Mã Nguồn Emotion Fusion & Choreography

Báo cáo chi tiết các thay đổi trong mã nguồn Python backend và Flutter tablet.

---

## 1. Danh Sách File Đã Thay Đổi và Tạo Mới

### Python Backend (`AI ADAM/`)
1. **`src/emotion_policy.py`**:
   - Thêm lớp `SignalBundle`: Đóng gói 7 tín hiệu đầu vào độc lập (`activity_context`, `intent`, `utterance_affect`, `observed_affect`, `answer_text`, `gesture`, `safety_context`).
   - Thêm cấu trúc `ChoreographyStep` và `EmotionChoreography`: Định nghĩa chuỗi composite 3 pha (`lead`, `primary`, `settle`).
   - Xây dựng 7 hàm tính điểm độc lập:
     - `score_context_channel()`
     - `score_intent_channel()`
     - `score_utterance_channel()`
     - `score_observed_affect_channel()`
     - `score_answer_channel()`
     - `score_gesture_channel()`
     - `score_safety_and_system_channel()`
   - Nâng cấp `EmotionController.decide()`:
     - Guard cho phát biểu tiêu cực của người dùng (tức giận/buồn/chóng mặt -> `EMPATHETIC`/`REASSURING`).
     - Guard và cooldown cho 5 restricted emotions.
     - Tính tổng điểm theo ma trận trọng số.
     - Điều chỉnh tương thích ngữ nghĩa (semantic compatibility).
     - Áp dụng recency penalty và starvation bonus.
     - Deterministic tie-break với mã băm MD5.
     - Trả về `evidences` đầy đủ và `ranked_candidates`.
   - Cung cấp telemetry snapshot qua `get_telemetry_snapshot()`, quản lý turn qua `new_turn(turn_id)`.
2. **`src/ws_server.py`**:
   - Thêm hàm `send_emotion_choreography(payload: dict)`.
   - Thêm hàm `send_cancel_choreography(turn_id: str, generation: int)`.
   - Bổ sung tham số `decision_id` và `has_choreography` cho `send_emotion`, `send_emotion_cue`, `send_emotion_runtime`.
3. **`robot_backend.py`**:
   - Tích hợp `_dispatch_runtime_emotion`: Nhận `choreography`, `ranked_candidates`, `turn_id`, `generation`, `decision_id`.
   - **Xóa bỏ hoàn toàn daemon sleeping thread**: Không dùng `time.sleep` hay `threading.Thread` trong follow-up. Khi có choreography thì sequence tự đảm nhiệm `settle`; khi không có choreography (legacy fallback) thì sử dụng `threading.Timer` có thể cancel (`_cancel_pending_followup()`) và tự động hủy tại `process_question`, `stop_speaking` hoặc lượt nói mới.
   - Bổ sung phát correlation metadata `decision_id` và cờ `has_choreography`.
4. **`tests/test_emotion_fusion_choreography.py`** *(Mới)*:
   - Bộ unit test kiểm tra 7 kênh độc lập, conflict resolution, starvation bonus, choreography builder bounds, telemetry snapshot.
   - Bổ sung kiểm tra `TestChoreographyDispatchAndScheduler`: Chứng minh không tạo sleeping thread hay timer khi có choreography, và cancel legacy timer khi có turn mới.

### Flutter Tablet App (`Adam_face_tablet/apptest/`)
1. **`lib/adam/emotion_transition.dart`**:
   - Thêm tham số `targetPoseOverride` vào constructor `EmotionTransition` để hỗ trợ hiển thị pose nội suy theo cường độ `intensity`.
2. **`lib/adam/adam_face_engine.dart`**:
   - Thêm các thuộc tính quản lý vòng đời choreography: `_currentChoreographyGeneration`, `_currentChoreographyTurnId`, `_choreographyStepTimer`, `_isExecutingChoreography`.
   - Cập nhật `_transitionToEmotion`: Hỗ trợ `targetPoseOverride`, `customDuration`, và callback `onComplete`.
   - Bổ sung phương thức `applyChoreography(Map<String, dynamic> data)`: Tự động chạy sequence `lead -> primary -> settle`, thực hiện blend pose qua `FacePose.lerp`, tôn trọng semantic restricted lease và lọc stale packet.
   - Bổ sung phương thức `cancelChoreography({int? generation, String? turnId})`: Hủy an toàn sequence đang chạy và đưa khuôn mặt về trạng thái baseline tự nhiên.
3. **`lib/services/robot_socket_service.dart`**:
   - Thêm nhánh xử lý tin nhắn `case 'emotion_choreography'` và `case 'cancel_choreography'`.
   - **Khử trùng lặp bounded dedupe**: Bổ sung `_choreographyDecisions` và `_executedChoreographies`. Client mới tự động bỏ qua các gói `emotion` và `emotion_cue` đi kèm gói choreography, chỉ thực thi một lifecycle choreography duy nhất, tránh rebase/lease chồng chéo và giật khuôn mặt. Client cũ không có cờ này vẫn nhận legacy bình thường.
4. **`test/emotion_choreography_test.dart`** *(Mới)*:
   - Bộ test xác nhận kiểm tra thực thi sequence choreography, khử race condition bằng generation token, tôn trọng restricted lease, pose blending với `FacePose.lerp`, và integration tests cho socket service deduplication chuỗi 3 payload.

---

## 2. API Contract và Định Dạng Dữ Liệu

### 1. Kênh Phân Phối Choreography (`ws_server.py -> robot_socket_service.dart`)
- **Event `emotion_choreography`**:
  ```json
  {
    "type": "emotion_choreography",
    "version": "1.0",
    "turn_id": "turn_12345",
    "generation": 2,
    "primary_emotion": "HAPPY",
    "lead": {"emotion": "ATTENTIVE", "phase": "lead", "duration_ms": 350, "intensity": 0.8},
    "primary": {"emotion": "HAPPY", "phase": "primary", "duration_ms": 2000, "intensity": 1.0},
    "settle": {"emotion": "NORMAL", "phase": "settle", "duration_ms": 1000, "intensity": 0.8},
    "steps": [ ... ]
  }
  ```
- **Event `cancel_choreography`**:
  ```json
  {
    "type": "cancel_choreography",
    "turn_id": "turn_12345",
    "generation": 2
  }
  ```

### 2. Kênh Telemetry Runtime (`EmotionController.get_telemetry_snapshot()`)
```json
{
  "counts": {"NORMAL": 5, "EXPLAINING": 4, "HAPPY": 3, ...},
  "coverage_count": 18,
  "coverage_pct": 66.7,
  "unused_emotions": ["ANGRY", "CRYING", ...],
  "recent_history": ["NORMAL", "EXPLAINING", "HAPPY"],
  "turn_id": "turn_12345",
  "generation": 2,
  "active_intent": "ask_major",
  "ranked_candidates": [
    {"emotion": "EXPLAINING", "score": 28.5, "breakdown": {"answer": 18.9, "priority": 6.0, ...}},
    {"emotion": "ATTENTIVE", "score": 19.2, "breakdown": {"context": 3.0, "answer": 10.8, ...}}
  ]
}
```

---

## 3. Quản Lý Vòng Đời & Race Condition
1. Khi bắt đầu một câu hỏi mới (`process_question`):
   - Sinh ra `turn_id` và tăng `generation`.
   - Gửi ngay tin nhắn `cancel_choreography` để tablet hủy bỏ bất kỳ chuyển động cũ còn sót lại.
2. Khi người dùng bấm nút dừng phát âm thanh trên tablet (`stop_speaking`):
   - Tablet gửi action lên backend, backend hủy ngay follow-up timer và gửi broadcast `cancel_choreography`.
3. Kiểm tra stale generation token trên tablet:
   - Nếu `generation < _currentChoreographyGeneration`: Tablet lập tức bỏ qua gói tin, ngăn chặn tình trạng gói tin đến trễ phá vỡ trạng thái mới.
