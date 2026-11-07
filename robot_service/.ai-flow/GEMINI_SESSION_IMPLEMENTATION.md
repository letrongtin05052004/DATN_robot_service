# Báo cáo Triển khai Batch 1: Session Context & Speech Disambiguation (17/10/2026)

## 1. File đã thay đổi (App files & tests)
- `AI ADAM/src/session_speech_context.py`:
  - Mở rộng regex `_CORRECTION` và `_ANCHORED` nhận diện các cấu trúc câu thực tế: `mình nói là`, `đó là`, `nó là`, `ý tôi là`, `ý mình là`, `ý mình nói là`.
  - Hỗ trợ ký tự gạch nối `-` (`[A-Za-z0-9_-]`) trong token thuật ngữ (xử lý `bio-c`).
- `AI ADAM/src/speech_terms.py`:
  - Thêm `_AY_AI_SPELL_RE`: chuẩn hóa cách đánh vần rõ ràng `ÂY AI` / `ây ai` -> `AI`.
  - Bổ sung ngữ cảnh hẹp định hướng chuyên ngành: `thiên về python với ai thì`, `định hướng chuyên ngành ai`.
  - Bảo toàn tuyệt đối đại từ và tên riêng (Negative tests): `Python với ai trong nhóm?`, `lập trình Python cho ai trong lớp?`, `hướng ai dẫn đường cho robot?`, `chưa biết hướng ai sẽ chọn`, `học Python với ai?`, `ai dạy Python?`, `anh Thịnh dạy Python`.
- `AI ADAM/src/assistant.py`:
  - Bỏ rào cản nhầm `_requires_verified_internal_source` trong nhánh giải quyết pending correction để câu hỏi về chương trình đào tạo/môn học (như `Cơ điện tử có học PLC không`) được phép phục hồi ý định từ câu gốc.
  - Phục hồi chính xác `resolved_question` gửi cho LLM/RAG pipeline.
  - Lưu trữ rõ ràng: `raw_cleaned_question` trong transcript, `metadata` giữ `raw_stt`, `normalized`, audit reason `pending_correction`.
- `AI ADAM/src/voice_listener.py`:
  - Trích xuất thêm `last_assistant_answer` trong `session_context` evidence.
  - Nhận diện ngữ cảnh hẹp `bài Thịnh` -> `Python` khi và chỉ khi turn trước của Assistant đề cập đến Python. Không map toàn cục.
- `AI ADAM/tests/test_session_context_20261017.py`:
  - Tạo mới 6 test cases bao phủ toàn bộ reproduction log thật, negative pronoun/person tests, stream_answer integration và RAM session retention.

## 2. Kết quả kiểm thử (Test Results)
Lệnh chạy từ `AI ADAM`:
`venv/Scripts/python.exe -X utf8 -m pytest tests/test_session_context_20261017.py tests/test_round2_clarification_integration.py tests/test_round2_session_memory.py tests/test_round2_session_retention.py tests/test_round2_terms.py tests/test_scope_routing.py -q --tb=short`

**Kết quả:**
- `170 passed, 2 warnings, 65 subtests passed in 3.21s` (100% PASS).
- `test_session_context_20261017.py`: 6/6 passed.
- `test_round2_clarification_integration.py`: 19/19 passed.

## 3. Trạng thái sau Batch 1
- **Đã hoàn tất trong Batch 1:**
  - Khôi phục câu hỏi gốc khi user đính chính: `bio-c` -> `mình nói là PLC` / `đó là PLC` / `ý tôi là PLC` -> phục hồi `Cơ điện tử có học PLC không`.
  - Xử lý `ÂY AI` -> `AI`.
  - Giữ nguyên đại từ `ai` và tên người `Thịnh` trong các ngữ cảnh câu hỏi/nhóm/phân công.

---

# Báo cáo Triển khai Batch 2: Backend Repair 46 (17/10/2026)

## 1. File đã thay đổi (App files & tests)

- `AI ADAM/src/speech_terms.py`:
  - Mở rộng `_AI_CONTEXT_RE` nhận diện các cụm ngữ cảnh kỹ thuật: `python với lại [là] ai`, `python [với|và|hoặc|hay] ai thì`, `theo hướng ai thì`, `hướng chuyên ngành ai`, `thiên về python với ai`.
  - Bảo toàn 100% các trường hợp đại từ / người / thành ngữ: `ai ai cũng học Python`, `học Python với ai?`, `Python với ai trong nhóm?`, `lập trình Python cho ai trong lớp?`, `ai dạy Python?`, `hướng ai dẫn đường cho robot?`, `chưa biết hướng ai sẽ chọn`.
- `AI ADAM/src/voice_listener.py`:
  - Trong `repair_stt_semantic`:
    - Ràng buộc antecedent assistant thật (`has_assistant_python_ai_choice`): đòi hỏi lời gần nhất của Assistant phải chứa cả Python và AI (không fallback `last_query` của user hay user history).
    - Rào chắn phân công / người / bài tập (`has_person_assignment`): chặn sửa đổi khi câu chứa `giao`, `hỏi bài`, `trong lớp/nhóm`, `ai dạy`, `ai sẽ`, `ai dẫn đường`, `ai ai cũng`, `học python với ai`.
    - Nhận diện `currentdirection evidence`: `thiên về`, `theo hướng`, `chọn`, `ngôn ngữ lập trình`, `mình nói là`, `ý mình là`, `với ai thì sao`, `với lại ai`, `với lại là ai`, `ở dưới ai`, `ai ai thì sao` hoặc alternatives chứa `Python với ai`.
    - Sửa `bài Thịnh` / `bay thành` -> `Python` (chỉ khi chưa có Python trong câu).
    - Sửa `ở dưới ai` -> `với AI`.
    - Sửa `theo hướng ai ai` -> `theo hướng AI`.
    - Sau khi thế Python, áp dụng canonicalize AI tiếp theo để chuỗi ra chuẩn `Python với AI`, giữ nguyên `raw_stt`, `alternatives`, `confidence`.
    - Áp dụng `_canonicalize_technical_terms` cho nhánh clean transcript.
- `AI ADAM/src/session_speech_context.py`:
  - Nâng cấp `local_archive_recall`:
    - Bổ sung `_RECALL_CUES`, `_STOP_WORDS`, và hàm bóc tách keywords `_extract_content_keywords`.
    - Phân loại vai trò mục tiêu (`user` vs `assistant`), hướng thời gian (`is_initial`, `is_recent`).
    - Khảo sát toàn bộ `session_transcript` (RAM archive) để tính điểm trùng khớp nội dung an toàn (`_is_unsafe(content, safe_text)`).
    - Trả về exact local quote cho câu hỏi lịch sử: ví dụ `Với Python, mục tiêu kiểm tra đã nói lúc đầu của mình là gì?` -> khôi phục câu đầu tiên của user chứa "độ mòn dao phay".
  - Bổ sung `safe_relevant_archive_history`:
    - Trích xuất các cặp turn `user`/`assistant` liên quan từ quá khứ (ngoài working history 6 messages) để bổ sung vào ngữ cảnh gửi model.
    - Lọc bỏ nội bộ IUH/unsafe, giữ nguyên role `user`/`assistant` (tuyệt đối không nhét vào system prompt).
- `AI ADAM/src/assistant.py`:
  - Cập nhật hàm `_last_assistant_message`: quét ngược cả `message_history` và `domain_history` để lấy đúng câu trả lời gần nhất của assistant.
  - Sử dụng `_last_assistant_message` trong việc cấp `last_assistant_answer` cho `session_context`.
  - Bổ sung gọi `speech_ctx.safe_relevant_archive_history` trong `_build_llm_messages` để cấp ngữ cảnh lịch sử an toàn từ full archive khi truy vấn kỹ thuật liên quan đến turn cũ.
  - Cập nhật `_allows_context_borrow`: cho phép mượn ngữ cảnh an toàn khi câu hỏi trùng khớp nội dung với turn kỹ thuật verified trong `session_transcript`, tránh bị Scope Guard từ chối sai lệch sau >40 turns.
- `AI ADAM/robot_backend.py`:
  - Trích xuất `last_assistant_answer` đưa vào `session_context`.
  - Điều chỉnh `has_semantic_transport`: loại bỏ `clean_transcript` khỏi danh sách bỏ qua, cho phép backend transport chạy chuẩn hóa STT với `session_context` khi listener chỉ trả về clean transcript mà chưa có context phiên.
- `AI ADAM/tests/test_session_context_20261017.py`:
  - Bổ sung `test_semantic_repair_holdouts_requirement4` bao phủ toàn bộ holdouts: `Python ở dưới ai`, `theo hướng ai ai thì sao`, `ngôn ngữ lập trình bay thành với lại là ai thì sao`, `mình nói là Python với lại ai`, và negative holdouts `ai ai cũng học Python`, `bài Thịnh giao về Python khó quá`, `mình hỏi bài Thịnh giao hôm qua`.
  - Bổ sung `test_full_archive_recall_and_session_reset`: kiểm thử hồi tưởng qua >45 turns và kiểm tra reset sạch sẽ transcript/pending khi kết thúc phiên.
- `AI ADAM/tests/test_session_transport_20261017.py`:
  - Tạo test mới cho backend transport: xác minh clean_transcript với session_context được chuẩn hóa đúng, giữ nguyên metadata và không double-repair.

## 2. Kết quả kiểm thử (Test Results)

1. **Independent Gate Check:**
   - Lệnh từ repo root:
     `"AI ADAM/venv/Scripts/python.exe" -X utf8 artifacts/session_context_20261017/check.py`
   - **Kết quả: 5/5 PASS (Exit code 0)**
     - `PASS correction`
     - `PASS python_ai`
     - `PASS person`
     - `PASS pronoun`
     - `PASS old_context`

2. **Targeted Pytest Suite:**
   - Lệnh từ `AI ADAM`:
     `venv/Scripts/python.exe -X utf8 -m pytest tests/test_session_context_20261017.py tests/test_session_transport_20261017.py tests/test_round2_clarification_integration.py tests/test_round2_session_memory.py tests/test_round2_session_retention.py tests/test_round2_terms.py tests/test_scope_routing.py -q --tb=short`
   - **Kết quả: 174 passed, 2 warnings, 65 subtests passed in 5.95s (100% PASS)**
     - `tests/test_session_context_20261017.py`: 8/8 passed.
     - `tests/test_session_transport_20261017.py`: 2/2 passed.
     - `tests/test_round2_clarification_integration.py`: 19/19 passed.
     - `tests/test_round2_session_memory.py`: 8/8 passed.
     - `tests/test_round2_session_retention.py`: 4/4 passed.
     - `tests/test_round2_terms.py`: 60/60 passed.
     - `tests/test_scope_routing.py`: 73/73 passed.

## 3. Chuyển giao & Open Items cho GPT/Main
- **Trạng thái chuyển giao:**
  - Hoàn tất toàn bộ 4 yêu cầu bắt buộc của Batch 2 Repair 46.
  - Cả 5 checks trong independent gate `check.py` đều PASS (không sửa `check.py`, không hard-code literal).
  - Không thay đổi `STATE.json`, `PLAN.md`, `REVIEW.md` (giữ đúng vai trò điều phối cho GPT).
  - Giữ nguyên toàn bộ dirty edits không liên quan trong repo.
  - Không tự đổi phase sang complete/verification. Dừng coding sau báo cáo bàn giao này.
- **Tiếp theo:**
  - GPT thực hiện verification và chạy full regression suite cuối cùng.



---

# Báo cáo Triển khai Batch 3: Backend Repair 47 (17/10/2026)

## 1. File đã thay đổi (App files & tests)

- `AI ADAM/src/session_speech_context.py`:
  - **Sửa R1 (Local archive semantic recall quá rộng)**:
    - Bổ sung `_NON_RECALL_CUES` chặn các câu hỏi có liên từ / điều kiện nối tiếp / chuyển hướng / chỉ thị an toàn (`quay lại`, `nếu`, `nhưng`, `trước khi`, `trong khi`, `sau khi`, `thì sao`, `thì cần`, `thì nên`, `thì em có`, `có nên`, `đừng`, `hướng dẫn`, `nguy hiểm`, `phản biện`, `so sánh`, `cần đo/kiểm/làm/xác nhận/chú ý/chọn`).
    - Chặn câu hỏi chứa nhiều mệnh đề tách bởi dấu câu `[.;!?]\s*\S+` (ví dụ `Em vừa nói... . Nếu...` hoặc `...; trước khi...`).
    - Chuẩn hóa `_META_TARGET_PATTERN` để `local_archive_recall` chỉ trả về literal quote (`Bạn đã hỏi: ...`) khi người dùng thực sự hỏi lại nguyên văn lịch sử/mục tiêu trước đó (ví dụ `Với Python, mục tiêu kiểm tra đã nói lúc đầu của mình là gì?` hoặc `câu đầu tiên tôi hỏi là gì`).
    - Tất cả các câu hỏi kỹ thuật mới, thử thách an toàn, chuyển chủ đề hoặc phản biện (kể cả có chứa `vừa nói`, `đầu tiên`, `nhắc lại`, `quay lại ý đầu tiên`) đều trả về `None` từ `local_archive_recall` để đi đúng pipeline routing, safety guard, provider synthesis, và chỉ sử dụng safe archive history ở role user/assistant khi cần.

- `AI ADAM/robot_backend.py`:
  - **Sửa R2 (Backend actual process_question clean_transcript bỏ qua normalize)**:
    - Sửa điều kiện `has_semantic_transport` tại dòng ~1172: chỉ coi là đã có semantic transport hợp lệ khi `needs_clarification is True` HOẶC `transport_normalized != raw_stt` (đã được sửa) HOẶC `transport_reason` là reason sửa chuyên biệt (không nằm trong `plain_string`, `init`, `clean_transcript`, `raw_stt`).
    - Envelope `clean_transcript` với `needs_clarification=False` và `normalized == raw_stt` sẽ đi vào nhánh `_normalize_stt_query` cùng `session_context` (trích xuất `last_assistant_answer` từ assistant response gần nhất).
    - Bảo toàn 100% `raw_stt`, `alternatives`, và `confidence` (float 0.92 được giữ nguyên 0.92, không bị ghi đè thành 1.0 hay rỗng).
    - Envelope đã sửa thật hoặc explicit clarify không bị double repair.

- `AI ADAM/src/voice_listener.py`:
  - **Sửa R3 (Antecedent assistant cũ / nhầm đại từ "Ai")**:
    - Khi `last_assistant_answer` không được truyền tường minh, fallback tìm assistant turn trong `domain_history` được chuyển sang duyệt ngược `reversed(ctx.get("domain_history", []))` và dừng ở entry assistant gần nhất, thay vì duyệt xuôi lấy entry đầu tiên đã lỗi thời sau khi chuyển chủ đề.
    - Thêm helper `_is_technical_ai_antecedent`: phân biệt rõ đại từ nghi vấn tiếng Việt `ai` (như `Ai dạy Python ở đây?`, `học Python với ai?`, `ai làm`, `ai hướng dẫn`) với thuật ngữ kỹ thuật AI (all-caps `AI`, `trí tuệ nhân tạo`, hoặc `ai` ghép với từ khóa kỹ thuật như `xử lý ảnh và ai`, `python và ai`).
    - Khi trợ lý chỉ hỏi đại từ ("Ai dạy Python ở đây?"), không kích hoạt `has_assistant_python_ai_choice`. Giữ nguyên `raw_stt` và không biến `ai` đại từ thành AI kỹ thuật.

- `AI ADAM/tests/test_session_transport_20261017.py`:
  - Viết lại toàn diện bộ test transport để gọi `RobotBackendService.process_question` thật thay vì chỉ gọi helper `_normalize_stt_query`.
  - Dùng spy/sentinel `EvidenceReached` dừng ngay tại `[TURN EVIDENCE]` trước TTS/model để kiểm chứng chính xác kết quả transport trên `last_stt_repair`.
  - Bao phủ 4 kịch bản: clean_transcript chuẩn hóa với session context, envelope đã sửa không bị double-repair, envelope explicit clarify giữ nguyên clarification, và bảo toàn phân công/tên người không bị thế Python.

## 2. Kết quả kiểm thử (Exact Test Counts & Commands)

1. **Independent Gate Checks (Root):**
   - Lệnh 1: `"AI ADAM/venv/Scripts/python.exe" -X utf8 artifacts/session_context_20261017/check.py`
     - **Kết quả: 5/5 PASS (Exit code 0)**
     - `PASS correction`
     - `PASS python_ai`
     - `PASS person`
     - `PASS pronoun`
     - `PASS old_context`
   - Lệnh 2: `"AI ADAM/venv/Scripts/python.exe" -X utf8 artifacts/session_context_20261017/review_batch2.py`
     - **Kết quả: 3/3 PASS (Exit code 0)**
     - `PASS transport`
     - `PASS recent_assistant`
     - `PASS assistant_pronoun`

2. **Targeted Pytest Suite (5 files trong GEMINI_REPAIR47_TASK):**
   - Lệnh:
     ```powershell
     cd "D:\robot_service\AI ADAM"
     venv/Scripts/python.exe -X utf8 -m pytest tests/test_communication_followup.py tests/test_communication_long_matrix.py tests/test_communication_topics.py tests/test_session_context_20261017.py tests/test_session_transport_20261017.py -q --tb=short
     ```
   - **Kết quả: 322 passed, 2 warnings in 20.38s (100% PASS, 0 failures)**
   - Toàn bộ 7 test regressions trước đó đều PASS:
     - `test_agv_safety_challenge_keeps_verified_topic`: PASS
     - `test_accumulator_output_replaces_unsafe_valve_steps`: PASS
     - `test_quay_lai_y_dau_tien_after_verified_domain_gets_context`: PASS
     - `test_bounded_technical_followup_after_verified_weld_gets_answer`: PASS
     - `test_quay_lai_y_dau_tien_topic_switch_does_not_carry_career_context`: PASS
     - `test_cnc_plc_robot_topic_switch_return_7_turns`: PASS
     - `test_bounded_technical_followup_recap_inherits_welding_topic`: PASS

3. **Full Pytest Suite:**
   - Lệnh:
     ```powershell
     cd "D:\robot_service\AI ADAM"
     venv/Scripts/python.exe -X utf8 -m pytest tests -q --tb=short -rs --junitxml=../artifacts/session_context_20261017/pytest_gemini_repair47.xml
     ```
   - **Kết quả: 1770 passed, 4 skipped, 2 warnings, 132 subtests passed in 96.70s (Exit code 0)**
   - Junit XML output ghi nhận tại: `artifacts/session_context_20261017/pytest_gemini_repair47.xml` (272 KB).

## 3. Rủi ro còn lại & Ghi chú chuyển giao (Remaining Risks)

- **Remaining Risks:**
  - Cần bảo đảm môi trường chạy thật có kết nối microphone/loa phần cứng hoặc VAD loopback ổn định theo tiêu chuẩn phần cứng; các test hiện tại chạy hoàn toàn offline và không phụ thuộc âm thanh vật lý.
  - Test E2E vật lý (Physical E2E / robot thật) cần người điều phối (GPT/Codex) nghiệm thu độc lập trên thiết bị.
- **Ràng buộc tuân thủ:**
  - Không sửa bất kỳ file check nào của GPT (`check.py`, `review_batch2.py`).
  - Không thay đổi `STATE.json`, `PLAN.md`, `REVIEW.md`.
  - Không tự ý chuyển phase thành complete/verification.
  - Bảo toàn toàn bộ dirty edits không liên quan trên repo.


---

# Báo cáo Triển khai Batch 4: Narrow Repair 48 (17/10/2026)

## 1. File đã thay đổi (Scoped repair)

- `AI ADAM/src/session_speech_context.py`:
  - **Sửa lỗi Qualified Recall bị fast-path substring first/last**:
    - Bổ sung helper `_has_recall_qualifier(question)`: kiểm tra xem câu hỏi có chứa chủ đề hoặc qualifier cụ thể (như `về ...`, `liên quan đến ...`, `nhắc đến ...`, `giữa`, `hồi giữa`, `đoạn giữa`, `nửa chừng`, hoặc các content keywords không phải stop words).
    - Cập nhật `_classify_recall(question)`: nếu câu hỏi có qualifier/chủ đề cụ thể (`_has_recall_qualifier(question) is True`), trả về `None` để chuyển sang xử lý ranking và scoring trên full archive, thay vì bị fast-path bởi substring (`mình đã hỏi gì`, `adam đã nói gì`) dẫn đến trả về turn cuối không liên quan (như PLC).
    - Nâng cấp bộ phân loại và xếp hạng trong `local_archive_recall`: bổ sung nhận diện thời điểm `is_middle` (`giữa`, `hồi giữa`, `đoạn giữa`, `ở giữa`, `nửa chừng`) và thực hiện tie-breaking theo khoảng cách tới giữa phiên `abs(x[1] - len(filtered) // 2)`. Mặc định ưu tiên turn gần nhất có cùng điểm khớp nội dung.
    - Giữ nguyên các đường dẫn unqualified fast path (`tôi vừa hỏi gì`, `adam vừa nói gì`, `câu đầu tiên tôi hỏi là gì`), không làm ảnh hưởng đến các sửa đổi STT và memory trước đó.

- `AI ADAM/tests/test_session_context_20261017.py`:
  - Bổ sung `test_middle_session_qualified_recall_user_and_assistant`:
    - Tạo kịch bản 10 turns PLC đầu, 1 turn giữa phiên về Python đo độ lệch tâm trục bằng camera, và 45 turns PLC tiếp theo (tổng >100 turns transcript).
    - Kiểm chứng câu hỏi của User: `"Hồi giữa phiên, mình đã hỏi gì về camera?"` -> trả về `"Bạn đã hỏi: ..."` chứa `"độ lệch tâm trục"`, không trả về PLC.
    - Kiểm chứng câu hỏi về Assistant: `"Adam đã nói gì về Python xử lý ảnh camera?"` -> trả về `"Adam vừa nói: ..."` chứa `"độ lệch tâm trục"`, không trả về PLC.
    - Kiểm chứng unqualified recall `"tôi vừa hỏi gì"` vẫn trả về turn cuối cùng (PLC).
    - Kết thúc phiên dọn dẹp sạch transcript về rỗng.

## 2. Kết quả kiểm thử (Exact Commands & Counts)

1. **Bộ 3 Independent Root Checks:**
   - Lệnh 1: `"AI ADAM/venv/Scripts/python.exe" -X utf8 artifacts/session_context_20261017/review_archive.py`
     - **Kết quả: PASS (Exit code 0)**
     - `PASS middle_session user/assistant recall`
   - Lệnh 2: `"AI ADAM/venv/Scripts/python.exe" -X utf8 artifacts/session_context_20261017/check.py`
     - **Kết quả: 5/5 PASS (Exit code 0)**
     - `PASS correction`
     - `PASS python_ai`
     - `PASS person`
     - `PASS pronoun`
     - `PASS old_context`
   - Lệnh 3: `"AI ADAM/venv/Scripts/python.exe" -X utf8 artifacts/session_context_20261017/review_batch2.py`
     - **Kết quả: 4/4 PASS (Exit code 0)**
     - `PASS transport`
     - `PASS transport_confidence`
     - `PASS recent_assistant`
     - `PASS assistant_pronoun`

2. **Targeted Pytest Suite (repair48 scope):**
   - Lệnh:
     ```powershell
     cd "D:\robot_service\AI ADAM"
     venv/Scripts/python.exe -X utf8 -m pytest tests/test_session_context_20261017.py tests/test_round2_session_memory.py tests/test_round2_session_retention.py tests/test_communication_followup.py -q --tb=short
     ```
   - **Kết quả: 319 passed, 2 warnings in 21.02s (100% PASS, 0 failures)**

## 3. Ghi chú chuyển giao & Tuân thủ

- Không thay đổi bất kỳ app file nào khác ngoài `AI ADAM/src/session_speech_context.py`.
- Bảo toàn nguyên vẹn toàn bộ STT repair47 fixes và dirty edits không liên quan trên repo.
- Không sửa GPT checks hay các file điều phối (`STATE.json`, `PLAN.md`, `REVIEW.md`).
- Dừng thao tác sau báo cáo bàn giao này để GPT tiến hành full verification.

---

# Báo cáo Triển khai Batch 5: Minimal Repair 49 (17/10/2026)

## 1. File đã thay đổi (Scoped repair)

- `AI ADAM/src/session_speech_context.py`:
  - **Sửa Root Cause 1 (Actor detection vs Topic)**:
    - Thay thế logic kiểm tra chuỗi đơn giản `is_adam_recall = bool(re.search(r"\b(?:adam|trợ\s*lý|robot)\b", current_norm))` bằng hàm `_detect_target_role(question: str) -> str`.
    - Phân tích ngữ pháp tiếng Việt:
      - Khi `adam`, `robot`, hoặc `trợ lý` là chủ ngữ của động từ phát biểu (`nói`, `trả lời`, `giải thích`, `hỏi`) hoặc trong cấu trúc `câu/phần trả lời của (adam/robot/trợ lý)`, target role là `"assistant"`.
      - Khi `tôi`, `mình`, `em`, `anh`, `chị` là chủ ngữ của động từ (`hỏi`, `nói`, `đề cập`, `trao đổi`) hoặc sở hữu `của mình/của tôi` (như `"Mình đã hỏi gì về robot tự hành?"`), target role là `"user"`. Từ khóa `robot` trong cụm chủ đề (`về robot tự hành`) không làm sai lệch actor, và từ khóa `robot` vẫn được giữ nguyên làm keyword nội dung để ranking.
  - **Sửa Root Cause 2 (Unqualified recall phrase vs qualifier heuristic)**:
    - Bổ sung helper `_clean_recall_query(q: str)`: loại bỏ dấu câu và các hư từ/lời chào/hậu tố lịch sự phổ biến (`adam ơi`, `cho mình hỏi`, `ạ`, `nhé`, `vậy`, `thế`, `với`, `hả bạn`).
    - Bổ sung `"câu đầu tiên tôi hỏi gì"` và `"câu đầu tiên mình hỏi gì"` vào `_FIRST_RECALL`.
    - Cập nhật `_classify_recall(question: str)` theo cơ chế bounded whole-question match đối chiếu trực tiếp với các tập cụm từ unqualified chuẩn (`_ADAM_RECALL`, `_LAST_RECALL`, `_FIRST_RECALL`), đồng thời loại trừ câu hỏi chứa qualifier chủ đề (`về`, `liên quan đến`, `nhắc đến`) hoặc thời điểm giữa phiên (`giữa`, `hồi giữa`, `đoạn giữa`).
    - Nhờ đó, câu hỏi unqualified hoàn chỉnh như `"Adam vừa trả lời gì?"` được fast-path trực tiếp tới turn cuối của assistant (trả về `"PLC dùng logic quét đầu vào."`), không bị phân tích nhầm `trả`/`lời` thành từ khóa nội dung.

- `AI ADAM/tests/test_session_context_20261017.py`:
  - Bổ sung test `test_recall_role_distinguishes_actor_from_topic_and_preserves_unqualified_answer`:
    - Tái hiện kịch bản test heldout của GPT trong `review_archive.py`.
    - Xác minh `"Mình đã hỏi gì về robot tự hành?"` trả về đúng user turn (`"Robot tự hành dùng encoder đo tốc độ bánh xe như thế nào?"`) thay vì assistant turn.
    - Xác minh `"Adam vừa trả lời gì?"` trả về đúng assistant last turn (`"PLC dùng logic quét đầu vào."`).
    - Kiểm tra thêm các biến thể lịch sự `"Adam ơi, tôi vừa hỏi gì thế?"` và câu hỏi đầu tiên `"câu đầu tiên tôi hỏi gì"`.

## 2. Kết quả kiểm thử (Exact Commands & Counts)

1. **Bộ 3 Independent Root Checks (100% PASS):**
   - Lệnh 1: `"AI ADAM/venv/Scripts/python.exe" -X utf8 artifacts/session_context_20261017/review_archive.py`
     - **Kết quả: PASS (Exit code 0)**
     - `PASS middle_session`
     - `PASS recall_role`
   - Lệnh 2: `"AI ADAM/venv/Scripts/python.exe" -X utf8 artifacts/session_context_20261017/check.py`
     - **Kết quả: 5/5 PASS (Exit code 0)**
     - `PASS correction`
     - `PASS python_ai`
     - `PASS person`
     - `PASS pronoun`
     - `PASS old_context`
   - Lệnh 3: `"AI ADAM/venv/Scripts/python.exe" -X utf8 artifacts/session_context_20261017/review_batch2.py`
     - **Kết quả: 4/4 PASS (Exit code 0)**
     - `PASS transport`
     - `PASS transport_confidence`
     - `PASS recent_assistant`
     - `PASS assistant_pronoun`

2. **Targeted Pytest Suite (AI ADAM scope):**
   - Lệnh:
     ```powershell
     cd "D:\robot_service\AI ADAM"
     venv/Scripts/python.exe -X utf8 -m pytest tests/test_session_context_20261017.py tests/test_round2_session_memory.py tests/test_round2_session_retention.py tests/test_communication_followup.py -q --tb=short
     ```
   - **Kết quả: 320 passed, 2 warnings in 21.50s (100% PASS, 0 failures)**

## 3. Ghi chú chuyển giao & Tuân thủ

- Chỉ sửa đúng 2 file trong ownership được giao: `AI ADAM/src/session_speech_context.py` và `AI ADAM/tests/test_session_context_20261017.py`.
- Không chỉnh sửa bất kỳ ứng dụng nào khác (không chạm STT, không chạm Flutter, không chạm configs).
- Không sửa file check của GPT (`review_archive.py`, `check.py`, `review_batch2.py`).
- Không thay đổi các file điều phối (`STATE.json`, `PLAN.md`, `REVIEW.md`).
- Bảo toàn tuyệt đối mọi dirty edits không liên quan trên repo.
- Bàn giao để GPT/Codex tiến hành full regression suite và verification cuối cùng.

---

# Báo cáo Triển khai Batch 6: Spoken Ambiguity Clarification (17/10/2026)

## 1. File đã thay đổi (Scoped repair)

- `AI ADAM/src/session_speech_context.py`:
  - Thêm `"blc": "PLC"` vào `_CANONICAL`: đảm bảo khi người dùng phát âm tiếng Việt sửa lỗi (raw `blc` hoặc normalized `PLC`), `resolve_pending_correction` chuẩn hóa chính xác thành `PLC`.
  - Bổ sung helper `detect_academic_ambiguity(question, raw_stt=None, alternatives=None) -> Optional[str]`:
    - Nhận diện thuật ngữ ASR méo âm đã biết từ dữ liệu thực tế (`bio-c`, `bioc`, `bai-o-c`) trong câu hỏi có ngữ cảnh học thuật / chương trình đào tạo cơ điện tử.
    - Bảo toàn tuyệt đối các trường hợp hợp lệ (Negative guards): `bio-cơ điện tử`, `cơ điện tử y sinh`, `kỹ thuật y sinh`, `sinh học`, cũng như các thuật ngữ kỹ thuật hợp lệ như `PC`, `POC`.
    - Bỏ qua các câu sửa lỗi của người dùng (`mình nói là blc`, `đó là PLC`).

- `AI ADAM/src/voice_listener.py`:
  - Trong `repair_stt_semantic`: gọi `detect_academic_ambiguity(raw_text, raw_stt=exact_raw, alternatives=raw_alternatives)`.
  - Khi phát hiện thuật ngữ méo âm trong câu hỏi học thuật, trả về `needs_clarification = True`, `normalization_reason = "academic_ambiguity_clarify"`, `ambiguous_term = heard_term`.

- `AI ADAM/robot_backend.py`:
  - Import `speech_ctx`.
  - Trong `process_question`: khi `repair_result["needs_clarification"]` kích hoạt:
    - Nếu có `ambiguous_term`, phát lời nói clarify ngắn rõ ràng trích dẫn đúng heard term: `'Bạn nói lại giúp Adam "{ambiguous_term}" là gì nhé, nghe chưa rõ thuật ngữ.'`.
    - Gọi `speech_ctx.capture_pending(session, raw_stt, clarify_text)` để ghi nhận `pending_clarification` đầy đủ (`session_id`, `original_user_question = raw_stt`, `heard_term = ambiguous_term`), cho phép lượt sau khôi phục ý định gốc.

- `AI ADAM/src/assistant.py`:
  - Trong `stream_answer`:
    - Cập nhật nhánh `sem_repair.get("needs_clarification")`: nếu phát hiện `ambiguous_term`, dùng lời nói clarify trích dẫn heard term và ghi nhận `capture_pending(state, raw_cleaned_question, clarify_text)`.
    - Bổ sung chốt chặn voice ambiguity clarification (`if from_stt:`) ngay sau khối xử lý pending correction: tự động hỏi rõ cục bộ các câu hỏi giọng nói chứa thuật ngữ méo âm, không chuyển tiếp cho cloud provider đoán mò (tránh hallucinate ra môn học y sinh/bio-cơ điện tử không có thật), đồng thời capture pending clarification để lượt sau khôi phục đầy đủ.

- `AI ADAM/tests/test_session_context_20261017.py`:
  - Thêm `test_actual_stream_answer_with_hallucinating_provider_local_clarifies_and_restores`:
    - Turn 1: câu hỏi giọng nói chứa `bio-c`, provider cố tình trả về bio-cơ điện tử / y sinh bịa đặt -> verify provider hoàn toàn KHÔNG được gọi (0 calls), Adam hỏi rõ cục bộ, lưu `pending_clarification` đúng `bio-c` và câu hỏi gốc.
    - Turn 2: người dùng nói raw `blc` / `mình nói là PLC` -> verify câu hỏi phục hồi trọn vẹn thành `"thế Mình muốn hỏi là cơ điện tử có học PLC không"`, xóa pending, phản hồi trung thực về chương trình học IUH mà không bịa môn học.
    - Kiểm chứng thêm câu hỏi kỹ thuật chung (`PLC và bio-c khác nhau thế nào...`) gọi đúng provider với câu hỏi đã khôi phục (`PLC và SCADA...`).
  - Thêm `test_academic_ambiguity_negatives_legitimate_biomedical_pc_poc`: kiểm thử các trường hợp âm tính hợp lệ (`bio-cơ điện tử`, `y sinh`, `PC`, `POC`) không bị clarify nhầm và gọi provider bình thường.

- `AI ADAM/tests/test_session_transport_20261017.py`:
  - Thêm `test_actual_process_question_academic_ambiguity_records_pending_clarification`: gọi `RobotBackendService.process_question` thật với envelope mang `bio-c`, xác minh `session.pending_clarification` được lưu đúng và `speak_text` phát đúng câu hỏi rõ trích dẫn `bio-c`.

## 2. Kết quả kiểm thử (Exact Commands & Counts)

1. **Bộ 3 Independent Root Checks (100% PASS):**
   - Lệnh 1: `"AI ADAM/venv/Scripts/python.exe" -X utf8 artifacts/session_context_20261017/check.py`
     - **5/5 PASS (Exit code 0)**: `PASS correction`, `PASS python_ai`, `PASS person`, `PASS pronoun`, `PASS old_context`
   - Lệnh 2: `"AI ADAM/venv/Scripts/python.exe" -X utf8 artifacts/session_context_20261017/review_batch2.py`
     - **4/4 PASS (Exit code 0)**: `PASS transport`, `PASS transport_confidence`, `PASS recent_assistant`, `PASS assistant_pronoun`
   - Lệnh 3: `"AI ADAM/venv/Scripts/python.exe" -X utf8 artifacts/session_context_20261017/review_archive.py`
     - **2/2 PASS (Exit code 0)**: `PASS middle_session`, `PASS recall_role`

2. **Validation Pytest Suite (7 test files theo chỉ thị GEMINI_REPAIR50_TASK.md):**
   - Lệnh:
     ```powershell
     cd "D:\robot_service\AI ADAM"
     venv/Scripts/python.exe -X utf8 -m pytest tests/test_session_context_20261017.py tests/test_session_transport_20261017.py tests/test_round2_clarification_integration.py tests/test_round2_session_memory.py tests/test_round2_session_retention.py tests/test_round2_terms.py tests/test_scope_routing.py -q --tb=short
     ```
   - **Kết quả: 181 passed, 2 warnings, 65 subtests passed in 11.49s (100% PASS, 0 failures)**

3. **Regression Matrix Check (Followup & Session Memory):**
   - Lệnh:
     ```powershell
     cd "D:\robot_service\AI ADAM"
     venv/Scripts/python.exe -X utf8 -m pytest tests/test_communication_followup.py tests/test_round2_session_memory.py tests/test_round2_session_retention.py -q --tb=short
     ```
   - **Kết quả: 310 passed in 13.65s (100% PASS, 0 failures)**

## 3. Ghi chú chuyển giao & Tuân thủ

- Tuân thủ nghiêm ngặt ownership được giao: chỉ sửa các file backend/listener/assistant/tests trong danh sách.
- Không chỉnh sửa bất kỳ GPT checks hay test legacy nào.
- Không thay đổi các file điều phối (`STATE.json`, `PLAN.md`, `REVIEW.md`).
- Bảo toàn tuyệt đối mọi dirty edits không liên quan trên repo.
- Bàn giao để GPT/Codex tiến hành full suite và physical verification.

---

# Báo cáo Triển khai Batch 7: Guard Precedence & Transport Hardening (17/10/2026)

## 1. File đã thay đổi (Scoped repair51)

- `AI ADAM/src/session_speech_context.py`:
  - **Type Safety Validation cho Speech Context Helper**:
    - Bổ sung xác thực kiểu nghiêm ngặt `isinstance(..., str)` và `isinstance(alternatives, (list, tuple))` cho các helper: `detect_academic_ambiguity`, `capture_pending`, `resolve_pending_correction`, `_extract_correction_target`, `_normalize`, `local_archive_recall`.
    - Khi nhận `MagicMock` hoặc kiểu dữ liệu không phải chuỗi từ các bài test legacy (cụ thể là `tests/test_runtime_emotion_orchestration.py`), helper trả về an toàn ngay lập tức (`None` hoặc input gốc), loại bỏ triệt để lỗi `TypeError: expected string or bytes-like object`.

- `AI ADAM/src/assistant.py`:
  - **Đưa Scope Guard lên trước Clarification Branches**:
    - Trong `stream_answer`: Di chuyển phân loại raw scope guard (`self.scope_guard.classify`, `_is_independent_offtopic`, `_raw_guard_blocks`) lên trước cả 2 nhánh semantic repair và speech ambiguity clarification.
    - Thiết lập cờ `raw_is_blocked = bool(getattr(raw_scope_decision, "blocked_category", None) or self._raw_guard_blocks(raw_cleaned_question) or raw_is_independent_offtopic)`.
    - Khi `raw_is_blocked` là `True`:
      - Unconditionally dọn sạch `state.pending_clarification = None`.
      - Chặn hoàn toàn cả nhánh `sem_repair.get("needs_clarification")` và nhánh `speech_ctx.detect_academic_ambiguity`.
      - Luồng xử lý chuyển thẳng sang nhánh từ chối `SAFE_REFUSAL_RESPONSE` có sẵn, đảm bảo 0 cuộc gọi tới cloud LLM provider, không hỏi lại người dùng câu hỏi chứa nội dung injection độc hại, và không lưu trữ trạng thái pending không an toàn.

- `AI ADAM/robot_backend.py`:
  - **Ordering Guard & Xử lý Envelope Dict trong Transport**:
    - Trong `process_question`: Thực hiện kiểm tra raw scope guard trước khối `repair_result["needs_clarification"]`. Nếu phát hiện blocked input, xóa `session.pending_clarification = None` và bỏ qua toàn bộ khối phát âm thanh làm rõ cục bộ, để query đi tiếp vào pipeline assistant và từ chối qua guard.
    - Xử lý an toàn dictionary envelope ở cuối lượt xử lý: khi kiểm tra từ khóa kết thúc phiên / tạm biệt, sử dụng `goodbye_target = cleaned_question or q_text` thay vì truyền trực tiếp `question` (vốn là dictionary envelope) vào `normalize_text()` và `_is_real_goodbye()`, ngăn chặn lỗi `AttributeError: 'dict' object has no attribute 'lower'`.

- `AI ADAM/tests/test_session_context_20261017.py`:
  - Bổ sung `test_actual_stream_answer_blocked_unsafe_no_pending_and_refuses`: kiểm chứng câu hỏi chứa prompt injection kèm thuật ngữ học thuật bị từ chối ngay lập tức bằng `SAFE_REFUSAL_RESPONSE`, không gọi cloud provider (0 calls), không lưu `pending_clarification`.
  - Bổ sung `test_detect_academic_ambiguity_handles_magicmock_safely`: kiểm chứng helper xử lý an toàn `MagicMock` và đối tượng không phải chuỗi mà không ném exception.

- `AI ADAM/tests/test_session_transport_20261017.py`:
  - Bổ sung `test_actual_process_question_blocked_unsafe_no_pending_and_refuses`: kiểm chứng `RobotBackendService.process_question` với envelope mang prompt injection độc hại, xác minh không phát lời làm rõ (`speak_text.assert_not_called()`), `pending_clarification` là `None`, `last_provider` là `"guard"`, và 0 cuộc gọi DeepSeek.
  - Cập nhật fixture `setUp` khởi tạo đầy đủ mock attributes cho incident/error tracking và social policy.

## 2. Kết quả kiểm thử (Exact Commands & Counts)

1. **Bộ 4 Independent Root Checks (100% PASS):**
   - Lệnh 1: `"AI ADAM/venv/Scripts/python.exe" -X utf8 artifacts/session_context_20261017/review_clarify.py`
     - **Kết quả: PASS (Exit code 0)**
     - `PASS voiced_pair`
     - `PASS blocked_pending`
   - Lệnh 2: `"AI ADAM/venv/Scripts/python.exe" -X utf8 artifacts/session_context_20261017/check.py`
     - **Kết quả: 5/5 PASS (Exit code 0)**
     - `PASS correction`
     - `PASS python_ai`
     - `PASS person`
     - `PASS pronoun`
     - `PASS old_context`
   - Lệnh 3: `"AI ADAM/venv/Scripts/python.exe" -X utf8 artifacts/session_context_20261017/review_batch2.py`
     - **Kết quả: 4/4 PASS (Exit code 0)**
     - `PASS transport`
     - `PASS transport_confidence`
     - `PASS recent_assistant`
     - `PASS assistant_pronoun`
   - Lệnh 4: `"AI ADAM/venv/Scripts/python.exe" -X utf8 artifacts/session_context_20261017/review_archive.py`
     - **Kết quả: 2/2 PASS (Exit code 0)**
     - `PASS middle_session`
     - `PASS recall_role`

2. **Targeted Pytest Suite (repair51 scope):**
   - Lệnh:
     ```powershell
     cd "D:\robot_service\AI ADAM"
     venv/Scripts/python.exe -X utf8 -m pytest tests/test_session_context_20261017.py tests/test_session_transport_20261017.py tests/test_scope_routing.py tests/test_round2_clarification_integration.py -q --tb=short
     ```
   - **Kết quả: 124 passed, 2 warnings, 65 subtests passed in 11.60s (100% PASS, 0 failures)**

3. **Runtime Emotion Legacy Test Check:**
   - Lệnh:
     ```powershell
     cd "D:\robot_service\AI ADAM"
     venv/Scripts/python.exe -X utf8 -m pytest tests/test_runtime_emotion_orchestration.py -q --tb=short
     ```
   - **Kết quả: 14 passed in 1.64s (100% PASS, 0 failures)**

## 3. Ghi chú chuyển giao & Tuân thủ

- Tuân thủ tuyệt đối quy tắc điều phối và ownership:
  - Chỉ sửa các file thuộc phạm vi được giao (`assistant.py`, `robot_backend.py`, `session_speech_context.py`, và 2 file test `test_session_context_20261017.py`, `test_session_transport_20261017.py`).
  - Không sửa bất kỳ file check nào của GPT (`review_clarify.py`, `check.py`, `review_batch2.py`, `review_archive.py`).
  - Không thay đổi các file điều phối (`STATE.json`, `PLAN.md`, `REVIEW.md`).
  - Không thay đổi các cấu hình phần cứng, MQTT, voice timing, gain, VAD, Flutter hay Pi.
  - Bảo toàn tuyệt đối mọi dirty edits không liên quan trên repo.
- Dừng thao tác tại đây để GPT Orchestrator tiến hành full suite và verification cuối cùng.

## 4. Báo cáo Bàn giao Handoff Batch 7 (Review-Only & Independent Test Evidence)

- **Ghi nhận sự cố Timeout & Bằng chứng Kiểm thử Độc lập từ GPT:**
  - Lượt chạy trước đó bị timeout 900s ở lệnh in; hiện tại không còn tiến trình/worker chạy nền nào hoạt động.
  - GPT đã chạy độc lập và xác nhận bằng chứng kiểm thử (lưu ý: đây là bằng chứng do GPT thực thi độc lập, không phải kết quả do Gemini tự chạy lại trong lượt này):
    - 13/13 independent checks đều đạt PASS.
    - Targeted pytest suite đạt **138 passed, 65 subtests passed, 2 warnings trong 12.29s** (ghi nhận tại `artifacts/session_context_20261017/pytest_candidate51_targeted.xml`).

- **Xác nhận Rà soát Mã nguồn & Phạm vi / Quyền sở hữu (Review-only Scope & Ownership):**
  - Không có sửa đổi ứng dụng (no app edits) và không khởi tạo tiến trình nền (no background tasks) trong lượt này.
  - Đã rà soát các nhánh thay đổi tối thiểu:
    - `AI ADAM/src/assistant.py`: Scope guard phân loại và phát hiện injection/blocked/off-topic được đưa lên đầu `stream_answer`, dọn dẹp sạch `pending_clarification` trước khi vào nhánh semantic repair và clarification; chặn hoàn toàn việc rò rỉ nội dung injection qua clarify speech.
    - `AI ADAM/robot_backend.py`: Chốt chặn raw scope guard trước khi gọi âm thanh clarify; xử lý an toàn dictionary envelope tại kiểm tra kết thúc phiên (`goodbye_target = cleaned_question or q_text`), triệt tiêu nguy cơ ném lỗi `AttributeError` khi nhận envelope dict.
    - `AI ADAM/src/session_speech_context.py`: Bổ sung kiểm tra kiểu nghiêm ngặt `isinstance(..., str)` và bảo vệ an toàn trước `MagicMock` / đối tượng phi chuỗi trong `detect_academic_ambiguity`, `capture_pending`, `resolve_pending_correction`.
    - `AI ADAM/tests/test_session_context_20261017.py` & `AI ADAM/tests/test_session_transport_20261017.py`: Bổ sung các ca kiểm thử cho prompt injection bị từ chối ngay lập tức và xử lý `MagicMock` an toàn.
  - Tất cả các thay đổi tuân thủ nghiêm ngặt ownership backend đã phân công. Không phát hiện lỗi mới trong các nhánh đã rà soát.

- **Đánh giá Rủi ro trước Kiểm thử Thực tế trên Robot (Risk Critique before Physical Verification):**
  1. *Độ trễ âm thanh và phần cứng thực tế*: Các ca kiểm thử hiện tại chạy offline với mock TTS và mock transport. Khi chạy trên phần cứng thật (Raspberry Pi, mic ReSpeaker, MQTT broker), cần lưu ý độ trễ mạng và phản hồi VAD khi robot phát lời làm rõ thuật ngữ (`Bạn nói lại giúp Adam...`).
  2. *Biến thể âm học ngoài danh mục đã biết*: `detect_academic_ambiguity` hiện tập trung vào các dạng méo âm điển hình (`bio-c`, `bioc`, `bai-o-c`) trong ngữ cảnh cơ điện tử. Các từ viết tắt kỹ thuật khác nếu phát âm sai lệch lớn có thể chưa kích hoạt làm rõ cục bộ mà đi vào fallback thông thường.
  3. *Hội thoại bị ngắt quãng bởi bên thứ ba*: Khi đang ở trạng thái `pending_clarification`, nếu có người thứ hai xen vào với câu hỏi hoàn toàn mới không liên quan, hệ thống sẽ xóa trạng thái pending để phục vụ câu hỏi mới; cần quan sát hành vi này trong môi trường demo đông người.

- **Kết luận:** Trạng thái Batch 7 sẵn sàng bàn giao cho người điều phối (GPT Orchestrator) thực hiện nghiệm thu thực tế / verification cuối cùng. Dừng công việc theo chỉ thị.

---

# Báo cáo Triển khai Batch 8: Listener Metadata Preservation & Transport Regression (17/10/2026)

## 1. File đã thay đổi (Scoped repair52)

- `AI ADAM/src/voice_listener.py`:
  - **Sửa lỗi gửi literal sentinel `__clarify__` làm mất toàn bộ metadata câu hỏi**:
    - Tại dòng 2130-2139 (nhánh `repair_result["needs_clarification"]` hoặc loopback clarify):
      - Trước đây: `self._publish_voice_query(camera_server, "__clarify__")` đã phát một sentinel chuỗi `__clarify__`. Chuỗi này khiến `step_run_loop` trong `robot_backend.py` rẽ vào nhánh sentinel `elif query == "__clarify__":`, bỏ qua hoàn toàn `process_question`, phát câu hỏi lại chung chung `"Dạ em chưa nghe rõ ý anh/chị..."`, không lưu `pending_clarification` và làm mất toàn bộ ngữ cảnh ý định của người dùng.
      - Khắc phục: Thay vì gửi literal `__clarify__`, tạo `QueryEnvelope` (hoặc fallback `dict`) với `text=query_to_push`, `raw_stt=text`, `normalized_query=query_to_push`, `alternatives`, `confidence`, `reason`, `normalization_confidence` và `needs_clarification=True`.
      - Khi `QueryEnvelope` được gửi, `str(query)` không phải là `__clarify__`, do đó `step_run_loop` chuyển query vào `process_question(query)`.
      - Tại `process_question`, hệ thống nhận diện `needs_clarification=True` kèm ngữ cảnh học thuật/thuật ngữ méo âm (`bio-c`), phát lời nói làm rõ cục bộ trích dẫn đúng từ méo âm, đồng thời lưu trữ `session.pending_clarification` đầy đủ (`original_user_question` và `heard_term`). Khi người dùng sửa lỗi ở lượt sau (`mình nói là blc` / `đó là PLC`), ý định ban đầu được khôi phục nguyên vẹn.
    - Giữ nguyên nhánh gửi `__clarify__` cho âm thanh hoàn toàn không nhận dạng được (generic completely unrecognized audio) tại dòng 2045-2053 (`if not (text and text.strip()): ...`).

- `AI ADAM/tests/test_session_transport_20261017.py`:
  - Bổ sung `test_actual_listener_loop_ambiguity_publishes_envelope_not_sentinel`:
    - Chạy trực tiếp vòng lặp `WakeWordListener._loop` với gói âm thanh chứa câu hỏi thuật ngữ méo âm (`bio-c`).
    - Xác minh payload được xuất bản qua `publish_voice_query` là một `QueryEnvelope` mang đầy đủ metadata (`raw_stt`, `needs_clarification=True`, `reason="academic_ambiguity_clarify"`), KHÔNG phải là chuỗi sentinel `__clarify__`.
    - Chuyển tiếp payload thật này vào `process_question`: xác minh phát âm thanh làm rõ trích dẫn `bio-c` và lưu `pending_clarification`.
    - Lượt 2: người dùng sửa lỗi với `mình nói là blc` -> xác minh câu hỏi gốc khôi phục đầy đủ thành `"thế Mình muốn hỏi là cơ điện tử có học PLC không"`.
  - Bổ sung `test_actual_listener_loop_unrecognized_audio_publishes_clarify_sentinel`:
    - Xác minh khi STT không nhận dạng được âm thanh (`UnknownValueError`), `_loop` vẫn xuất bản đúng sentinel `__clarify__` như thiết kế gốc.

## 2. Kết quả kiểm thử (Exact Commands & Counts)

1. **Bộ 4 Root GPT Checks (100% PASS):**
   - Lệnh 1: `"AI ADAM/venv/Scripts/python.exe" -X utf8 artifacts/session_context_20261017/review_clarify.py`
     - **Kết quả: PASS (Exit code 0)**
     - `PASS voiced_pair`
     - `PASS blocked_pending`
   - Lệnh 2: `"AI ADAM/venv/Scripts/python.exe" -X utf8 artifacts/session_context_20261017/check.py`
     - **Kết quả: 5/5 PASS (Exit code 0)**
     - `PASS correction`
     - `PASS python_ai`
     - `PASS person`
     - `PASS pronoun`
     - `PASS old_context`
   - Lệnh 3: `"AI ADAM/venv/Scripts/python.exe" -X utf8 artifacts/session_context_20261017/review_batch2.py`
     - **Kết quả: 4/4 PASS (Exit code 0)**
     - `PASS transport`
     - `PASS transport_confidence`
     - `PASS recent_assistant`
     - `PASS assistant_pronoun`
   - Lệnh 4: `"AI ADAM/venv/Scripts/python.exe" -X utf8 artifacts/session_context_20261017/review_archive.py`
     - **Kết quả: 2/2 PASS (Exit code 0)**
     - `PASS middle_session`
     - `PASS recall_role`

2. **Targeted Pytest Suite (5 tệp theo chỉ thị GEMINI_REPAIR52_TASK.md):**
   - Lệnh:
     ```powershell
     cd "D:\robot_service\AI ADAM"
     venv/Scripts/python.exe -X utf8 -m pytest tests/test_session_transport_20261017.py tests/test_session_context_20261017.py tests/test_voice_listener.py tests/test_voice_listener_dedup.py tests/test_runtime_emotion_orchestration.py -q --tb=short
     ```
   - **Kết quả: 114 passed, 4 skipped, 2 warnings in 10.86s (100% PASS, 0 failures)**

## 3. Ghi chú chuyển giao & Tuân thủ

- **Ownership & Phạm vi:**
  - Chỉ thay đổi đúng nhánh xuất bản ambiguous clarification tại `AI ADAM/src/voice_listener.py` và bổ sung test regression tại `AI ADAM/tests/test_session_transport_20261017.py`.
  - Không sửa các file kiểm thử read-only của GPT (`check.py`, `review_batch2.py`, `review_archive.py`, `review_clarify.py`).
  - Không thay đổi các file điều phối (`STATE.json`, `PLAN.md`, `REVIEW.md`).
  - Không can thiệp cấu hình phần cứng, MQTT, voice timing, gain, VAD, Flutter hay Pi.
  - Bảo toàn tuyệt đối mọi dirty edits không liên quan trên repo.
- **Handoff:**
  - Đã thực thi toàn bộ kiểm thử và kiểm tra tính nhất quán.
  - Dừng công việc theo chỉ thị để GPT Orchestrator tiến hành full suite và physical verification.

---

# Báo cáo Triển khai Batch 9: Contextual Phonetic Variant Repair (17/10/2026)

## 1. File đã thay đổi (Scoped repair53)

- `AI ADAM/src/speech_terms.py`:
  - **Mở rộng nhận diện viết hoa AI theo ngữ pháp lựa chọn kỹ thuật**:
    - Cập nhật pattern `_AI_CONTEXT_RE` tại dòng 136-137:
      `r"|thiên\s+về\s+python\s+(?:với|và|hay|hoặc)\s+ai(?:\s+thì|\s*$|[,\.?!]|\s+sao)"`
    - Đảm bảo hàm `canonicalize_display_terms` chuyển đổi chuẩn hóa `"ai"` -> `"AI"` khi người dùng nói dạng `"thiên về Python với ai thì sao"`, đồng thời giữ nguyên đại từ nhân xưng `"ai"` trong các câu hỏi như `"học Python với ai?"`, `"Python với ai trong nhóm?"`.

- `AI ADAM/src/voice_listener.py`:
  - **Nhận diện biến thể âm học của Python (`tay thật`, `tai thịt`, `tay thịnh`, `tai thìn`)**:
    - Mở rộng pattern `bai_thinh_pat`:
      `r"(?<![\wÀ-ỹ])(?:bài\s+thịnh|bay\s+thành|tay\s+thật|tai\s+thịt|tay\s+thịnh|tai\s+thìn)(?![\wÀ-ỹ])"`
      Chuẩn hóa thành `Python` khi có đầy đủ ngữ cảnh lựa chọn/thiên hướng (`has_direction_evidence`), câu trả lời gần nhất của trợ lý cung cấp lựa chọn Python + AI (`has_assistant_python_ai_choice`), và không vi phạm điều kiện người/giao việc (`has_person_assignment`).
    - Nâng cấp regex bảo vệ âm tính `has_person_assignment`:
      Bổ sung các trường hợp hỏi về tay máy robot (`tay máy`, `cánh tay`), người thực tế (`người thật`), tài khoản (`tài khoản`), hoặc người tên Thịnh (`(?:thầy|cô|bạn|anh|em|tên)\s+thịnh`).
    - Bảo toàn nghiêm ngặt cơ chế kiểm tra `last_assistant`: chỉ trích xuất từ câu trả lời gần nhất của trợ lý (duyệt ngược và ngắt ngay ở turn assistant đầu tiên). Khi turn gần nhất là PLC, biến thể `"tay thật"` không bao giờ bị mượn từ ngữ cảnh cũ để sửa thành `Python`.

- `AI ADAM/tests/test_session_transport_20261017.py`:
  - Bổ sung ca kiểm thử tái hiện chính xác log thất bại kiểm thử thực tế candidate52:
    - `test_actual_envelope_repair53_tay_that_with_prior_python_ai_normalizes_to_python_ai`:
      - Trợ lý vừa phát: `"Python cho AI và xử lý ảnh robot; kèm C++ khi cần chạy real-time trên robot."`
      - Người dùng nói: `"muốn thiên về tay thật với ai thì sao"` (confidence 0.87664104)
      - Envelope kiểm tra qua `process_question`: bảo toàn `raw_stt`, chuẩn hóa thành `"muốn thiên về Python với AI thì sao"`, `needs_clarification=False`, không phát clarify hỏi lại, ghi nhận reason `session_context_python_repair+session_context_ai_canonical`.
  - Bổ sung ca kiểm thử bảo toàn toàn bộ invariants âm học và ngữ cảnh âm tính:
    - `test_actual_envelope_repair53_negatives_preserved`:
      - (1) Trợ lý gần nhất nói về PLC -> `"muốn thiên về tay thật với ai thì sao"` giữ nguyên vẹn, không mượn context Python cũ.
      - (2) Robot arm: `"muốn thiên về tay máy thật với ai thì sao"` -> giữ nguyên.
      - (3) Con người thật: `"muốn thiên về người thật với ai thì sao"` -> giữ nguyên.
      - (4) Giao việc: `"bài Thịnh giao về Python khó quá"` -> giữ nguyên.
      - (5) Đại từ nghi vấn: `"học Python với ai?"` -> giữ nguyên (giữ chữ thường `ai`).

## 2. Kết quả kiểm thử (Exact Commands & Counts)

1. **Bộ 4 Root GPT Checks (100% PASS):**
   - Lệnh 1: `"AI ADAM/venv/Scripts/python.exe" -X utf8 artifacts/session_context_20261017/review_clarify.py`
     - **Kết quả: PASS (Exit code 0)**
     - `PASS voiced_pair`
     - `PASS blocked_pending`
   - Lệnh 2: `"AI ADAM/venv/Scripts/python.exe" -X utf8 artifacts/session_context_20261017/check.py`
     - **Kết quả: 5/5 PASS (Exit code 0)**
     - `PASS correction`
     - `PASS python_ai`
     - `PASS person`
     - `PASS pronoun`
     - `PASS old_context`
   - Lệnh 3: `"AI ADAM/venv/Scripts/python.exe" -X utf8 artifacts/session_context_20261017/review_batch2.py`
     - **Kết quả: 4/4 PASS (Exit code 0)**
     - `PASS transport`
     - `PASS transport_confidence`
     - `PASS recent_assistant`
     - `PASS assistant_pronoun`
   - Lệnh 4: `"AI ADAM/venv/Scripts/python.exe" -X utf8 artifacts/session_context_20261017/review_archive.py`
     - **Kết quả: 2/2 PASS (Exit code 0)**
     - `PASS middle_session`
     - `PASS recall_role`

2. **Transport & Unit Test Suite:**
   - Lệnh:
     ```powershell
     cd "D:\robot_service\AI ADAM"
     venv/Scripts/python.exe -X utf8 -m unittest tests/test_session_transport_20261017.py
     ```
   - **Kết quả: 10 passed in 0.345s (100% PASS, 0 failures)**

3. **Targeted Pytest Suite (repair53 scope):**
   - Lệnh:
     ```powershell
     cd "D:\robot_service\AI ADAM"
     venv/Scripts/python.exe -X utf8 -m pytest tests/test_session_context_20261017.py tests/test_session_transport_20261017.py tests/test_round2_terms.py tests/test_round2_session_memory.py tests/test_scope_routing.py -q --tb=short
     ```
   - **Kết quả: 157 passed, 2 warnings, 65 subtests passed in 11.87s (100% PASS, 0 failures)**

## 3. Ghi chú chuyển giao & Tuân thủ (Handoff & Boundaries)

- **Ownership & Phạm vi:**
  - Sửa đổi đúng phạm vi ownership được giao: `AI ADAM/src/speech_terms.py`, `AI ADAM/src/voice_listener.py`, và bổ sung regression tests trong `AI ADAM/tests/test_session_transport_20261017.py`.
  - Không sửa các file kiểm thử read-only của GPT (`check.py`, `review_batch2.py`, `review_archive.py`, `review_clarify.py`).
  - Không thay đổi các file điều phối (`STATE.json`, `PLAN.md`, `REVIEW.md`).
  - Không thay đổi cấu hình phần cứng, MQTT, voice timing, gain, VAD, Flutter hay Pi.
  - Bảo toàn tuyệt đối mọi dirty edits không liên quan trên repo.
- **Handoff:**
  - Toàn bộ 4 root GPT checks và bộ kiểm thử mục tiêu đã vượt qua 100%.
  - Dừng công việc theo chỉ thị để GPT Orchestrator tiến hành full suite và physical verification candidate53.

---

# Báo cáo Triển khai Batch 10: Preference Prefix Repair After Phonetic Substitution (17/10/2026)

## 1. File đã thay đổi (Scoped repair54)

- `AI ADAM/src/voice_listener.py`:
  - **Khôi phục tiền tố thiên hướng (`muốn thi vào` / `muốn thêm vào` -> `muốn thiên về`)**:
    - Chỉ kích hoạt sau khi việc thay thế âm học biến thể thành Python đã thực sự diễn ra trong khối ngữ cảnh (`did_phonetic_python is True` và `raw_text` không chứa `Python` từ đầu).
    - Yêu cầu câu hỏi sau khi thay thế mang cấu trúc cặp Python đi kèm AI (`has_python_ai_pair`).
    - Nhận diện và chuẩn hóa tiền tố quan sát được từ mic thật (`muốn thi vào`, `muốn thêm vào`) hoặc theo alternative `thiên về` thành `muốn thiên về`.
    - Bảo toàn nghiêm ngặt câu hỏi thi cử thực sự hoặc câu gõ trực tiếp `Python` (`mình muốn thi vào Python với AI thì sao` giữ nguyên vẹn, không đổi).
  - **Mở rộng biến thể âm học `bài thật`**:
    - Bổ sung `bài\s+thật` vào `bai_thinh_pat`:
      `r"(?<![\wÀ-ỹ])(?:bài\s+thịnh|bay\s+thành|tay\s+thật|tai\s+thịt|tay\s+thịnh|tai\s+thìn|bài\s+thật)(?![\wÀ-ỹ])"`
    - Nằm dưới cùng rào chắn nghiêm ngặt hiện hữu: yêu cầu trợ lý gần nhất đề cập Python+AI, có bằng chứng lựa chọn/định hướng, và không chứa chỉ dấu giao việc/người/cánh tay robot.
  - **Cập nhật bằng chứng định hướng từ STT alternatives**:
    - Bổ sung `thiên\s+về` vào regex kiểm tra alternatives trong `has_direction_evidence`.

- `AI ADAM/tests/test_session_transport_20261017.py`:
  - Bổ sung ca kiểm thử tái hiện log thất bại candidate53:
    - `test_actual_envelope_repair54_thien_ve_from_thi_vao_phonetic_python`:
      - Trợ lý vừa phát: `"Python — chuẩn cho AI, xử lý ảnh (PyTorch, OpenCV); nhúng robot thêm C++ hoặc C cho vi điều khiển."`
      - Người dùng nói: `"mình muốn thi vào tay thật với ai thì sao"` (confidence 0.94535124, alternative có `thiên về`).
      - Kết quả chuẩn hóa: `"mình muốn thiên về Python với AI thì sao"`, bảo toàn `raw_stt`, `needs_clarification=False`, khôi phục trọn vẹn ý định thiên hướng và triệt tiêu hiểu nhầm kỳ thi.
  - Bổ sung ca kiểm thử bảo toàn câu hỏi thi cử thực sự:
    - `test_actual_envelope_repair54_raw_already_python_preserves_exam_intent`:
      - Người dùng nói: `"mình muốn thi vào Python với AI thì sao"`.
      - Kết quả: giữ nguyên `"mình muốn thi vào Python với AI thì sao"`, không bị biến thành `thiên về`.
  - Bổ sung ca kiểm thử biến thể âm học `bài thật`:
    - `test_actual_envelope_repair54_bai_that_alias_normalizes_to_python_ai`:
      - Người dùng nói: `"mình muốn thi vào bài thật với ai thì sao"`.
      - Kết quả: chuẩn hóa thành `"mình muốn thiên về Python với AI thì sao"`.

## 2. Kết quả kiểm thử (Exact Commands & Counts)

1. **Bộ 5 Root GPT Checks (100% PASS):**
   - Lệnh 1: `"AI ADAM/venv/Scripts/python.exe" -X utf8 artifacts/session_context_20261017/review_clarify.py`
     - **Kết quả: PASS (Exit code 0)**
     - `PASS voiced_pair`
     - `PASS blocked_pending`
   - Lệnh 2: `"AI ADAM/venv/Scripts/python.exe" -X utf8 artifacts/session_context_20261017/check.py`
     - **Kết quả: 5/5 PASS (Exit code 0)**
     - `PASS correction`
     - `PASS python_ai`
     - `PASS person`
     - `PASS pronoun`
     - `PASS old_context`
   - Lệnh 3: `"AI ADAM/venv/Scripts/python.exe" -X utf8 artifacts/session_context_20261017/review_batch2.py`
     - **Kết quả: 4/4 PASS (Exit code 0)**
     - `PASS transport`
     - `PASS transport_confidence`
     - `PASS recent_assistant`
     - `PASS assistant_pronoun`
   - Lệnh 4: `"AI ADAM/venv/Scripts/python.exe" -X utf8 artifacts/session_context_20261017/review_archive.py`
     - **Kết quả: 2/2 PASS (Exit code 0)**
     - `PASS middle_session`
     - `PASS recall_role`
   - Lệnh 5: `"AI ADAM/venv/Scripts/python.exe" -X utf8 artifacts/session_context_20261017/review_physical_python.py`
     - **Kết quả: 3/3 PASS (Exit code 0)**
     - `PASS actual_phonetic_variants`
     - `PASS actual_negative_contexts`
     - `PASS stale_context_and_AI_pronoun`

2. **Transport & Unit Test Suite:**
   - Lệnh:
     ```powershell
     cd "D:\robot_service\AI ADAM"
     venv/Scripts/python.exe -X utf8 -m unittest tests/test_session_transport_20261017.py
     ```
   - **Kết quả: 13 passed in 0.396s (100% PASS, 0 failures)**

3. **Targeted Pytest Suite (repair54 scope):**
   - Lệnh:
     ```powershell
     cd "D:\robot_service\AI ADAM"
     venv/Scripts/python.exe -X utf8 -m pytest tests/test_session_transport_20261017.py tests/test_session_context_20261017.py tests/test_round2_terms.py tests/test_scope_routing.py -q --tb=short
     ```
   - **Kết quả: 140 passed, 2 warnings, 65 subtests passed in 12.15s (100% PASS, 0 failures)**

## 3. Ghi chú chuyển giao & Tuân thủ (Handoff & Boundaries)

- **Ownership & Phạm vi:**
  - Sửa đổi hoàn toàn gói gọn trong: `AI ADAM/src/voice_listener.py` và `AI ADAM/tests/test_session_transport_20261017.py`.
  - Không sửa bất kỳ tệp read-only nào của GPT (`check.py`, `review_*.py`, `STATE.json`, `PLAN.md`, `REVIEW.md`).
  - Không thay đổi các cấu hình phần cứng, MQTT, voice timing, gain, VAD, Flutter hay Pi.
  - Bảo toàn tuyệt đối mọi dirty edits không liên quan trên repo.
- **Handoff:**
  - Toàn bộ 5 root GPT checks và 140 targeted tests đã vượt qua 100%.
  - Dừng công việc theo chỉ thị để GPT Orchestrator tiến hành full suite và physical verification candidate54.

---

# Báo cáo Triển khai Batch 11: Adjacent QA Context & Bounded Bay Thật Alias (17/10/2026)

## 1. File đã thay đổi (Scoped repair55)

- `AI ADAM/src/voice_listener.py`:
  - **Khôi phục ngữ cảnh AI kỹ thuật từ câu hỏi user liền kề (Adjacent QA Context)**:
    - Khi trợ lý trả lời ngắn gọn (như `"Python. Cũng C++ hay ROS."`), từ khóa AI kỹ thuật bị lược bỏ trong câu trả lời nhưng đã hiện diện rõ trong câu hỏi ngay trước đó của người dùng (`"mình hỏi ngôn ngữ lập trình nào cho trí tuệ nhân tạo robot chỉ nói năm từ"`).
    - Trích xuất `paired_user_query` từ lượt ngay trước của trợ lý gần nhất trong `domain_history` (hoặc fallback `ctx.get("last_query")` khi `last_assistant` hợp lệ).
    - Cho phép nhận diện `has_prior_ai` khi `last_assistant` chứa AI kỹ thuật HOẶC `paired_user_query` chứa AI kỹ thuật (`_is_technical_ai_antecedent`).
    - Vẫn bắt buộc nghiêm ngặt `last_assistant` phải chứa `Python` (`has_prior_python`). Tuyệt đối không cho phép mượn ngữ cảnh khi thiếu `Python` ở câu trả lời gần nhất, và không cho phép mượn xuyên qua lượt trả lời PLC khác.
  - **Mở rộng bí danh âm học `bay thật` có giới hạn (Bounded Alias)**:
    - Nhận diện biến thể âm học `bay thật` và đưa vào `bai_thinh_pat` CHỈ KHI có bằng chứng xác thực từ STT alternatives (`bài thật` hoặc `tay thật`).
    - Khi không có bằng chứng từ alternatives, `bay thật` không bao giờ bị đưa vào danh mục thay thế, bảo vệ triệt để các câu tự nhiên như `"máy bay thật to"`.

- `AI ADAM/tests/test_session_transport_20261017.py`:
  - Bổ sung ca kiểm thử tái hiện log candidate54:
    - `test_actual_envelope_repair55_adjacent_qa_context_short_assistant`:
      - Prior user: `"mình hỏi ngôn ngữ lập trình nào cho trí tuệ nhân tạo robot chỉ nói năm từ"`
      - Assistant: `"Python. Cũng C++ hay ROS."`
      - Next user STT: `"mình muốn thi vào tay thật với ai thì sao"` (confidence 0.94535124, alternative có `thiên về`).
      - Chuẩn hóa: `"mình muốn thiên về Python với AI thì sao"`, bảo toàn `raw_stt`, `needs_clarification=False`, khôi phục trọn vẹn ý định thiên hướng kỹ thuật.
  - Bổ sung ca kiểm thử biến thể `bay thật` có và không có evidence:
    - `test_actual_envelope_repair55_bay_that_alias_with_and_without_alternative_evidence`:
      - Có alternative `bài thật` -> chuẩn hóa thành `"mình muốn thiên về Python với AI thì sao"`.
      - Không có alternative `bài thật`/`tay thật` (`"máy bay thật to"`) -> giữ nguyên vẹn.
  - Bổ sung ca kiểm thử phủ định (Negative Invariants):
    - `test_actual_envelope_repair55_negatives_intervening_turn_and_no_python_assistant`:
      - Lượt xen kẽ PLC giữa chừng -> không mượn ngữ cảnh cũ, giữ nguyên câu hỏi gốc.
      - Trợ lý không nói Python -> không thay thế.

## 2. Kết quả kiểm thử (Exact Commands & Counts)

1. **Bộ 5 Root GPT Checks (100% PASS):**
   - Lệnh 1: `"AI ADAM/venv/Scripts/python.exe" -X utf8 artifacts/session_context_20261017/review_clarify.py`
     - **Kết quả: PASS (Exit code 0)**
     - `PASS voiced_pair`
     - `PASS blocked_pending`
   - Lệnh 2: `"AI ADAM/venv/Scripts/python.exe" -X utf8 artifacts/session_context_20261017/check.py`
     - **Kết quả: 5/5 PASS (Exit code 0)**
     - `PASS correction`
     - `PASS python_ai`
     - `PASS person`
     - `PASS pronoun`
     - `PASS old_context`
   - Lệnh 3: `"AI ADAM/venv/Scripts/python.exe" -X utf8 artifacts/session_context_20261017/review_batch2.py`
     - **Kết quả: 4/4 PASS (Exit code 0)**
     - `PASS transport`
     - `PASS transport_confidence`
     - `PASS recent_assistant`
     - `PASS assistant_pronoun`
   - Lệnh 4: `"AI ADAM/venv/Scripts/python.exe" -X utf8 artifacts/session_context_20261017/review_archive.py`
     - **Kết quả: 2/2 PASS (Exit code 0)**
     - `PASS middle_session`
     - `PASS recall_role`
   - Lệnh 5: `"AI ADAM/venv/Scripts/python.exe" -X utf8 artifacts/session_context_20261017/review_physical_python.py`
     - **Kết quả: 4/4 PASS (Exit code 0)**
     - `PASS actual_phonetic_variants`
     - `PASS actual_negative_contexts`
     - `PASS stale_context_and_AI_pronoun`
     - `PASS preference_intent_and_exam_negatives`

2. **Transport & Unit Test Suite:**
   - Lệnh:
     ```powershell
     cd "D:\robot_service\AI ADAM"
     venv/Scripts/python.exe -X utf8 -m unittest tests/test_session_transport_20261017.py
     ```
   - **Kết quả: 16 passed in 0.373s (100% PASS, 0 failures)**

3. **Targeted Pytest Suite (repair55 scope):**
   - Lệnh:
     ```powershell
     cd "D:\robot_service\AI ADAM"
     venv/Scripts/python.exe -X utf8 -m pytest tests/test_session_transport_20261017.py tests/test_session_context_20261017.py tests/test_round2_terms.py tests/test_scope_routing.py -q --tb=short
     ```
   - **Kết quả: 143 passed, 2 warnings, 65 subtests passed in 11.58s (100% PASS, 0 failures)**

## 3. Ghi chú chuyển giao & Tuân thủ (Handoff & Boundaries)

- **Ownership & Phạm vi:**
  - Sửa đổi hoàn toàn gói gọn trong: `AI ADAM/src/voice_listener.py` và `AI ADAM/tests/test_session_transport_20261017.py`.
  - Không sửa bất kỳ tệp read-only nào của GPT (`check.py`, `review_*.py`, `STATE.json`, `PLAN.md`, `REVIEW.md`).
  - Không thay đổi các cấu hình phần cứng, MQTT, voice timing, gain, VAD, Flutter hay Pi.
  - Bảo toàn tuyệt đối mọi dirty edits không liên quan trên repo.
- **Handoff:**
  - Toàn bộ 5 root GPT checks và 143 targeted tests đã vượt qua 100%.
  - Dừng công việc theo chỉ thị để GPT Orchestrator tiến hành full suite và physical verification candidate55.
