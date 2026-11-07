#!/usr/bin/env python3
"""Guarded DeepSeek backend executor for the repository AI flow."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import urllib.request
from pathlib import Path
from typing import Any
from urllib.parse import urlparse


PROTECTED_PARTS = {".git", ".ai-flow", ".cursor", ".agents"}
PROTECTED_FILES = {"AGENTS.md"}
SENSITIVE_NAME = re.compile(
    r"(^\.env(?:\..*)?$|credential|secret|token|password|\.pem$|\.key$|\.pfx$)",
    re.IGNORECASE,
)
SENSITIVE_CONTENT = [
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    re.compile(r"\b\d{6,12}:AA[A-Za-z0-9_-]{20,}\b"),
    re.compile(
        r"(?i)\b(?:api[_-]?key|access[_-]?token|auth[_-]?token|client[_-]?secret|password)\b\s*[:=]\s*['\"][^'\"\r\n]{8,}['\"]"
    ),
]
ALLOWED_DIRECT_TESTS = {"pytest", "pytest.exe", "ruff", "ruff.exe", "mypy", "mypy.exe"}
ALLOWED_PYTHON_MODULES = {"pytest", "unittest", "compileall", "ruff", "mypy"}


class ExecutorError(RuntimeError):
    pass


def _inside(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def _repo_path(root: Path, raw: str, *, must_exist: bool = False) -> Path:
    if not isinstance(raw, str) or not raw.strip():
        raise ExecutorError("Đường dẫn rỗng hoặc không hợp lệ.")
    path = (root / raw).resolve()
    if not _inside(path, root):
        raise ExecutorError(f"Đường dẫn vượt repo root: {raw}")
    if must_exist and not path.is_file():
        raise ExecutorError(f"Không tìm thấy file: {raw}")
    return path


def _rel(path: Path, root: Path) -> str:
    return path.resolve().relative_to(root.resolve()).as_posix()


def _is_sensitive(path: Path) -> bool:
    return any(SENSITIVE_NAME.search(part) for part in path.parts)


def _validate_owned_path(path: Path, root: Path) -> None:
    rel = path.resolve().relative_to(root.resolve())
    rel_lower = rel.as_posix().lower()
    protected_files = {item.lower() for item in PROTECTED_FILES}
    protected_parts = {item.lower() for item in PROTECTED_PARTS}
    if rel_lower in protected_files or any(part.lower() in protected_parts for part in rel.parts):
        raise ExecutorError(f"File được bảo vệ không thể giao cho DeepSeek: {rel.as_posix()}")
    if _is_sensitive(rel):
        raise ExecutorError(f"File nhạy cảm không thể giao cho DeepSeek: {rel.as_posix()}")


def _sha256(path: Path) -> str | None:
    if not path.exists():
        return None
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _assert_no_secret_content(label: str, content: str) -> None:
    if any(pattern.search(content) for pattern in SENSITIVE_CONTENT):
        raise ExecutorError(f"Phát hiện secret-like content trong context; từ chối gửi DeepSeek: {label}")


def _redact_output(text: str) -> str:
    redacted = text
    for key, value in os.environ.items():
        if re.search(r"(?i)(key|token|secret|password|credential)", key) and len(value) >= 4:
            redacted = redacted.replace(value, "[REDACTED]")
    redacted = re.sub(r"Bearer\s+\S+", "Bearer [REDACTED]", redacted, flags=re.IGNORECASE)
    return redacted


def load_manifest(root: Path, manifest_path: Path) -> dict[str, Any]:
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ExecutorError(f"Manifest không đọc được: {exc}") from exc
    if not isinstance(data, dict) or data.get("version") != 1:
        raise ExecutorError("Manifest phải là JSON object với version=1.")
    if not isinstance(data.get("task"), str) or not data["task"].strip():
        raise ExecutorError("Manifest thiếu task.")

    allowed_raw = data.get("allowed_files")
    if not isinstance(allowed_raw, list) or not allowed_raw:
        raise ExecutorError("Manifest phải có allowed_files không rỗng.")
    allowed: list[str] = []
    for raw in allowed_raw:
        path = _repo_path(root, raw)
        _validate_owned_path(path, root)
        normalized = _rel(path, root)
        if normalized not in allowed:
            allowed.append(normalized)
    data["allowed_files"] = allowed

    contexts = data.get("context_files", [])
    if not isinstance(contexts, list):
        raise ExecutorError("context_files phải là list.")
    normalized_contexts: list[str] = []
    for raw in contexts:
        path = _repo_path(root, raw, must_exist=True)
        rel = _rel(path, root)
        if _is_sensitive(Path(rel)):
            raise ExecutorError(f"Context nhạy cảm bị từ chối: {rel}")
        if rel not in normalized_contexts:
            normalized_contexts.append(rel)
    data["context_files"] = normalized_contexts

    excerpts = data.get("file_excerpts", {})
    if not isinstance(excerpts, dict):
        raise ExecutorError("file_excerpts phải là object.")
    normalized_excerpts: dict[str, list[list[int]]] = {}
    for raw, ranges in excerpts.items():
        path = _repo_path(root, raw, must_exist=True)
        rel = _rel(path, root)
        if rel not in allowed and rel not in {".ai-flow/REQUEST.md", ".ai-flow/PLAN.md", ".ai-flow/REVIEW.md"}:
            raise ExecutorError(f"file_excerpts chỉ được tham chiếu allowed_files hoặc handoff chuẩn: {rel}")
        if not isinstance(ranges, list) or not ranges:
            raise ExecutorError(f"file_excerpts[{rel}] phải là list không rỗng.")
        line_count = len(path.read_text(encoding="utf-8", errors="replace").splitlines())
        checked_ranges: list[list[int]] = []
        for item in ranges:
            if (
                not isinstance(item, list)
                or len(item) != 2
                or not all(isinstance(value, int) and not isinstance(value, bool) for value in item)
            ):
                raise ExecutorError(f"Range không hợp lệ trong file_excerpts[{rel}].")
            start, end = item
            if start < 1 or end < start or end > line_count:
                raise ExecutorError(
                    f"Range ngoài giới hạn trong file_excerpts[{rel}]: {start}-{end}/{line_count}"
                )
            checked_ranges.append([start, end])
        normalized_excerpts[rel] = checked_ranges
    data["file_excerpts"] = normalized_excerpts

    tests = data.get("test_commands")
    if not isinstance(tests, list) or not tests:
        raise ExecutorError("Manifest phải có test_commands không rỗng.")
    for index, spec in enumerate(tests):
        validate_test_spec(root, spec, index)

    max_rounds = data.get("max_rounds", 2)
    max_prompt_chars = data.get("max_prompt_chars", 26000)
    if not isinstance(max_rounds, int) or not 1 <= max_rounds <= 4:
        raise ExecutorError("max_rounds phải trong khoảng 1..4.")
    if not isinstance(max_prompt_chars, int) or not 6000 <= max_prompt_chars <= 28000:
        raise ExecutorError("max_prompt_chars phải trong khoảng 6000..28000.")
    data["max_rounds"] = max_rounds
    data["max_prompt_chars"] = max_prompt_chars
    return data


def validate_test_spec(root: Path, spec: Any, index: int) -> None:
    if not isinstance(spec, dict):
        raise ExecutorError(f"test_commands[{index}] phải là object.")
    argv = spec.get("argv")
    if not isinstance(argv, list) or not argv or not all(isinstance(x, str) and x for x in argv):
        raise ExecutorError(f"test_commands[{index}].argv không hợp lệ.")
    if any("\n" in x or "\r" in x for x in argv):
        raise ExecutorError(f"test_commands[{index}] chứa newline.")
    cwd = _repo_path(root, spec.get("cwd", "."))
    if not cwd.is_dir():
        raise ExecutorError(f"Test cwd không tồn tại: {spec.get('cwd', '.')}")
    exe = Path(argv[0]).name.lower()
    executable_path = Path(argv[0])
    if executable_path.is_absolute():
        resolved_exe = executable_path.resolve()
        if resolved_exe != Path(sys.executable).resolve() and not _inside(resolved_exe, root):
            raise ExecutorError(f"Test executable tuyệt đối nằm ngoài repo: {argv[0]}")
    elif "/" in argv[0] or "\\" in argv[0]:
        _repo_path(cwd, argv[0], must_exist=True)
    if exe in {"python", "python.exe", "py", "py.exe"}:
        if "-c" in argv:
            raise ExecutorError("Python -c bị cấm trong test_commands.")
        if "-m" in argv:
            pos = argv.index("-m")
            if pos + 1 >= len(argv) or argv[pos + 1] not in ALLOWED_PYTHON_MODULES:
                raise ExecutorError("Python module không nằm trong allowlist.")
        elif len(argv) > 1 and argv[1].endswith(".py"):
            _repo_path(cwd, argv[1], must_exist=True)
        else:
            raise ExecutorError("Python test command phải dùng module cho phép hoặc script trong repo.")
    elif exe not in ALLOWED_DIRECT_TESTS:
        raise ExecutorError(f"Test executable không được phép: {argv[0]}")
    timeout = spec.get("timeout_seconds", 300)
    if not isinstance(timeout, int) or not 1 <= timeout <= 1800:
        raise ExecutorError("timeout_seconds phải trong khoảng 1..1800.")


def _state_phase(root: Path) -> str:
    state_path = root / ".ai-flow" / "STATE.json"
    try:
        state = json.loads(state_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ExecutorError(f"STATE.json không hợp lệ: {exc}") from exc
    phase = state.get("phase")
    if phase not in {"implementation", "repair"}:
        raise ExecutorError(f"DeepSeek executor không chạy ở phase '{phase}'.")
    return str(phase)


def build_prompt(
    root: Path,
    manifest: dict[str, Any],
    phase: str,
    feedback: str = "",
) -> tuple[str, dict[str, str | None]]:
    standard_context = [".ai-flow/REQUEST.md", ".ai-flow/PLAN.md"]
    if phase == "repair":
        standard_context.append(".ai-flow/REVIEW.md")
    paths: list[str] = []
    for raw in standard_context + manifest["context_files"] + manifest["allowed_files"]:
        if raw not in paths:
            paths.append(raw)

    snapshots: dict[str, str | None] = {}
    parts = [
        "Bạn là DeepSeek backend implementer. Chỉ thực hiện backend track được giao.",
        "Trả về DUY NHẤT một JSON object, không markdown, không giải thích ngoài JSON.",
        "Schema bắt buộc:",
        '{"summary":"ngắn gọn","edits":[{"path":"repo/relative/path","operation":"replace|create","old_text":"exact text for replace","new_text":"replacement or full created file"}],"notes":["optional"]}',
        "Quy tắc: chỉ dùng allowed_files; không delete; replace phải dùng old_text nguyên văn và duy nhất; tạo test cùng code khi cần; không sửa acceptance criteria.",
        f"PHASE: {phase}",
        f"TASK: {manifest['task'].strip()}",
        "ALLOWED_FILES: " + json.dumps(manifest["allowed_files"], ensure_ascii=False),
    ]
    if feedback:
        parts.extend(["PREVIOUS_TEST_FAILURE:", feedback[-6000:]])

    for raw in paths:
        path = _repo_path(root, raw)
        if raw in manifest["allowed_files"]:
            snapshots[raw] = _sha256(path)
        if path.exists():
            full_content = path.read_text(encoding="utf-8", errors="replace")
            ranges = manifest["file_excerpts"].get(raw)
            if ranges:
                lines = full_content.splitlines(keepends=True)
                selected: list[str] = []
                for start, end in ranges:
                    selected.extend([
                        f"--- EXCERPT LINES {start}-{end} ---\n",
                        "".join(lines[start - 1 : end]),
                        f"--- END EXCERPT LINES {start}-{end} ---\n",
                    ])
                content = "".join(selected)
            else:
                content = full_content
            _assert_no_secret_content(raw, content)
        elif raw in manifest["allowed_files"]:
            content = "[FILE DOES NOT EXIST; operation=create is required]"
        else:
            raise ExecutorError(f"Context bắt buộc không tồn tại: {raw}")
        parts.extend([f"--- FILE {raw} ---", content, f"--- END {raw} ---"])

    prompt = "\n".join(parts)
    if len(prompt) > manifest["max_prompt_chars"]:
        raise ExecutorError(
            f"Prompt {len(prompt)} ký tự vượt max_prompt_chars={manifest['max_prompt_chars']}; chia backend track thành batch nhỏ hơn."
        )
    return prompt, snapshots


def parse_response(raw: str) -> dict[str, Any]:
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text)
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start < 0 or end <= start:
            raise ExecutorError("DeepSeek không trả về JSON object.")
        try:
            data = json.loads(text[start : end + 1])
        except json.JSONDecodeError as exc:
            raise ExecutorError(f"JSON response không hợp lệ: {exc}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("summary"), str):
        raise ExecutorError("Response thiếu summary.")
    if not isinstance(data.get("edits"), list):
        raise ExecutorError("Response thiếu edits list.")
    notes = data.get("notes", [])
    if not isinstance(notes, list) or not all(isinstance(x, str) for x in notes):
        raise ExecutorError("Response notes không hợp lệ.")
    return data


def apply_response(
    root: Path,
    manifest: dict[str, Any],
    response: dict[str, Any],
    snapshots: dict[str, str | None],
) -> list[str]:
    allowed = set(manifest["allowed_files"])
    originals: dict[str, str | None] = {}
    planned: dict[str, str] = {}

    for index, edit in enumerate(response["edits"]):
        if not isinstance(edit, dict):
            raise ExecutorError(f"edits[{index}] không phải object.")
        raw = edit.get("path")
        operation = edit.get("operation")
        if raw not in allowed:
            raise ExecutorError(f"DeepSeek cố sửa file ngoài ownership: {raw}")
        path = _repo_path(root, raw)
        _validate_owned_path(path, root)
        if _sha256(path) != snapshots.get(raw):
            raise ExecutorError(f"File thay đổi đồng thời sau khi tạo prompt: {raw}")
        if raw not in originals:
            originals[raw] = path.read_text(encoding="utf-8") if path.exists() else None
            planned[raw] = originals[raw] or ""
        new_text = edit.get("new_text")
        if not isinstance(new_text, str):
            raise ExecutorError(f"edits[{index}].new_text phải là string.")
        if operation == "create":
            if originals[raw] is not None:
                raise ExecutorError(f"Không thể create file đã tồn tại: {raw}")
            if planned[raw]:
                raise ExecutorError(f"Chỉ cho phép một create cho file: {raw}")
            planned[raw] = new_text
        elif operation == "replace":
            if originals[raw] is None:
                raise ExecutorError(f"Replace yêu cầu file tồn tại: {raw}")
            old_text = edit.get("old_text")
            if not isinstance(old_text, str) or not old_text:
                raise ExecutorError(f"edits[{index}].old_text phải là string không rỗng.")
            count = planned[raw].count(old_text)
            if count != 1:
                raise ExecutorError(f"old_text phải khớp đúng một lần trong {raw}; thực tế={count}.")
            planned[raw] = planned[raw].replace(old_text, new_text, 1)
        else:
            raise ExecutorError(f"Operation bị từ chối: {operation}")

    changed = [raw for raw, value in planned.items() if value != (originals[raw] or "") or originals[raw] is None]
    if not changed:
        return []

    written: list[str] = []
    try:
        for raw in changed:
            path = _repo_path(root, raw)
            path.parent.mkdir(parents=True, exist_ok=True)
            fd, temp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
            try:
                with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
                    handle.write(planned[raw])
                os.replace(temp_name, path)
            finally:
                if os.path.exists(temp_name):
                    os.unlink(temp_name)
            written.append(raw)
    except Exception:
        for raw in reversed(written):
            path = _repo_path(root, raw)
            previous = originals[raw]
            if previous is None:
                path.unlink(missing_ok=True)
            else:
                path.write_text(previous, encoding="utf-8", newline="")
        raise
    return changed


def run_tests(root: Path, manifest: dict[str, Any]) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    clean_env = os.environ.copy()
    clean_env.pop("DEEPSEEK_API_KEY", None)
    clean_env.pop("DEEPSEEK_HELPER_API_KEY", None)
    for index, spec in enumerate(manifest["test_commands"]):
        validate_test_spec(root, spec, index)
        cwd = _repo_path(root, spec.get("cwd", "."))
        argv = spec["argv"]
        timeout = spec.get("timeout_seconds", 300)
        try:
            proc = subprocess.run(
                argv,
                cwd=cwd,
                env=clean_env,
                text=True,
                encoding="utf-8",
                errors="replace",
                capture_output=True,
                timeout=timeout,
                shell=False,
            )
            output = _redact_output((proc.stdout + "\n" + proc.stderr).strip())[-6000:]
            results.append({"argv": argv, "cwd": _rel(cwd, root), "exit_code": proc.returncode, "output": output})
        except subprocess.TimeoutExpired as exc:
            results.append({"argv": argv, "cwd": _rel(cwd, root), "exit_code": 124, "output": f"Timeout sau {timeout}s: {exc}"})
        if results[-1]["exit_code"] != 0:
            break
    return results


def _find_cli_entry() -> tuple[str, str]:
    node = shutil.which("node")
    if not node:
        candidate = Path(r"C:\Program Files\nodejs\node.exe")
        node = str(candidate) if candidate.is_file() else None
    appdata = os.environ.get("APPDATA", "")
    entry = Path(appdata) / "npm" / "node_modules" / "run-deepseek-cli" / "dist" / "index.js"
    if not node or not entry.is_file():
        raise ExecutorError("Không tìm thấy Node.js hoặc run-deepseek-cli global package.")
    return node, str(entry)


def invoke_cli(prompt: str, model: str, timeout: int) -> str:
    if not os.environ.get("DEEPSEEK_API_KEY"):
        raise ExecutorError("DEEPSEEK_API_KEY chưa được nạp vào process executor.")
    node, entry = _find_cli_entry()
    try:
        proc = subprocess.run(
            [node, entry, "--model", model, "chat", prompt],
            text=True,
            encoding="utf-8",
            errors="replace",
            capture_output=True,
            timeout=timeout,
            shell=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise ExecutorError(f"DeepSeek CLI timeout sau {timeout}s.") from exc
    if proc.returncode != 0:
        safe_error = _redact_output(proc.stderr)
        raise ExecutorError(f"DeepSeek CLI exit={proc.returncode}: {safe_error[-1500:]}")
    if not proc.stdout.strip():
        raise ExecutorError(f"DeepSeek CLI không trả nội dung. stderr={proc.stderr[-1000:]}")
    return proc.stdout

def invoke_router(prompt: str, model: str, timeout: int) -> str:
    try:
        provider = tomllib.loads((Path.home() / ".codex" / "config.toml").read_text(encoding="utf-8"))["model_providers"]["9router"]
        base_url = provider["base_url"].rstrip("/")
        parsed_url = urlparse(base_url)
        if parsed_url.scheme not in {"http", "https"} or parsed_url.hostname not in {"localhost", "127.0.0.1", "::1"}:
            raise ExecutorError("9router must use loopback to protect credentials.")
        request = urllib.request.Request(
            base_url + "/chat/completions",
            data=json.dumps({"model": model, "messages": [{"role": "user", "content": prompt}], "stream": False}).encode("utf-8"),
            headers={"Content-Type": "application/json", **provider["http_headers"]},
        )
        with urllib.request.urlopen(request, timeout=timeout) as response:
            result = json.load(response)
        return result["choices"][0]["message"]["content"]
    except ExecutorError:
        raise
    except (OSError, KeyError, IndexError, TypeError, ValueError) as exc:
        raise ExecutorError(f"9router response invalid ({type(exc).__name__}); response and credentials not logged.") from exc


def format_failures(results: list[dict[str, Any]]) -> str:
    chunks = []
    for result in results:
        if result["exit_code"] != 0:
            chunks.append(
                f"cwd={result['cwd']} argv={json.dumps(result['argv'], ensure_ascii=False)} exit={result['exit_code']}\n{result['output']}"
            )
    return "\n".join(chunks)[-6000:]


def write_report(
    root: Path,
    manifest: dict[str, Any],
    summaries: list[str],
    changed: set[str],
    tests: list[dict[str, Any]],
    status: str,
    blocker: str = "",
) -> None:
    lines = [
        "# DeepSeek backend implementation",
        "",
        f"- Trạng thái: `{status}`",
        f"- Task: {manifest['task'].strip()}",
        f"- Vòng thực hiện: {len(summaries)}",
        "",
        "## File đã thay đổi",
    ]
    lines.extend([f"- `{path}`" for path in sorted(changed)] or ["- Không có."])
    lines.extend(["", "## Tóm tắt"])
    lines.extend([f"- {item.strip()}" for item in summaries] or ["- Không có."])
    lines.extend(["", "## Kiểm thử"])
    for result in tests:
        command = " ".join(result["argv"])
        verdict = "PASS" if result["exit_code"] == 0 else "FAIL"
        lines.append(f"- `{result['cwd']}> {command}`: {verdict} (exit {result['exit_code']})")
        if result["exit_code"] != 0 and result["output"]:
            lines.extend(["", "```text", result["output"][-3000:], "```"])
    if blocker:
        lines.extend(["", "## Blocker", "", blocker])
    report = root / ".ai-flow" / "DEEPSEEK_IMPLEMENTATION.md"
    report.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")


def execute(args: argparse.Namespace) -> int:
    root = Path(args.repo_root).resolve()
    phase = _state_phase(root)
    manifest_path = _repo_path(root, args.manifest, must_exist=True)
    manifest = load_manifest(root, manifest_path)
    if args.dry_run:
        prompt, snapshots = build_prompt(root, manifest, phase)
        print(json.dumps({"status": "dry_run", "prompt_chars": len(prompt), "snapshots": snapshots}, indent=2, ensure_ascii=False))
        return 0

    summaries: list[str] = []
    changed: set[str] = set()
    last_tests: list[dict[str, Any]] = []
    feedback = ""
    response_path = Path(args.response_file).resolve() if args.response_file else None
    try:
        rounds = 1 if response_path else manifest["max_rounds"]
        for round_index in range(1, rounds + 1):
            prompt, snapshots = build_prompt(root, manifest, phase, feedback)
            raw = response_path.read_text(encoding="utf-8") if response_path else (
                invoke_router(prompt, args.model, args.cli_timeout) if args.via_9router else invoke_cli(prompt, args.model, args.cli_timeout)
            )
            response = parse_response(raw)
            summaries.append(response["summary"])
            changed.update(apply_response(root, manifest, response, snapshots))
            last_tests = run_tests(root, manifest)
            if all(item["exit_code"] == 0 for item in last_tests):
                write_report(root, manifest, summaries, changed, last_tests, "ready_for_antigravity")
                print(json.dumps({"status": "success", "round": round_index, "changed_files": sorted(changed)}, ensure_ascii=False))
                return 0
            feedback = format_failures(last_tests)
        blocker = "Backend tests chưa PASS sau số vòng repair cho phép."
        write_report(root, manifest, summaries, changed, last_tests, "blocked", blocker)
        raise ExecutorError(blocker)
    except Exception as exc:
        if not isinstance(exc, ExecutorError):
            exc = ExecutorError(str(exc))
        write_report(root, manifest, summaries, changed, last_tests, "blocked", str(exc))
        raise exc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Guarded DeepSeek backend executor")
    parser.add_argument("--repo-root", required=True)
    parser.add_argument("--manifest", default=".ai-flow/DEEPSEEK_TASK.json")
    parser.add_argument("--model", default="deepseek-chat")
    parser.add_argument("--cli-timeout", type=int, default=45)
    parser.add_argument("--via-9router", action="store_true")
    parser.add_argument("--response-file", help="Offline response JSON for deterministic testing")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    try:
        return execute(args)
    except ExecutorError as exc:
        print(json.dumps({"status": "error", "message": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
