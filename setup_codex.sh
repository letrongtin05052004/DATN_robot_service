#!/usr/bin/env bash
set -e

echo "=== Bắt đầu cài đặt cấu hình Codex + 9Router trên Ubuntu ==="

CODEX_DIR="$HOME/.codex"
ROLES_DIR="$CODEX_DIR/roles"

# 1. Tạo thư mục cấu hình
echo "1. Tạo thư mục $ROLES_DIR..."
mkdir -p "$ROLES_DIR"

# 2. Tạo ~/.codex/config.toml
echo "2. Tạo $CODEX_DIR/config.toml..."
cat << 'EOF' > "$CODEX_DIR/config.toml"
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
description = "Claude Opus 5.5 High - Nhận bản tóm tắt context từ GPT-6.1 Sol để xây dựng phương án và kiến trúc dự án"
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
EOF

# 3. Tạo ~/.codex/AGENTS.md
echo "3. Tạo $CODEX_DIR/AGENTS.md..."
cat << 'EOF' > "$CODEX_DIR/AGENTS.md"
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
EOF

# 4. Tạo các file roles trong ~/.codex/roles/
echo "4. Tạo các file vai trò subagent trong $ROLES_DIR/..."

# 4.1 claude.toml
cat << 'EOF' > "$ROLES_DIR/claude.toml"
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
EOF

# 4.2 gemini.toml
cat << 'EOF' > "$ROLES_DIR/gemini.toml"
model = "ag/gemini-3.8-flash-high"
model_reasoning_effort = "high"
model_provider = "9router"
model_catalog_json = '~/.codex/custom_models_catalog.json'
developer_instructions = """
Bạn là Gemini 3.8 Flash High.
Nhiệm vụ mặc định: Chuyên trách xử lý Backend (API, Database, Server logic) và Flutter (UI, State Management, Mobile/Cross-platform).
Linh hoạt: Bạn có thể thay đổi chức năng (đọc dự án, coding, debug, viết test...) tùy vào tình huống công việc được giao trong prompt.
"""
EOF

# 4.3 deepseek.toml
cat << 'EOF' > "$ROLES_DIR/deepseek.toml"
model = "ds/deepseek-v4-flash"
model_reasoning_effort = "medium"
model_provider = "9router"
model_catalog_json = '~/.codex/custom_models_catalog.json'
developer_instructions = """
Bạn là DeepSeek V4 Flash.
Nhiệm vụ mặc định: Chuyên trách Coding tốc độ cao, viết hàm, triển khai module theo phương án kiến trúc, refactoring và viết test.
Linh hoạt: Bạn có thể thay đổi chức năng tùy vào tình huống công việc được giao trong prompt.
"""
EOF

# 4.4 gpt6.toml
cat << 'EOF' > "$ROLES_DIR/gpt6.toml"
model = "cx/gpt-6.1-sol"
model_reasoning_effort = "medium"
model_provider = "9router"
model_catalog_json = '~/.codex/custom_models_catalog.json'
developer_instructions = """
Bạn là GPT-6.1 Sol (Medium).
Nhiệm vụ mặc định: Đọc dự án, phân tích cấu trúc và tóm tắt lại ngữ cảnh (Context Brief) rõ ràng, chuẩn xác để chuyển giao cho Claude Opus 5.5 xây dựng phương án kiến trúc.
Linh hoạt: Bạn có thể thay đổi chức năng (coding, review, xử lý logic, debug...) tùy vào tình huống công việc được yêu cầu trong prompt.
"""
EOF

# 5. Tạo ~/.codex/custom_models_catalog.json bằng Python (chuẩn UTF-8 không BOM)
echo "5. Tạo $CODEX_DIR/custom_models_catalog.json..."
python3 -c "
import json
import os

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
      'max_context_window': 872000,
      'support_verbosity': True,
      'default_verbosity': None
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
      'max_context_window': 872000,
      'support_verbosity': True,
      'default_verbosity': None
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
      'max_context_window': 872000,
      'support_verbosity': True,
      'default_verbosity': None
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
      'max_context_window': 872000,
      'support_verbosity': True,
      'default_verbosity': None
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
      'max_context_window': 872000,
      'support_verbosity': True,
      'default_verbosity': None
    }
  ]
}

target = os.path.expanduser('~/.codex/custom_models_catalog.json')
with open(target, 'w', encoding='utf-8') as f:
    json.dump(catalog, f, indent=2, ensure_ascii=False)
"

chmod +x "$0" 2>/dev/null || true

echo ""
echo "=== Kiểm tra lại danh sách file đã tạo ==="
ls -la "$CODEX_DIR"
echo ""
ls -la "$ROLES_DIR"
echo ""
echo "=== Hoàn tất cài đặt thành công! ==="
