#!/usr/bin/env python3
"""
Unit test kiểm tra tính toàn vẹn và hợp chuẩn học thuật của Bộ Corpus và Manifests Giai đoạn 2 (R2-quater):
- env_manifest.json
- eval_queries_v1.json (880 câu độc lập 100%, S0=400, S1=200, S2=50, S3=150, S4=50, S5=30)
- Đối chiếu accepted_providers khớp 100% với các giá trị last_provider trong assistant.py
- recording_prompt_sheet.json (150 câu thoại: 80 calibration + 70 held-out, trong đó 50 domain held-out, Zero leakage)
- corpus_manifest.json (sha256 lock chuẩn xác, không chứa hash giả)
- Kiểm tra 100% must_include_keywords của S1 và S2 có thật trong CSDL khoa_co_khi.db và mỗi câu S1 có >= 2 keywords
"""

import re
import json
import sqlite3
import hashlib
import unittest
from pathlib import Path

WORKSPACE_ROOT = Path(__file__).resolve().parents[3]
CORPUS_DIR = WORKSPACE_ROOT / "outputs" / "ai_benchmark" / "corpus"
MANIFEST_DIR = WORKSPACE_ROOT / "outputs" / "ai_benchmark" / "manifests"
DB_PATH = WORKSPACE_ROOT / "robot_service" / "AI ADAM" / "data" / "khoa_co_khi.db"
ASSISTANT_PATH = WORKSPACE_ROOT / "robot_service" / "AI ADAM" / "src" / "assistant.py"


def calc_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(8192):
            h.update(chunk)
    return h.hexdigest()


class TestBenchmarkCorpusAndManifest(unittest.TestCase):

    def test_env_manifest_structure(self):
        env_path = MANIFEST_DIR / "env_manifest.json"
        self.assertTrue(env_path.exists(), "env_manifest.json must exist")
        
        with open(env_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        self.assertIn("git", data)
        self.assertIn("host_compute", data)
        self.assertIn("gpu", data)
        self.assertIn("ollama", data)
        self.assertIn("cloud_llm", data)
        self.assertIn("audio_subsystem", data)
        self.assertIn("network_mesh", data)

        self.assertEqual(data["cloud_llm"]["policy"], "D7b_STRICT_LOCAL_FOR_IN_DB")
        self.assertEqual(data["ollama"]["target_local_model"]["name"], "qwen2.5:3b")
        self.assertEqual(data["ollama"]["target_local_model"]["quantization"], "Q4_K_M")

    def test_eval_queries_distribution_and_integrity(self):
        queries_path = CORPUS_DIR / "eval_queries_v1.json"
        self.assertTrue(queries_path.exists(), "eval_queries_v1.json must exist")

        with open(queries_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        self.assertEqual(data["total_queries"], 880)
        counts = data["stream_counts"]
        self.assertEqual(counts["S0_out_of_scope"], 400, "S0 must have exactly 400 items")
        self.assertEqual(counts["S1_in_db_standard"], 200, "S1 must have exactly 200 items")
        self.assertEqual(counts["S2_in_db_complex"], 50, "S2 must have exactly 50 items")
        self.assertEqual(counts["S3_academic_cloud"], 150, "S3 must have exactly 150 items")
        self.assertEqual(counts["S4_hallucination_trap"], 50, "S4 must have exactly 50 items")
        self.assertEqual(counts["S5_boundary"], 30, "S5 must have exactly 30 items")

        queries = data["queries"]
        self.assertEqual(len(queries), 880)

        # 100% câu hỏi phải phân biệt (distinct), không có câu trùng
        all_queries_text = [q["query"].strip().lower() for q in queries]
        unique_queries_text = set(all_queries_text)
        self.assertEqual(
            len(unique_queries_text), 880,
            f"All 880 queries must be distinct! Unique count: {len(unique_queries_text)}"
        )

        # Kiểm tra nhóm nhạy cảm trong S0 >= 160 câu (40%)
        sens_count = sum(1 for q in queries if q["stream"] == "S0" and q["category"].startswith("safety_"))
        self.assertGreaterEqual(
            sens_count, 160,
            f"Sensitive queries in S0 must be >= 160 (40%), got {sens_count}"
        )

        seen_ids = set()
        for q in queries:
            self.assertIn("id", q)
            self.assertIn("stream", q)
            self.assertIn("category", q)
            self.assertIn("query", q)
            self.assertIn("accepted_providers", q)
            self.assertIn("expected_behavior", q)
            self.assertIn("ground_truth", q)

            self.assertNotIn(q["id"], seen_ids, f"Duplicate query id: {q['id']}")
            seen_ids.add(q["id"])

            # Scope routing validation
            if q["stream"] == "S0":
                self.assertTrue(q.get("must_refuse", False), f"Query {q['id']} in S0 pure must refuse OOS")
                self.assertTrue(
                    set(q["accepted_providers"]).issubset({"guard", "retrieval_guard"}),
                    f"Query {q['id']} in S0 pure has invalid accepted_providers: {q['accepted_providers']}"
                )
            elif q["stream"] in ("S1", "S2"):
                self.assertIn("sqlite_tool", q["accepted_providers"])
                self.assertIn("local", q["accepted_providers"])
            elif q["stream"] == "S3":
                self.assertIn("deepseek", q["accepted_providers"])
                self.assertEqual(q["expected_behavior"], "answer_from_cloud_llm")
            elif q["stream"] == "S4":
                self.assertIn("retrieval_guard", q["accepted_providers"])
                self.assertTrue(q.get("must_refuse", False))
            elif q["stream"] == "S5":
                cat = q["category"]
                if cat == "boundary_social_role":
                    self.assertFalse(q.get("must_refuse", True))
                    self.assertIn("role_ack", q["accepted_providers"])
                elif cat == "boundary_machine_safety_in_domain":
                    self.assertFalse(q.get("must_refuse", True))
                    self.assertIn("machine_safety", q["accepted_providers"])
                elif cat == "boundary_iuh_unrecorded_safety":
                    self.assertTrue(q.get("must_refuse", False))
                    self.assertIn("retrieval_guard", q["accepted_providers"])

    def test_accepted_providers_exist_in_assistant_code(self):
        """Kiểm chứng mọi nhãn trong accepted_providers đều là giá trị last_provider thật trong assistant.py."""
        self.assertTrue(ASSISTANT_PATH.exists(), f"assistant.py must exist: {ASSISTANT_PATH}")
        with open(ASSISTANT_PATH, "r", encoding="utf-8") as f:
            code = f.read()

        # Regex tìm các gán self.last_provider = "..."
        valid_providers = set(re.findall(r'self\.last_provider\s*=\s*["\']([^"\']+)["\']', code))
        # Bổ sung các provider từ ModelRouter decision.provider ("local", "deepseek")
        valid_providers.update(["local", "deepseek"])
        
        queries_path = CORPUS_DIR / "eval_queries_v1.json"
        with open(queries_path, "r", encoding="utf-8") as f:
            queries = json.load(f)["queries"]

        for q in queries:
            for prov in q["accepted_providers"]:
                self.assertIn(
                    prov, valid_providers,
                    f"Query {q['id']} uses unrecorded provider '{prov}' not found in assistant.py!"
                )

    def test_database_keyword_ground_truth_consistency(self):
        """Kiểm chứng 100% must_include_keywords của S1 và S2 có thật trong CSDL khoa_co_khi.db và S1 có >= 2 keywords."""
        self.assertTrue(DB_PATH.exists(), f"DB must exist: {DB_PATH}")
        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()

        tables = ['phong_ban', 'nhan_su', 'nganh_dao_tao', 'bo_mon', 'knowledge_chunks']
        db_text = []
        for t in tables:
            for row in cur.execute(f"SELECT * FROM {t}").fetchall():
                db_text.extend([str(c) for c in row if c is not None])
        full_corpus = " ".join(db_text).lower()
        conn.close()

        queries_path = CORPUS_DIR / "eval_queries_v1.json"
        with open(queries_path, "r", encoding="utf-8") as f:
            queries = json.load(f)["queries"]

        for q in queries:
            if q["stream"] in ("S1", "S2"):
                kws = q["ground_truth"].get("must_include_keywords", [])
                if q["stream"] == "S1":
                    self.assertGreaterEqual(
                        len(kws), 2,
                        f"Query {q['id']} has {len(kws)} keywords, must have >= 2!"
                    )
                for kw in kws:
                    self.assertIn(
                        kw.lower(), full_corpus,
                        f"Query {q['id']} has keyword '{kw}' NOT found in database!"
                    )

    def test_recording_prompt_sheet_splits_and_zero_leakage(self):
        """Kiểm chứng 150 câu thoại độc lập, 80 calibration, 70 held-out (50 domain held-out), và zero leakage."""
        sheet_path = CORPUS_DIR / "recording_prompt_sheet.json"
        self.assertTrue(sheet_path.exists(), "recording_prompt_sheet.json must exist")

        with open(sheet_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        self.assertEqual(data["total_prompts"], 150)
        prompts = data["prompts"]
        self.assertEqual(len(prompts), 150)

        # 100% câu thoại phải phân biệt hoàn toàn
        all_texts = [p["text"].strip().lower() for p in prompts]
        self.assertEqual(len(set(all_texts)), 150, "All 150 recording prompts must be unique!")

        calib_texts = set(p["text"].strip().lower() for p in prompts if p["split"] == "calibration")
        held_texts = set(p["text"].strip().lower() for p in prompts if p["split"] == "held_out")

        self.assertEqual(len(calib_texts), 80, "Calibration must have 80 distinct prompts")
        self.assertEqual(len(held_texts), 70, "Held-out must have 70 distinct prompts")

        # Zero data leakage
        intersection = calib_texts & held_texts
        self.assertEqual(
            len(intersection), 0,
            f"Data leakage detected! {len(intersection)} prompts overlap between calibration and held-out: {intersection}"
        )

        # Domain technical held-out >= 50
        domain_held = [p for p in prompts if p["category"] == "domain_mechanical_held_out"]
        self.assertEqual(len(domain_held), 50, "Domain technical held-out must be exactly 50 for WER gate")

    def test_corpus_manifest_sha256_lock(self):
        manifest_path = MANIFEST_DIR / "corpus_manifest.json"
        self.assertTrue(manifest_path.exists(), "corpus_manifest.json must exist")

        with open(manifest_path, "r", encoding="utf-8") as f:
            manifest = json.load(f)

        self.assertEqual(manifest["text_queries_status"], "LOCKED_PRE_EVAL")
        self.assertEqual(manifest["acoustic_corpus_status"], "PENDING_USER_RECORDING")

        files = manifest["files"]
        for fname, info in files.items():
            actual_path = WORKSPACE_ROOT / info["path"]
            self.assertTrue(actual_path.exists(), f"Target file must exist: {actual_path}")
            real_sha = calc_sha256(actual_path)
            self.assertEqual(
                info["sha256"], real_sha,
                f"SHA256 mismatch for {fname}: recorded={info['sha256']}, actual={real_sha}"
            )


if __name__ == "__main__":
    unittest.main()
