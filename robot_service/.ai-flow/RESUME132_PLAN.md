# repair132 — missing technical prefix, không sửa âm thanh

## Evidence và nguyên nhân

RESUME132_TRIAGE.md: WAV1 native Azure nhận đủ câu; Google bỏ ba từ. Codex actual callback probe trả functional_subject=None, prefix_gate=False, detector=None, backend_context=None. Backend2337–2390 vì thế không yêu cầu native initial evidence; validator1095 cũng từ chối frame này. Không có bằng chứng Azure đã chạy trong turn131. Scope từ chối raw thiếu domain không phải bằng chứng phải nới scope.

## Ownership và thay đổi nhỏ nhất

DeepSeek sole app owner: `AI ADAM/src/session_speech_context.py`, chỉ prefix gate/detector và constants ngay cạnh. Codex sở hữu tài liệu và independent tooling/tests. Gemini read-only review; không Antigravity/Claude/Muse. Không sửa native/listener/backend/assistant/scope/Flutter, gain0.65/mic1.1/adaptive/VAD/timer/IPA/catalog/deadline6s.

Giữ nguyên grammar cũ device/help-device. Thêm frame **predicate-first** hữu hạn gồm các thao tác chung nhận dạng / xử lý / giám sát / điều khiển, có đối tượng không rỗng và how-tail cũ (ra sao/như thế nào/thế nào), <=240chars, không URL/email/newline/dấu phân câu giữa/multiple clauses. Không tạo alias hoặc regex literal nguyên câu. Từ đầu không phải tên/đại từ; ca chứa `ai` đại từ không eligible. Grammar này chỉ quyết định thăm dò, KHÔNG suy ra thuật ngữ.

Với frame MỚI, `detect_prefix_question` chỉ nhận actual full alternative có **một firsttoken EXACT canonical catalog + đúng một helpglue hiện có (giúp hoặc hỗ trợ) + đúng một devicefamily hiện có (robot/hệ thống/máy/thiết bị) + TOÀN BỘ rawtokens không đổi**. Không chấp nhận chỉ term+raw, thiếu device/glue, reorder/duplicate/multiterm, đổi tail, tên/đại từ hay lowercase ai. Với frame CŨ giữ contract130/131, không cho nhánh generic equality bypass điều kiện frame mới. Kết quả giữ nguyên proposed_question từ actual Azure, raw/archive không đổi; xác nhận miệng trước resolve như pipeline hiện có. Một comment ponytail nêu grammar ceiling và mở rộng bằng evidence/heldouts.

## Acceptance định trước

- Pure và actual callback/listener/process_question: raw gốc cùng actual Azure tạo proposal, không gọi LLM trước oral yes; yes phục hồi nguyên câu, no/explicit correction giữ predicate/raw/session.
- Heldout đa thuật ngữ/device/glue: xử lý dữ liệu cảm biến, giám sát nhiệt độ, điều khiển động cơ; không chỉ câu AI.
- Negative: tên/ai đại từ, thiếu object/how-tail, arbitrary prefix, lowercase term, nhiều term/glue/device, changed tail/number/negation, URL/email/compound/newline; raw unchanged khi null/timeout, context stale/SID/count sai; alternatives conflict reject.
- Tất cả tests cũ prefix126/transport128/initial/head/ASR còn đạt. Không sửa oracle/skip/xfail.
- Backend OFF trong full regression. Sau review/logic/full đạt mới reload candidate để physical AI2/3/variant/pronoun theo handoff; ba phiên mới mỗi scenario dùng đóng gate. Không nói yes nếu proposal sai term.
- G01/G02/G03/G04/G05/G11 liên quan; toàn G01–G12 vẫn OPEN tới nghiệm thu đầy đủ.

## Validation

Cwd `AI ADAM`: `venv/Scripts/python.exe -X utf8 -m pytest ../artifacts/session_context_20261018/review_prefix132.py ../artifacts/session_context_20261018/review_prefix126.py ../artifacts/session_context_20261018/review_prefix_transport128.py ../artifacts/session_context_20261018/review_initial_head121.py ../artifacts/session_context_20261018/review_head_transport123.py ../artifacts/session_context_20261018/review_initial113.py tests/test_asr_correction_confirmation_transport_20261017.py tests/test_asr_correction_confirmation_20261017.py -q --tb=short`.

Full giữ lệnh HANDOFF_20261019.md, XML mới pytest_resume132_full.xml. Sau focused/diff Gemini review mới full/hardware. Rủi ro thêm bounded native call<=6s cho predicate-first; actual native cũng có thể sai nên tuyệt đối không tự nhận proposal hoặc thay raw.

## Phản biện

DeepSeek advisory live3005001a-c8b8-45fb-8083-441eba5786f3,deepseek-flash2461tokens/stop/no truncations: cảnh báo cần phân biệt gate/validator/scope, không mở regex riêng ca. Codex actual probe đã phân biệt gate+detector. Gemini vòng đầu nêu wake/passive/1200ms/override không có evidence, Codex bác và yêu cầu review lại source thật; chưa tính vòng đó là source review PASS.
