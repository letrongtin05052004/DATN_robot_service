# Quy trình phối hợp Đa Agent (Multi-Agent Workflow) - cost-optimized-3 + Superpowers

Hệ thống hoạt động theo phương thức **Subagent-Driven Development (SDD)** kết hợp combo **`cost-optimized-3`** qua 9Router:
- **`gpt6`** (`cx/gpt-6.1-sol`, effort: `medium`) - Lead Orchestrator & Task Reviewer
- **`deepseek`** (`ds/deepseek-v4.1-flash`, effort: `medium`) - Task Implementer (Code & Test)
- **`claude`** (`cc/claude-opus-5-5`, effort: `medium`) - Architect & Senior Critic
- **`gemini`** (`ag/gemini-3.8-flash-high`, effort: `high`) - Context Explorer & Background Research

---

## 1. Quy tắc Thực thi Superpowers: `subagent-driven-development`

> [!IMPORTANT]
> **Chế độ thực thi mặc định:** **`subagent-driven-development`** (Điều phối đa AI cùng làm và phản biện chéo).
> Mỗi task trong kế hoạch sẽ được giao cho một Implementer Subagent riêng biệt, sau đó một Reviewer Subagent sẽ vào kiểm định, phản biện độc lập trước khi chuyển sang task tiếp theo.

### Quy trình vòng lặp Đa Agent:
1. **Lập Kế hoạch (`writing-plans`):**
   - Lead (`gpt6`) chia mục tiêu thành các task nhỏ (2-5 phút), mỗi task có tiêu chí kiểm thử rõ ràng.
2. **Thực thi Task (Implementer - `deepseek`):**
   - Lead spawn subagent `deepseek` (`ds/deepseek-v4.1-flash`) với context sạch để viết code và unit test theo TDD (Red ➔ Green ➔ Refactor).
3. **Phản biện & Kiểm định độc lập (Reviewer - `gpt6` hoặc `claude`):**
   - Ngay khi Implementer hoàn thành task, Lead dispatch một Reviewer độc lập (`claude` cho task kiến trúc/thuật toán, `gpt6` cho task kiểm định chung) vào soi code:
     - Kiểm tra tuân thủ Spec & Plan.
     - Kiểm tra chất lượng code, bảo mật, edge cases.
     - Nếu có lỗi: Gửi phản biện yêu cầu Implementer sửa ngay tại chỗ (Fix loop).
     - Chỉ khi Reviewer xác nhận PASS: Mới đóng task và chuyển sang task kế tiếp.
4. **Nghiệm thu toàn cục (`verification-before-completion`):**
   - Sau khi hoàn thành tất cả task, Lead kích hoạt whole-branch review và chạy toàn bộ test suite thực tế trước khi báo hoàn tất.

---

## 2. Phân bổ Vai trò trong vòng lặp Phản biện

1. **Lead Orchestrator (`gpt6`):**
   - Quản lý tiến độ kế hoạch, dispatch subagent cho từng task, tổng hợp kết quả và trao đổi với người dùng.
2. **Implementer (`deepseek`):**
   - Tập trung vào viết mã nguồn cụ thể, implement các file, viết unit test.
3. **Reviewer & Critic (`claude` / `gpt6`):**
   - Đóng vai trò "phản biện khắt khe", không ngần ngại chỉ ra lỗi, yêu cầu refactor nếu code chưa đạt chuẩn.
4. **Explorer (`gemini`):**
   - Được gọi khi cần đọc quét tài liệu tham khảo lớn hoặc các file log dài.
