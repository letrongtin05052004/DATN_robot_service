import argparse
import io
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "deepseek_executor.py"
SPEC = importlib.util.spec_from_file_location("deepseek_executor", SCRIPT)
assert SPEC and SPEC.loader
executor = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(executor)


class DeepSeekExecutorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / ".ai-flow").mkdir()
        (self.root / ".ai-flow" / "STATE.json").write_text(
            json.dumps({"phase": "implementation", "iteration": 0, "max_iterations": 3}),
            encoding="utf-8",
        )
        (self.root / ".ai-flow" / "REQUEST.md").write_text("Request", encoding="utf-8")
        (self.root / ".ai-flow" / "PLAN.md").write_text("Plan", encoding="utf-8")
        (self.root / "src").mkdir()
        (self.root / "tests").mkdir()
        (self.root / "src" / "sample.py").write_text("VALUE = 1\n", encoding="utf-8")
        (self.root / "tests" / "check.py").write_text(
            "from pathlib import Path\nassert 'VALUE = 2' in (Path(__file__).parents[1] / 'src' / 'sample.py').read_text()\n",
            encoding="utf-8",
        )
        self.manifest_data = {
            "version": 1,
            "task": "Change value and verify it.",
            "allowed_files": ["src/sample.py"],
            "context_files": [],
            "test_commands": [
                {
                    "cwd": ".",
                    "argv": [sys.executable, "tests/check.py"],
                    "timeout_seconds": 30,
                }
            ],
            "max_rounds": 1,
            "max_prompt_chars": 12000,
        }
        self.manifest_path = self.root / ".ai-flow" / "DEEPSEEK_TASK.json"
        self.manifest_path.write_text(json.dumps(self.manifest_data), encoding="utf-8")

    def tearDown(self):
        self.temp.cleanup()

    def load(self):
        return executor.load_manifest(self.root, self.manifest_path)

    def test_manifest_rejects_protected_and_outside_paths(self):
        for bad in ["AGENTS.md", "agents.MD", ".ai-flow/STATE.json", ".AI-FLOW/STATE.json", "../outside.py"]:
            data = dict(self.manifest_data)
            data["allowed_files"] = [bad]
            self.manifest_path.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaises(executor.ExecutorError):
                self.load()

    def test_manifest_rejects_shell_and_python_code_execution(self):
        for argv in [["powershell", "Get-ChildItem"], [sys.executable, "-c", "print(1)"]]:
            data = dict(self.manifest_data)
            data["test_commands"] = [{"cwd": ".", "argv": argv}]
            self.manifest_path.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaises(executor.ExecutorError):
                self.load()

    def test_context_rejects_secret_like_content(self):
        secret_context = self.root / "src" / "config.py"
        secret_context.write_text('api_key = "not-a-real-but-secret-shaped-value"\n', encoding="utf-8")
        data = dict(self.manifest_data)
        data["context_files"] = ["src/config.py"]
        self.manifest_path.write_text(json.dumps(data), encoding="utf-8")
        manifest = self.load()
        with self.assertRaises(executor.ExecutorError):
            executor.build_prompt(self.root, manifest, "implementation")

    def test_file_excerpts_limit_prompt_but_snapshot_full_allowed_file(self):
        (self.root / "src" / "sample.py").write_text(
            "FIRST = 1\nVALUE = 1\nLAST = 1\n", encoding="utf-8"
        )
        data = dict(self.manifest_data)
        data["file_excerpts"] = {"src/sample.py": [[2, 2]]}
        self.manifest_path.write_text(json.dumps(data), encoding="utf-8")
        manifest = self.load()

        prompt, snapshots = executor.build_prompt(self.root, manifest, "implementation")

        self.assertIn("VALUE = 1", prompt)
        self.assertNotIn("FIRST = 1", prompt)
        self.assertNotIn("LAST = 1", prompt)
        self.assertEqual(snapshots["src/sample.py"], executor._sha256(self.root / "src" / "sample.py"))

    def test_file_excerpts_limit_standard_handoff_in_repair(self):
        (self.root / ".ai-flow" / "STATE.json").write_text(
            json.dumps({"phase": "repair", "iteration": 1, "max_iterations": 3}), encoding="utf-8"
        )
        (self.root / ".ai-flow" / "PLAN.md").write_text("KEEP\nSKIP\n", encoding="utf-8")
        (self.root / ".ai-flow" / "REVIEW.md").write_text("CHANGES_REQUIRED\nOLD\n", encoding="utf-8")
        data = dict(self.manifest_data)
        data["file_excerpts"] = {".ai-flow/PLAN.md": [[1, 1]], ".ai-flow/REVIEW.md": [[1, 1]]}
        self.manifest_path.write_text(json.dumps(data), encoding="utf-8")

        prompt, snapshots = executor.build_prompt(self.root, self.load(), "repair")

        self.assertIn("KEEP", prompt)
        self.assertIn("CHANGES_REQUIRED", prompt)
        self.assertNotIn("SKIP", prompt)
        self.assertNotIn("OLD", prompt)
        self.assertEqual(snapshots.keys(), {"src/sample.py"})

    def test_file_excerpts_reject_non_owned_and_invalid_ranges(self):
        (self.root / "src" / "context.py").write_text("CTX = 1\n", encoding="utf-8")
        cases = [
            {"src/context.py": [[1, 1]]},
            {"src/sample.py": [[0, 1]]},
            {"src/sample.py": [[1, 99]]},
            {"src/sample.py": [[2, 1]]},
            {"src/sample.py": ["1-1"]},
        ]
        for excerpts in cases:
            data = dict(self.manifest_data)
            data["file_excerpts"] = excerpts
            self.manifest_path.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaises(executor.ExecutorError):
                self.load()

    def test_redacts_sensitive_environment_values(self):
        old = executor.os.environ.get("EXAMPLE_SECRET_TOKEN")
        executor.os.environ["EXAMPLE_SECRET_TOKEN"] = "sensitive-test-value"
        try:
            self.assertEqual(executor._redact_output("x sensitive-test-value y"), "x [REDACTED] y")
        finally:
            if old is None:
                executor.os.environ.pop("EXAMPLE_SECRET_TOKEN", None)
            else:
                executor.os.environ["EXAMPLE_SECRET_TOKEN"] = old

    def test_apply_exact_replace_and_reject_out_of_scope(self):
        manifest = self.load()
        _, snapshots = executor.build_prompt(self.root, manifest, "implementation")
        response = {"summary": "done", "notes": [], "edits": [{
            "path": "src/sample.py",
            "operation": "replace",
            "old_text": "VALUE = 1",
            "new_text": "VALUE = 2",
        }]}
        changed = executor.apply_response(self.root, manifest, response, snapshots)
        self.assertEqual(changed, ["src/sample.py"])
        self.assertEqual((self.root / "src" / "sample.py").read_text(), "VALUE = 2\n")

        bad = {"summary": "bad", "notes": [], "edits": [{
            "path": "src/other.py", "operation": "create", "new_text": "x"
        }]}
        with self.assertRaises(executor.ExecutorError):
            executor.apply_response(self.root, manifest, bad, snapshots)

    def test_validation_is_atomic_before_write(self):
        data = dict(self.manifest_data)
        data["allowed_files"] = ["src/sample.py", "src/second.py"]
        (self.root / "src" / "second.py").write_text("SECOND = 1\n", encoding="utf-8")
        self.manifest_path.write_text(json.dumps(data), encoding="utf-8")
        manifest = self.load()
        _, snapshots = executor.build_prompt(self.root, manifest, "implementation")
        response = {"summary": "bad second edit", "notes": [], "edits": [
            {"path": "src/sample.py", "operation": "replace", "old_text": "VALUE = 1", "new_text": "VALUE = 2"},
            {"path": "src/second.py", "operation": "replace", "old_text": "MISSING", "new_text": "SECOND = 2"},
        ]}
        with self.assertRaises(executor.ExecutorError):
            executor.apply_response(self.root, manifest, response, snapshots)
        self.assertEqual((self.root / "src" / "sample.py").read_text(), "VALUE = 1\n")

    def test_rejects_concurrent_change(self):
        manifest = self.load()
        _, snapshots = executor.build_prompt(self.root, manifest, "implementation")
        (self.root / "src" / "sample.py").write_text("VALUE = 9\n", encoding="utf-8")
        response = {"summary": "stale", "notes": [], "edits": [{
            "path": "src/sample.py", "operation": "replace", "old_text": "VALUE = 1", "new_text": "VALUE = 2"
        }]}
        with self.assertRaises(executor.ExecutorError):
            executor.apply_response(self.root, manifest, response, snapshots)

    def test_offline_end_to_end_writes_report_and_runs_tests(self):
        response_path = self.root / "response.json"
        response_path.write_text(json.dumps({
            "summary": "Updated sample value.",
            "notes": [],
            "edits": [{
                "path": "src/sample.py",
                "operation": "replace",
                "old_text": "VALUE = 1",
                "new_text": "VALUE = 2",
            }],
        }), encoding="utf-8")
        args = argparse.Namespace(
            repo_root=str(self.root),
            manifest=".ai-flow/DEEPSEEK_TASK.json",
            model="deepseek-chat",
            cli_timeout=45,
            response_file=str(response_path),
            dry_run=False,
        )
        self.assertEqual(executor.execute(args), 0)
        report = (self.root / ".ai-flow" / "DEEPSEEK_IMPLEMENTATION.md").read_text(encoding="utf-8")
        self.assertIn("ready_for_antigravity", report)
        self.assertIn("PASS", report)

    def test_parse_fenced_response(self):
        parsed = executor.parse_response(
            '```json\n{"summary":"ok","edits":[],"notes":[]}\n```'
        )
        self.assertEqual(parsed["summary"], "ok")

    def test_router_reads_local_config_and_response(self):
        config_dir = self.root / ".codex"
        config_dir.mkdir()
        (config_dir / "config.toml").write_text(
            '[model_providers.9router]\nbase_url = "http://localhost:20128/v1"\n'
            '[model_providers.9router.http_headers]\nAuthorization = "Bearer test-only"\n',
            encoding="utf-8",
        )
        payload = io.BytesIO(json.dumps({"choices": [{"message": {"content": '{"ok":true}'}}]}).encode())
        with mock.patch.object(executor.Path, "home", return_value=self.root), mock.patch.object(
            executor.urllib.request, "urlopen", return_value=payload
        ) as open_request:
            self.assertEqual(executor.invoke_router("test", "ds/deepseek-chat", 5), '{"ok":true}')
        self.assertEqual(open_request.call_args.args[0].full_url, "http://localhost:20128/v1/chat/completions")

    def test_router_rejects_non_loopback_before_network(self):
        config_dir = self.root / ".codex"
        config_dir.mkdir()
        (config_dir / "config.toml").write_text(
            '[model_providers.9router]\nbase_url = "https://remote.example/v1"\n'
            '[model_providers.9router.http_headers]\nAuthorization = "Bearer test-only"\n',
            encoding="utf-8",
        )
        with mock.patch.object(executor.Path, "home", return_value=self.root), mock.patch.object(
            executor.urllib.request, "urlopen"
        ) as open_request:
            with self.assertRaises(executor.ExecutorError):
                executor.invoke_router("test", "ds/deepseek-chat", 5)
        open_request.assert_not_called()


if __name__ == "__main__":
    unittest.main()
