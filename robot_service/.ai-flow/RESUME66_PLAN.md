# repair66 — unknown phrase slot tổng quát, sau repair65

Context `.ai-flow/RESUME66_HELDOUT.md`; DeepSeek read-only advisory live aa3d2c47-e458-4bdb-b8e3-db9ddeb3e04e, deepseek-flash,1013tokens,stop,no truncation. GPT đã đối chiếu `_AVAILABILITY_SLOT`, adjacent finder, actual classifier/stream. Không thêm alias cụ thể bio cơ/bi ô xi=>PLC.

Ownership DeepSeek: `AI ADAM/src/session_speech_context.py`, append `AI ADAM/tests/test_academic_context_generalization_20261017.py` và `test_explicit_correction_context_20261017.py`. Chỉ sau65B bàn giao, không coding đồng thời. Gemini critic và GPT verification sau. Không sửa assistant/classifier nếu shared slot đã đủ, không đổi sourceguard/privacy/normalizer/IPA/timer/gain/VAD/listener.

Thiết kế tối thiểu: bounded unknown phrase1–4 Unicode-letter words trong SLOT của khung có học/dạy/môn/học phần ... không. Giữ canonical catalogue và `_TERM_TOKEN` cho target; không mở bare-correction thành arbitraryphrase. Không nhận conjunction/list/multiintent: và/hoặc/hay/với/cùng/rồi/nhưng/cho/để/trong/tại/của... hoặc comma/slash/ampersand; không nuốt negation. Tránh `.*`/global replacement. Có thể dùng một constant word/phrase regex để chia sẻ `_AVAILABILITY_SLOT` và OLD span trong `_ANCHORED`; NEW target vẫn grammar hiện hành. Anchored OLD phải khớp exact heardslot, không được bỏ mismatch rồi mượn topic cũ. Chú thích `ponytail:` ceiling4words/đường nâng khi có evidence.

Acceptance:
- Actual raw “tôi điện tử có học bio cơ không?” và “cơ điện tử có học bi ô xi không?” -> đính chính PLC/SCADA/IoT/Python giữ nguyên toàn bộ frame; raw/history không sửa. Không yêu cầu user nói lại câu đầy đủ khi đủ single-slot evidence.
- Lượt trước có đáp án generic hay hỏi rõ đều sửa được. Target chưa biết hỏi lại bằng lời, giữ pending; chained corrections cùngframe. Anchored OLD đúng/mismatch đều được test.
- “PLC và SCADA”, “PLC hoặc CNC”, hai availability slots không collapse. Social/person/unsafe/intervening/reset không được mượn. Public robot learning vẫn đi technical route, IUH course thiếu source không hallucinate.
- Actual get_context_str method-bound trên academic unknownmultiword không gọi hybrid/provider nếu không có verifiedstructuredsource, không hỏi thừa trường. Mock chỉ I/O, không mock classifier/guard away.

Validation từ `AI ADAM`:

`D:/robot_service/AI ADAM/venv/Scripts/python.exe -X utf8 -m pytest tests/test_academic_context_generalization_20261017.py tests/test_explicit_correction_context_20261017.py tests/test_round2_clarification_integration.py tests/test_session_context_20261017.py tests/test_scope_routing.py tests/test_communication_topics.py -q --tb=short`

GPT actualsource heldouts + fullsuite sau65B/66, rồi native cloud actualWAV/physical ma trận. Không complete từ test source. Các case bài Thịnh/AI ngữ cảnh vẫn kiểm trong ma trận cũ, không ép mọi ai thànhAI.
