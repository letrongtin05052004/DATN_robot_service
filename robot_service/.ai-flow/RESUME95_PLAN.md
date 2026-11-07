# repair95 — giữ mạch gần và truy hồi cũ cùng ngân sách

Codex xác minh repair94: longmatrix6FAIL6PASS4.65s, XML pytest_history94_regression.xml. Archive OR recent thay thế lời vừa nói bằng top semantic; lỗi thiết kế Codex, không lỗi test. Gemini đồng thuận phải pin verified recent, nhưng đề xuất chỉ1oldpair sẽ làm mất hai constraint24V/RS422 đã có acceptance; không dùng trần đó.

DeepSeek sole owner assistant.py và session_speech_context.py. Thay đổi tối thiểu: helper optional recent_history (defaultNone giữ API cũ). Caller truyền domain_messages đã qua guards. Match recent whole user/assistant tuples với full raw transcript, chọn occurrence gần nhất theo thứ tự; pin các cặp actual đó bất kể lexicalscore, vẫn safe_text. Không dedupe toàn archive theo content: các lượt lặp thực sự phải còn riêng. Không match đủ recent thì trả[] để caller dùng verifiedfallback, không suy đoán ID/normalizedmetadata. Tối đa max_pairs relevant + các recent đã pin (caller3+2=5pairs), chung6000contentchars, wholepairs; ưu tiên recent mới nhất rồi relevant, sắp thứ tự actualindex trước output. Không nhân đôi pair cùng index. Khi recent không có, giữ behavior94. Không bỏ privacy/source/scope/newtopic gates. Hai caller truyền verifiedrecent và vẫn fallback nếu helper rỗng.

Không đổi rawarchive, ASR/IPA/VAD/timer/config/gain/Flutter. Không thêm mergeframework hay semanticrewrite. Ceiling5pairs6000chars không đáp ứng mọi constraint; còn gate dài/hồi tưởng tổng quát, phải kiểm tiếp.

Acceptance: legacy longmatrix12PASS; short94 và long90 đềuPASS, budget6000, chronology, duplicate trueoccurrences, privacy, newtopic unchanged. Codex thêm heldout pinrecent khác từ khóa và old2constraints; toàn regression backendOFF trước deploy. Scope95 standalone component vẫnOPEN, xử lý batch riêng.
