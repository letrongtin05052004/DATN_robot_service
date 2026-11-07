# Repair 26 — bàn giao backend

- File đổi: `AI ADAM/src/assistant.py` (3 hunk), `AI ADAM/tests/test_e2e_la1_regressions.py` (9 cases mới), báo cáo này. Giữ dirty edits; snapshot trước sửa tại `artifacts/e2e_la1_repair_20261013/assistant_before.py` và `test_regressions_before.py`.
- Checkpoint SHA256 trước sửa: assistant `793dce349288b7bbe1b3cf1a3d62422736e25ee4b0dee9133d4a7098909e7efb`; tests `22e65cc7928796300dc73ace8c7ccd89871f2f3452d2b8c810ff4774e20ba30a`.
- S1: sau blocked/raw/core off-topic checks, explicit major names trả `ResolutionResult` giữ nguyên câu, `is_follow_up=False`. Không trả None để tránh resolver kế tiếp lại clarify cold query. Orphan và verified contextual follow-up giữ nguyên; mixed off-topic/injection vẫn reject.
- S2: correction chỉ chạy khi `not use_domain_knowledge`; bỏ counters/cue classification. Domain prompt so riêng Cơ khí/Chế tạo máy/Cơ điện tử, không thay bằng AI/robot; không khẳng định xu hướng thị trường/chương trình IUH chưa xác minh. OutputGuard/official/source policy không sửa. Regression giữ nguyên raw response có “Cơ khí chế tạo máy” nhằm kiểm local override, không chứng nhận chất lượng nội dung response đó.

## Lệnh/kết quả

PowerShell repo root, trước mỗi pytest:

```powershell
$env:PYTHONUTF8='1'
$env:PYTHONPATH='D:\robot_service\AI ADAM;D:\robot_service\AI ADAM\src'
```

- Trước 3 hunk, chạy `& 'AI ADAM/venv/Scripts/python.exe' -m pytest 'AI ADAM/tests/test_e2e_la1_regressions.py' -q`: exit 1, `4 failed, 8 passed`. Fail exact cold S1, hai S2 domain cases, distinct-three prompt.
- Sau sửa, chạy PLAN targeted:

```powershell
& 'AI ADAM/venv/Scripts/python.exe' -m pytest 'AI ADAM/tests/test_e2e_la1_regressions.py' 'AI ADAM/tests/test_source_grounding.py' 'AI ADAM/tests/test_retrieval_source_policy.py' 'AI ADAM/tests/test_scope_routing.py' -q
git diff --check
```

- Targeted: exit 0, `177 passed, 65 subtests passed in 2.49s`. Diff check exit 0; có warning LF/CRLF ở dirty files khác.
- Không API thật, deploy/restart, sửa guard/source/audio/Flutter, gọi coding agent khác. Parent chạy full verification và real-provider/acoustic/human gates. Chưa kết luận E2E PASS; runtime chưa reload repair này.

## Checkpoint cuối

- Thêm `ponytail:` giới hạn explicit recognition ở bốn tên ngành, upgrade qua shared topic recognizer khi cần sản phẩm; normalize một lần. Vị trí vẫn sau safety/raw/core off-topic checks.
- Chạy lại đúng PLAN targeted command trên: exit 0, `177 passed, 65 subtests passed in 2.42s`. Dừng coding, bàn giao parent full verification.

## Amendment — sửa contract test cũ

- Chỉ sửa vùng test lỗi và hai test ngay cạnh trong `AI ADAM/tests/test_communication_followup.py`; không đổi assistant/guard/prompt trong bước này. Snapshot SHA256 khớp `21ED8381E4B4153413677564FB875C38A7C4AA5AA40338560073365D88B5B247`. Diff với snapshot: 48 insertions, 21 deletions.
- Đổi test cũ thành `test_major_advice_output_guard_rejects_unsupported_iuh_major_list`: raw fake có “của IUH” bị OutputGuard reject `unsupported_institutional_claim`; final bằng insufficient evidence, khác raw, không tự sinh correction, sources cleared.
- Tách generic fake gộp ngành: chỉ assert không gắn IUH/correction; không assert final==raw, không chứng nhận fake đúng nghĩa. Prompt quality/live provider là gate riêng.
- Coverage hiện có chưa chứng minh official correction còn chạy vì câu so sánh generic chuyển sang domain synthesis. Thêm một test hẹp với câu official, context là correction đã grounded, fake provider và spy correction: xác nhận một provider call, một correction call, final đúng correction. Không mạng/API.
- Lần chạy đầu test official mới lỗi signature `ask(force_provider=...)`; sửa test dùng `stream_answer(force_provider=...)`, không đổi production.

```powershell
$env:PYTHONUTF8='1'
$env:PYTHONPATH='D:\robot_service\AI ADAM;D:\robot_service\AI ADAM\src'
& 'AI ADAM/venv/Scripts/python.exe' -m pytest 'AI ADAM/tests/test_communication_followup.py' -k major_advice -q
```

- Kết quả cuối: exit 0, `16 passed, 262 deselected in 1.53s`.
- PLAN targeted command trên: exit 0, `177 passed, 65 subtests passed in 2.41s`.
- `git diff --check`: exit 0; `git diff --no-index --stat` với snapshot trả 1 theo semantics có diff, không phải test lỗi.
- Không full suite/restart/deploy trong worker. Dừng coding, parent tiếp tục verification; runtime14932 chưa reload. Chưa E2E PASS.
