# repair80 — bảo toàn hai nguồn bất định, không né kiểm thử

Phản biện ba bên: Codex actualfullsuite4FAIL, Gemini xác nhận earlyreturn và cảnh báo nuốt acronym, DeepSeek advisory live1203tokens/stop/no truncation. Codex bác chỉ move detector sau brandguards: như vậy unknown tnc có thể bị bỏ qua. Bác khẳng định ENfixture xác nhận PLC: actual EN có TLC, chỉ xác nhận RaspberryPi4.

DeepSeek owner `AI ADAM/src/voice_listener.py`: trong repair_stt_semantic, giữ detector trước brand và giữ các field ambiguity. Chỉ hoãn earlyreturn nếu existing `_narrow_bilingual_trigger(raw_text)` true, cho existing brandguards chạy để giữ normalization/evidence/confidence. Ở đúng hai successfulbrandrecovery branches, không xóa uncertainty đã phát hiện: needs_clarification phải giữ True khi `_ambiguous_academic` có giá trị. Không thêm helper/state/provider/alias; không bỏ unknown-acronym detection. English product evidence chỉ xác nhận product, không giả xác nhận PLC.

DeepSeek owner `AI ADAM/tests/test_bilingual_product_confirmation.py`: chỉ hai test success fixture có actual PLC/TLC disagreement, đổi `assertFalse(needs_clarification)` thành `assertTrue` kèm exact ambiguous_term PLC. Giữ toàn bộ assertions productnormalized/raw/alts/confidence/Englishconfidence/nofabrication; không sửa fixture để tránh lỗi, không xóa test. Đây là nâng contract: giữ recovery đồng thời hỏi rõ acronym, không còn giả hai slot đều chắc. Hai test reason absent/conflict phải giữ nguyên và PASS. Cấm đổi tests khác.

Codex immutable review_resume80.py: unknown/canonicalprimary × Englishunique/absent/conflict, và negative không bất định; không nuốt acronym, giữ EN exact. Thêm regression79/78/76/75 và fullsuite. Gemini review đúng actual fixture, không claim API hoặc E2E từ mock.

Giới hạn cố ý: arbitration chưa dùng English để xác nhận acronym; product recovery không cho phép đoán acronym. Cần kiểm context hai slot thực tế trước đóng G04. Nếu pending template làm mất một slot sau correction, lập batch có phản chứng riêng, không che lỗi. Gain0.65/mic1.1/VAD/timer/IPA/MQTT giữ, backendOFF. Không deploy trong executor; no complete.
