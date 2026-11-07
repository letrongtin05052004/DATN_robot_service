#!/usr/bin/env bash
# Open interactive Claude CLI session corresponding to the current Antigravity conversation
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
SESSION_FILE="${PROJECT_DIR}/.claude_current_session"

cd "${PROJECT_DIR}" || exit 1

if [ -f "${SESSION_FILE}" ]; then
    SESSION_ID="$(cat "${SESSION_FILE}" | tr -d '[:space:]')"
    echo "Connecting to Claude session: ${SESSION_ID} ..."
    claude --resume "${SESSION_ID}"
else
    echo "No saved session found. Opening Claude resume menu..."
    claude --resume
fi
