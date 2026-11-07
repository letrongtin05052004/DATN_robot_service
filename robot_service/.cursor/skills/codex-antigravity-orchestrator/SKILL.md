---
name: codex-antigravity-orchestrator
description: Điều phối tuần tự pipeline Codex, DeepSeek backend và Antigravity Flutter trong repo này, từ planning qua implementation, verification và repair.
---

# Codex–DeepSeek–Antigravity Orchestrator

Codex là orchestrator gọn và final verifier. DeepSeek sở hữu backend track; Antigravity sở hữu Flutter track và integration handoff. Giao tiếp bằng các file trong `.ai-flow/` và luôn chạy tuần tự.

## Quy trình

1. Đọc `AGENTS.md`, `.ai-flow/REQUEST.md` và `.ai-flow/STATE.json`.
2. Nếu phase là `planning`, dùng tìm kiếm hẹp để chọn file ứng viên. Với task không tầm thường (từ 3 file, liên track, module lạ hoặc cần đọc source rộng), tạo `.ai-flow/DEEPSEEK_ADVISORY_TASK.json` từ `assets/deepseek-advisory-task.example.json`, rồi chạy advisor read-only:

   ```powershell
   & .cursor/skills/codex-antigravity-orchestrator/scripts/invoke-deepseek-advisor.ps1 -DryRun
   & .cursor/skills/codex-antigravity-orchestrator/scripts/invoke-deepseek-advisor.ps1
   ```

   Đọc JSON advisory trước, sau đó chỉ spot-check evidence/rủi ro quan trọng. DeepSeek không được quyết định scope, ownership hay acceptance criteria. Helper lỗi hoặc bị tắt thì fail-open để Codex xử lý trực tiếp.
3. Khảo sát phần còn cần xác nhận và viết `.ai-flow/PLAN.md`; nếu có backend track, tạo `.ai-flow/DEEPSEEK_TASK.json` từ `assets/deepseek-task.example.json`, rồi đổi phase thành `implementation`. Không sửa code ứng dụng.
4. Với backend track, chạy dry-run rồi executor thật:

   ```powershell
   & .cursor/skills/codex-antigravity-orchestrator/scripts/invoke-deepseek-implementer.ps1 -DryRun
   & .cursor/skills/codex-antigravity-orchestrator/scripts/invoke-deepseek-implementer.ps1
   ```

   Manifest phải chia ownership theo batch nhỏ, test commands dùng `argv`, và prompt không vượt 28.000 ký tự. Với file lớn, có thể dùng `file_excerpts` ánh xạ path trong `allowed_files` sang các range `[start_line, end_line]`; executor vẫn snapshot/hash toàn bộ file và chỉ gửi trích đoạn vào prompt. Executor nạp API key từ DPAPI, kiểm tra structured edits, chạy tests và tạo `.ai-flow/DEEPSEEK_IMPLEMENTATION.md`.
5. Không dùng `deepseek-codex-helper` read-only để thay cho backend executor. Khi executor fail, đọc blocker/report và không gọi Antigravity cho tới khi backend được xử lý.
6. Sau khi backend bàn giao, hoặc ngay sau planning nếu không có backend track, gọi Antigravity từ repo root:

   ```powershell
   & .cursor/skills/codex-antigravity-orchestrator/scripts/invoke-antigravity.ps1 -Unattended
   ```

7. Nếu script không tìm thấy `agy`, yêu cầu người dùng khởi động lại IDE/phiên Codex để nhận PATH mới; không tự cài lại.
8. Khi phase là `verification`, đọc các artifact, kiểm tra file thay đổi và chạy validation trong `PLAN.md`. Với diff lớn hoặc lỗi khó triage, đổi advisory manifest sang stage `verification`/`repair`, cho DeepSeek tóm tắt diff/log rồi Codex spot-check. Không sửa code ứng dụng.
9. Viết `REVIEW.md` bắt đầu bằng `PASS` hoặc `CHANGES_REQUIRED` và cập nhật `STATE.json` theo `AGENTS.md`.
10. Nếu phase thành `repair` và chưa đạt `max_iterations`, giao từng lỗi về đúng owner, chạy DeepSeek trước Antigravity khi cả hai cùng có việc, rồi verification lại.
11. Chỉ kết thúc khi `PASS`, đạt giới hạn vòng lặp, hoặc có blocker cần người dùng quyết định.

## DeepSeek advisor read-only (không phải implementer)

Skill `deepseek-codex-helper` là tầng scout/triage giá rẻ, tách biệt với DeepSeek backend implementer:
- **Trước khi chốt `PLAN.md`**: Tự đọc nhóm file đã duyệt, tạo impact summary, rủi ro, edge cases và test gợi ý để giảm source Codex phải nạp.
- **Trong `verification`/`repair`**: Tóm tắt diff hoặc log lỗi đã chọn và đề xuất giả thuyết nguyên nhân gốc rễ.

Quy tắc khi tham vấn:
- Mặc định gọi cho task không tầm thường; bỏ qua task nhỏ/hiển nhiên để tránh overhead.
- Không chuyển nguyên `REQUEST.md`, toàn bộ lịch sử chat, log lớn hay toàn bộ diff. Chỉ chuyển trích đoạn liên quan hoặc file cụ thể trong ngân sách token.
- Dùng `DEEPSEEK_ADVISORY_TASK.json`; kết quả theo phase được lưu tại `.ai-flow/DEEPSEEK_<PHASE>_ADVISORY.json` và phải có usage khi live call thành công.
- Helper không cập nhật file, không có shell/tool và không được tạo báo cáo `DEEPSEEK_IMPLEMENTATION.md`.
- Không coi phản hồi của DeepSeek là verdict `PASS` hay `CHANGES_REQUIRED`. Codex phải tự đối chiếu mã nguồn và test thực tế trước khi kết luận.

## Ranh giới

- Chỉ dùng `-Unattended` khi người dùng đã yêu cầu pipeline hoàn toàn tự động.
- Không commit, push, deploy, xóa file hoặc mở rộng phạm vi.
- Không gọi Antigravity nếu `PLAN.md` chưa có acceptance criteria và validation commands.
- Không gọi Antigravity khi backend track bắt buộc chưa có báo cáo bàn giao hợp lệ của DeepSeek.
- Không chạy DeepSeek và Antigravity đồng thời trong cùng workspace.
- Không tự áp patch từ câu trả lời chat. Chỉ script executor được áp structured edits sau khi path, ownership, hash và exact old text đều hợp lệ.
- Nếu workspace không có Git, dựa vào danh sách file trong `IMPLEMENTATION.md` và nhắc người dùng rằng khả năng rollback bị hạn chế.
