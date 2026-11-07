#!/usr/bin/env bash
# Wrapper script for Gemini to interact with Official Claude Code
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
python3 "${SCRIPT_DIR}/claude_bridge.py" "$@"
