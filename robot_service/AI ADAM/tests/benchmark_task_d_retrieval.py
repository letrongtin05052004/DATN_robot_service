"""Benchmark có thể chạy độc lập cho FTS5 và embedding Ollama của Task D."""

from __future__ import annotations

import json
import math
import os
import sqlite3
import sys
import time
import urllib.request


PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_DIR not in sys.path:
    sys.path.insert(0, PROJECT_DIR)

from src import config
from src.retrieval import HybridRetriever


CASES = [
    ("Ngành Cơ điện tử học những gì?", "nganh_dao_tao", "Cơ điện tử"),
    ("Ngành nào phù hợp để học robot và PLC?", "nganh_dao_tao", "Cơ điện tử"),
    ("Phòng nào phù hợp để thực hành CNC?", "phong_ban", "CNC"),
    ("Học Chế tạo máy có thể làm công việc gì?", "nganh_dao_tao", "Chế tạo máy"),
    ("Nơi thực hành cảm biến và cơ cấu chấp hành ở đâu?", "phong_ban", "Cơ Điện Tử"),
]


def _documents(db_path):
    conn = sqlite3.connect(db_path)
    try:
        docs = []
        for row in conn.execute("SELECT id,ten_tieng_viet,chuc_nang,aliases FROM phong_ban"):
            docs.append(("phong_ban", str(row[0]), row[1], " ".join(x or "" for x in row[1:])))
        for row in conn.execute("SELECT id,ten_tieng_viet,mo_ta,co_hoi_viec_lam FROM nganh_dao_tao"):
            docs.append(("nganh_dao_tao", str(row[0]), row[1], " ".join(x or "" for x in row[1:])))
        return docs
    finally:
        conn.close()


def _embed(model, texts):
    payload = json.dumps({"model": model, "input": texts}).encode("utf-8")
    request = urllib.request.Request(
        "http://127.0.0.1:11434/api/embed",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=120) as response:
        return json.loads(response.read().decode("utf-8"))["embeddings"]


def _cosine(left, right):
    dot = sum(a * b for a, b in zip(left, right))
    norm = math.sqrt(sum(a * a for a in left) * sum(b * b for b in right))
    return dot / norm if norm else 0.0


def main():
    started = time.perf_counter()
    retriever = HybridRetriever(config.SQLITE_DB_PATH, vector_store=False)
    fts_hits = 0
    fts_results = []
    print(f"Embedding model configured: {config.EMBEDDING_MODEL}")
    for question, expected_type, expected_title in CASES:
        result = retriever.retrieve(question)
        top3 = result.items[:3]
        hit = any(
            item.source.entity_type == expected_type
            and expected_title.lower() in item.source.title.lower()
            for item in top3
        )
        fts_hits += int(hit)
        fts_results.append(hit)
        print(f"FTS hit={hit}: {question} -> {[item.source.title for item in top3]}")

    docs = _documents(config.SQLITE_DB_PATH)
    vector_hits = 0
    vector_results = []
    try:
        document_vectors = _embed(config.EMBEDDING_MODEL, [doc[3] for doc in docs])
        for question, expected_type, expected_title in CASES:
            query_vector = _embed(config.EMBEDDING_MODEL, [question])[0]
            ranked = sorted(
                zip(docs, document_vectors),
                key=lambda pair: _cosine(query_vector, pair[1]),
                reverse=True,
            )[:3]
            hit = any(doc[0] == expected_type and expected_title.lower() in doc[2].lower() for doc, _ in ranked)
            vector_hits += int(hit)
            vector_results.append(hit)
            print(f"Vector hit={hit}: {question} -> {[doc[2] for doc, _ in ranked]}")
        vector_summary = f"{vector_hits}/{len(CASES)}"
    except Exception as exc:
        vector_summary = f"SKIPPED ({exc})"

    elapsed = time.perf_counter() - started
    hybrid_hits = sum(
        fts_hit or (vector_results[index] if index < len(vector_results) else False)
        for index, fts_hit in enumerate(fts_results)
    )
    print(
        f"SUMMARY FTS_TOP3={fts_hits}/{len(CASES)} VECTOR_TOP3={vector_summary} "
        f"HYBRID_TOP3={hybrid_hits}/{len(CASES)} elapsed={elapsed:.2f}s"
    )
    if vector_summary.startswith("SKIPPED"):
        return 0 if fts_hits == len(CASES) else 2
    return 0 if hybrid_hits == len(CASES) else 1


if __name__ == "__main__":
    raise SystemExit(main())
