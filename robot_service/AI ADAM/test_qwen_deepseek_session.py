#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Kiểm tra Qwen local, DeepSeek API và bộ nhớ hội thoại Task C.

Chạy từ PowerShell:
    cd "D:\robot_service\AI ADAM"
    python test_qwen_deepseek_session.py

Script không hiển thị API key và không ghi nội dung hội thoại xuống database.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import time
import urllib.request


# Module này là CLI health-check chạy trực tiếp (python test_qwen_deepseek_session.py),
# không phải pytest test suite. Đánh dấu để pytest không thu thập các hàm test_*.
__test__ = False

BASE_DIR = Path(__file__).resolve().parent
ROBOT_SERVICE_DIR = BASE_DIR.parent
LOG_DIR = ROBOT_SERVICE_DIR / "log"


def configure_console():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)


def ensure_project_python():
    """Cho phép người dùng chạy bằng đúng lệnh `python <script>` như backend."""
    if not sys.platform.startswith("win"):
        return
    venv_python = BASE_DIR / "venv" / "Scripts" / "python.exe"
    if not venv_python.exists():
        return
    try:
        already_using_venv = Path(sys.executable).resolve() == venv_python.resolve()
    except OSError:
        already_using_venv = False
    if already_using_venv or os.environ.get("ADAM_TEST_VENV_REEXEC") == "1":
        return

    print(f"[INFO] Chuyển sang Python của dự án: {venv_python}", flush=True)
    child_env = os.environ.copy()
    child_env["ADAM_TEST_VENV_REEXEC"] = "1"
    child_env["PYTHONUNBUFFERED"] = "1"
    exit_code = subprocess.call(
        [str(venv_python), *sys.argv], cwd=str(BASE_DIR), env=child_env
    )
    raise SystemExit(exit_code)


def ollama_ready(timeout=1.0):
    try:
        with socket.create_connection(("127.0.0.1", 11434), timeout=timeout):
            return True
    except OSError:
        return False


def find_ollama():
    candidates = []
    path_executable = shutil.which("ollama")
    if path_executable:
        candidates.append(Path(path_executable))
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        candidates.append(Path(local_app_data) / "Programs" / "Ollama" / "ollama.exe")
    return next((item for item in candidates if item.is_file()), None)


def ensure_ollama(auto_start=True, wait_seconds=30.0):
    if ollama_ready():
        return True, "Ollama đã chạy tại 127.0.0.1:11434"
    if not auto_start:
        return False, "Ollama chưa chạy và chế độ tự khởi động đã bị tắt."

    executable = find_ollama()
    if executable is None:
        return False, "Không tìm thấy ollama.exe."

    LOG_DIR.mkdir(parents=True, exist_ok=True)
    stdout_log = open(LOG_DIR / "ollama_stdout.log", "ab", buffering=0)
    stderr_log = open(LOG_DIR / "ollama_stderr.log", "ab", buffering=0)
    flags = subprocess.CREATE_NO_WINDOW if sys.platform.startswith("win") else 0
    process = subprocess.Popen(
        [str(executable), "serve"],
        cwd=str(BASE_DIR),
        stdin=subprocess.DEVNULL,
        stdout=stdout_log,
        stderr=stderr_log,
        creationflags=flags,
    )
    stdout_log.close()
    stderr_log.close()

    deadline = time.monotonic() + wait_seconds
    while time.monotonic() < deadline:
        if ollama_ready():
            return True, f"Đã tự khởi động Ollama bằng {executable}"
        if process.poll() is not None:
            return False, f"Ollama dừng với mã lỗi {process.returncode}; xem {LOG_DIR}."
        time.sleep(0.5)
    return False, f"Ollama chưa sẵn sàng sau {wait_seconds:.0f} giây."


def post_json(url, payload, timeout):
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def test_qwen(config, timeout):
    try:
        with urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=5) as response:
            tags = json.loads(response.read().decode("utf-8"))
        model_names = {item.get("name", "") for item in tags.get("models", [])}
        if config.LLM_MODEL not in model_names:
            return False, f"Chưa có model {config.LLM_MODEL}. Chạy: ollama pull {config.LLM_MODEL}"

        body = post_json(
            "http://127.0.0.1:11434/api/generate",
            {
                "model": config.LLM_MODEL,
                "prompt": "Chỉ trả lời đúng một từ tiếng Việt: hoạt động",
                "stream": False,
                "options": {"temperature": 0, "num_predict": 16},
            },
            timeout,
        )
        answer = (body.get("response") or "").strip()
        if not answer:
            return False, "Qwen trả về nội dung rỗng."
        return True, f"Model={config.LLM_MODEL}; phản hồi={answer!r}"
    except Exception as exc:
        return False, f"Lỗi Qwen/Ollama: {exc}"


def test_deepseek(config, timeout):
    try:
        from src.llm_router import DeepSeekClient

        client = DeepSeekClient(
            api_key=config.DEEPSEEK_API_KEY,
            base_url=config.DEEPSEEK_BASE_URL,
            model=config.DEEPSEEK_MODEL,
            timeout_seconds=timeout,
            max_tokens=32,
            enabled=config.DEEPSEEK_ENABLED,
        )
        if not client.available:
            return False, "DeepSeek đang tắt hoặc DEEPSEEK_API_KEY chưa được cấu hình trong .env."
        answer = client.invoke([
            {
                "role": "system",
                "content": "Bạn đang thực hiện health check. Chỉ trả lời ngắn gọn bằng tiếng Việt.",
            },
            {"role": "user", "content": "Hãy trả lời: DeepSeek hoạt động."},
        ]).strip()
        if not answer:
            return False, "DeepSeek trả về nội dung rỗng."
        return True, f"Model={config.DEEPSEEK_MODEL}; phản hồi={answer!r}"
    except Exception as exc:
        return False, f"Lỗi DeepSeek API: {exc}"


def test_task_c_core(config):
    """Kiểm tra phân giải và SQLite mà không phụ thuộc câu chữ do LLM sinh ra."""
    try:
        from src.conversation import ContextResolver, EntityMemory, SessionManager
        from src.db_tools import fast_search_khoa

        first_question = "Trưởng bộ môn Cơ điện tử là ai?"
        follow_up = "Phòng đó ở đâu?"
        manager = SessionManager(max_turns=config.SESSION_MAX_TURNS)
        first_session = manager.start_session()
        first_context = fast_search_khoa(first_question)
        EntityMemory(config.SQLITE_DB_PATH).update_state(
            first_session, first_question, first_context
        )
        resolution = ContextResolver().resolve(follow_up, first_session)
        second_context = fast_search_khoa(resolution.resolved_query)

        person = first_session.active_person or {}
        checks = {
            "person_id=37": person.get("id") == 37,
            "person=Lê Ngọc Trân": person.get("name") == "Lê Ngọc Trân",
            "follow-up được phân giải": "Lê Ngọc Trân" in resolution.resolved_query,
            "SQLite trả về X03.06": "X03.06" in second_context,
        }

        old_session_id = first_session.session_id
        manager.end_session("manual_test")
        memory_cleared = manager.snapshot() is None
        second_session = manager.start_session()
        isolated = (
            second_session.session_id != old_session_id
            and second_session.active_person is None
            and second_session.message_history == []
        )
        checks["bộ nhớ được xóa"] = memory_cleared
        checks["người dùng mới được cách ly"] = isolated

        details = "; ".join(
            f"{name}={'OK' if passed else 'FAIL'}" for name, passed in checks.items()
        )
        details += f"\n       Câu đã phân giải: {resolution.resolved_query}"
        return all(checks.values()), details
    except Exception as exc:
        return False, f"Lỗi kiểm tra Task C core: {exc}"


def test_task_c_end_to_end():
    """Chạy hai câu thật qua AdmissionAssistant và Qwen, rồi kiểm tra reset phiên."""
    try:
        from src.assistant import AdmissionAssistant, clean_llm_response

        assistant = AdmissionAssistant()
        assistant.start_session(force_new=True)
        answer_1 = clean_llm_response("".join(assistant.stream_answer(
            "Trưởng bộ môn Cơ điện tử là ai?", force_provider="local"
        )))
        state_after_first = assistant.get_session_snapshot()
        answer_2 = clean_llm_response("".join(assistant.stream_answer(
            "Phòng đó ở đâu?", force_provider="local"
        )))
        state_after_second = assistant.get_session_snapshot()

        resolved = state_after_second.last_resolved_query if state_after_second else ""
        person = state_after_second.active_person if state_after_second else None
        room = state_after_second.active_room if state_after_second else None
        history_size = len(state_after_second.message_history) if state_after_second else 0
        checks = {
            "câu 1 có phản hồi": bool(answer_1),
            "câu 2 có phản hồi": bool(answer_2),
            "nhớ person_id=37": bool(person and person.get("id") == 37),
            "phân giải câu tiếp nối": "Lê Ngọc Trân" in resolved,
            "nhớ room_id SQLite": bool(room and room.get("id") == 8),
            "lưu lịch sử ngắn hạn": history_size >= 4,
            "phiên đầu tồn tại": state_after_first is not None,
        }
        assistant.end_session(reason="manual_test_complete")
        checks["reset xóa phiên"] = assistant.get_session_snapshot() is None

        details = (
            "; ".join(f"{name}={'OK' if passed else 'FAIL'}" for name, passed in checks.items())
            + f"\n       ADAM câu 1: {answer_1}"
            + f"\n       ADAM câu 2: {answer_2}"
            + f"\n       Câu đã phân giải: {resolved}"
        )
        return all(checks.values()), details
    except Exception as exc:
        return False, f"Lỗi kiểm tra Task C end-to-end: {exc}"


def print_result(name, result):
    passed, details = result
    print(f"[{'PASS' if passed else 'FAIL'}] {name}")
    print(f"       {details}")
    return passed


def parse_args():
    parser = argparse.ArgumentParser(
        description="Test Qwen local, DeepSeek API và bộ nhớ hội thoại Task C của ADAM."
    )
    parser.add_argument("--timeout", type=float, default=60.0, help="Timeout mỗi model, mặc định 60 giây.")
    parser.add_argument("--skip-deepseek", action="store_true", help="Không gọi DeepSeek API.")
    parser.add_argument("--logic-only", action="store_true", help="Chỉ test Task C core, không gọi Qwen/DeepSeek.")
    parser.add_argument("--no-auto-start-ollama", action="store_true", help="Không tự khởi động Ollama.")
    return parser.parse_args()


def main():
    configure_console()
    args = parse_args()
    from src import config

    print("=" * 72)
    print("ADAM HEALTH CHECK: QWEN + DEEPSEEK + SESSION TASK C")
    print("=" * 72)
    print(f"Python: {sys.version.split()[0]} ({sys.executable})")
    print(f"Qwen: {config.LLM_MODEL}")
    print(f"DeepSeek: {config.DEEPSEEK_MODEL}; API key configured: {'yes' if config.DEEPSEEK_API_KEY else 'no'}")
    print("Lưu ý: script không hiển thị API key.\n")

    results = []
    core_result = test_task_c_core(config)
    results.append(print_result("Task C core (SQLite + ContextResolver + reset)", core_result))

    if args.logic_only:
        print("\n[SKIP] Qwen, DeepSeek và Task C end-to-end (--logic-only).")
    else:
        ready, message = ensure_ollama(
            auto_start=not args.no_auto_start_ollama,
            wait_seconds=min(max(args.timeout, 5.0), 60.0),
        )
        results.append(print_result("Ollama service", (ready, message)))

        if ready:
            with ThreadPoolExecutor(max_workers=2) as executor:
                qwen_future = executor.submit(test_qwen, config, args.timeout)
                deepseek_future = None
                if not args.skip_deepseek:
                    deepseek_future = executor.submit(test_deepseek, config, args.timeout)

                qwen_result = qwen_future.result()
                results.append(print_result("Qwen local", qwen_result))
                if deepseek_future is not None:
                    results.append(print_result("DeepSeek API", deepseek_future.result()))
                else:
                    print("[SKIP] DeepSeek API (--skip-deepseek).")

            if qwen_result[0]:
                results.append(print_result("Task C end-to-end qua Qwen", test_task_c_end_to_end()))
            else:
                results.append(False)
                print("[FAIL] Task C end-to-end qua Qwen")
                print("       Bỏ qua vì Qwen local chưa hoạt động.")

    passed_count = sum(1 for item in results if item)
    print("\n" + "=" * 72)
    print(f"KẾT QUẢ: {passed_count}/{len(results)} nhóm kiểm tra PASS")
    print("=" * 72)
    return 0 if all(results) else 1


if __name__ == "__main__":
    configure_console()
    ensure_project_python()
    raise SystemExit(main())
