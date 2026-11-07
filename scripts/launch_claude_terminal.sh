#!/usr/bin/env bash
# Launch AI Collaborator (Claude Code or Codex GPT-6.1 Sol Fallback) in a visible terminal
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
STATUS_FILE="${PROJECT_DIR}/.ai_provider_status"

export DISPLAY="${DISPLAY:-:1}"

ACTIVE_PROVIDER="claude"
if [ -f "${STATUS_FILE}" ]; then
    if grep -q '"active_provider": "codex"' "${STATUS_FILE}"; then
        ACTIVE_PROVIDER="codex"
    fi
fi

if [ "${ACTIVE_PROVIDER}" = "codex" ]; then
    echo "Active provider is Codex (GPT-6.1 Sol). Launching Codex interactive terminal..."
    if command -v gnome-terminal > /dev/null 2>&1; then
        nohup gnome-terminal --title="Codex (GPT-6.1 Sol - Architect & Reviewer)" --working-directory="${PROJECT_DIR}" -- codex -m cx/gpt-6.1-sol > /dev/null 2>&1 &
    elif command -v x-terminal-emulator > /dev/null 2>&1; then
        nohup x-terminal-emulator -e "codex -m cx/gpt-6.1-sol" > /dev/null 2>&1 &
    fi
else
    # Claude Code
    if pgrep -f "claude.*--resume" > /dev/null 2>&1; then
        echo "Claude Code interactive terminal is already running."
        exit 0
    fi

    echo "Active provider is Claude Code. Launching Claude interactive terminal..."
    if command -v gnome-terminal > /dev/null 2>&1; then
        nohup gnome-terminal --title="Claude Code (Architect / Critic)" --working-directory="${PROJECT_DIR}" -- "${SCRIPT_DIR}/open_claude.sh" > /dev/null 2>&1 &
    elif command -v x-terminal-emulator > /dev/null 2>&1; then
        nohup x-terminal-emulator -e "${SCRIPT_DIR}/open_claude.sh" > /dev/null 2>&1 &
    fi
fi
