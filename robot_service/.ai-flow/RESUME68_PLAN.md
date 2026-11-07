# repair68 — xác nhận bằng lời khi ASR bất đồng

GPT điều phối/verification; DeepSeek sở hữu backend, coding tuần tự; Gemini read-only phản biện. Không Flutter track, không Antigravity khi chưa có thay đổi giao thức UI. Giữ mọi chỉnh sửa cũ, sourceguard, raw transcript, giọng IPA, Adam/peer0.6, mic1.1, VAD, timer45s/5s và MQTT.

Evidence: RESUME67_PHYSICAL_VERIFICATION.md. Google nghe correction PLC thành dnc; Azure cùng WAV nhận PLC; cả hai vẫn nhận SCADA thành trader. Không alias dnc/PLC hoặc trader/SCADA. DeepSeek advisory live đã lưu usage trong DEEPSEEK_REPAIR_ADVISORY.json; câu '6 callers/s' sai: single-flight tối đa một worker đang chạy, caller deadline6s, không phải rate limit.

## Thứ tự và ownership

68A DeepSeek: AI ADAM/src/session_speech_context.py, AI ADAM/src/assistant.py, AI ADAM/tests/test_asr_correction_confirmation_20261017.py (mới). Thêm optional asr_candidate vào stream_answer, validate trước mọi tác dụng phụ. Candidate chỉ là đề nghị cần xác nhận bằng lời, chưa phải factual normalized query. Helper có exact yes/no, chỉ dùng với proposal thuộc phiên hiện tại. Giữ original frame khi từ chối; không tạo global correction cho yes/no. Unknown-target nhắc đọc chậm/đánh vần bằng lời, không yêu cầu gõ.

68B sau bàn giao68A: DeepSeek AI ADAM/robot_backend.py, AI ADAM/src/voice_listener.py, tests/test_asr_correction_confirmation_transport_20261017.py mới. Optional eligibility callback read-only và metadata qua QueryEnvelope hiện có. Reuse native Azure full-WAV helper chỉ khi primary nonempty unknown explicit correction, valid safe current-session single-slot frame. Known term/no antecedent/social/person/multi-target/unsafe skip. Kiểm session trước/sau; candidate giữ session_id/raw_stt/provider/transcript; primary text và alternatives không bị thay. Không duplicate fallback khi primary empty. Nếu cần sửa core68A sau bàn giao, GPT phân lại rõ trước.

GPT kiểm diff/test, chạy independent negative checks. Không xfail/skip mới, không sửa test cũ để xanh. Native candidate metadata phải validate from_stt=True, dict/string types và bounds, exact session/raw, provider azure, whole explicit canonical correction, primary unknown, old anchor khớp. Pending original cần safe/single-slot hoặc existing explicit pending đã kiểm; ambiguous/multi-slot không proposal. Candidate hỏng bỏ qua; không crash, không lưu. Proposal utterance/user archive đúng một lần, không LLM/factual answer; exact affirmative resolve original frame và đi sourceguard bình thường. Exact negative bỏ proposal nhưng giữ frame, hỏi bằng lời. Safety/new independent topic/session reset xóa proposal theo pending lifecycle. Không tái dùng proposal sau lượt rõ thuật ngữ khác.

## Validation

68D assistant pending-confirmation block +newtransporttests ownership DeepSeek après68C; Gemini staleproposal finding đã được GPT2runnablechecks tái hiện. RESUME68D_REVIEW.md. Không đổi backend để đáp ứng test mới đặt sai layer; validation nằmcore. Unit tests mock TTS I/O để khôngcloud.

68C ownership DeepSeek tiếp helper +backendcallback +newtransporttests sau68B2 bàn giao. RESUME68C_REVIEW.md ghi sourcebug mới: metadata reason asr_candidate_confirmed cần tham gia adjacent chain cùng toàn bộ current guard. Không Flutter track. Tất cả changes còn trongrepair68, không complete.

68B amendment: callback read-only trả `{session_id, context_turn_count}` hoặc None (không chỉ bool), dùng session_manager.snapshot() để không đọc state đang ghi. Dùng độ dài session_transcript làm revision sẵn có, không thêm counter mới. Listener so khớp callback trước/sau native; candidate giữ revision này. Helper validate/select phải bỏ candidate nếu revision khác độ dài archive hiện tại; ngăn áp vào câu khác dù session_id chưa đổi. Không reset/truncate archive. Helper ownership chuyển DeepSeek68B sau68A1 đã bàn giao. `select_asr_candidate_frame(state, None)` chỉ chọn frame read-only cho eligibility; candidate_meta dict vẫn bắt buộc term hợp lệ. Không keyword giả để gọi helper.

68A từ repo root: `"AI ADAM/venv/Scripts/python.exe" -X utf8 -m pytest "AI ADAM/tests/test_asr_correction_confirmation_20261017.py" "AI ADAM/tests/test_explicit_correction_context_20261017.py" "AI ADAM/tests/test_round2_clarification_integration.py" "AI ADAM/tests/test_academic_context_generalization_20261017.py" --runxfail -q --tb=short`.

68B transport actual listener loop với cloud mocked: eligibility zero calls negatives, same raw WAV native call positive, candidate not normalization, stale-before/after no publish, errors/timeouts no candidate, source metadata validation. Commands chi tiết trong manifest68B sau interface68A.

Full backend (backend stopped): python -X utf8 -m pytest tests ../artifacts/session_context_20261017/review_resume64.py ../artifacts/session_context_20261017/review_resume65.py ../artifacts/session_context_20261017/review_resume66.py --runxfail -q --tb=short. Flutter86/Audio21 giữ evidence67 nếu không đổi file liên quan.

Physical: C1 cùng phiên ambiguous -> PLC bất đồng -> spoken yes -> câu gốc; SCADA tiếng Việt/đánh vần, không đoán; C3 recordedhuman Python/AI; rồi cơ bản/trung cấp/nâng cao/negative/source/reset trong RESUME_20261017_MATRIX.md. Loa–mic production, peer0.6 một lần, không inject query/face/ACK. Giữ video/event IDs/played ACK và phiên. Chỉ final rollout khi acceptance thực tế đạt; không claim 100% giọng chưa kiểm.
