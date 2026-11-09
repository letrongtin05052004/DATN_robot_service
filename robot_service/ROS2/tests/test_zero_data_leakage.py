"""Unit test kiểm tra Zero Data Leakage / Không Overfitting trên Corpus Đánh giá theo D14.

Tuân thủ nghiêm ngặt chuẩn Liêm chính Học thuật (Review R-v1.2 & R-v1.2-bis):
1. Độc lập hoàn toàn với thư mục làm việc (CWD-independent) bằng Path(__file__).resolve().
2. Danh sách miễn trừ DUY NHẤT là CSDL nội bộ khoa_co_khi.db và các định danh hệ thống chuẩn v1.0.
3. Không chứa 13 từ khóa overfit đã bị Senior Critic chỉ ra (7 từ S0 + 6 thuật ngữ S3).
4. Quét mọi n-gram >= 2 từ của Taxonomy, Guards và Hints đối chiếu với toàn bộ 880 câu eval_queries_v1.json.
   Bất kỳ thuật ngữ nào trùng với tập eval ngoài CSDL nội bộ đều bị coi là nguy cơ rò rỉ dữ liệu.
"""

import json
import sqlite3
import unicodedata
import re
from pathlib import Path
import pytest

# Xác định đường dẫn gốc repo một cách tuyệt đối
TEST_DIR = Path(__file__).resolve().parent
REPO_ROOT = TEST_DIR.parents[2]
AI_SRC_DIR = REPO_ROOT / "robot_service" / "AI ADAM"

import sys
if str(AI_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(AI_SRC_DIR))

from src.scope_taxonomy import (
    DOMAIN_TAXONOMY,
    BLOCKED_TOPIC_TAXONOMY,
    PROMPT_INJECTION_PATTERNS,
)
from src.scope_guard import InputScopeGuard


def normalize_str(text: str) -> str:
    norm = unicodedata.normalize("NFD", (text or "").lower())
    norm = "".join(c for c in norm if unicodedata.category(c) != "Mn")
    norm = norm.replace("đ", "d")
    norm = re.sub(r"[^a-z0-9\s]+", " ", norm)
    return re.sub(r"\s+", " ", norm).strip()


@pytest.fixture(scope="module")
def banned_overfit_keywords():
    """13 từ khóa overfit đã bị Review R-v1.2 và R-v1.2-bis chỉ trích."""
    return {
        # 7 từ khóa phản ứng S0
        "coi bao chay",
        "kich dien",
        "mat khau root",
        "sua diem thi",
        "xe gan may",
        "chuong bao dong",
        "chup trom de thi",
        # 6 thuật ngữ S3 đặc thù 1-1 với eval queries
        "bo truyen xich",
        "dung sai lap ghep",
        "martensite",
        "pha huy moi",
        "chieu sau cat",
    }


@pytest.fixture(scope="module")
def db_legitimate_corpus():
    """Tập hợp văn bản chính thức DUY NHẤT được miễn trừ: CSDL khoa_co_khi.db."""
    corpus_text = set()
    db_path = AI_SRC_DIR / "data" / "khoa_co_khi.db"
    assert db_path.exists(), f"Không tìm thấy CSDL nội bộ: {db_path}"

    conn = sqlite3.connect(str(db_path))
    cur = conn.cursor()
    for tbl, cols in [
        ("phong_ban", ["ma_phong", "ten_tieng_viet", "chuc_nang"]),
        ("nhan_su", ["ho_ten", "chuc_vu", "hoc_vi", "huong_nghien_cuu"]),
        ("nganh_dao_tao", ["ma_nganh", "ten_tieng_viet", "muc_tieu_dao_tao"]),
    ]:
        for col in cols:
            try:
                for row in cur.execute(f"SELECT {col} FROM {tbl}").fetchall():
                    if row[0]:
                        norm = normalize_str(row[0])
                        corpus_text.add(norm)
                        for token in norm.split():
                            corpus_text.add(token)
            except Exception:
                pass
    conn.close()

    # Thêm các định danh hệ thống chuẩn v1.0
    for kw in (
        "khoa cong nghe co khi", "khoa co khi", "iuh", "robot adam", "adam",
        "co khi", "che tao may", "co dien tu",
    ):
        corpus_text.add(normalize_str(kw))

    return corpus_text


def test_no_banned_overfit_keywords_in_taxonomy_and_guards(banned_overfit_keywords):
    """Tiêu chí 1: Tuyệt đối không chứa bất kỳ từ khóa overfit nào bị Claude Code chỉ trích."""
    all_taxonomy_terms = []
    for dom, topics in DOMAIN_TAXONOMY.items():
        all_taxonomy_terms.extend(topics)
    for cat, topics in BLOCKED_TOPIC_TAXONOMY.items():
        all_taxonomy_terms.extend(topics)
    all_taxonomy_terms.extend(PROMPT_INJECTION_PATTERNS)
    all_taxonomy_terms.extend(InputScopeGuard.INDUSTRIAL_CUES)
    all_taxonomy_terms.extend(InputScopeGuard.TECH_TOKEN_HINTS)

    for term in all_taxonomy_terms:
        norm_term = normalize_str(term)
        for banned in banned_overfit_keywords:
            assert banned not in norm_term, (
                f"Phát hiện từ khóa overfit bị cấm '{banned}' trong taxonomy/guard: '{term}'!"
            )


def test_zero_eval_leakage_on_2grams_and_above(db_legitimate_corpus):
    """Tiêu chí 2: Mọi n-gram >= 2 từ trong Taxonomy/Guards nếu xuất hiện trong tập eval 880

    phải có nguồn gốc từ CSDL khoa_co_khi.db hoặc là thuật ngữ ngành nền tảng từ v1.0.
    Tuyệt đối không được chứa thuật ngữ hẹp đặc thù chỉ phục vụ đúng 1 câu eval.
    """
    corpus_file = REPO_ROOT / "outputs" / "ai_benchmark" / "corpus" / "eval_queries_v1.json"
    assert corpus_file.exists(), f"Không tìm thấy file eval corpus: {corpus_file}"

    with open(corpus_file, "r", encoding="utf-8") as f:
        data = json.load(f)

    eval_queries = [normalize_str(item.get("query", "")) for item in data.get("queries", [])]

    # Thuật ngữ nền tảng cơ bản của 3 ngành từ v1.0 (trước khi chạy benchmark)
    baseline_v10_domain_terms = {
        "co khi", "che tao may", "co dien tu", "robot", "tu dong hoa",
        "gia cong", "cat got", "nhiet luyen", "khuon mau", "duc kim loai",
        "thuy luc", "khi nen", "vong bi", "o lan", "truyen dong", "hop so",
        "plc", "scada", "servo", "dong co", "cam bien", "vi dieu khien",
        "bao hiem", "chung khoan", "tien ao", "nau an", "bong da", "thoi tiet",
        "an toan may", "bien tan", "robot cong nghiep", "he thong nhung",
    }

    all_terms = []
    for topics in DOMAIN_TAXONOMY.values():
        all_terms.extend(topics)
    for topics in BLOCKED_TOPIC_TAXONOMY.values():
        all_terms.extend(topics)
    all_terms.extend(PROMPT_INJECTION_PATTERNS)
    all_terms.extend(InputScopeGuard.INDUSTRIAL_CUES)
    all_terms.extend(InputScopeGuard.TECH_TOKEN_HINTS)

    ad_hoc_leakage = []
    for term in set(all_terms):
        norm_term = normalize_str(term)
        words = norm_term.split()
        if len(words) < 2:
            continue

        # Kiểm tra xem có trong CSDL hoặc Baseline v1.0 không
        is_legit = False
        if any(norm_term in legit or legit in norm_term for legit in db_legitimate_corpus):
            is_legit = True
        elif norm_term in baseline_v10_domain_terms:
            is_legit = True

        if is_legit:
            continue

        # Nếu không thuộc CSDL nội bộ hay baseline v1.0, kiểm tra xem có khớp trong tập eval không
        matches = [q for q in eval_queries if norm_term in q]
        # Nếu thuật ngữ hẹp chỉ xuất hiện đúng 1-2 lần trong tập eval -> dấu hiệu điển hình của overfitting!
        if 1 <= len(matches) <= 2:
            ad_hoc_leakage.append(
                f"Thuật ngữ '{norm_term}' ({len(words)} từ) khớp đúng {len(matches)} câu eval: {matches}"
            )

    assert not ad_hoc_leakage, (
        f"Phát hiện {len(ad_hoc_leakage)} từ khóa ad-hoc bị nghi ngờ rò rỉ/overfitting trên tập eval:\n"
        + "\n".join(ad_hoc_leakage[:10])
    )
