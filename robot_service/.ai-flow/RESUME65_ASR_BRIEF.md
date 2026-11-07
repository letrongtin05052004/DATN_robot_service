# Context dự kiến repair65 — fallback nhận âm, chưa triển khai

Physical63 valid WAV 162860 bytes bị Google UnknownValue, không mở session. Native Azure SDK đã cài, credentials dùng cùng speech runtime; probes `.ai-flow/RESUME64_ASR_PROBE.md` cho thấy có ích trên cùng WAV nhưng không sửa mọi trường hợp. Không thay provider mù hoặc alias badword.

Source đã spot-check:
- `src/voice_listener.py:625` `_recognize_google_phrases` giữ phrase order/all-or-nothing, nhận `sr.AudioData`. Google show_all có thể trả rỗng thay vì raise. Helper split10–30s, không sửa helper này.
- Loop ~2037–2104 đọc WAV từ Pi, Google primary, UnknownValue mới weak retry nếu eligible, sau đó text rỗng yêu cầu nói lại. Có guard `_session_packet_current()` sau recognition và trước publish; token capture trước STT. Receipt feedback tồn tại trong active session.
- `analyze_stt_result` nhận dict alternative gồm transcript/confidence, bảo toàn alternatives. Repair/context/sourceguard phía sau phải giữ nguyên.
- `src.speech_terms.ENGLISH_TERMS` catalogue chung, `tts_stream._azure_speech_config()` trả key/region trong memory; không in/log credentials. Native Azure PushAudioInputStream cho PCM, PhraseListGrammar gợi ý nhẹ, không sửa text.

Phương án cần phản biện: thử Azure CHỈ khi Google+retry không có transcript, packet còn đúng phiên. Giới hạn packet PCM16 mono16k <=9s để recognize_once không cắt câu dài; đường Google long-phrase nguyên vẹn. Không đổi VAD/gain/timer/IPA, không tạo partial transcript/fake history. Deadline 6s phía caller, single-flight daemon worker với semaphore để request treo không nhân vô hạn; worker trả kết quả local, chỉ caller còn chờ và token đúng mới tiếp nhận. SDK thiếu/key thiếu/NoMatch/error/deadline thì giữ hỏi lại hiện hành, không exception secrets. Chỉ fallback success mới set provenance azure; Google success không gọi Azure. Không confidence giả. Catalogue hint không ép đại từ ai thành AI.

Rủi ro cần advisor nhận xét: once partial, empty Google result vs Unknown, timeout thread không hủy network, late results/stale session, accidental test networkcalls, phrase hallucination. Không scope/ownership/verdict decisions. Đây chưa phải hợp đồng code; chốt sau timer64B bàn giao và advisory.
