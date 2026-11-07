# Repair từ data acoustic — verification kế tiếp26

## Nguyên nhân tái hiện trước sửa

Codex12:30:31–35 chạy isolated assistant fixture no-context với runtime client thật `ds/deepseek-chat`, cloud_first, không mutate backend/audio:

- S1 session `session_20261013_123031_221b7865`: calls0, provider=context_resolver, clarify103 ký tự. “Hai ngành này” đòi antecedent mặc dù câu đã nêu hai lĩnh vực.
- S2 session `session_20261013_123031_e0224be1`: calls1; raw response guard=`approved_domain_knowledge`, unsupported_major_claim=True. Raw gộp “Cơ khí chế tạo máy”, đưa AI làm lựa chọn ngành, không có IUH claim. Backend thay bằng correction IUH, guard reject rồi fallback. Không phải DeepSeek từ chối; cả local override và prompt ambiguity cần sửa.
- Diagnostic này live API/no-audio, không chứng minh raw response lượt12:19 giống hệt (log cũ không giữ first-response). Không ghi keys/headers.

## Ownership và sửa nhỏ nhất

Claude đã duyệt trên evidence Codex. Gemini duy nhất backend/tests: `AI ADAM/src/assistant.py`, `AI ADAM/tests/test_e2e_la1_regressions.py`, report `.ai-flow/GEMINI_E2E_LA1_REPAIR_26.md`. DeepSeek advisory read-only; chỉ coding tooling sau backend nếu cần. Không coding đồng thời; preserve dirty tree.

1. S1 sau safety/raw/core off-topic checks: explicit subjects ngay trong câu có ưu tiên trước historical/deictic resolution. Reuse EntityMemory/logic nhận diện sẵn có, không bypass theo từ “ngành” rộng. Orphan deictic vẫn clarify, verified contextual follow-up không đổi.
2. S2 correction gate `not use_domain_knowledge`; bỏ OR ba-ngành khi generic domain/sources-cleared. Official SQLite route, OutputGuard và pending source giữ nguyên. Không thêm counters/cue abstraction.
3. Domain prompt khi câu có Cơ khí/Chế tạo máy/Cơ điện tử: so riêng đúng ba lựa chọn; AI/robot là sở thích/ứng dụng, không thay ngành; giữ kiến thức nghề nghiệp chung, không claim chương trình/cơ cấu IUH. Không hardcode câu trả lời thay LLM, không add dependency/class/config.

## Tests/acceptance

- Regression exact S1coldsession, orphan clarify, mixed off-topic/injection vẫn reject, verified context unchanged.
- Exact S2/provider giả có substring “Cơ khí chế tạo máy” không bị thay correction; prompt nêu ba requested choices riêng. So2ngành vẫn pass; fabricatedIUH vẫn reject; official/source policy không đổi.
- Reproduce regression failures trước patch; không weaken tests.
- Codex tự chạy full backend/audio riêng + targeted sourcepolicy/resolver/lifecycle/Flutterevents. Real provider post-fix ghi raw/final/callcount/guard và kiểm ý nghĩa, không chỉ guardpass.
- Acoustic mới chỉ sau runtime reload: speaker→mic, rawSTT/turn/answer/all IDs ACK+tabletcompleted. Synthetic không humanPASS; chưa có WAVmic không fake RMSclip.

```powershell
$env:PYTHONUTF8='1'
$env:PYTHONPATH='D:\robot_service\AI ADAM;D:\robot_service\AI ADAM\src'
& 'AI ADAM/venv/Scripts/python.exe' -m pytest 'AI ADAM/tests/test_e2e_la1_regressions.py' 'AI ADAM/tests/test_source_grounding.py' 'AI ADAM/tests/test_retrieval_source_policy.py' 'AI ADAM/tests/test_scope_routing.py' -q
& 'AI ADAM/venv/Scripts/python.exe' -m pytest 'AI ADAM/tests' -q
& 'AI ADAM/venv/Scripts/python.exe' -m pytest Audio_service/tests -q
& 'AI ADAM/venv/Scripts/python.exe' tools/e2e_la1_acoustic_run.py --self-check
git diff --check
```

## Reload

### Live rollout mới 13/10/2026 13:01

Người dùng yêu cầu đóng tiến trình cũ trừ MQTT, nạp bản mới và thu E2E thật. Identity check backend14932/launcher3616 rồi Stop-Process thành công; MQTT5808 giữ nguyên. Khởi backend source repair26 với logs `backend_stdout_la1_20261013_1301.log`/stderr tương ứng. Build Flutter bằng version flags 1.0.8+15 từ source hiện tại, backup APK installed trước install-r; không sửa pubspec hay reset data. Pi kiểm hash/config cap30 production trước test, không đổi gain/VAD/ALSA/MQTT.

DeepSeek duy nhất tooling owner: `tools/e2e_la1_acoustic_run.py`, `artifacts/deploy_20261008/communication_live_runner.py`, test hẹp nếu cần `AI ADAM/tests/test_communication_live_runner.py` (chỉ tooling test, không backend logic). Thêm tùy chọn backend-log/output-dir và timeout chờ accepted hữu hạn mặc định giữ hành vi cũ, wrapper dùng90s; hết timeout không coi PASS. Giữ exact-ID/subtitle/SSH pin/sourcevolume và bằng chứng raw; không bơm transcript/status. Gemini không coding đồng thời. Self-check/tests tooling rồi Codex spot-check trước acoustic. Observer MQTT foreground bounded có thể lưu WAV thật; không vòng đường launcher nếu bị chặn.

## Amendment sau full verification: contract test cũ

- Full backend: `1 failed, 1329 passed, 3 skipped, 109 subtests passed`. Lỗi duy nhất `test_major_advice_output_guard_replaces_unsupported_iuh_major_list` trong `AI ADAM/tests/test_communication_followup.py`: generic domain `sources_cleared` bị test ép tự sinh danh sách IUH.
- Claude tư vấn trên trích đoạn Codex, tool đọc source aborted; không coi đây là independent source review. Gemini thêm ownership chỉ vùng test lỗi và test ngay cạnh trong file trên. Snapshot `artifacts/e2e_la1_repair_20261013/test_communication_followup_before.py`, SHA256 `21ED8381E4B4153413677564FB875C38A7C4AA5AA40338560073365D88B5B247`.
- Đổi test sang reject fake có `của IUH`, assert final là insufficient evidence, raw bị guard reject, không tự sinh correction IUH. Tách test generic không được gắn IUH; không chứng nhận fake gộp/sai ba ngành là đúng. Giữ test chất lượng prompt và live API riêng. Đối chiếu coverage official verified; thêm một test hẹp nếu thiếu.
- Không đổi assistant/guard/prompt để phục vụ expectation sai. Nếu institutional fake không bị reject thì dừng báo backend bug, không làm yếu test. Chạy `test_communication_followup.py -k major_advice -q`, targeted và full backend lại; Codex tự xác nhận diff với snapshot.

Snapshot source trước patch bảo toàn dirty edits. Runtime hiệnPID14932 vẫn bản trước repair. Stop từng bị tool policy chặn: không retry đường vòng/agent bypass. Nếu user chưa dừng process thì xin đóng backend sau local validation để mở bản mới. Không đổi Pi/gain/VAD/ALSA/MQTT/Flutter/guard/source.
