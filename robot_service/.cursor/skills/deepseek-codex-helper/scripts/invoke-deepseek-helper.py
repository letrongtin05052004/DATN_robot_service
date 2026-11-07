#!/usr/bin/env python3
"""
invoke-deepseek-helper.py - Token-efficient read-only advisory tool for Codex using DeepSeek API.
"""

import argparse
import json
import os
import re
import socket
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

SYSTEM_PROMPT = """You are DeepSeek Codex Helper, a precise, read-only AI coding advisor.
Your role is to analyze selected code snippets, diffs, or test logs provided by the user.
Constraints:
- You do not modify code or write files.
- Base your analysis strictly on the provided context. Do not invent facts or assume missing files.
- Do not repeat large context or echo unnecessary background.
- Respond strictly with a single JSON object matching the schema below.

Output limits:
- 'summary': at most 2 concise sentences.
- 'evidence', 'risks', 'suggested_checks': at most 3 concise items each; each item must be under 250 characters.

Required JSON schema:
{
  "summary": "<at most 2 concise sentences summarizing findings>",
  "evidence": ["<key quote or line reference, max 3 items, <= 250 chars each>"],
  "risks": ["<identified risk or caveat, max 3 items, <= 250 chars each>"],
  "suggested_checks": ["<concrete verification step or test, max 3 items, <= 250 chars each>"],
  "confidence": "high" | "medium" | "low"
}"""

SENSITIVE_PATTERNS = [
    re.compile(r"^\.env(\..+)?$", re.IGNORECASE),
    re.compile(r".*\.(pem|key|pfx|pkcs12)$", re.IGNORECASE),
    re.compile(r".*(id_rsa|id_ed25519|id_ecdsa).*", re.IGNORECASE),
    re.compile(r".*(credential|secret|token).*", re.IGNORECASE),
]


def redact_secrets(text: str, secret_key: Optional[str] = None) -> str:
    """Redacts authorization headers, tokens, and secret keys from text."""
    if not text:
        return text
    redacted = re.sub(r"Bearer\s+[A-Za-z0-9\-._~+/]+=*", "Bearer [REDACTED]", text, flags=re.IGNORECASE)
    redacted = re.sub(r"(authorization:\s*)[^\r\n]+", r"\1[REDACTED]", redacted, flags=re.IGNORECASE)
    if secret_key and len(secret_key.strip()) > 3:
        redacted = redacted.replace(secret_key.strip(), "[REDACTED]")
    return redacted


def is_sensitive_path(path: Path) -> bool:
    """Checks whether the file path matches sensitive patterns."""
    name = path.name
    if any(p.match(name) for p in SENSITIVE_PATTERNS):
        return True
    if ".git" in path.parts:
        return True
    return False


def is_within_repo(child: Path, parent: Path) -> bool:
    """Checks if child path is within parent repo root safely across platforms."""
    try:
        child_res = str(child.resolve())
        parent_res = str(parent.resolve())
        common = os.path.commonpath([child_res, parent_res])
        if os.name == "nt":
            return common.lower() == parent_res.lower()
        return common == parent_res
    except Exception:
        return False


def is_helper_enabled() -> bool:
    """Checks whether the helper is enabled via DEEPSEEK_HELPER_ENABLED env var."""
    val = os.environ.get("DEEPSEEK_HELPER_ENABLED", "true").strip().lower()
    if val in ("1", "true", "yes", "on"):
        return True
    if val in ("0", "false", "no", "off"):
        return False
    return False


VALID_CONFIDENCE = {"high", "medium", "low"}
VALID_REASONING_EFFORTS = {"none", "low", "high", "max"}


def validate_response_schema(data: Any) -> None:
    """Validates that parsed JSON strictly conforms to the expected assistant schema and bounds."""
    if not isinstance(data, dict):
        raise ValueError(f"Model response must be a JSON object, got {type(data).__name__}")

    required_fields = ["summary", "evidence", "risks", "suggested_checks", "confidence"]
    for field in required_fields:
        if field not in data:
            raise ValueError(f"Missing required field in JSON response: '{field}'")

    summary = data["summary"]
    if not isinstance(summary, str):
        raise ValueError("Field 'summary' must be a string")

    summary_clean = summary.strip()
    if not summary_clean:
        raise ValueError("Field 'summary' must not be empty")

    if len(summary_clean) > 400:
        raise ValueError(f"Field 'summary' exceeds maximum length of 400 characters (got {len(summary_clean)})")

    # Split into sentences ending with [.!?] followed by whitespace or end of string
    sentences = [s.strip() for s in re.split(r'(?<=[.!?])\s+', summary_clean) if s.strip()]
    if len(sentences) > 2:
        raise ValueError(f"Field 'summary' must contain at most 2 sentences, got {len(sentences)}")

    max_list_items = 3
    max_item_chars = 250
    for list_field in ["evidence", "risks", "suggested_checks"]:
        val = data[list_field]
        if not isinstance(val, list):
            raise ValueError(f"Field '{list_field}' must be a list of strings")
        if len(val) > max_list_items:
            raise ValueError(
                f"Field '{list_field}' must contain at most {max_list_items} items, got {len(val)}"
            )
        for idx, item in enumerate(val):
            if not isinstance(item, str):
                raise ValueError(f"Item {idx} in '{list_field}' must be a string")
            if len(item.strip()) > max_item_chars:
                raise ValueError(
                    f"Item {idx} in '{list_field}' exceeds maximum length of {max_item_chars} characters (got {len(item.strip())})"
                )

    conf = data["confidence"]
    if not isinstance(conf, str) or conf.strip().lower() not in VALID_CONFIDENCE:
        raise ValueError(
            f"Field 'confidence' must be one of {sorted(VALID_CONFIDENCE)}, got '{conf}'"
        )


def truncate_content(
    text: str,
    budget: int,
    label: str = "",
) -> Tuple[str, bool, int]:
    """
    Truncates text to fit within budget.
    Ensures len(result) <= budget and includes a marker if budget permits.
    Returns (result_text, is_truncated, included_chars).
    """
    orig_len = len(text)
    if orig_len <= budget:
        return text, False, orig_len

    if budget <= 0:
        return "", True, 0

    marker_candidate = f"\n[TRUNCATED: original {orig_len} chars, included {budget} chars]"
    if budget >= len(marker_candidate) + 10:
        marker = marker_candidate
    elif budget >= 14:
        marker = "\n[TRUNCATED:]"
    else:
        marker = ""

    content = text[: budget - len(marker)] + marker
    return content, True, len(content)


def resolve_and_read_context(
    repo_root: Path,
    context_files: List[str],
    max_input_chars: int,
    max_file_chars: Optional[int] = None,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], int]:
    """
    Validates, canonicalizes, and reads context files within budget.
    Returns (included_files, truncations, total_chars_used).
    """
    repo_root = repo_root.resolve()
    included_files: List[Dict[str, Any]] = []
    truncations: List[Dict[str, Any]] = []
    total_chars_used = 0

    if max_file_chars is None or max_file_chars <= 0:
        max_file_chars = min(max_input_chars, 4000)

    for raw_path in context_files:
        candidate = (repo_root / raw_path).resolve()
        if not is_within_repo(candidate, repo_root):
            raise PermissionError(f"Access denied: Context file outside repo root: '{raw_path}'")

        if not candidate.exists() or not candidate.is_file():
            raise FileNotFoundError(f"Context file not found: '{raw_path}'")

        if is_sensitive_path(candidate):
            raise PermissionError(f"Access denied: Sensitive file cannot be included: '{raw_path}'")

        try:
            rel_path = str(candidate.relative_to(repo_root)).replace("\\", "/")
        except ValueError:
            rel_path = str(candidate).replace("\\", "/")

        try:
            raw_content = candidate.read_text(encoding="utf-8", errors="replace")
        except Exception as e:
            raise IOError(f"Could not read context file '{raw_path}': {e}")

        orig_len = len(raw_content)
        remaining_budget = max(0, max_input_chars - total_chars_used)
        file_budget = min(max_file_chars, remaining_budget)

        content, truncated, included_chars = truncate_content(raw_content, file_budget, label=rel_path)

        if truncated:
            truncations.append({
                "file": rel_path,
                "target": rel_path,
                "original_chars": orig_len,
                "included_chars": included_chars,
                "truncated": True,
            })

        total_chars_used += included_chars
        included_files.append({
            "file": rel_path,
            "content": content,
            "original_chars": orig_len,
            "included_chars": included_chars,
            "truncated": truncated,
        })

    return included_files, truncations, total_chars_used


def build_user_prompt(
    task: str,
    included_files: List[Dict[str, Any]],
    stdin_content: Optional[str] = None,
) -> str:
    """Builds the user prompt containing task and context files."""
    parts = [f"TASK:\n{task.strip()}\n"]
    if stdin_content:
        parts.append(f"ADDITIONAL CONTEXT (stdin):\n{stdin_content.strip()}\n")

    if included_files:
        parts.append("CONTEXT FILES:")
        for item in included_files:
            parts.append(f"--- File: {item['file']} ---")
            parts.append(item["content"])
            parts.append("--- End of File ---\n")

    return "\n".join(parts)


def build_payload(
    model: str,
    system_prompt: str,
    user_prompt: str,
    max_output_tokens: int,
    reasoning_effort: Optional[str] = None,
) -> Dict[str, Any]:
    """Constructs the request payload for DeepSeek /chat/completions."""
    payload: Dict[str, Any] = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "max_tokens": max_output_tokens,
        "stream": False,
        "response_format": {"type": "json_object"},
    }
    if reasoning_effort:
        payload["reasoning_effort"] = reasoning_effort
    return payload


def parse_model_json(content: str) -> Dict[str, Any]:
    """Cleans markdown code fences, parses JSON, and validates schema."""
    text = content.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\n?", "", text)
        text = re.sub(r"\n?```$", "", text).strip()
    parsed = json.loads(text)
    validate_response_schema(parsed)
    return parsed


def extract_usage(data: Dict[str, Any]) -> Dict[str, int]:
    """Extracts standard usage, DeepSeek cache tokens, and reasoning tokens."""
    usage = data.get("usage", {}) if isinstance(data, dict) else {}
    if not isinstance(usage, dict):
        usage = {}
    completion_details = usage.get("completion_tokens_details", {})
    if not isinstance(completion_details, dict):
        completion_details = {}
    reasoning_tokens = completion_details.get("reasoning_tokens", usage.get("reasoning_tokens", 0))
    if not isinstance(reasoning_tokens, int):
        reasoning_tokens = 0
    return {
        "prompt_tokens": int(usage.get("prompt_tokens", 0) or 0),
        "completion_tokens": int(usage.get("completion_tokens", 0) or 0),
        "total_tokens": int(usage.get("total_tokens", 0) or 0),
        "prompt_cache_hit_tokens": int(usage.get("prompt_cache_hit_tokens", 0) or 0),
        "prompt_cache_miss_tokens": int(usage.get("prompt_cache_miss_tokens", 0) or 0),
        "reasoning_tokens": reasoning_tokens,
    }


def call_api(
    base_url: str,
    api_key: str,
    payload: Dict[str, Any],
    timeout: float = 60.0,
) -> Dict[str, Any]:
    """Performs HTTP POST to the OpenAI-compatible chat completions endpoint."""
    endpoint = f"{base_url.rstrip('/')}/chat/completions"
    req_body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(endpoint, data=req_body, method="POST")
    req.add_header("Content-Type", "application/json")
    req.add_header("Authorization", f"Bearer {api_key}")

    with urllib.request.urlopen(req, timeout=timeout) as resp:
        charset = resp.headers.get_content_charset() or "utf-8"
        raw_body = resp.read().decode(charset)
        return json.loads(raw_body)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="DeepSeek Codex Helper: Read-only token-efficient advisor for Codex."
    )
    parser.add_argument("--repo-root", default=".", help="Root path of the repository")
    parser.add_argument("--task", required=True, help="Task description or question for analysis")
    parser.add_argument(
        "--context-file",
        action="append",
        default=[],
        dest="context_files",
        help="Path to context file (repeatable)",
    )
    parser.add_argument("--stdin", action="store_true", help="Read additional context from stdin")
    parser.add_argument(
        "--enabled",
        dest="enabled",
        action="store_true",
        default=None,
        help="Explicitly enable helper (overrides DEEPSEEK_HELPER_ENABLED)",
    )
    parser.add_argument(
        "--disable",
        "--disabled",
        dest="disabled",
        action="store_true",
        default=False,
        help="Explicitly disable helper (overrides DEEPSEEK_HELPER_ENABLED)",
    )
    parser.add_argument(
        "--max-input-chars",
        type=int,
        default=6000,
        help="Maximum characters of input context to include (default: 6000)",
    )
    parser.add_argument(
        "--max-file-chars",
        type=int,
        default=None,
        help="Maximum characters per file (default: min(max-input-chars, 4000))",
    )
    parser.add_argument(
        "--max-output-tokens",
        type=int,
        default=int(os.environ.get("DEEPSEEK_HELPER_MAX_TOKENS", "800")),
        help="Maximum tokens for completion response (default: 800)",
    )
    parser.add_argument(
        "--model",
        default=os.environ.get("DEEPSEEK_HELPER_MODEL", "deepseek-flash"),
        help="DeepSeek model ID (default: deepseek-flash)",
    )
    parser.add_argument(
        "--base-url",
        default=os.environ.get("DEEPSEEK_HELPER_BASE_URL", "https://api.deepseek.com"),
        help="DeepSeek API base URL (default: https://api.deepseek.com)",
    )
    parser.add_argument(
        "--reasoning-effort",
        default=os.environ.get("DEEPSEEK_HELPER_REASONING_EFFORT", "none"),
        help="Reasoning effort: none, low, high, max (default: none)",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=float(os.environ.get("DEEPSEEK_HELPER_TIMEOUT", "60.0")),
        help="API request timeout in seconds (default: 60.0)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Output payload and size estimates without making network call",
    )

    args = parser.parse_args(argv)

    # Check whether helper is enabled
    if args.disabled:
        enabled = False
    elif args.enabled is not None:
        enabled = args.enabled
    else:
        enabled = is_helper_enabled()

    if not enabled:
        disabled_resp = {
            "status": "disabled",
            "error_type": "helper_disabled",
            "message": "DeepSeek helper is disabled via DEEPSEEK_HELPER_ENABLED. Fallback to direct Codex handling.",
        }
        print(json.dumps(disabled_resp, indent=2, ensure_ascii=False))
        return 6

    # Validate reasoning_effort and budget constraints before network call
    reasoning_effort = (args.reasoning_effort or "none").strip().lower()
    if reasoning_effort not in VALID_REASONING_EFFORTS:
        error_resp = {
            "status": "error",
            "error_type": "invalid_argument",
            "message": f"Invalid --reasoning-effort '{args.reasoning_effort}'. Must be one of {sorted(VALID_REASONING_EFFORTS)}.",
        }
        print(json.dumps(error_resp, indent=2, ensure_ascii=False))
        return 1

    if reasoning_effort in {"low", "high", "max"} and args.max_output_tokens < 1000:
        error_resp = {
            "status": "error",
            "error_type": "invalid_budget",
            "message": (
                f"Thinking mode (reasoning_effort='{reasoning_effort}') requires --max-output-tokens >= 1000 "
                f"because token budget covers both reasoning and visible output. Got {args.max_output_tokens}."
            ),
        }
        print(json.dumps(error_resp, indent=2, ensure_ascii=False))
        return 1

    repo_root = Path(args.repo_root).resolve()
    truncations: List[Dict[str, Any]] = []

    # Enforce budget on task if it exceeds bounds
    MAX_TASK_CHARS = 4000
    task_budget = min(MAX_TASK_CHARS, args.max_input_chars)
    task_raw = args.task.strip()
    task_content, task_truncated, task_included_chars = truncate_content(
        task_raw, task_budget, label="task"
    )
    if task_truncated:
        truncations.append({
            "file": "<task>",
            "target": "task",
            "original_chars": len(task_raw),
            "included_chars": task_included_chars,
            "truncated": True,
        })

    # Remaining context budget for files + stdin
    context_budget = max(0, args.max_input_chars - task_included_chars)

    # Read context files within context budget
    try:
        included_files, file_truncations, files_chars = resolve_and_read_context(
            repo_root=repo_root,
            context_files=args.context_files,
            max_input_chars=context_budget,
            max_file_chars=args.max_file_chars,
        )
        truncations.extend(file_truncations)
    except (PermissionError, FileNotFoundError, IOError) as e:
        sys.stderr.write(f"Context error: {e}\n")
        return 1

    # Read stdin within remaining context budget
    stdin_content = None
    if args.stdin:
        try:
            stdin_raw = sys.stdin.read()
        except Exception as e:
            sys.stderr.write(f"Error reading stdin: {e}\n")
            return 1

        remaining_stdin_budget = max(0, context_budget - files_chars)
        stdin_content, stdin_truncated, stdin_inc_chars = truncate_content(
            stdin_raw.strip(), remaining_stdin_budget, label="stdin"
        )
        if stdin_truncated:
            truncations.append({
                "file": "<stdin>",
                "target": "stdin",
                "original_chars": len(stdin_raw.strip()),
                "included_chars": stdin_inc_chars,
                "truncated": True,
            })
        if not stdin_content:
            stdin_content = None

    user_prompt = build_user_prompt(task_content, included_files, stdin_content)
    payload = build_payload(
        model=args.model,
        system_prompt=SYSTEM_PROMPT,
        user_prompt=user_prompt,
        max_output_tokens=args.max_output_tokens,
        reasoning_effort=reasoning_effort,
    )

    if args.dry_run:
        dry_run_output = {
            "status": "dry_run",
            "model": args.model,
            "base_url": args.base_url,
            "reasoning_effort": reasoning_effort,
            "max_input_chars": args.max_input_chars,
            "max_output_tokens": args.max_output_tokens,
            "total_input_chars": len(user_prompt) + len(SYSTEM_PROMPT),
            "estimated_prompt_tokens": (len(user_prompt) + len(SYSTEM_PROMPT)) // 4,
            "truncations": truncations,
            "included_files": [f["file"] for f in included_files],
            "payload": payload,
        }
        print(json.dumps(dry_run_output, indent=2, ensure_ascii=False))
        return 0

    # Live call: strictly read DEEPSEEK_HELPER_API_KEY
    helper_api_key = os.environ.get("DEEPSEEK_HELPER_API_KEY", "").strip()
    if not helper_api_key:
        error_resp = {
            "status": "error",
            "error_type": "missing_api_key",
            "message": "DEEPSEEK_HELPER_API_KEY environment variable is not set. DeepSeek helper aborted safely.",
        }
        print(json.dumps(error_resp, indent=2, ensure_ascii=False))
        return 2

    try:
        raw_resp = call_api(
            base_url=args.base_url,
            api_key=helper_api_key,
            payload=payload,
            timeout=args.timeout,
        )
    except urllib.error.HTTPError as e:
        err_body = ""
        try:
            err_body = e.read().decode("utf-8", errors="replace")
        except Exception:
            pass
        error_resp = {
            "status": "error",
            "error_type": "http_error",
            "status_code": e.code,
            "message": redact_secrets(e.reason if hasattr(e, "reason") else str(e), helper_api_key),
            "details": redact_secrets(err_body, helper_api_key),
        }
        print(json.dumps(error_resp, indent=2, ensure_ascii=False))
        return 3
    except (urllib.error.URLError, TimeoutError, socket.timeout) as e:
        error_resp = {
            "status": "error",
            "error_type": "network_error",
            "message": redact_secrets(str(getattr(e, "reason", e)), helper_api_key),
        }
        print(json.dumps(error_resp, indent=2, ensure_ascii=False))
        return 4
    except Exception as e:
        error_resp = {
            "status": "error",
            "error_type": "unexpected_error",
            "message": redact_secrets(str(e), helper_api_key),
        }
        print(json.dumps(error_resp, indent=2, ensure_ascii=False))
        return 4

    usage = extract_usage(raw_resp)
    choices = raw_resp.get("choices", []) if isinstance(raw_resp, dict) else []
    if not choices or not isinstance(choices, list):
        error_resp = {
            "status": "error",
            "error_type": "empty_response",
            "message": "API response contained no choices",
            "usage": usage,
        }
        print(json.dumps(error_resp, indent=2, ensure_ascii=False))
        return 5

    first_choice = choices[0] if isinstance(choices[0], dict) else {}
    finish_reason = first_choice.get("finish_reason")
    message = first_choice.get("message", {}) if isinstance(first_choice.get("message"), dict) else {}
    content = message.get("content", "")

    if finish_reason == "length":
        error_resp = {
            "status": "error",
            "error_type": "truncated_output",
            "finish_reason": "length",
            "message": (
                "Response was truncated because max_tokens was reached before completing JSON output. "
                "Consider increasing --max-output-tokens or setting --reasoning-effort none."
            ),
            "usage": usage,
        }
        print(json.dumps(error_resp, indent=2, ensure_ascii=False))
        return 5

    if not content or not str(content).strip():
        error_resp = {
            "status": "error",
            "error_type": "empty_content",
            "finish_reason": finish_reason or "unknown",
            "message": (
                "Model returned empty content (possibly exhausted by reasoning or formatting issues). "
                "Consider increasing --max-output-tokens or setting --reasoning-effort none."
            ),
            "usage": usage,
        }
        print(json.dumps(error_resp, indent=2, ensure_ascii=False))
        return 5

    try:
        parsed_result = parse_model_json(str(content))
    except Exception as e:
        error_resp = {
            "status": "error",
            "error_type": "malformed_response",
            "finish_reason": finish_reason or "unknown",
            "message": redact_secrets(f"Failed to parse model output as valid schema JSON: {e}", helper_api_key),
            "usage": usage,
        }
        print(json.dumps(error_resp, indent=2, ensure_ascii=False))
        return 5

    final_output = {
        "status": "success",
        "request_id": raw_resp.get("id"),
        "model": raw_resp.get("model", args.model),
        "result": parsed_result,
        "finish_reason": finish_reason or "stop",
        "usage": usage,
        "truncations": truncations,
    }
    print(json.dumps(final_output, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
