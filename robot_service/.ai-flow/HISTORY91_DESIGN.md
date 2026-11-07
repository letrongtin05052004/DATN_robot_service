# Đề xuất batch bộ nhớ có ngân sách — chưa quyền coding

Codex actual baseline cũ FAIL24Vmissing (review_session_history90.py). DeepSeek live planning advisory request355407cc-074d-4aba-b6ba-dec55dd7d2e5 modeldeepseek-flash usage1622in371out1993total/stop/no truncation. Advisory câu risk nói safe_fn thiếuguard là diễn giải sai: actualsafe_fn CÓ các guards, tuyệt đối giữ.

Đề xuất nhỏ: assistant._deepseek_messages hai calls max_pairs1 ->3, chỉ context archive retrieval, không gỡ domain/newtopic/privacy hoặc raw source guards. Helper safe_relevant_archive_history giữ rawarchive, properrolepairs, safe callback failclosed, keywords/relevance hiện có; thêm ceiling6000contentchars cho phần selectedhistory, không truncate turn hoặc đổi raw. Khi tie relevance ưu tiên pair gần nhất (score,index descending), sau select trả chronological. Pair quá budget bỏ qua, không gửi một nửa cặp; sốpair không phải tokenbudget. Không dùng configRAG làm memorybudget hoặc bịaHISTORY_MAX. Giữ no-quote prose pendinglegacy90 như source thực, không claimđãxóa.

Các test mới: hai ràng buộc24V/RS422 sau110pairs, cảarchive224messages bất biến/resetclear; budget6000chars; pairunsafe khônglọt; tierelevance ưu tiênmới chronological. Memory đủ mọi case ngoài này vẫn chưa nghiệmthu: multiwordcorrection, recentexclude6, relevance1keywordinsidebroaderquery, normalizedmetadataolderturn, voice-only/SAMESESSIONphysical>100 và genericfollowup. Không hứa storage=LLMfullcontext. Batch từngrủiro cóphảnchứng, khôngrewritehelpermù.

Chờ full90 và Gemini read-only phảnbiện trước manifest. DeepSeek sẽsolewriterhelper+assistant; Codex khôngsửaapps. BackendOFF/MQTTAudioactive, gain0.65/mic1.1 giữ.
