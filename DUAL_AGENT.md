# Quy trình Phối hợp Song Agent: Gemini (Antigravity) ⟷ Claude (Chính thức)

Hệ thống hoạt động theo mô hình **Dual-Agent Pair Programming** khép kín giữa 2 bên:
- **Gemini (trong Antigravity):** Host Orchestrator, Explorer & Implementer.
- **Claude (Tài khoản chính thức qua Claude Code CLI):** Chief Architect & Senior Reviewer.

---

## 1. Phân chia Vai trò & Trách nhiệm

```mermaid
flowchart TD
    User(["Người dùng"]) -->|1. Yêu cầu tính năng / Fix bug| Gemini["Gemini (Antigravity)"]
    Gemini -->|2. Đọc context & gửi spec| Bridge["scripts/ask_claude.sh"]
    Bridge -->|3. Lấy ý kiến kiến trúc / plan| Claude["Claude (Official Account)"]
    Claude -->|4. Trả về Architecture / Plan| Gemini
    Gemini -->|5. Viết code & Chạy Test| Code["Codebase & Unit Test"]
    Code -->|6. Gửi Git Diff nghiệm thu| Bridge
    Bridge -->|7. Review & Phản biện độc lập| Claude
    Claude -->|8. Xác nhận PASS / Refactor| Gemini
    Gemini -->|9. Báo cáo kết quả hoàn thiện| User
```

| Vai trò | Phân công nhiệm vụ | Công cụ sử dụng |
| :--- | :--- | :--- |
| **Gemini (Antigravity)** | - Giao tiếp trực tiếp với người dùng.<br>- Đọc quét mã nguồn, file log, tóm tắt context.<br>- Viết mã nguồn, chạy terminal (build, test, git).<br>- Điều phối gọi Claude qua CLI bridge. | - Tool Antigravity (read, write, bash, subagents).<br>- Script `./scripts/ask_claude.sh`. |
| **Claude (Official)** | - Hoạch định kiến trúc hệ thống (Architecture Spec).<br>- Giải quyết logic phức tạp, thuật toán hóc búa.<br>- Soi lỗi độc lập (Reviewer), kiểm tra edge cases và bảo mật. | - Claude Code CLI (`claude -p`).<br>- Tài khoản Anthropic chính thức (Claude Pro / Max / API). |

---

## 2. Các lệnh Cầu nối (Bridge Commands)

Gemini kích hoạt Claude bằng script tại thư mục dự án:

1. **Hỏi ý kiến kiến trúc / lập kế hoạch:**
   ```bash
   ./scripts/ask_claude.sh "Dựa trên yêu cầu sau: <yêu cầu>, hãy thiết kế kiến trúc và liệt kê các bước triển khai chi tiết."
   ```

2. **Gửi file kèm theo để Claude phân tích:**
   ```bash
   ./scripts/ask_claude.sh "Hãy phân tích và tối ưu hàm này" --file path/to/file.py
   ```

3. **Gửi Diff để Claude Review trước khi chốt:**
   ```bash
   git diff | ./scripts/ask_claude.sh "Hãy review khắt khe đoạn code diff này. Có lỗi logic, edge case hay vi phạm bảo mật nào không?"
   ```

---

## 3. Trạng thái Đăng nhập Claude

- Kiểm tra trạng thái:
  ```bash
  ./scripts/ask_claude.sh --check
  ```
- Đăng nhập (thực hiện một lần trên Ubuntu Terminal):
  ```bash
  claude auth login
  ```
  *(Hoặc export biến môi trường `ANTHROPIC_API_KEY` nếu dùng API Key).*
