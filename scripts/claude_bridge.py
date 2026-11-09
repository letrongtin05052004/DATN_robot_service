#!/usr/bin/env python3
"""
Dual-Agent Bridge for Antigravity (Gemini <-> Claude Code CLI with Codex GPT-6.1 Sol Fallback)
Priority 1: Official Claude Code CLI (independent, not through 9Router).
Fallback: Codex CLI with model cx/gpt-6.1-sol when Claude runs out of tokens or hits rate limits.
"""

import sys
import os
import subprocess
import json
import argparse
import tempfile
from pathlib import Path

CLAUDE_BIN = "claude"
CODEX_BIN = "codex"
FALLBACK_MODEL = "cx/gpt-6.1-sol"

PROJECT_DIR = Path(__file__).resolve().parent.parent
SESSION_FILE = PROJECT_DIR / ".claude_current_session"
CODEX_SESSION_FILE = PROJECT_DIR / ".codex_current_session"
STATUS_FILE = PROJECT_DIR / ".ai_provider_status"

TOKEN_EXHAUSTION_KEYWORDS = [
    "5-hour limit",
    "hit your",
    "resets",
    "usage limit",
    "rate limit",
    "credit balance",
    "out of credits",
    "insufficient_quota",
    "exceeded your current quota",
    "token limit",
    "overloaded",
    "billing",
    "free tier",
    "429"
]

def set_active_provider(provider: str, reason: str = ""):
    try:
        data = {"active_provider": provider, "reason": reason}
        STATUS_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")
    except Exception:
        pass

def get_active_provider() -> str:
    if STATUS_FILE.exists():
        try:
            data = json.loads(STATUS_FILE.read_text(encoding="utf-8"))
            return data.get("active_provider", "claude")
        except Exception:
            pass
    return "claude"

def get_claude_project_dir() -> Path:
    slug = str(PROJECT_DIR).replace("/", "-")
    return Path.home() / ".claude" / "projects" / slug

def check_claude_auth() -> bool:
    """Check if Claude Code is logged in."""
    try:
        res = subprocess.run([CLAUDE_BIN, "auth", "status"], capture_output=True, text=True)
        for line in res.stdout.splitlines():
            if '"loggedIn":true' in line.replace(" ", ""):
                return True
        if os.environ.get("ANTHROPIC_API_KEY"):
            return True
        return False
    except FileNotFoundError:
        return False

def ask_codex(prompt: str) -> int:
    """Execute query with Codex CLI (cx/gpt-6.1-sol) with session resumption."""
    print("🤖 [CODEX cx/gpt-6.1-sol]: Đang gửi yêu cầu tới Codex...", file=sys.stderr)
    set_active_provider("codex", "Active Codex session")

    thread_id = None
    if CODEX_SESSION_FILE.exists():
        t = CODEX_SESSION_FILE.read_text(encoding="utf-8").strip()
        if t:
            thread_id = t

    with tempfile.NamedTemporaryFile(mode="r+", delete=False) as tmp:
        tmp_name = tmp.name

    try:
        if thread_id:
            cmd = [
                CODEX_BIN, "exec", "resume",
                thread_id,
                "-m", FALLBACK_MODEL,
                "--skip-git-repo-check",
                "-o", tmp_name,
                "--",
                prompt
            ]
            proc = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
            if proc.returncode == 0:
                with open(tmp_name, "r", encoding="utf-8") as f:
                    content = f.read()
                print(content)
                return 0
            else:
                print(f"Warning: Codex resume for thread {thread_id} failed. Starting new thread...", file=sys.stderr)
                thread_id = None

        cmd = [
            CODEX_BIN, "exec",
            "-m", FALLBACK_MODEL,
            "--skip-git-repo-check",
            "--json",
            "--",
            prompt
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode == 0:
            final_text = ""
            for line in proc.stdout.splitlines():
                try:
                    data = json.loads(line)
                    if data.get("type") == "thread.started":
                        new_tid = data.get("thread_id")
                        if new_tid:
                            CODEX_SESSION_FILE.write_text(new_tid, encoding="utf-8")
                    elif data.get("type") == "item.completed":
                        item = data.get("item", {})
                        if item.get("type") == "agent_message":
                            final_text = item.get("text", "")
                except Exception:
                    pass
            if final_text:
                print(final_text)
            else:
                print(proc.stdout)
            return 0
        else:
            print(f"Error from Codex ({FALLBACK_MODEL}): {proc.stderr}", file=sys.stderr)
            return proc.returncode
    except Exception as e:
        print(f"Failed to execute Codex: {e}", file=sys.stderr)
        return 1
    finally:
        if os.path.exists(tmp_name):
            os.remove(tmp_name)

def ask_claude(prompt: str, context_file: str = None, output_format: str = "text", force_provider: str = None) -> int:
    full_prompt = prompt
    if context_file:
        c_path = Path(context_file)
        if c_path.exists():
            full_prompt = f"--- Context từ file {context_file} ---\n{c_path.read_text(encoding='utf-8')}\n\n--- Yêu cầu ---\n{prompt}"
        else:
            print(f"Warning: Context file {context_file} not found.", file=sys.stderr)

    provider = force_provider or get_active_provider()
    if force_provider == "codex":
        return ask_codex(full_prompt)

    if not check_claude_auth():
        print("Notice: Claude CLI chưa đăng nhập hoặc không khả dụng. Kích hoạt Codex GPT-6.1 Sol.", file=sys.stderr)
        return ask_codex(full_prompt)

    # Lấy Conversation ID từ môi trường Antigravity
    conv_id = os.environ.get("ANTIGRAVITY_CONVERSATION_ID")
    if not conv_id:
        if SESSION_FILE.exists():
            conv_id = SESSION_FILE.read_text(encoding="utf-8").strip()
        else:
            import uuid
            conv_id = str(uuid.uuid4())

    try:
        SESSION_FILE.write_text(conv_id, encoding="utf-8")
    except Exception:
        pass

    project_claude_dir = get_claude_project_dir()
    session_jsonl = project_claude_dir / f"{conv_id}.jsonl"

    cmd = [CLAUDE_BIN, "-p", full_prompt, "--dangerously-skip-permissions"]

    if session_jsonl.exists():
        cmd.extend(["--resume", conv_id])
    else:
        cmd.extend(["--session-id", conv_id])

    if output_format in ["json", "stream-json"]:
        cmd.extend(["--output-format", output_format])

    proc = subprocess.run(cmd, capture_output=True, text=True)

    if proc.returncode != 0:
        combined_output = (proc.stdout or "") + " " + (proc.stderr or "")
        is_exhausted = any(kw.lower() in combined_output.lower() for kw in TOKEN_EXHAUSTION_KEYWORDS)
        print(f"Notice: Claude CLI gặp lỗi hoặc hết token (Exit: {proc.returncode}, exhausted: {is_exhausted}).", file=sys.stderr)
        return ask_codex(full_prompt)

    # Claude thành công
    set_active_provider("claude", "Claude active and healthy")
    if proc.stdout:
        print(proc.stdout, end="")
    return 0

def main():
    parser = argparse.ArgumentParser(description="Dual-Agent Bridge with Claude & Codex Fallback")
    parser.add_argument("prompt", nargs="?", default="", help="Prompt text to send")
    parser.add_argument("--file", "-f", help="Attach a file content as context")
    parser.add_argument("--format", choices=["text", "json", "stream-json"], default="text", help="Output format")
    parser.add_argument("--provider", choices=["auto", "claude", "codex"], default="auto", help="Force AI provider")
    parser.add_argument("--reset-session", action="store_true", help="Reset Codex session thread")
    parser.add_argument("--check", action="store_true", help="Check status")

    args = parser.parse_args()

    if args.reset_session:
        if CODEX_SESSION_FILE.exists():
            CODEX_SESSION_FILE.unlink()
            print("Codex session thread reset.")

    if args.check:
        claude_ok = check_claude_auth()
        active = get_active_provider()
        print(f"Active Provider: {active}")
        print(f"Claude Code CLI: {'Ready (Official)' if claude_ok else 'Not logged in'}")
        print(f"Codex Model: {FALLBACK_MODEL} (Ready)")
        sys.exit(0)

    prompt = args.prompt
    if not prompt and not sys.stdin.isatty():
        prompt = sys.stdin.read()

    if not prompt:
        print("Error: No prompt provided.", file=sys.stderr)
        sys.exit(1)

    force = None if args.provider == "auto" else args.provider
    code = ask_claude(prompt, context_file=args.file, output_format=args.format, force_provider=force)
    sys.exit(code)

if __name__ == "__main__":
    main()
