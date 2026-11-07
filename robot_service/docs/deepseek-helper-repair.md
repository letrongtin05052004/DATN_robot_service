# Báo Cáo Sửa Đổi DeepSeek Codex Helper

## Kết quả nghiệm thu live (2026-10-01)

- Live API với `deepseek-flash`, `reasoning_effort=none`, context giới hạn 2.500 ký tự và output cap 800: PASS.
- `finish_reason=stop`; JSON đủ schema và đúng giới hạn độ dài.
- Usage: 1.260 prompt tokens, 358 completion tokens, 1.618 total tokens, 0 reasoning tokens.
- Mỗi invocation chỉ tạo một request; không có retry ẩn.
- Một smoke request trước repair đã bị truncate ở 500 completion tokens; kết quả đó được dùng làm bằng chứng để siết output contract và nâng budget mặc định lên 800.

## 1. Mục tiêu và Bối cảnh

Trước đây, `deepseek-codex-helper` gặp tình trạng tiêu tốn phần lớn ngân sách token đầu ra vào phần suy nghĩ nội bộ, dẫn đến việc `content` trả về bị rỗng hoặc bị cắt ngắn (`finish_reason="length"`). Ngoài ra, chi phí token chưa minh bạch và thiếu sự kiểm soát ngân sách trước khi gửi request lên API.

Bản sửa đổi này cấu hình lại helper thành công cụ tư vấn chỉ đọc thực sự hiệu quả, tiết kiệm token và tương thích hoàn toàn với quy trình điều phối giữa Codex và Antigravity.

---

## 2. Các Thay Đổi Trọng Tâm

### 2.1 Chế độ Non-Thinking mặc định
- Đặt mặc định `reasoning_effort=none` cho mọi yêu cầu tư vấn ngắn định dạng JSON. Điều này giúp model phản hồi trực tiếp cấu trúc JSON nhanh chóng mà không tiêu hao token vào chuỗi suy nghĩ dài.
- Cho phép người dùng opt-in thinking rõ ràng với các mức `low`, `high`, `max`.

### 2.2 Kiểm soát Ngân sách Chặt chẽ và Siết Output Contract
- Giảm dung lượng ngữ cảnh đầu vào mặc định `--max-input-chars` từ 12.000 xuống **6.000** ký tự (mỗi file tối đa 4.000 ký tự).
- Điều chỉnh ngân sách đầu ra mặc định `--max-output-tokens` thành **800** (thay vì 500) để đảm bảo đủ dung lượng hoàn tất JSON 5 trường chuẩn mà không bị cắt tỉa token.
- Siết chặt output contract trong `SYSTEM_PROMPT` và kiểm tra nghiêm ngặt (client-side validation):
  - `summary`: tối đa 2 câu ngắn gọn, tối đa 400 ký tự.
  - Các danh sách (`evidence`, `risks`, `suggested_checks`): tối đa 3 items mỗi danh sách; mỗi item tối đa 250 ký tự; không lặp context.
- Khi người dùng bật thinking mode (`low`, `high`, `max`), tool bắt buộc `--max-output-tokens >= 1000` (được xác thực ngay lập tức trước khi thực hiện network call). Nếu không đủ, tool lập tức trả về lỗi `invalid_budget` (exit code 1) nhằm ngăn ngừa tình trạng cạn kiệt budget giữa chừng.
- Tham số `--reasoning-effort` được giới hạn nghiêm ngặt trong tập `{"none", "low", "high", "max"}`.

### 2.3 Phân Loại Lỗi và Báo Cáo Usage Đầy Đủ
- **Empty Content**: Khi model trả về chuỗi rỗng trong `content`, tool trả về mã lỗi `empty_content` (exit code 5) kèm đầy đủ thông số usage và `finish_reason`. Tuyệt đối không fallback sang chuỗi suy nghĩ nội bộ và không hiển thị suy nghĩ nội bộ.
- **Truncated Output**: Khi `finish_reason="length"`, tool trả về lỗi `truncated_output` (exit code 5) kèm khuyến nghị tăng `--max-output-tokens` hoặc dùng `--reasoning-effort none`.
- **Malformed Response**: Khi JSON trả về không đúng schema 5 trường (`summary`, `evidence`, `risks`, `suggested_checks`, `confidence`) hoặc vi phạm các giới hạn về số câu/số item/độ dài item, tool trả về lỗi `malformed_response` (exit code 5) và không ghi log toàn bộ response thô để tránh rò rỉ dữ liệu.
- Trích xuất đầy đủ 6 chỉ số token: `prompt_tokens`, `completion_tokens`, `total_tokens`, `prompt_cache_hit_tokens`, `prompt_cache_miss_tokens`, và `reasoning_tokens`.

### 2.4 Không Retry Ngầm (Single Transport Call)
- Mỗi lần gọi lệnh tương ứng chính xác tối đa một HTTP request duy nhất.
- Khi gặp lỗi mạng, HTTP 4xx/5xx, lỗi parse JSON hay content rỗng, tool thoát ngay và báo cáo lỗi để Codex quyết định; không có bất kỳ vòng lặp retry tự động nào.

### 2.5 Bảo Mật và Tách Biệt Hoàn Toàn Runtime
- Tool chỉ đọc biến môi trường `DEEPSEEK_HELPER_API_KEY`, tách biệt hoàn toàn khỏi khóa runtime của robot.
- Tự động ẩn các khóa bí mật trong thông điệp lỗi qua hàm `redact_secrets`.

---

## 3. Kết Quả Kiểm Thử (Unit Tests)

Đã chạy thành công bộ **28 test cases** bao phủ:
1. `test_dry_run_success`: Kiểm tra payload mặc định `reasoning_effort=none`, ngân sách 6000 input ký tự, 800 output tokens.
2. `test_dry_run_thinking_opt_in`: Kiểm tra payload khi bật thinking mode với ngân sách hợp lệ.
3. `test_invalid_reasoning_effort_rejected`: Chặn tham số không hợp lệ trước mạng.
4. `test_thinking_opt_in_low_budget_rejected`: Chặn bật thinking mode khi ngân sách token < 1000.
5. `test_empty_content_with_reasoning_fails_safely`: Phản hồi rỗng trả lỗi an toàn, có usage, không leak suy nghĩ nội bộ.
6. `test_truncated_length_finish_reason`: Báo lỗi cắt ngắn khi chạm max_tokens.
7. `test_malformed_schema_api_response`: Xác thực schema nghiêm ngặt, không in response thô.
8. `test_schema_validation_rejects_summary_exceeding_two_sentences`: Chặn trường summary vượt quá 2 câu.
9. `test_schema_validation_rejects_list_exceeding_three_items`: Chặn danh sách quá 3 phần tử.
10. `test_schema_validation_rejects_list_item_exceeding_length`: Chặn phần tử trong danh sách vượt quá 250 ký tự.
11. `test_schema_validation_rejects_empty_summary`: Chặn summary rỗng.
12. `test_single_transport_call_no_retry`: Đảm bảo chỉ gọi HTTP đúng 1 lần duy nhất khi lỗi.
13. Các bài test bảo vệ đường dẫn file, dữ liệu nhạy cảm, mã hóa bí mật và cơ chế tắt helper.

---

## 4. Hướng Dẫn Nghiệm Thu Live Smoke Test (Codex)

Sau khi kiểm tra local PASS, Codex có thể thực hiện live smoke test với đúng 1 request bằng lệnh:

```powershell
& "AI ADAM\venv\Scripts\python.exe" ".cursor\skills\deepseek-codex-helper\scripts\invoke-deepseek-helper.py" `
    --repo-root "D:\robot_service" `
    --task "Đọc quy tắc được cung cấp và nêu ngắn gọn vai trò của DeepSeek cùng một kiểm tra cần làm trước khi dùng khuyến nghị." `
    --context-file "AGENTS.md" `
    --reasoning-effort none `
    --max-input-chars 2500 `
    --max-output-tokens 800
```

Tiêu chí đạt:
- Exit code: 0
- JSON đầu ra có `"status": "success"`
- Trường `result` chứa đầy đủ 5 trường theo schema chuẩn, tuân thủ giới hạn gọn gàng (summary <= 2 câu, mỗi list <= 3 items)
- Usage hiển thị đầy đủ token tiêu thụ và cache hit/miss
