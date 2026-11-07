# repair65 — native Azure fallback có giới hạn

## Context và quyết định

Hợp đồng riêng sau timer64 hoàn tất source verification. Advisory live `ec01d907-7f3b-401f-8c72-e4776efdc514`, deepseek-flash, 1307 tokens, finish stop, không truncation. `.ai-flow/RESUME65_ASR_BRIEF.md`, `.ai-flow/RESUME64_ASR_PROBE.md` chứa dữ liệu thật. GPT bác giới hạn recognize_once<=9s như bảo đảm đủ câu: khoảng lặng giữa câu vẫn có thể cắt. Dùng native continuous recognition tới EOF, chỉ trả khi session kết thúc bình thường; không nhận kết quả partial tại deadline.

DeepSeek ownership: file mới `AI ADAM/src/azure_stt_fallback.py`, `AI ADAM/src/voice_listener.py` chỉ import + fallback gate sau Google/retry trước STT timing/stale guard, file mới `AI ADAM/tests/test_azure_stt_fallback_20261017.py`. Không sửa normalizer/phrase splitter/session/IPA/gain/VAD/providers LLM. Gemini read-only sau bàn giao; GPT kiểm độc lập và E2E. Coding tuần tự sau timer.

## Acceptance và thiết kế tối thiểu

1. Google thành công giữ nguyên transcript/alternatives, không gọi Azure. Google+weak retry không transcript (UnknownValue hoặc empty_result) mới fallback. Google RequestError giữ existing error behavior trong batch này. Không fallback sau kết quả Google nonempty dù nghe sai; context layer hiện có xử lý tiếp.
2. Chỉ valid WAV mono PCM16 16k, hữu hạn duration 0<duration<=30s, đủ packet production threshold10KB; packet còn đúng phiên. Đưa SAME raw WAV, không gain hoặc phrase injection text. Phiên idle wake hợp lệ với tokenNone vẫn dùng stale-session equality hiện có.
3. Native Azure SDK đã cài; cấu hình key/region dùng helper hiện có nhưng không log/in giá trị hoặc lỗi SDK nguyên văn. Thiếu dependency/config/network/error/NoMatch => None, giữ spoken clarification. PhraseListGrammar soft hints catalogue ENGLISH_TERMS cộng Encoder/Cơ điện tử/IUH/Adam; không sửa recognized text, không ép ai thành AI.
4. PushAudioInputStream PCM + continuous recognized/session_stopped/canceled events. Gom các RecognizedSpeech đúng thứ tự, chỉ trả sau EOF/session_stopped không bị canceled. Nếu không hoàn tất toàn bộ trong6s caller bỏ TẤT CẢ text, không transcript đầu câu. Stop native recognizer trong finally. `ponytail:` native cloud deadline; single-flight daemon thread+nonblocking lock giới hạn tối đa một request đang chạy kể cả network call không hủy được, packet sau bỏ fallback nếu slot bận; nâng sang worker process khi cần hard cancel native SDK. Không dùng ThreadPoolExecutor context chờ quá deadline.
5. Result Google-compatible alternative transcript không confidence bịa, thêm provider=azure trong result/stt_info để audit; downstream raw STT đúng output provider. Không lộ key qua traceback. Caller current-token check trước và sau call, không publish/history/UI từ worker. Deadline/late completion không ảnh hưởng phiên mới. Import/SDK không được tạo network khi module import hoặc unit test.

## Validation chính xác

Từ `AI ADAM`:

`D:/robot_service/AI ADAM/venv/Scripts/python.exe -X utf8 -m pytest tests/test_azure_stt_fallback_20261017.py tests/test_stt_phrase_segments.py tests/test_stt_latency_feedback.py tests/test_session_transport_20261017.py tests/test_technical_name_language_20261017.py -q --tb=short`

Tests mock native SDK và I/O, không credentials/network: successful multi-segment EOF order; partial timeout/cancel/noMatch/error/SDK missing/config missing =>None; invalid/oversize/shortwav; single-flight/deadline/late result; raw content unchanged; actual listener gate Google success skips, Google empty+UnknownValue fallback, stale before/after drops, provider/raw metadata. Test API seam cho Google stage có thể cần helper nhỏ để listener loop dùng trực tiếp; không duplicate recognition code.

GPT fullsuite không backend live, native probes cùng actual capturedWAV (không gọi replay E2E), sau đó mới loa–mic thật với observer/timeline/ACK và ma trận cũ. Source PASS không thay physical, không bảo đảm100% mọi giọng. Không final rollout khi còn fail.
