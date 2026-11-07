"""Unit tests cho Knowledge Admin CLI (exit codes và lệnh quản trị Task H)."""

import argparse
import importlib
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_DIR not in sys.path:
    sys.path.insert(0, PROJECT_DIR)

from src import config
from src.knowledge_admin import cmd_refresh_due, cmd_reindex
from src.knowledge_store import KnowledgeStore


class KnowledgeAdminCLITests(unittest.TestCase):
    def setUp(self):
        self.original_db_path = config.SQLITE_DB_PATH
        self.original_env_db_path = os.environ.get("SQLITE_DB_PATH")
        handle = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.db_path = handle.name
        handle.close()
        config.SQLITE_DB_PATH = self.db_path
        self.store = KnowledgeStore(self.db_path)

    def tearDown(self):
        config.SQLITE_DB_PATH = self.original_db_path
        if self.original_env_db_path is not None:
            os.environ["SQLITE_DB_PATH"] = self.original_env_db_path
        else:
            os.environ.pop("SQLITE_DB_PATH", None)
        if os.path.exists(self.db_path):
            try:
                os.unlink(self.db_path)
            except Exception:
                pass

    def test_cmd_reindex_returns_zero_on_success(self):
        args = argparse.Namespace()
        with patch.object(self.store, "reindex", return_value=None):
            exit_code = cmd_reindex(self.store, args)
            self.assertEqual(exit_code, 0, "cmd_reindex phải trả về 0 khi tái chỉ mục thành công")

    def test_cmd_reindex_returns_non_zero_on_failure(self):
        args = argparse.Namespace()
        with patch.object(self.store, "reindex", side_effect=RuntimeError("Lỗi kết nối vector database")):
            exit_code = cmd_reindex(self.store, args)
            self.assertNotEqual(exit_code, 0, "cmd_reindex phải trả về exit code khác 0 khi reindex ném ngoại lệ")

    def test_cmd_refresh_due_returns_zero_when_no_due_documents(self):
        args = argparse.Namespace(once=True)
        exit_code = cmd_refresh_due(self.store, args)
        self.assertEqual(exit_code, 0, "cmd_refresh_due phải trả về 0 khi không có tài liệu nào tới hạn")

    def test_cmd_refresh_due_returns_non_zero_when_fetch_fails(self):
        args = argparse.Namespace(once=True)
        mock_due_docs = [
            {"id": 1, "url": "https://example.com/due-doc-1"},
            {"id": 2, "url": "https://example.com/due-doc-2"},
        ]
        with patch.object(self.store, "check_due_documents", return_value=mock_due_docs):
            with patch("src.knowledge_admin.SafeCrawler") as mock_crawler_cls:
                mock_crawler_instance = mock_crawler_cls.return_value
                mock_crawler_instance.fetch.side_effect = RuntimeError("Host unreachable or SSRF violation")
                exit_code = cmd_refresh_due(self.store, args)
                self.assertNotEqual(exit_code, 0, "cmd_refresh_due phải trả về exit code khác 0 khi có lỗi fetch tài liệu")

    def test_config_sqlite_db_path_environment_variable_override_and_fallback(self):
        """Kiểm tra config.SQLITE_DB_PATH đọc đúng biến môi trường và fallback về mặc định."""
        test_temp_db = os.path.abspath(os.path.join(tempfile.gettempdir(), "test_env_config.db"))
        
        # 1. Khi SQLITE_DB_PATH được đặt trong môi trường
        os.environ["SQLITE_DB_PATH"] = test_temp_db
        importlib.reload(config)
        self.assertEqual(
            config.SQLITE_DB_PATH,
            test_temp_db,
            "config.SQLITE_DB_PATH phải nhận giá trị tuyệt đối từ biến môi trường SQLITE_DB_PATH",
        )
        self.assertEqual(
            config.get_sqlite_db_path(),
            test_temp_db,
        )

        # 2. Khi SQLITE_DB_PATH không được đặt
        os.environ.pop("SQLITE_DB_PATH", None)
        importlib.reload(config)
        expected_default = os.path.abspath(os.path.join(config.DATA_DIR, "khoa_co_khi.db"))
        self.assertEqual(
            config.SQLITE_DB_PATH,
            expected_default,
            "config.SQLITE_DB_PATH phải fallback về khoa_co_khi.db khi biến môi trường không được đặt",
        )

    def test_cli_init_subprocess_respects_sqlite_db_path_env_and_isolates_operational_db(self):
        """Chạy subprocess kiến thức admin init với SQLITE_DB_PATH=<temp>, chứng minh CSDL temp được tạo và CSDL vận hành không bị chạm."""
        temp_dir = tempfile.mkdtemp()
        temp_db = os.path.join(temp_dir, "test_admin_subprocess_isolate.db")
        default_db = os.path.abspath(os.path.join(PROJECT_DIR, "data", "khoa_co_khi.db"))

        self.assertFalse(os.path.exists(temp_db), "CSDL temp không được tồn tại trước khi chạy test")
        default_db_mtime = os.path.getmtime(default_db) if os.path.exists(default_db) else None

        env = os.environ.copy()
        env["SQLITE_DB_PATH"] = temp_db
        env["PYTHONIOENCODING"] = "utf-8"
        site_packages = os.path.join(PROJECT_DIR, "venv", "Lib", "site-packages")
        current_pp = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = f"{PROJECT_DIR};{site_packages};{current_pp}"

        try:
            proc = subprocess.run(
                [sys.executable, "-m", "src.knowledge_admin", "init"],
                cwd=PROJECT_DIR,
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(proc.returncode, 0, f"Lệnh init phải thoát với code 0. Stderr: {proc.stderr}")
            self.assertTrue(os.path.exists(temp_db), "CSDL temp phải được tạo thành công bởi lệnh init")
            self.assertIn("[Init]", proc.stdout)

            # Xác thực dữ liệu đã được tạo trong CSDL temp
            conn = sqlite3.connect(temp_db)
            try:
                cur = conn.cursor()
                domains_count = cur.execute("SELECT count(*) FROM knowledge_domains").fetchone()[0]
                self.assertGreater(domains_count, 0, "CSDL temp phải chứa các miền tri thức đã seed")
                topics_count = cur.execute("SELECT count(*) FROM knowledge_topics").fetchone()[0]
                self.assertGreater(topics_count, 0, "CSDL temp phải chứa các topic đã seed")
                seed_note_count = cur.execute(
                    "SELECT count(*) FROM web_documents WHERE url='seed://automation_vs_mechatronics'"
                ).fetchone()[0]
                self.assertEqual(seed_note_count, 1, "CSDL temp phải chứa seed note so sánh")
            finally:
                conn.close()

            # Xác thực CSDL vận hành không bị sửa đổi / chạm vào
            if default_db_mtime is not None:
                new_default_mtime = os.path.getmtime(default_db)
                self.assertEqual(
                    default_db_mtime,
                    new_default_mtime,
                    "CSDL vận hành khoa_co_khi.db tuyệt đối không được bị sửa đổi hay cập nhật mtime khi chỉ định SQLITE_DB_PATH temp",
                )
        finally:
            if os.path.exists(temp_db):
                try:
                    os.unlink(temp_db)
                except Exception:
                    pass
            try:
                os.rmdir(temp_dir)
            except Exception:
                pass

    def test_cli_smoke_commands_subprocess_isolation(self):
        """Kiểm tra chuỗi lệnh CLI list-topics, list-pending, check-due trên CSDL temp cô lập qua subprocess."""
        temp_dir = tempfile.mkdtemp()
        temp_db = os.path.join(temp_dir, "test_admin_subprocess_smoke.db")
        default_db = os.path.abspath(os.path.join(PROJECT_DIR, "data", "khoa_co_khi.db"))
        default_db_mtime = os.path.getmtime(default_db) if os.path.exists(default_db) else None

        env = os.environ.copy()
        env["SQLITE_DB_PATH"] = temp_db
        env["PYTHONIOENCODING"] = "utf-8"
        site_packages = os.path.join(PROJECT_DIR, "venv", "Lib", "site-packages")
        current_pp = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = f"{PROJECT_DIR};{site_packages};{current_pp}"

        try:
            # 1. Chạy init để tạo database temp
            init_proc = subprocess.run(
                [sys.executable, "-m", "src.knowledge_admin", "init"],
                cwd=PROJECT_DIR,
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(init_proc.returncode, 0)

            # 2. Chạy list-topics
            topics_proc = subprocess.run(
                [sys.executable, "-m", "src.knowledge_admin", "list-topics"],
                cwd=PROJECT_DIR,
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(topics_proc.returncode, 0)
            self.assertIn("co_khi", topics_proc.stdout)
            self.assertIn("co_dien_tu", topics_proc.stdout)
            self.assertIn("che_tao_may", topics_proc.stdout)

            # 3. Chạy list-pending
            pending_proc = subprocess.run(
                [sys.executable, "-m", "src.knowledge_admin", "list-pending"],
                cwd=PROJECT_DIR,
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(pending_proc.returncode, 0)
            self.assertIn("So sánh Tự động hóa và Cơ điện tử", pending_proc.stdout)

            # 4. Chạy check-due
            due_proc = subprocess.run(
                [sys.executable, "-m", "src.knowledge_admin", "check-due"],
                cwd=PROJECT_DIR,
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(due_proc.returncode, 0)

            # 5. Xác thực CSDL vận hành không bị chạm
            if default_db_mtime is not None:
                self.assertEqual(
                    os.path.getmtime(default_db),
                    default_db_mtime,
                    "CSDL vận hành không được bị chạm khi chạy các lệnh CLI trên CSDL temp",
                )
        finally:
            if os.path.exists(temp_db):
                try:
                    os.unlink(temp_db)
                except Exception:
                    pass
            try:
                os.rmdir(temp_dir)
            except Exception:
                pass


if __name__ == "__main__":
    unittest.main()
