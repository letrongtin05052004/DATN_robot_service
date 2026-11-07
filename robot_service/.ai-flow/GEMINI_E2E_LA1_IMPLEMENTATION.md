# Báo cáo triển khai Gemini Backend — E2E LA1 (Batch 1: S1 & Batch 2: S2)

Phase: `repair`, iteration: 23.
Ownership hoàn thành:
- Batch 1: `AI ADAM/src/assistant.py`, `AI ADAM/tests/test_e2e_la1_regressions.py`.
- Batch 2: `Audio_service/config.py`, `Audio_service/tests/test_phrase_duration.py`.
Bảo toàn mọi dirty edits có sẵn của workspace. Không sửa `camera_server.py`, không sửa `voice_listener.py`.

---

## BATCH 1 — Xử lý S1 (Prompt & Domain Knowledge Guard Fix)

### 1. File đã thay đổi
- `AI ADAM/src/assistant.py`:
  - Trong `_deepseek_messages` (nhánh `use_domain_knowledge=True`): loại bỏ hoàn toàn đoạn tiêm định chế ("Chỉ nêu đúng ba ngành IUH đã xác minh..."). Thay bằng prompt hướng dẫn so sánh khách quan chuyên môn kỹ thuật và cơ hội việc làm của các ngành được hỏi trên phạm vi tham khảo chung; nghiêm cấm tự bịa đặt cơ cấu tổ chức hay thông tin tuyển sinh chưa xác minh.
  - Tại dòng ~5992 trong `stream_answer`: cập nhật điều kiện kích hoạt `_verified_majors_correction()`. Chỉ kích hoạt khi câu hỏi về ba ngành chính thức hoặc không phải câu hỏi so sánh hai ngành trong domain knowledge, tránh ghi đè phản hồi so sánh chuyên môn hợp lệ bằng câu thông báo định chế chưa được grounded.
- `AI ADAM/tests/test_e2e_la1_regressions.py`:
  - Tạo mới bộ test hồi quy tập trung cho S1:
    + `test_s1_prompt_does_not_contain_institutional_enumeration`: kiểm tra prompt không còn chứa ép buộc 3 ngành IUH.
    + `test_s1_generic_comparison_returns_comparison_not_correction`: kiểm tra câu trả lời so sánh 2 ngành "Cơ điện tử và Tự động hóa" qua `OutputGuard` thành công với lý do `approved_domain_knowledge`.
    + `test_s1_unauthorized_institutional_claim_rejected_by_output_guard`: kiểm tra các phát biểu định chế IUH không có context vẫn bị `OutputGuard` từ chối chính xác với mã `unsupported_institutional_claim`.

### 2. Kết quả kiểm thử Batch 1
- **Targeted suite:** `152 passed, 1 skipped` in 1.35s.
- **Full backend suite:** `1321 passed, 3 skipped, 109 subtests passed` in 83.17s.

---

## BATCH 2 — Xử lý S2 (Audio Capture Duration Ceiling Fix)

### 1. Root Cause & Quyết định kiến trúc
- **Evidence xác thực:** Log journal Pi lúc 10:27:13 ghi nhận `Max speech duration reached (15.0s). Packaging WAV...`. Cắt câu và tạo đuôi 3.1s (97 KB) sau là do ngưỡng trần cứng `MAX_SPEECH_DURATION = 15.0s` trong audio hardware capture của Pi, không phải lỗi do hàng đợi hay VAD silence.
- **Quyết định:** Rút lại hoàn toàn phương án coalescing phức tạp và rút lại thay đổi `camera_server.py`/`voice_listener.py`. Chỉ chỉnh sửa cấu hình trần capture `MAX_SPEECH_DURATION` lên 30.0s.

### 2. File đã thay đổi
- `Audio_service/config.py`:
  - Nâng `MAX_SPEECH_DURATION = 30.0` (từ 15.0 lên 30.0) kèm chú thích `ponytail:` ghi nhận giới hạn trần cứng 30s và lộ trình nâng cấp utterance-aware packetization sau này.
  - Giữ nguyên toàn bộ cấu hình VAD ngưỡng cơ sở 180 RMS, phần cứng gain, ALSA, và MQTT topics.
- `Audio_service/tests/test_phrase_duration.py`:
  - Tạo bộ test độc lập kiểm thử trực tiếp `I2SMicrophoneRecorder.record_phrase` với stream và monotonic clock giả lập:
    + Cải tiến độ bền vững của test (test robustness improvement): bước nhảy thời gian được đồng bộ nghiêm ngặt mỗi lần `stream.read` (chunk 0.032s), `time.monotonic()` trả về timestamp hiện tại bất biến giữa các lần gọi trong cùng chunk.
    + `I2SMicrophoneRecorder` được khởi tạo an toàn bên trong block patch `pyaudio.PyAudio`.
    + Giải mã trực tiếp khung WAV từ bytes kết quả để kiểm tra độ dài audio thực tế thay vì chỉ đọc metrics dict.
    + `test_speech_over_15s_and_tail_captured_as_single_wav`: câu nói 18s (> 15s) tạo ra WAV dài 20.45s (gồm 18.05s tiếng nói + 2.4s im lặng), `active_speech_duration >= 17.8s`, thu trọn vẹn cả câu và đuôi trong 1 file WAV duy nhất.
    + `test_speech_over_30s_still_capped_at_30s`: câu nói liên tục > 30s bị chặn trần an toàn ở 30.0s, WAV giải mã <= 30.6s.
    + `test_short_silence_duration_behavior_unchanged`: câu nói ngắn 3.2s ngắt bình thường sau 2.2s im lặng (WAV ~5.6s), không bị chờ tới 30s.
    + `test_stop_checker_cancels_cleanly`: `stop_checker=lambda: False` hủy ghi âm an toàn, trả về `None`.

### 3. Kết quả kiểm thử Batch 2
1. **Targeted phrase duration tests:**
   ```powershell
   & 'AI ADAM/venv/Scripts/python.exe' -m pytest Audio_service/tests/test_phrase_duration.py -v
   ```
   *Kết quả:* `4 passed in 1.25s` (Exit code: 0).

2. **Full Audio service test suite:**
   ```powershell
   & 'AI ADAM/venv/Scripts/python.exe' -m pytest Audio_service/tests -q
   ```
   *Kết quả:* `124 passed, 6 subtests passed in 6.82s` (Exit code: 0).

3. **Backend targeted regressions regression check:**
   ```powershell
   $env:PYTHONPATH='D:\robot_service\AI ADAM;D:\robot_service\AI ADAM\src'; $env:PYTHONIOENCODING='utf-8'; & 'AI ADAM/venv/Scripts/python.exe' -m pytest 'AI ADAM/tests/test_e2e_la1_regressions.py' 'AI ADAM/tests/test_source_grounding.py' 'AI ADAM/tests/test_retrieval_source_policy.py' 'AI ADAM/tests/test_voice_query_lifecycle.py' 'AI ADAM/tests/test_voice_listener.py' -q
   ```
   *Kết quả:* `152 passed, 1 skipped, 2 warnings in 1.84s` (Exit code: 0).

4. **Offline evidence parser self-check:**
   ```powershell
   & 'AI ADAM/venv/Scripts/python.exe' tools/e2e_la1_evidence.py --self-check
   ```
   *Kết quả:* `self-check OK` (Exit code: 0).

5. **Kiểm tra định dạng git:**
   ```powershell
   git diff --check
   ```
   *Kết quả:* Exit code 0, không có trailing whitespace hay conflict markers.

---

## 4. Tổng kết Tiêu chí Nghiệm thu
- **S1:** Đã giải quyết xong; prompt không còn tiêm định chế, OutputGuard vẫn chặn mọi tuyên bố định chế không có context.
- **S2:** Đã giải quyết xong; tăng trần speech duration lên 30s giúp câu hỏi dài > 15s không bị cắt làm 2 WAV, trần 30s vẫn chặn an toàn, VAD silence 2.2s giữ nguyên.
- Không deploy live, không sửa phần cứng, không gọi subagent khác. Sẵn sàng bàn giao cho Codex kiểm thử cuối.
