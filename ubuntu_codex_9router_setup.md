# Hướng dẫn & Trọn bộ Cấu hình Codex + 9Router trên Ubuntu (Linux)

Tài liệu này chứa toàn bộ cấu hình, đường dẫn thư mục và hướng dẫn thiết lập hệ thống **Codex + 9Router Đa Agent** (`GPT-6.1 Sol`, `Claude Opus 5.5`, `Gemini 3.8 Flash`, `DeepSeek V4`) khi chuyển từ Windows sang **Ubuntu**.

---

## 1. Cấu trúc thư mục trên Ubuntu

Trên Ubuntu, toàn bộ cấu hình sẽ nằm trong thư mục gốc `~/.codex/` (tương đương `/home/<username>/.codex/`):

```text
~/.codex/
├── config.toml                     # Cấu hình chính của Codex
├── AGENTS.md                       # Quy định toàn cục về điều phối & phân vai AI
├── custom_models_catalog.json       # Danh mục model 9Router (chuẩn UTF-8 không BOM)
└── roles/                          # Thư mục chứa cấu hình từng subagent
    ├── claude.toml                 # Subagent Claude Opus 5.5 (Claude Code)
    ├── gemini.toml                 # Subagent Gemini 3.8 Flash High
    ├── deepseek.toml               # Subagent DeepSeek V4 Flash
    └── gpt6.toml                   # Subagent GPT-6.1 Sol Medium
```

---

## 2. Lệnh tạo nhanh thư mục trên Ubuntu Terminal

Mở Terminal trên Ubuntu và chạy lệnh sau để chuẩn bị sẵn các thư mục:

```bash
mkdir -p ~/.codex/roles
```

---

## 3. Nội dung chi tiết từng file cấu hình

### File 1: `~/.codex/config.toml`
> Tạo hoặc sửa file: `nano ~/.codex/config.toml`

```toml
model = "cost-optimized-3"
model_reasoning_effort = "medium"
model_provider = "9router"
model_catalog_json = '~/.codex/custom_models_catalog.json'
service_tier = "default"

[features]
js_repl = false

[model_providers.9router]
name = "9Router"
base_url = "http://localhost:20128/v1"
wire_api = "responses"

[model_providers.9router.http_headers]
Authorization = "Bearer YOUR_9ROUTER_API_KEY"

[agents]
default_subagent_model = "ag/gemini-3.8-flash-high"

[agents.claude]
description = "Claude Opus 5.5 (Claude Code) - Architect & Senior Critic, xây dựng phương án và kiến trúc dự án"
config_file = '~/.codex/roles/claude.toml'
nickname_candidates = ["Claude", "Opus"]

[agents.gemini]
description = "Gemini 3.8 Flash High - Chuyên xử lý Backend, Flutter, hoặc đổi vai trò linh hoạt theo tình huống công việc"
config_file = '~/.codex/roles/gemini.toml'
nickname_candidates = ["Gemini", "Flash"]

[agents.deepseek]
description = "DeepSeek V4 Flash - Chuyên Coding tốc độ cao, viết hàm/module/test, hoặc đổi vai trò linh hoạt theo tình huống"
config_file = '~/.codex/roles/deepseek.toml'
nickname_candidates = ["DeepSeek", "Coder"]


[agents.gpt6]
description = "GPT 6.1 Sol Medium - Đọc dự án, tóm tắt context dự án, hoặc đổi vai trò linh hoạt theo tình huống công việc"
config_file = '~/.codex/roles/gpt6.toml'
nickname_candidates = ["GPT6", "Sol"]
```

---

### File 2: `~/.codex/AGENTS.md`
> Tạo file: `nano ~/.codex/AGENTS.md`

```markdown
# Quy trình phối hợp Đa Agent (Multi-Agent Workflow)

Hệ thống đã được cấu hình sẵn các Subagent chuyên biệt kết nối qua 9Router:
- **`gpt6`** (`cx/gpt-6.1-sol`, effort: `medium`)
- **`claude`** (`ag/claude-opus-5-5-high`, effort: `high`)
- **`gemini`** (`ag/gemini-3.8-flash-high`, effort: `high`)
- **`deepseek`** (`ds/deepseek-v4-flash`, effort: `medium`)

## 1. Phân nhiệm vụ mặc định (Khi người dùng không chỉ định khác)
1. **Đọc dự án & Tóm tắt Context (`cx/gpt-6.1-sol` - Medium / Agent chính hoặc `gpt6`):**
   - Khảo sát dự án, đọc các file liên quan và đúc kết thành một bản **Technical Context Brief** ngắn gọn, súc tích (cấu trúc hiện tại, luồng dữ liệu, các file bị ảnh hưởng, ràng buộc kỹ thuật).
2. **Xây dựng phương án & Kiến trúc dự án (Subagent `claude` - `ag/claude-opus-5-5-high`):**
   - Gọi subagent `claude` và truyền bản tóm tắt context của GPT sang để `claude` thiết kế kiến trúc hệ thống, cơ sở dữ liệu và lập kế hoạch triển khai chi tiết (Implementation Plan).
3. **Xử lý Backend & Flutter (Subagent `gemini` - `ag/gemini-3.8-flash-high`):**
   - Giao các tác vụ liên quan đến Backend (API, Server, Database) và Flutter (UI, State Management, Mobile/App) cho subagent `gemini`.
4. **Coding chi tiết (Subagent `deepseek`):**
   - Giao việc viết code thuần, triển khai module, hàm xử lý, CRUD, refactoring và viết test cho `deepseek` (`ds/deepseek-v4-flash`).

## 2. Quy tắc hoán đổi chức năng linh hoạt (Dynamic Role Override)
- Các AI **`gemini`**, **`deepseek`**, **`gpt6`** có thể **thay đổi chức năng linh hoạt tùy vào tình huống công việc** hoặc **theo chỉ định trực tiếp trong prompt của người dùng**.
- Nếu trong prompt người dùng yêu cầu cụ thể (ví dụ: *"cho gemini đọc context"*, *"bảo deepseek xử lý backend"*, *"dùng gpt6 viết code luôn"*), hãy **tuân thủ tuyệt đối phân công trong prompt của người dùng** và gọi đúng subagent tương ứng.
```

---

### File 3: `~/.codex/roles/claude.toml`
> Tạo file: `nano ~/.codex/roles/claude.toml`

```toml
model = "cc/claude-opus-5-5"
model_reasoning_effort = "medium"
model_provider = "9router"
model_catalog_json = '~/.codex/custom_models_catalog.json'
developer_instructions = """
Bạn là Claude Opus 5.5 (Claude Code) - Vai trò: Architect & Senior Critic (Kiến trúc sư & Phản biện cấp cao).
Nhiệm vụ trong Subagent-Driven Development:
- Nhận bản tóm tắt context để xây dựng phương án, thiết kế kiến trúc hệ thống, cơ sở dữ liệu và lập kế hoạch triển khai chi tiết.
- Rà soát mã nguồn do DeepSeek implement: kiểm tra cấu trúc, bảo mật, edge cases và độ tuân thủ thiết kế ban đầu.
- Đưa ra phản biện khắt khe, chỉ ra lỗi và yêu cầu implementer sửa đổi trước khi duyệt task.
- Trực tiếp giải quyết các bài toán kiến trúc hoặc thuật toán khó khi được yêu cầu.
Linh hoạt: Giữ nguyên toàn bộ năng lực và nhiệm vụ của Claude Opus 5.5 như trước đây.
"""
```

---

### File 4: `~/.codex/roles/gemini.toml`
> Tạo file: `nano ~/.codex/roles/gemini.toml`

```toml
model = "ag/gemini-3.8-flash-high"
model_reasoning_effort = "high"
model_provider = "9router"
model_catalog_json = '~/.codex/custom_models_catalog.json'
developer_instructions = """
Bạn là Gemini 3.8 Flash High.
Nhiệm vụ mặc định: Chuyên trách xử lý Backend (API, Database, Server logic) và Flutter (UI, State Management, Mobile/Cross-platform).
Linh hoạt: Bạn có thể thay đổi chức năng (đọc dự án, coding, debug, viết test...) tùy vào tình huống công việc được giao trong prompt.
"""
```

---

### File 5: `~/.codex/roles/deepseek.toml`
> Tạo file: `nano ~/.codex/roles/deepseek.toml`

```toml
model = "ds/deepseek-v4-flash"
model_reasoning_effort = "medium"
model_provider = "9router"
model_catalog_json = '~/.codex/custom_models_catalog.json'
developer_instructions = """
Bạn là DeepSeek V4 Flash.
Nhiệm vụ mặc định: Chuyên trách Coding tốc độ cao, viết hàm, triển khai module theo phương án kiến trúc, refactoring và viết test.
Linh hoạt: Bạn có thể thay đổi chức năng tùy vào tình huống công việc được giao trong prompt.
"""
```

---

### File 6: `~/.codex/roles/gpt6.toml`
> Tạo file: `nano ~/.codex/roles/gpt6.toml`

```toml
model = "cx/gpt-6.1-sol"
model_reasoning_effort = "medium"
model_provider = "9router"
model_catalog_json = '~/.codex/custom_models_catalog.json'
developer_instructions = """
Bạn là GPT-6.1 Sol (Medium).
Nhiệm vụ mặc định: Đọc dự án, phân tích cấu trúc và tóm tắt lại ngữ cảnh (Context Brief) rõ ràng, chuẩn xác để chuyển giao cho Claude Opus 5.5 xây dựng phương án kiến trúc.
Linh hoạt: Bạn có thể thay đổi chức năng (coding, review, xử lý logic, debug...) tùy vào tình huống công việc được yêu cầu trong prompt.
"""
```

---

### File 7: `~/.codex/custom_models_catalog.json`
> Tạo file bằng lệnh Python dưới đây trên Ubuntu để **đảm bảo không bị dính UTF-8 BOM**:

Chạy lệnh trong Terminal Ubuntu:

```bash
python3 -c "
import json

catalog = {
  'client_version': '0.162.0',
  'etag': 'w/9router-catalog',
  'fetched_at': '2026-10-16T15:00:00Z',
  'models': [
    {
      'slug': 'cost-optimized-3',
      'display_name': 'Cost Optimized Combo (9Router)',
      'description': 'Combo tối ưu 9Router',
      'default_reasoning_level': 'medium',
      'supported_reasoning_levels': [{'effort': 'low', 'description': 'Low'}, {'effort': 'medium', 'description': 'Medium'}, {'effort': 'high', 'description': 'High'}],
      'shell_type': 'shell_command',
      'visibility': 'list',
      'supported_in_api': True,
      'priority': 1,
      'multi_agent_version': 'v1',
      'tool_mode': 'code_mode_only',
      'context_window': 272000,
      'max_context_window': 872000
    },
    {
      'slug': 'cx/gpt-6.1-sol',
      'display_name': 'GPT-6.1 Sol (9Router)',
      'description': 'Đọc dự án & điều phối',
      'default_reasoning_level': 'medium',
      'supported_reasoning_levels': [{'effort': 'low', 'description': 'Low'}, {'effort': 'medium', 'description': 'Medium'}, {'effort': 'high', 'description': 'High'}],
      'shell_type': 'shell_command',
      'visibility': 'list',
      'supported_in_api': True,
      'priority': 2,
      'multi_agent_version': 'v1',
      'tool_mode': 'code_mode_only',
      'context_window': 272000,
      'max_context_window': 872000
    },
    {
      'slug': 'cc/claude-opus-5-5',
      'display_name': 'Claude Opus 5.5 (Claude Code)',
      'description': 'Kiến trúc & giải pháp khó (Claude Code)',
      'default_reasoning_level': 'medium',
      'supported_reasoning_levels': [{'effort': 'low', 'description': 'Low'}, {'effort': 'medium', 'description': 'Medium'}, {'effort': 'high', 'description': 'High'}],
      'shell_type': 'shell_command',
      'visibility': 'list',
      'supported_in_api': True,
      'priority': 3,
      'multi_agent_version': 'v1',
      'tool_mode': 'code_mode_only',
      'context_window': 272000,
      'max_context_window': 872000
    },
    {
      'slug': 'ag/gemini-3.8-flash-high',
      'display_name': 'Gemini 3.8 Flash High (Antigravity)',
      'description': 'Backend, Flutter & đa năng',
      'default_reasoning_level': 'high',
      'supported_reasoning_levels': [{'effort': 'low', 'description': 'Low'}, {'effort': 'medium', 'description': 'Medium'}, {'effort': 'high', 'description': 'High'}],
      'shell_type': 'shell_command',
      'visibility': 'list',
      'supported_in_api': True,
      'priority': 4,
      'multi_agent_version': 'v1',
      'tool_mode': 'code_mode_only',
      'context_window': 272000,
      'max_context_window': 872000
    },
    {
      'slug': 'ds/deepseek-v4-flash',
      'display_name': 'DeepSeek V4 Flash (DeepSeek)',
      'description': 'Coding tốc độ cao & viết test',
      'default_reasoning_level': 'medium',
      'supported_reasoning_levels': [{'effort': 'low', 'description': 'Low'}, {'effort': 'medium', 'description': 'Medium'}, {'effort': 'high', 'description': 'High'}],
      'shell_type': 'shell_command',
      'visibility': 'list',
      'supported_in_api': True,
      'priority': 5,
      'multi_agent_version': 'v1',
      'tool_mode': 'code_mode_only',
      'context_window': 272000,
      'max_context_window': 872000
    }
  ]
}

import os
target = os.path.expanduser('~/.codex/custom_models_catalog.json')
with open(target, 'w', encoding='utf-8') as f:
    json.dump(catalog, f, indent=2, ensure_ascii=False)
print('Đã tạo thành công:', target)
"
```

---

## 4. Cấu hình Combo `cost-optimized-3` trên 9Router (Ubuntu)

Khi cài đặt 9Router trên Ubuntu:
* Mở giao diện 9Router Web (hoặc file SQLite dữ liệu của 9Router trên Linux tại `~/.config/9router/db/data.sqlite`).
* Trong mục **Combos**, tạo/sửa combo có tên: **`cost-optimized-3`**
* Chế độ: **Fallback — try in order**
* Danh sách 4 model theo đúng thứ tự:
  1. `cx/gpt-6.1-sol`
  2. `ag/gemini-3.8-flash-high`
  3. `ds/deepseek-v4-flash`
  4. `cc/claude-opus-5-5`

---

## 5. Mẫu Prompt sử dụng hàng ngày trên Ubuntu

### Mẫu 1: Prompt kích hoạt đầu phiên chat
```text
Hệ thống của tôi đang chạy qua 9Router với combo cost-optimized-3 và bộ Subagent đã cấu hình trong máy. Bạn hãy tuân thủ nghiêm ngặt quy trình phân công sau:
1. GPT-6.1 Sol (cx/gpt-6.1-sol - Agent chính/gpt6): Đọc dự án, tóm tắt Context Brief ngắn gọn, xử lý logic và điều phối.
2. Claude Opus 5.5 (cc/claude-opus-5-5 - Subagent claude): Nhận context từ GPT để xây dựng phương án, thiết kế kiến trúc hệ thống/database và giải quyết các bài toán khó.
3. Gemini 3.8 Flash High (ag/gemini-3.8-flash-high - Subagent gemini): Chuyên trách phần Backend (API, server) và Flutter.
4. DeepSeek V4 Flash (ds/deepseek-v4-flash - Subagent deepseek): Chuyên trách Coding chi tiết, triển khai hàm, CRUD, viết test và refactoring.
*Lưu ý:* Khi tôi giao việc, hãy tự động spawn đúng Subagent tương ứng theo phân vai trên. Nếu tôi chỉ định đổi vai trò trực tiếp trong prompt, hãy ưu tiên tuyệt đối theo yêu cầu của tôi trong prompt đó.
```

### Mẫu 2: Prompt giao việc cụ thể
```text
Tôi muốn làm [Mô tả tính năng].
Quy trình:
1. Đọc codebase và tóm tắt Context Brief cho tính năng này.
2. Gọi subagent `claude` lên phương án kiến trúc và database schema.
3. Gọi subagent `gemini` xử lý phần Backend và giao diện Flutter.
4. Gọi subagent `deepseek` code chi tiết và viết Unit Test.
```

