---
name: deepseek-codex-helper
description: Read-only advisory skill using DeepSeek API to assist Codex (5.6sol) with small file summaries, test failure analysis, and diff risk reviews while conserving tokens.
---

# DeepSeek Codex Helper

`deepseek-codex-helper` provides a read-only advisory tool for Codex using DeepSeek API. It is separate from the repository's tool-capable DeepSeek backend implementer role and cannot satisfy that role.

## Roles and Boundaries

- **Codex (5.6sol)**: The sole orchestrator and decision owner. DeepSeek may perform source scouting and draft planning analysis, but architectural decisions, accepted plans, and final verdicts (`PASS` or `CHANGES_REQUIRED`) remain strictly with Codex.
- **DeepSeek backend implementer**: Owns the backend track through a separate tool-capable executor and writes `.ai-flow/DEEPSEEK_IMPLEMENTATION.md`.
- **Antigravity**: Owns the Flutter track and integration handoff according to `.ai-flow/`.
- **This helper**: Operates strictly as a read-only advisor. It cannot modify the workspace, run shell commands, perform Git operations, or count as completion of the backend track.

## When to Use and When Not to Use

### Recommended Use Cases:
1. **Source scouting for planning**: Read pre-selected files directly and return a compact impact/risk summary so Codex can spot-check instead of loading every file.
2. **Analyzing error logs or test failures**: Formulating root cause hypotheses and suggesting regression checks from log excerpts.
3. **Reviewing diffs or plans**: Identifying potential risks, overlooked edge cases, or missing verification steps.

### When NOT to Use:
1. **Trivial tasks**: Where the overhead of prompt preparation exceeds direct inspection by Codex.
2. **Final architectural decisions**: DeepSeek must not be delegated full-system decisions.
3. **Sensitive files or secrets**: Never send `.env`, credentials, private keys, or tokens.
4. **Entire repository or large diffs**: Never send full repos or massive logs; only targeted excerpts.
5. **Concurrent execution**: DeepSeek must not run concurrently with Antigravity during implementation.

## Workflow

1. **Context selection**: Codex selects 1 to a few relevant files or excerpts.
2. **Budget and schema limits**: Set input character limit (`--max-input-chars`, default: 6000) and output token limit (`--max-output-tokens`, default: 800). Output schema strictly limits `summary` to at most 2 sentences, each list (`evidence`, `risks`, `suggested_checks`) to at most 3 items, and each item to under 250 characters without echoing large context.
3. **Reasoning Mode**: By default, advisory runs non-thinking (`--reasoning-effort none`) to ensure fast, reliable JSON delivery without consuming output budget on reasoning tokens. If deep reasoning is needed, opt in explicitly with `--reasoning-effort low|high|max` and set `--max-output-tokens >= 1000`.
4. **Execute invocation**: Run `invoke-deepseek-helper.py` with appropriate parameters. Exactly one HTTP request is made; no hidden retries.
5. **Independent verification**: Codex receives JSON output (`summary`, `evidence`, `risks`, `suggested_checks`, `confidence`), verifies findings against actual source and tests, and independently determines the next step.

For repository orchestration, prefer the manifest wrapper so output and usage are persisted consistently:

```powershell
& ".cursor/skills/codex-antigravity-orchestrator/scripts/invoke-deepseek-advisor.ps1" -DryRun
& ".cursor/skills/codex-antigravity-orchestrator/scripts/invoke-deepseek-advisor.ps1"
```

## Command Usage

Run the script using repo virtual environment Python (default non-thinking):

```powershell
& "D:\robot_service\AI ADAM\venv\Scripts\python.exe" ".cursor\skills\deepseek-codex-helper\scripts\invoke-deepseek-helper.py" `
    --repo-root "D:\robot_service" `
    --task "Review risk and suggest regression checks" `
    --context-file "AGENTS.md" `
    --max-input-chars 6000 `
    --max-output-tokens 800
```

Thinking mode opt-in (requires `--max-output-tokens >= 1000`):

```powershell
& "D:\robot_service\AI ADAM\venv\Scripts\python.exe" ".cursor\skills\deepseek-codex-helper\scripts\invoke-deepseek-helper.py" `
    --repo-root "D:\robot_service" `
    --task "Analyze complex edge case" `
    --context-file "AGENTS.md" `
    --reasoning-effort low `
    --max-output-tokens 1200
```

Dry-run mode (no network call):

```powershell
& "D:\robot_service\AI ADAM\venv\Scripts\python.exe" ".cursor\skills\deepseek-codex-helper\scripts\invoke-deepseek-helper.py" `
    --repo-root "D:\robot_service" `
    --task "Inspect dry-run payload" `
    --context-file "AGENTS.md" `
    --dry-run
```

Disable mode / manual override:

```powershell
& "D:\robot_service\AI ADAM\venv\Scripts\python.exe" ".cursor\skills\deepseek-codex-helper\scripts\invoke-deepseek-helper.py" `
    --repo-root "D:\robot_service" `
    --task "Inspect" `
    --disable
```

## Environment Configuration

- `DEEPSEEK_HELPER_ENABLED`: Master switch to enable or disable the helper (`true`/`false`, `1`/`0`, `yes`/`no`, default: `true`). When disabled, the tool exits cleanly with exit code 6 and returns a JSON object with `status: "disabled"`, making zero network calls and allowing Codex to fail-open and proceed independently.
- `DEEPSEEK_HELPER_API_KEY`: Dedicated API key for coding helper (required for live calls; strictly separated from robot runtime keys).
- `DEEPSEEK_HELPER_BASE_URL`: Base API endpoint (default: `https://api.deepseek.com`).
- `DEEPSEEK_HELPER_MODEL`: Model identifier (default: `deepseek-flash` - DeepSeek V4.1 Flash).
- `DEEPSEEK_HELPER_REASONING_EFFORT`: Reasoning effort level (default: `none`, accepts `none`, `low`, `high`, `max`).
- `DEEPSEEK_HELPER_TIMEOUT`: Timeout in seconds (default: `60`).
- `DEEPSEEK_HELPER_MAX_TOKENS`: Maximum output tokens (default: `800`). When thinking effort is enabled, minimum 1000 tokens is required.
