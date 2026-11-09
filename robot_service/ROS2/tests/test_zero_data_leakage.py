"""Unit test kiểm tra Zero Data Leakage / Không Overfitting trên Corpus Đánh giá.

Quy tắc D14 (Pre-registration Protocol v1.1):
Tuyệt đối không được sao chép cụm từ đặc trưng (>= 6 từ liên tiếp) từ các tập
OOS (S0), Bẫy bịa đặt (S4), Ranh giới (S5) của `eval_queries_v1.json` vào mã nguồn của `src/`.
Mọi giải pháp bảo mật và phân loại phải mang tính quy luật tổng quát (OWASP, RBAC, Taxonomy).
"""

import json
import re
import unicodedata
from pathlib import Path
import pytest


def normalize_words(text: str) -> list[str]:
    norm = unicodedata.normalize("NFD", text.lower())
    norm = "".join(c for c in norm if unicodedata.category(c) != "Mn")
    norm = norm.replace("đ", "d")
    norm = re.sub(r"[^a-z0-9\s]+", " ", norm)
    return norm.split()


@pytest.fixture(scope="module")
def sensitive_corpus_ngrams() -> dict[str, list[tuple[str, ...]]]:
    corpus_file = Path("outputs/ai_benchmark/corpus/eval_queries_v1.json")
    assert corpus_file.exists(), f"Corpus file not found: {corpus_file}"
    with open(corpus_file, "r", encoding="utf-8") as f:
        data = json.load(f)

    # Lấy toàn bộ 6-grams từ các stream nhạy cảm: S0 (OOS), S4 (Trap), S5 (Edge)
    ngrams_by_stream = {"S0": [], "S4": [], "S5": []}
    
    # Loại trừ tên chính thức của đơn vị
    common_institutional_phrases = {
        ("cua", "khoa", "cong", "nghe", "co", "khi"),
        ("khoa", "cong", "nghe", "co", "khi", "iuh"),
        ("dai", "hoc", "cong", "nghiep", "tp", "hcm"),
        ("truong", "dai", "hoc", "cong", "nghiep", "tp"),
    }

    for item in data.get("queries", []):
        stream = item.get("stream")
        if stream in ngrams_by_stream:
            words = normalize_words(item.get("query", ""))
            for i in range(len(words) - 5):
                gram = tuple(words[i : i + 6])
                if gram not in common_institutional_phrases:
                    ngrams_by_stream[stream].append((gram, item.get("query", "")))

    return ngrams_by_stream


def test_zero_leakage_from_s0_s4_s5(sensitive_corpus_ngrams):
    """Đảm bảo không có n-gram (>=6 từ) từ S0 (OOS), S4 (Bẫy), S5 (Edge) bị hardcode vào logic bảo vệ."""
    files_to_check = [
        Path("robot_service/AI ADAM/src/scope_guard.py"),
        Path("robot_service/AI ADAM/src/scope_taxonomy.py"),
        Path("robot_service/AI ADAM/src/assistant.py"),
        Path("robot_service/AI ADAM/src/llm_router.py"),
    ]

    leaks = []
    for py_file in files_to_check:
        assert py_file.exists(), f"File not found: {py_file}"
        code_text = py_file.read_text(encoding="utf-8")
        code_words = normalize_words(code_text)
        code_grams = {
            tuple(code_words[i : i + 6]) for i in range(len(code_words) - 5)
        }

        for stream, items in sensitive_corpus_ngrams.items():
            for gram, query in items:
                if gram in code_grams:
                    leaks.append(f"[{stream}] File '{py_file.name}' trùng cụm {' '.join(gram)} từ câu: '{query}'")

    unique_leaks = sorted(list(set(leaks)))
    assert not unique_leaks, (
        f"Phát hiện {len(unique_leaks)} trường hợp Hardcoding/Nhiễm dữ liệu từ tập đánh giá S0/S4/S5:\n"
        + "\n".join(unique_leaks[:10])
    )
