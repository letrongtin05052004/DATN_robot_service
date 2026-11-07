# Context repair78 — câu ngắn không được tự chọn thiết bị khác

Audio77 đã nạp hai gain0.65, mic1.1. AdaptiveVAD59PASS+6subtests. Backend76 full2229PASS không đủ E2E.

Evidence thật: `capture77d_gain065/input_0002.wav`, PLC nguồn chuẩn sharedIPA0.65, 4.096s/RMS674.197/1clipped. `log/voice_listener.log`13:27:30 Google raw `tnc dùng để làm gì`, alternatives tnc/CNC/pnc/PNJ/tn-c. `repair_stt_semantic` chọn CNC theo alternative_evidence_match, tự ghi normalization_confidence0.95. Ca manual không active session, không TURN/memory verdict. SAMEWAV Azure native diagnostic nhận PLC1.39s (`native77_samewav.jsonl`), không có nghĩa mọi SDK kết quả đúng hay cho phép ép PLC.

Source: `session_speech_context.detect_academic_ambiguity` trả None ở academiccontextgate trước bounded consonant unknown same-frame detector. `voice_listener.repair_stt_semantic` gọi detector đầu hàm nhưng short practical question không vào academicgate rồi alternatives chọn domain đầu tiên. Cần kiểm chứng nguyên nhân bằng heldout78, không thêm alias tnc→PLC.

Scope đề xuất: áp bounded uncertainty cho short practical/nonacademic questions với cùng guards đã có. Không mở rộng multi-slot/repeated/URL/email/legitimate primary, không đổi actualraw/provider/mic/VAD/gain/timer/IPA. Hỏi lại bằng lời, giữ pending intent; không tự đoán canonical từ Azure diagnostics. GPT20heldouts độc lập và fullbackend sau repair; physical phải chạy lại.

Baseline độc lập: review_resume78.py7FAIL13PASS. Active physical77e bổ sung: session132837_2eaaae47 intendedPLC nhưng rawcanonicalCNC(.9163), assistant trả lời CNC. IntendedPython bị mất thuật ngữ thành 'thường dùng trong robot như thế nào'. Vì vậy shortunknownguard chỉ sửa một nhánh, không coi giải quyết canonicalwrong/dropterm. Tham vấn dựa brief/heldout, không được nói đã đọc source toàn bộ. Cần đánh giá separateprovider strategy nhưng chưa được mở rộng implementation trongbatch78.
