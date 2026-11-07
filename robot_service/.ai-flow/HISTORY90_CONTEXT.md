# Context bộ nhớ — evidence trước thiết kế

User yêu cầu giữ nguyên văn toàn phiên và dùng lịch sử như phiên chat để hiểu nối tiếp/quay lại chủ đề, reset khi hết phiên. Lưu archive đã có nhưng không đồng nghĩa context đủ. Không gửi bí mật/nội bộ IUH/injection lên cloud; lịch sử không thay verified source.

Actual test Codex artifacts/session_context_20261018/review_session_history90.py: SessionManager224messages, hai lượt đầu Encoder nguồn24V và tín hiệu differentialRS422, sau đó110pairs PLC. _deepseek_messages(... use_domain_knowledge=True, current_domain='co_dien_tu') cho câu quay lại Encoder chỉ có pairRS422, thiếu24V. pytest_history90_baseline.log FAIL. Đây logic prompt check, không acousticE2E.

session_state.py: session_transcript list không truncate; clear_sensitive_memory clears cảarchive/pending/history khi end. session_manager max_turns6 -> message_history12, archive vẫn đủ. Existing50/60pairs tests PASS, chưa thực tế>100turns.

session_speech_context.safe_relevant_archive_history(state,question,max_pairs=2,safe_text=None): nếu transcript<=6 trả[]; keywords=_extract_content_keywords(question), search transcript[:-6]; scan adjacent user+assistant only; require cả hai safe; score=sum keyword substring in combined; accept>=2 hoặc1whenonly1keyword; rankscore desc then originali, select max_pairs, chronological output nguyênvăncontent. Không budgetchar/tokens, không ưu tiên correction normalized metadata.

assistant._deepseek_messages domainpath: _verified_domain_history trả tối đa4messages, domain-match/ràngbuộc verified; có điều kiện newtopic drop history. Gọi archivehelper max_pairs=1, safe_fn không rawguard/independentofftopic/requiresverifiedinternalsource, appendarchive rồi domainmessages. Cloudcall passstateNone nếu _history_contains_internal_data(state), classmarker detect assistantcontent domain_history/message_history. Không bỏ privacyguard để chữamemory. Non-domain selfreference cũng max_pairs1.

Configactual: LOCAL_LLM_NUM_CTX2048; DEEPSEEK_MAX_TOKENS1024output. RETRIEVAL_CONTEXT_MAX_CHARS defaultmax1800min7000localctx*3-1800 dành RAG, không có HISTORY_MAX. SESSION_MAX_TURNS6. Không đề nghị vô hạnprompt hoặc gọi model tự tóm tắt nặng. Immutable rawarchive là audit; normalized metadata có thể bổ sung prompt nhưng không ghi đè raw. Vai trò message không được gộp thành system hoặc instruction trusted.

Ứng viênsmallbatch: tăng sốpairrelevant có trần + budgetởhelper và giữ actualselectedchronological; cần tests2oldconstraints/dedupe/budget/sensitive/reset/metadata. Chưa chốt architecture/ownership, advisory không có quyền đổi acceptance. Source đang candidate89 cho physical, không sửa khi physicalrun. Gain0.65/mic1.1 giữ.
