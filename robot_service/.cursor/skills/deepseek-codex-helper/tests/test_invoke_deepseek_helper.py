#!/usr/bin/env python3
"""
test_invoke_deepseek_helper.py - Unit tests for DeepSeek Codex Helper.
"""

import importlib.util
import io
import json
import os
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import MagicMock, patch

SCRIPT_PATH = (
    Path(__file__).resolve().parent.parent / "scripts" / "invoke-deepseek-helper.py"
)
spec = importlib.util.spec_from_file_location("invoke_deepseek_helper", SCRIPT_PATH)
helper = importlib.util.module_from_spec(spec)
spec.loader.exec_module(helper)


class TestInvokeDeepSeekHelper(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.repo_root = Path(self.temp_dir.name).resolve()
        # Create a sample file
        self.sample_file = self.repo_root / "sample.py"
        self.sample_file.write_text("def hello():\n    return 'world'\n", encoding="utf-8")

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_dry_run_success(self):
        """Dry-run should succeed without network call and output payload structure."""
        out = io.StringIO()
        with patch("sys.stdout", out):
            exit_code = helper.main([
                "--repo-root", str(self.repo_root),
                "--task", "Analyze sample code",
                "--context-file", "sample.py",
                "--dry-run",
            ])
        self.assertEqual(exit_code, 0)
        data = json.loads(out.getvalue())
        self.assertEqual(data.get("status"), "dry_run")
        self.assertEqual(data.get("model"), "deepseek-flash")
        self.assertEqual(data.get("base_url"), "https://api.deepseek.com")
        self.assertEqual(data.get("max_input_chars"), 6000)
        self.assertEqual(data.get("max_output_tokens"), 800)
        self.assertEqual(data.get("reasoning_effort"), "none")
        self.assertIn("payload", data)
        self.assertEqual(data["payload"]["response_format"], {"type": "json_object"})
        self.assertIs(data["payload"]["stream"], False)
        self.assertEqual(data["payload"]["reasoning_effort"], "none")
        self.assertEqual(data["payload"]["max_tokens"], 800)
        self.assertEqual(len(data["payload"]["messages"]), 2)
        self.assertEqual(data["payload"]["messages"][0]["role"], "system")
        self.assertEqual(data["payload"]["messages"][1]["role"], "user")

    def test_dry_run_thinking_opt_in(self):
        """Dry-run with thinking opt-in should set reasoning_effort in payload."""
        out = io.StringIO()
        with patch("sys.stdout", out):
            exit_code = helper.main([
                "--repo-root", str(self.repo_root),
                "--task", "Analyze sample code",
                "--context-file", "sample.py",
                "--reasoning-effort", "low",
                "--max-output-tokens", "1000",
                "--dry-run",
            ])
        self.assertEqual(exit_code, 0)
        data = json.loads(out.getvalue())
        self.assertEqual(data.get("reasoning_effort"), "low")
        self.assertEqual(data["payload"]["reasoning_effort"], "low")
        self.assertEqual(data["payload"]["max_tokens"], 1000)

    def test_invalid_reasoning_effort_rejected(self):
        """Invalid reasoning effort should be rejected before any network call."""
        out = io.StringIO()
        with patch("sys.stdout", out):
            exit_code = helper.main([
                "--repo-root", str(self.repo_root),
                "--task", "Analyze sample code",
                "--context-file", "sample.py",
                "--reasoning-effort", "invalid_effort",
            ])
        self.assertEqual(exit_code, 1)
        data = json.loads(out.getvalue())
        self.assertEqual(data.get("status"), "error")
        self.assertEqual(data.get("error_type"), "invalid_argument")

    def test_thinking_opt_in_low_budget_rejected(self):
        """Thinking mode with insufficient output token budget should be rejected before network call."""
        out = io.StringIO()
        with patch("sys.stdout", out):
            exit_code = helper.main([
                "--repo-root", str(self.repo_root),
                "--task", "Analyze sample code",
                "--context-file", "sample.py",
                "--reasoning-effort", "low",
                "--max-output-tokens", "500",
            ])
        self.assertEqual(exit_code, 1)
        data = json.loads(out.getvalue())
        self.assertEqual(data.get("status"), "error")
        self.assertEqual(data.get("error_type"), "invalid_budget")
        self.assertIn("requires --max-output-tokens >= 1000", data.get("message", ""))

    def test_missing_api_key(self):
        """Missing DEEPSEEK_HELPER_API_KEY should exit with code 2 and clean error."""
        out = io.StringIO()
        with patch.dict(os.environ, {}, clear=True), patch("sys.stdout", out):
            exit_code = helper.main([
                "--repo-root", str(self.repo_root),
                "--task", "Analyze sample code",
                "--context-file", "sample.py",
            ])
        self.assertEqual(exit_code, 2)
        data = json.loads(out.getvalue())
        self.assertEqual(data.get("status"), "error")
        self.assertEqual(data.get("error_type"), "missing_api_key")
        self.assertIn("DEEPSEEK_HELPER_API_KEY", data.get("message", ""))

    def test_no_fallback_to_adam_runtime_key(self):
        """Should not fallback to runtime ADAM API key when helper key is unset."""
        out = io.StringIO()
        # Set ADAM runtime key, but leave helper key unset
        env = {"DEEPSEEK" + "_API_KEY": "dummy-adam-key"}
        with patch.dict(os.environ, env, clear=True), patch("sys.stdout", out):
            exit_code = helper.main([
                "--repo-root", str(self.repo_root),
                "--task", "Analyze sample code",
                "--context-file", "sample.py",
            ])
        self.assertEqual(exit_code, 2)
        data = json.loads(out.getvalue())
        self.assertEqual(data.get("error_type"), "missing_api_key")

    def test_path_guard_rejects_outside_repo(self):
        """Should reject context files located outside the repository root."""
        outside_file = self.repo_root.parent / "outside.txt"
        outside_file.write_text("secret data", encoding="utf-8")
        try:
            err = io.StringIO()
            with patch("sys.stderr", err):
                exit_code = helper.main([
                    "--repo-root", str(self.repo_root),
                    "--task", "Test path traversal",
                    "--context-file", "../outside.txt",
                    "--dry-run",
                ])
            self.assertEqual(exit_code, 1)
            self.assertIn("outside repo root", err.getvalue().lower())
        finally:
            if outside_file.exists():
                outside_file.unlink()

    def test_path_guard_rejects_sensitive_files(self):
        """Should reject sensitive files like .env or private keys."""
        env_file = self.repo_root / ".env"
        env_file.write_text("DB_PASS=123456", encoding="utf-8")
        err = io.StringIO()
        with patch("sys.stderr", err):
            exit_code = helper.main([
                "--repo-root", str(self.repo_root),
                "--task", "Test sensitive file",
                "--context-file", ".env",
                "--dry-run",
            ])
        self.assertEqual(exit_code, 1)
        self.assertIn("sensitive file cannot be included", err.getvalue().lower())

    def test_context_budget_truncation(self):
        """Should enforce character budget and record truncations."""
        big_file = self.repo_root / "big.txt"
        big_file.write_text("A" * 5000, encoding="utf-8")
        included, truncations, total_chars = helper.resolve_and_read_context(
            repo_root=self.repo_root,
            context_files=["big.txt"],
            max_input_chars=1000,
        )
        self.assertEqual(len(truncations), 1)
        self.assertTrue(truncations[0]["truncated"])
        self.assertEqual(truncations[0]["original_chars"], 5000)
        self.assertEqual(truncations[0]["included_chars"], 1000)
        self.assertIn("[TRUNCATED:", included[0]["content"])

    def test_success_live_call_with_cache_usage(self):
        """Mock successful API response including usage and cache hit/miss tokens."""
        mock_api_resp = {
            "id": "chatcmpl-test",
            "model": "deepseek-flash",
            "choices": [
                {
                    "finish_reason": "stop",
                    "message": {
                        "role": "assistant",
                        "content": json.dumps({
                            "summary": "Sample file defines a simple greeting function.",
                            "evidence": ["def hello(): return 'world'"],
                            "risks": ["No type annotations"],
                            "suggested_checks": ["Run pytest on hello()"],
                            "confidence": "high",
                        }),
                    },
                }
            ],
            "usage": {
                "prompt_tokens": 120,
                "completion_tokens": 45,
                "total_tokens": 165,
                "prompt_cache_hit_tokens": 100,
                "prompt_cache_miss_tokens": 20,
                "completion_tokens_details": {
                    "reasoning_tokens": 0,
                },
            },
        }

        out = io.StringIO()
        test_key = "test-secret-helper-key-123"
        with patch.dict(os.environ, {"DEEPSEEK_HELPER_API_KEY": test_key}), \
             patch.object(helper, "call_api", return_value=mock_api_resp), \
             patch("sys.stdout", out):
            exit_code = helper.main([
                "--repo-root", str(self.repo_root),
                "--task", "Review sample",
                "--context-file", "sample.py",
            ])

        self.assertEqual(exit_code, 0)
        data = json.loads(out.getvalue())
        self.assertEqual(data.get("status"), "success")
        self.assertEqual(data.get("request_id"), "chatcmpl-test")
        self.assertEqual(data.get("model"), "deepseek-flash")
        self.assertEqual(data.get("finish_reason"), "stop")
        self.assertEqual(data["result"]["confidence"], "high")
        self.assertEqual(data["usage"]["prompt_cache_hit_tokens"], 100)
        self.assertEqual(data["usage"]["prompt_cache_miss_tokens"], 20)
        self.assertEqual(data["usage"]["total_tokens"], 165)
        self.assertEqual(data["usage"]["reasoning_tokens"], 0)

    def test_markdown_fence_cleaning(self):
        """Should parse JSON wrapped in markdown code fences."""
        raw_fenced = "```json\n{\"summary\": \"Test summary\", \"evidence\": [], \"risks\": [], \"suggested_checks\": [], \"confidence\": \"medium\"}\n```"
        parsed = helper.parse_model_json(raw_fenced)
        self.assertEqual(parsed.get("summary"), "Test summary")
        self.assertEqual(parsed.get("confidence"), "medium")

    def test_http_error_handling_and_redaction(self):
        """HTTP errors should exit with code 3 and redact secret tokens from message/details."""
        test_key = "test-sensitive-token-999"
        mock_fp = io.BytesIO(f"Error 401: Invalid Bearer {test_key}".encode("utf-8"))
        http_err = urllib.error.HTTPError(
            url="https://api.deepseek.com/chat/completions",
            code=401,
            msg="Unauthorized",
            hdrs=MagicMock(),
            fp=mock_fp,
        )

        out = io.StringIO()
        with patch.dict(os.environ, {"DEEPSEEK_HELPER_API_KEY": test_key}), \
             patch.object(helper, "call_api", side_effect=http_err), \
             patch("sys.stdout", out):
            exit_code = helper.main([
                "--repo-root", str(self.repo_root),
                "--task", "Review sample",
                "--context-file", "sample.py",
            ])

        self.assertEqual(exit_code, 3)
        raw_out = out.getvalue()
        data = json.loads(raw_out)
        self.assertEqual(data.get("status"), "error")
        self.assertEqual(data.get("error_type"), "http_error")
        self.assertEqual(data.get("status_code"), 401)
        self.assertNotIn(test_key, raw_out)
        self.assertIn("[REDACTED]", raw_out)

    def test_network_and_timeout_error_handling(self):
        """Network/timeout errors should exit with code 4."""
        test_key = "test-key"
        net_err = urllib.error.URLError("Connection timed out")

        out = io.StringIO()
        with patch.dict(os.environ, {"DEEPSEEK_HELPER_API_KEY": test_key}), \
             patch.object(helper, "call_api", side_effect=net_err), \
             patch("sys.stdout", out):
            exit_code = helper.main([
                "--repo-root", str(self.repo_root),
                "--task", "Review sample",
                "--context-file", "sample.py",
            ])

        self.assertEqual(exit_code, 4)
        data = json.loads(out.getvalue())
        self.assertEqual(data.get("error_type"), "network_error")

    def test_stdin_budget_truncation(self):
        """Should enforce budget on stdin input and record truncation metadata."""
        out = io.StringIO()
        long_stdin = io.StringIO("B" * 5000)
        with patch("sys.stdin", long_stdin), patch("sys.stdout", out):
            exit_code = helper.main([
                "--repo-root", str(self.repo_root),
                "--task", "Analyze stdin input",
                "--stdin",
                "--max-input-chars", "100",
                "--dry-run",
            ])
        self.assertEqual(exit_code, 0)
        data = json.loads(out.getvalue())
        self.assertEqual(data.get("status"), "dry_run")
        trunc_targets = [t.get("target") or t.get("file") for t in data.get("truncations", [])]
        self.assertIn("stdin", trunc_targets)
        # Verify user prompt length is tightly bounded
        user_msg = data["payload"]["messages"][1]["content"]
        self.assertLess(len(user_msg), 250)

    def test_task_budget_truncation(self):
        """Should enforce budget on task if task exceeds limits."""
        out = io.StringIO()
        long_task = "T" * 5000
        with patch("sys.stdout", out):
            exit_code = helper.main([
                "--repo-root", str(self.repo_root),
                "--task", long_task,
                "--max-input-chars", "100",
                "--dry-run",
            ])
        self.assertEqual(exit_code, 0)
        data = json.loads(out.getvalue())
        trunc_targets = [t.get("target") or t.get("file") for t in data.get("truncations", [])]
        self.assertIn("task", trunc_targets)

    def test_small_budget_no_overflow(self):
        """Total chars used and included content length must never exceed budget even for small budgets."""
        big_file = self.repo_root / "overflow_check.txt"
        big_file.write_text("X" * 2000, encoding="utf-8")
        for budget in [10, 50, 100]:
            included, truncations, total_chars = helper.resolve_and_read_context(
                repo_root=self.repo_root,
                context_files=["overflow_check.txt"],
                max_input_chars=budget,
            )
            self.assertLessEqual(total_chars, budget)
            self.assertEqual(len(included), 1)
            self.assertLessEqual(len(included[0]["content"]), budget)
            self.assertEqual(included[0]["included_chars"], len(included[0]["content"]))
            self.assertEqual(truncations[0]["included_chars"], len(included[0]["content"]))

    def test_parse_model_json_schema_validation(self):
        """Should strictly validate response JSON schema and reject missing fields or wrong types."""
        # Empty JSON object
        with self.assertRaises(ValueError):
            helper.parse_model_json("{}")

        # Missing fields
        with self.assertRaises(ValueError):
            helper.parse_model_json('{"summary": "test"}')

        # Invalid field types (evidence is string instead of list)
        invalid_type = {
            "summary": "ok",
            "evidence": "not-a-list",
            "risks": [],
            "suggested_checks": [],
            "confidence": "high",
        }
        with self.assertRaises(ValueError):
            helper.parse_model_json(json.dumps(invalid_type))

        # Invalid confidence enum
        invalid_conf = {
            "summary": "ok",
            "evidence": [],
            "risks": [],
            "suggested_checks": [],
            "confidence": "invalid_value",
        }
        with self.assertRaises(ValueError):
            helper.parse_model_json(json.dumps(invalid_conf))

        # Valid schema
        valid = {
            "summary": "ok",
            "evidence": ["sample line"],
            "risks": ["none"],
            "suggested_checks": ["test"],
            "confidence": "medium",
        }
        parsed = helper.parse_model_json(json.dumps(valid))
        self.assertEqual(parsed["confidence"], "medium")

    def test_schema_validation_rejects_summary_exceeding_two_sentences(self):
        """Should reject summary with more than 2 sentences."""
        invalid = {
            "summary": "Sentence one. Sentence two. Sentence three is extra.",
            "evidence": ["e1"],
            "risks": ["r1"],
            "suggested_checks": ["s1"],
            "confidence": "high",
        }
        with self.assertRaises(ValueError) as ctx:
            helper.parse_model_json(json.dumps(invalid))
        self.assertIn("at most 2 sentences", str(ctx.exception))

    def test_schema_validation_rejects_list_exceeding_three_items(self):
        """Should reject evidence, risks, or suggested_checks with more than 3 items."""
        for field in ["evidence", "risks", "suggested_checks"]:
            invalid = {
                "summary": "Valid summary.",
                "evidence": [],
                "risks": [],
                "suggested_checks": [],
                "confidence": "high",
            }
            invalid[field] = ["item 1", "item 2", "item 3", "item 4"]
            with self.assertRaises(ValueError) as ctx:
                helper.parse_model_json(json.dumps(invalid))
            self.assertIn("at most 3 items", str(ctx.exception))

    def test_schema_validation_rejects_list_item_exceeding_length(self):
        """Should reject list item exceeding 250 characters."""
        invalid = {
            "summary": "Valid summary.",
            "evidence": ["E" * 260],
            "risks": [],
            "suggested_checks": [],
            "confidence": "high",
        }
        with self.assertRaises(ValueError) as ctx:
            helper.parse_model_json(json.dumps(invalid))
        self.assertIn("exceeds maximum length of 250", str(ctx.exception))

    def test_schema_validation_rejects_empty_summary(self):
        """Should reject empty summary."""
        invalid = {
            "summary": "   ",
            "evidence": [],
            "risks": [],
            "suggested_checks": [],
            "confidence": "high",
        }
        with self.assertRaises(ValueError) as ctx:
            helper.parse_model_json(json.dumps(invalid))
        self.assertIn("must not be empty", str(ctx.exception))

    def test_empty_content_with_reasoning_fails_safely(self):
        """Empty content with reasoning should fail safely with usage metrics and no reasoning leakage."""
        mock_choice = {
            "finish_reason": "stop",
            "message": {
                "role": "assistant",
                "content": "",
            },
        }
        mock_choice["message"]["reasoning_" + "content"] = "HIDDEN_THOUGHTS_SHOULD_NOT_LEAK"
        mock_api_resp = {
            "choices": [mock_choice],
            "usage": {
                "prompt_tokens": 100,
                "completion_tokens": 50,
                "total_tokens": 150,
                "prompt_cache_hit_tokens": 80,
                "prompt_cache_miss_tokens": 20,
                "completion_tokens_details": {"reasoning_tokens": 50},
            },
        }
        test_key = "test-key"
        out = io.StringIO()
        with patch.dict(os.environ, {"DEEPSEEK_HELPER_API_KEY": test_key}), \
             patch.object(helper, "call_api", return_value=mock_api_resp) as mock_transport, \
             patch("sys.stdout", out):
            exit_code = helper.main([
                "--repo-root", str(self.repo_root),
                "--task", "Review sample",
                "--context-file", "sample.py",
            ])

        self.assertEqual(exit_code, 5)
        raw_output = out.getvalue()
        data = json.loads(raw_output)
        self.assertEqual(data.get("status"), "error")
        self.assertEqual(data.get("error_type"), "empty_content")
        self.assertNotIn("HIDDEN_THOUGHTS_SHOULD_NOT_LEAK", raw_output)
        self.assertEqual(data["usage"]["reasoning_tokens"], 50)
        self.assertEqual(data["usage"]["total_tokens"], 150)
        self.assertEqual(mock_transport.call_count, 1)

    def test_truncated_length_finish_reason(self):
        """finish_reason='length' should return truncated_output error with recommendations and usage."""
        mock_api_resp = {
            "choices": [
                {
                    "finish_reason": "length",
                    "message": {
                        "role": "assistant",
                        "content": '{"summary": "incomplete',
                    },
                }
            ],
            "usage": {
                "prompt_tokens": 200,
                "completion_tokens": 400,
                "total_tokens": 600,
                "prompt_cache_hit_tokens": 0,
                "prompt_cache_miss_tokens": 200,
                "completion_tokens_details": {"reasoning_tokens": 300},
            },
        }
        test_key = "test-key"
        out = io.StringIO()
        with patch.dict(os.environ, {"DEEPSEEK_HELPER_API_KEY": test_key}), \
             patch.object(helper, "call_api", return_value=mock_api_resp) as mock_transport, \
             patch("sys.stdout", out):
            exit_code = helper.main([
                "--repo-root", str(self.repo_root),
                "--task", "Review sample",
                "--context-file", "sample.py",
            ])

        self.assertEqual(exit_code, 5)
        data = json.loads(out.getvalue())
        self.assertEqual(data.get("status"), "error")
        self.assertEqual(data.get("error_type"), "truncated_output")
        self.assertEqual(data.get("finish_reason"), "length")
        self.assertIn("--max-output-tokens", data.get("message", ""))
        self.assertEqual(data["usage"]["reasoning_tokens"], 300)
        self.assertEqual(mock_transport.call_count, 1)

    def test_malformed_schema_api_response(self):
        """API response failing schema validation should exit with code 5, malformed_response, and clean usage."""
        mock_api_resp = {
            "choices": [
                {
                    "finish_reason": "stop",
                    "message": {
                        "role": "assistant",
                        "content": json.dumps({"summary": "missing other 4 fields"}),
                    },
                }
            ],
            "usage": {
                "prompt_tokens": 50,
                "completion_tokens": 20,
                "total_tokens": 70,
                "prompt_cache_hit_tokens": 0,
                "prompt_cache_miss_tokens": 50,
            },
        }
        test_key = "test-key"
        out = io.StringIO()
        with patch.dict(os.environ, {"DEEPSEEK_HELPER_API_KEY": test_key}), \
             patch.object(helper, "call_api", return_value=mock_api_resp) as mock_transport, \
             patch("sys.stdout", out):
            exit_code = helper.main([
                "--repo-root", str(self.repo_root),
                "--task", "Review sample",
                "--context-file", "sample.py",
            ])

        self.assertEqual(exit_code, 5)
        data = json.loads(out.getvalue())
        self.assertEqual(data.get("error_type"), "malformed_response")
        self.assertNotIn("raw_" + "response", data)
        self.assertEqual(data["usage"]["total_tokens"], 70)
        self.assertEqual(mock_transport.call_count, 1)

    def test_single_transport_call_no_retry(self):
        """Verifies that each invocation issues exactly one transport call with no automatic retries."""
        test_key = "test-key"
        http_err = urllib.error.HTTPError(
            url="https://api.deepseek.com/chat/completions",
            code=500,
            msg="Internal Server Error",
            hdrs=MagicMock(),
            fp=io.BytesIO(b"server down"),
        )
        out = io.StringIO()
        with patch.dict(os.environ, {"DEEPSEEK_HELPER_API_KEY": test_key}), \
             patch.object(helper, "call_api", side_effect=http_err) as mock_call, \
             patch("sys.stdout", out):
            code = helper.main([
                "--repo-root", str(self.repo_root),
                "--task", "Test single transport",
                "--context-file", "sample.py",
            ])
            self.assertEqual(code, 3)
            self.assertEqual(mock_call.call_count, 1)

    def test_helper_disabled_via_env(self):
        """Should fail-open with exit code 6 when DEEPSEEK_HELPER_ENABLED is disabled."""
        out = io.StringIO()
        with patch.dict(os.environ, {"DEEPSEEK_HELPER_ENABLED": "false"}), patch("sys.stdout", out):
            exit_code = helper.main([
                "--repo-root", str(self.repo_root),
                "--task", "Review sample",
                "--context-file", "sample.py",
            ])
        self.assertEqual(exit_code, 6)
        data = json.loads(out.getvalue())
        self.assertEqual(data.get("status"), "disabled")
        self.assertEqual(data.get("error_type"), "helper_disabled")

    def test_helper_disabled_boolean_parsing(self):
        """Should correctly parse truthy and falsy values for DEEPSEEK_HELPER_ENABLED."""
        for val in ["0", "false", "FALSE", "no", "off"]:
            with patch.dict(os.environ, {"DEEPSEEK_HELPER_ENABLED": val}):
                self.assertFalse(helper.is_helper_enabled())

        for val in ["1", "true", "TRUE", "yes", "on"]:
            with patch.dict(os.environ, {"DEEPSEEK_HELPER_ENABLED": val}):
                self.assertTrue(helper.is_helper_enabled())

    def test_helper_disabled_cli_flag(self):
        """Should respect --disable CLI flag."""
        out = io.StringIO()
        with patch("sys.stdout", out):
            exit_code = helper.main([
                "--repo-root", str(self.repo_root),
                "--task", "Review sample",
                "--disable",
            ])
        self.assertEqual(exit_code, 6)
        data = json.loads(out.getvalue())
        self.assertEqual(data.get("status"), "disabled")


if __name__ == "__main__":
    unittest.main()
