# GPT review65 — CHANGES_REQUIRED

Executor test hẹp PASS chưa đủ. `python -X utf8 -m pytest artifacts/session_context_20261017/review_resume65.py -q --tb=short`: 4 FAIL, bằng chứng exact source:

- `_resolve_speech_config` tạo SpeechConfig không gán speech_recognition_language, native default không phải vi-VN. Phải set rõ vi-VN.
- `_soft_hints` tìm ENGLISH_TERMS trên voice_listener qua sys.modules nhưng module không export nó. Hint chỉ có4basewords, mất PLC/Python/AI... Dùng trực tiếp `src.speech_terms.ENGLISH_TERMS`, không introspection.
- `on_recognized` bỏ qua NoMatch sau đoạn nhận được; EOF bình thường trả transcript đầu bị cụt. Mixed recognized+NoMatch phải reject toàn bộ; không publish partial.
- `_extract_pcm` chấp nhận WAV khai báo nframes nhưng thiếu2000bytesPCM. Phải kiểm len(pcm)==nframes*2, reject oversize trước parse để metadata/trailing garbage không cấp phát vô hạn.

Xóa compatibility không cần: _resolve_speech_config chỉ hỗ trợ tuple(key,region) đúng API _azure_speech_config, không native SpeechConfig ducktype/configobject. Giữ _load_tts_stream seam hiện có để tests mock; test _patch_tts đổi fixture sang tuple dummy, không hạ assertions. AudioStreamFormat dùng constructor native đã probe, bỏ thử get_pcm_format không cần. Không thêm factory/framework/config.

Test còn thiếu integration: fallback_gate/accept bool unit không chứng minh listener gọi đúng lúc. Bổ sung actual WakeWordListener._loop với one-packet fake camera/Recognizer and native fallback mock; Google nonempty skip, Google UnknownValue+empty gọi fallback, RequestError skip, stale packet trước/sau không publish. Mock toàn bộ cloud calls; không fake code-only acceptance thành physicalPASS. Giữ every existingassertion; nguyên tắc language/hints/mixednomatch/trustboundary thêm tests không sửa GPTcounterexamples.
