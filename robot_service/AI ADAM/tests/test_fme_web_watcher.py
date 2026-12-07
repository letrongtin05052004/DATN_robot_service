"""Unit tests for tools/fme_web_watcher.py (new IUH CMS HTML portal + fallback + error handling)."""

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROBOT_SERVICE_DIR = Path(__file__).resolve().parents[2]
if str(ROBOT_SERVICE_DIR) not in sys.path:
    sys.path.insert(0, str(ROBOT_SERVICE_DIR))

from tools import fme_web_watcher


SAMPLE_HOMEPAGE_HTML = """
<!DOCTYPE html>
<html lang="vi">
<head><base href="https://fme.iuh.edu.vn/" /></head>
<body>
  <div class="news-list">
    <div class="group">
      <a href="vi/thong-bao/thong-bao-thuc-tap-hk2_dot-1-713.html">
        Thông báo: Danh sách sinh viên đi thực tập doanh nghiệp trong HK2_đợt 1
      </a>
      <span>07-12-2026</span>
      <a href="vi/thong-bao/thong-bao-thuc-tap-hk2_dot-1-713.html">Xem thêm</a>
    </div>
    <div class="group">
      <a href="vi/thong-bao/thong-bao-bao-ve-kltn-712.html">
        Thông báo: Lịch nộp và Bảo vệ Khóa luận tốt nghiệp học kỳ 1
      </a>
      <span>05 tháng 12 năm 2026</span>
    </div>
    <article class="group">
      <a href="vi/tin-tuc-doan-hoi/trao-giai-medm-lan-4-709.html">
        Khoa Công nghệ Cơ khí tổ chức Lễ Tổng kết và Trao giải MEDM lần 4
      </a>
      <span>30/11/2026</span>
    </article>
    <div class="group">
      <a href="vi/tin-tuc-su-kien-khoa/le-be-giang-2023-507.html">
        Lễ Bế giảng và trao bằng tốt nghiệp IUH 2023
      </a>
      <span>03/12/2023</span>
    </div>
  </div>
</body>
</html>
"""

SAMPLE_ARTICLE_HTML = """
<!DOCTYPE html>
<html lang="vi">
<body>
  <article class="bg-white">
    <h1>Thông báo: Danh sách sinh viên đi thực tập</h1>
    <div class="article-content">
      <p>Khoa Công nghệ Cơ khí đã lập danh sách sinh viên đi thực tập doanh nghiệp.</p>
      <p>Thời gian nộp báo cáo: trước ngày 20/12/2026.</p>
    </div>
  </article>
</body>
</html>
"""


def test_parse_html_posts_sorts_by_date_desc_and_deduplicates():
    posts = fme_web_watcher.parse_html_posts(SAMPLE_HOMEPAGE_HTML, base_url="https://fme.iuh.edu.vn/")
    assert [p["id"] for p in posts] == ["713", "712", "709", "507"]
    assert posts[0]["date"] == "2026-12-07"
    assert posts[1]["date"] == "2026-12-05"
    assert posts[2]["date"] == "2026-11-30"
    assert posts[3]["date"] == "2023-12-03"
    assert posts[0]["link"] == "https://fme.iuh.edu.vn/vi/thong-bao/thong-bao-thuc-tap-hk2_dot-1-713.html"
    assert "Danh sách sinh viên đi thực tập" in posts[0]["title"]["rendered"]


def test_scrape_article_full_extracts_article_content_and_retries_underscore_404(monkeypatch):
    requested_urls = []

    def fake_get(url, headers=None, verify=False, timeout=12):
        requested_urls.append(url)
        if "_" in url:
            return SimpleNamespace(status_code=404, text="<html>Not found</html>")
        return SimpleNamespace(status_code=200, text=SAMPLE_ARTICLE_HTML)

    monkeypatch.setattr(fme_web_watcher.requests, "get", fake_get)

    content = fme_web_watcher.scrape_article_full(
        "https://fme.iuh.edu.vn/vi/thong-bao/thong-bao-thuc-tap-hk2_dot-1-713.html"
    )
    assert len(requested_urls) == 2
    assert requested_urls[1].endswith("thong-bao-thuc-tap-hk2-dot-1-713.html")
    assert "danh sách sinh viên đi thực tập doanh nghiệp" in content
    assert "Hạn nộp báo cáo" in content


def test_fetch_latest_posts_raises_when_all_sources_fail(monkeypatch):
    def fake_get(url, headers=None, verify=False, timeout=12):
        return SimpleNamespace(status_code=404, text="<html>404</html>")

    monkeypatch.setattr(fme_web_watcher.requests, "get", fake_get)

    with pytest.raises(RuntimeError):
        fme_web_watcher.fetch_latest_posts(limit=5)


def test_build_vector_db_releases_cached_chroma_client_before_rebuild(tmp_path, monkeypatch):
    """Reproduces ChromaDB (code: 1032) readonly database when rebuilding in the same process."""
    import sqlite3
    from langchain_core.documents import Document
    from langchain_core.embeddings import Embeddings
    from src import config, db_manager

    class DummyEmbeddings(Embeddings):
        def embed_documents(self, texts):
            return [[0.1, 0.2, 0.3, 0.4] for _ in texts]

        def embed_query(self, text):
            return [0.1, 0.2, 0.3, 0.4]

    db_path = tmp_path / "test.db"
    conn = sqlite3.connect(str(db_path))
    conn.close()
    chroma_dir = tmp_path / "chroma_db"

    monkeypatch.setattr(config, "VECTOR_DB_DIR", str(chroma_dir))
    monkeypatch.setattr(
        db_manager,
        "build_approved_vector_documents",
        lambda _conn: [Document(page_content="Thông báo 1", metadata={"source": "test"})],
    )

    emb = DummyEmbeddings()
    # Build once (caches SharedSystemClient in process)
    vs1 = db_manager.build_vector_db(str(db_path), emb)
    assert vs1 is not None

    # Rebuild in the SAME process (previously threw code 1032 readonly database)
    vs2 = db_manager.build_vector_db(str(db_path), emb)
    vs2.add_documents([Document(page_content="Thông báo 2", metadata={"source": "test"})], ids=["doc_2"])
    assert (chroma_dir / "chroma.sqlite3").exists()


def test_stt_phonetic_repair_generalizes_beyond_hardcoded_regexes(tmp_path):
    import sqlite3
    from src.stt_phonetic_repair import get_stt_repair_lexicon, phonetic_repair_domain_phrases
    from src.voice_listener import repair_stt_semantic

    # 1. Real misheard utterances from live logs (repaired without hardcoded regexes)
    r1 = repair_stt_semantic("Cho mình hỏi lịch bảo vệ pháp luật tốt nghiệp của khoa cơ khí")
    assert r1["normalized_query"] == "Cho mình hỏi lịch bảo vệ khóa luận tốt nghiệp của khoa cơ khí"
    assert "phonetic_domain_repair" in r1["normalization_reason"]

    r2 = repair_stt_semantic(
        "tôi hỏi là luật bảo vệ pháp luật tốt nghiệp trên website không có phí diễn ra khi nào"
    )
    assert (
        r2["normalized_query"]
        == "tôi hỏi là lịch bảo vệ khóa luận tốt nghiệp trên website khoa cơ khí diễn ra khi nào"
    )

    r3 = repair_stt_semantic("Khi khi nào bắt đầu nộp quỹ thuyết minh báo lỗi tốt nghiệp")
    assert r3["normalized_query"] == "Khi khi nào bắt đầu nộp quyển thuyết minh khóa luận tốt nghiệp"

    r4 = repair_stt_semantic("hẹn nộp báo cáo cuối kì khối lượng tốt nghiệp là khi nào")
    assert "hạn nộp" in r4["normalized_query"]
    assert "báo cáo cuối kỳ" in r4["normalized_query"]
    assert "khóa luận tốt nghiệp" in r4["normalized_query"]

    # 2. Unseen misheard utterances (generalization proof)
    r5 = repair_stt_semantic("danh sách sinh viên đi thật tập danh nghiệp học kỳ 2")
    assert r5["normalized_query"] == "danh sách sinh viên đi thực tập doanh nghiệp học kỳ 2"

    r6 = repair_stt_semantic("khi nào tổ chức lễ chao bằng tốt nghiệp tháng 11")
    assert r6["normalized_query"] == "khi nào tổ chức lễ trao bằng tốt nghiệp tháng 11"

    # 3. Negative controls: valid phrases & unrelated questions MUST NOT be corrupted
    neg1 = repair_stt_semantic("cho mình hỏi lịch bảo vệ đồ án tốt nghiệp")
    assert neg1["normalized_query"] == "cho mình hỏi lịch bảo vệ đồ án tốt nghiệp"

    neg2 = repair_stt_semantic("tôi muốn hỏi về luật giao thông")
    assert neg2["normalized_query"] == "tôi muốn hỏi về luật giao thông"

    neg3 = repair_stt_semantic("học phí một học kỳ là bao nhiêu")
    assert neg3["normalized_query"] == "học phí một học kỳ là bao nhiêu"

    # 4. Dynamic lexicon auto-learns new phrases from crawled web_documents titles
    db_file = tmp_path / "dynamic_test.db"
    conn = sqlite3.connect(str(db_file))
    conn.execute("CREATE TABLE web_documents (id INTEGER PRIMARY KEY, title TEXT)")
    conn.execute(
        "INSERT INTO web_documents (title) VALUES (?)",
        ("Thông báo: Cuộc thi vẽ kỹ thuật",),
    )
    conn.commit()
    conn.close()

    dyn_lex = get_stt_repair_lexicon(db_path=str(db_file))
    repaired, hits = phonetic_repair_domain_phrases(
        "khi nào diễn ra cuộc thi vẽ kĩ thuột vậy?", phrases=dyn_lex
    )
    assert repaired == "khi nào diễn ra cuộc thi vẽ kỹ thuật vậy?"
    assert hits


def test_clean_html_smart_strips_view_count_and_preserves_table_rows():
    html_v1 = """
    <div class="article-content">
      <p>3. LỊCH BẢO VỆ:</p>
      <table>
        <tr><th>NGÀY</th><th>SÁNG</th><th>CHIỀU</th></tr>
        <tr>
          <td>Ngày 26/12/2026</td>
          <td>Từ 07:30 đến 11:30 ngành Công nghệ Kỹ thuật Cơ khí</td>
          <td>Từ 13:30 đến 17:00 ngành Công nghệ Kỹ thuật Cơ điện tử</td>
        </tr>
      </table>
      <p>Chia sẻ:</p>
      <a href="https://www.facebook.com/sharer/sharer.php?u=x">FB</a>
      <div>587 lượt xem</div>
    </div>
    """
    html_v2 = html_v1.replace("587 lượt xem", "588 lượt xem")
    c1 = fme_web_watcher.clean_html_smart(html_v1)
    c2 = fme_web_watcher.clean_html_smart(html_v2)

    assert c1 == c2, "Thay đổi lượt xem không được làm thay đổi nội dung chuẩn hóa!"
    assert "lượt xem" not in c1.lower()
    assert "chia sẻ" not in c1.lower()
    assert "facebook.com/sharer" not in c1.lower()
    # Ngày và ngành Cơ điện tử phải nằm trên cùng 1 dòng bảng để LLM 3B đọc chính xác
    table_lines = [ln for ln in c1.splitlines() if "26/12/2026" in ln]
    assert len(table_lines) == 1
    assert "Cơ điện tử" in table_lines[0]
    assert "CHIỀU:" in table_lines[0]


def test_retrieval_ranks_kltn_defense_first_for_mechatronics_queries():
    from src.retrieval import HybridRetriever

    r = HybridRetriever()
    for q in (
        "ngành cơ điện tử bảo vệ khóa luận ngày nào",
        "Theo thông tin website khoa cơ khí thì ngành Công nghệ kỹ thuật cơ điện tử bảo vệ khóa luận tốt nghiệp vào ngày nào",
    ):
        res = r.retrieve(q)
        assert res.accepted, f"Query should be accepted: {q} ({res.reason})"
        assert res.items, f"No items returned for: {q}"
        top_title = (res.items[0].source.title or "").lower()
        assert "bảo vệ khóa luận tốt nghiệp" in top_title, f"Rank #1 wrong for {q!r}: {top_title!r}"
        assert "26/12/2026" in res.items[0].content


def test_p1_stop_words_and_internal_source_precision():
    from src.retrieval import _query_terms, requires_verified_internal_source

    # P1 #1: 'thi' và 'trang' không được nằm trong _STOP_WORDS
    assert "thi" in _query_terms("phòng thí nghiệm X ở đâu")
    assert "thi" in _query_terms("lịch thi cuối kỳ")
    assert "trang" in _query_terms("trang thiết bị phòng CNC")

    # P1 #2: Câu tư vấn chung không bị khóa nguồn nội bộ; câu hỏi lịch/KLTN cụ thể phải trả True
    assert requires_verified_internal_source("kỹ sư cơ điện tử tốt nghiệp ra làm gì") is False
    assert requires_verified_internal_source("thực tập ở doanh nghiệp có lợi gì") is False
    assert requires_verified_internal_source("ngành cơ điện tử bảo vệ khóa luận ngày nào") is True
    assert requires_verified_internal_source("lịch nộp đơn đăng ký thực tập doanh nghiệp khi nào") is True


def test_sync_new_posts_is_idempotent_across_view_count_changes(tmp_path, monkeypatch):
    import shutil
    import sqlite3
    from src import config

    db_path = tmp_path / "sync_test.db"
    shutil.copy2(config.SQLITE_DB_PATH, db_path)
    manifest_path = tmp_path / "manifest.json"
    monkeypatch.setattr(config, "SQLITE_DB_PATH", str(db_path))
    monkeypatch.setattr(fme_web_watcher, "SQLITE_DB_PATH", db_path)
    monkeypatch.setattr(fme_web_watcher, "MANIFEST_PATH", manifest_path)
    monkeypatch.setattr(fme_web_watcher, "get_vector_store", lambda force_rebuild=False: None)

    test_url = "https://fme.iuh.edu.vn/vi/thong-bao/kltn-idempotent-test-999.html"
    sample_post = {
        "id": "999",
        "link": test_url,
        "title": {"rendered": "Thông báo: Lịch nộp và Bảo vệ Khóa luận tốt nghiệp (Test)"},
        "date": "2026-12-05",
        "modified": "2026-12-05",
        "content": {"rendered": ""},
    }
    monkeypatch.setattr(fme_web_watcher, "fetch_latest_posts", lambda limit=10: [sample_post])

    view_counter = {"n": 587}

    def fake_get(url, headers=None, verify=False, timeout=12):
        html = (
            '<div class="article-content">'
            "<p>Ngày 26/12/2026 tổ chức bảo vệ khóa luận tốt nghiệp ngành Cơ điện tử.</p>"
            f"<div>{view_counter['n']} lượt xem</div>"
            "</div>"
        )
        return SimpleNamespace(status_code=200, text=html)

    monkeypatch.setattr(fme_web_watcher.requests, "get", fake_get)

    # Lần 1: tạo 1 bài mới
    updated_1 = fme_web_watcher.sync_new_posts(limit=5)
    assert len(updated_1) == 1

    # Lần 2: lượt xem tăng từ 587 -> 588, phải tạo ĐÚNG 0 version mới
    view_counter["n"] = 588
    updated_2 = fme_web_watcher.sync_new_posts(limit=5)
    assert updated_2 == []

    conn = sqlite3.connect(str(db_path))
    ver_count = conn.execute(
        "SELECT COUNT(*) FROM source_versions sv JOIN web_documents wd ON sv.document_id = wd.id WHERE wd.url = ?",
        (test_url,),
    ).fetchone()[0]
    conn.close()
    assert ver_count == 1
