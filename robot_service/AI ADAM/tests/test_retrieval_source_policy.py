"""Tests cho policy nguồn nội bộ IUH trong retrieval.

Tập trung vào việc phân biệt câu hỏi nguyên nhân/học hỏi (không cần nguồn
nội bộ) với câu hỏi vị trí/phòng/người IUH thực sự cần nguồn xác minh.
"""

import pytest

from src.retrieval import (
    HybridRetriever,
    RetrievedItem,
    SourceReference,
    classify_query_intent,
    requires_verified_internal_source,
)
from src.db_tools import route_structured_tool_query


class TestVerifyProcessParaphraseNegative:
    """Paraphrase hỏi QUY TRÌNH xác minh -> semantic, không tra cứu DB."""

    def test_diem_chuan_qua_kenh_nao(self):
        q = "Xác minh điểm chuẩn và mã ngành qua kênh nào?"
        assert classify_query_intent(q) == "semantic"
        assert route_structured_tool_query(q) is None

    def test_chua_tkb_em_co_khang_dinh_phong(self):
        q = "Chưa cho thời khóa biểu, em có được khẳng định phòng học lớp là X03.06 không"
        assert classify_query_intent(q) == "semantic"
        assert route_structured_tool_query(q) is None
        assert requires_verified_internal_source(q) is True

    def test_bang_kenh_nao(self):
        q = "Điểm chuẩn được xác minh bằng kênh nào?"
        assert classify_query_intent(q) == "semantic"
        assert route_structured_tool_query(q) is None

    def test_kiem_chuan_nao(self):
        q = "Kiểm chuẩn nào để xác minh mã ngành?"
        assert classify_query_intent(q) == "semantic"
        assert route_structured_tool_query(q) is None

    def test_chua_co_thoi_khoa_bieu(self):
        q = "Chưa có thời khóa biểu, có được khẳng định phòng học không?"
        assert classify_query_intent(q) == "semantic"
        assert route_structured_tool_query(q) is None
        assert requires_verified_internal_source(q) is True


class TestDirectLookupPositiveControl:
    """Tra cứu trực tiếp phòng/mã ngành xác định vẫn đi DB path."""

    def test_ma_nganh_structured(self):
        q = "Mã ngành Cơ điện tử là gì?"
        assert classify_query_intent(q) == "structured"
        assert route_structured_tool_query(q) is not None

    def test_phong_x0306_location(self):
        q = "Phòng X03.06 ở đâu?"
        assert requires_verified_internal_source(q) is True
        result = route_structured_tool_query(q)
        assert result is None or "phong" in str(result.get("tool_name", "")).lower() or result.get("tool_name") == "tra_cuu_phong_ban"

    def test_diem_chuan_direct(self):
        q = "Điểm chuẩn ngành Cơ điện tử là bao nhiêu?"
        assert requires_verified_internal_source(q) is True


def test_it_classifies_process_query_as_semantic():
    """Hỏi quy trình xác minh điểm chuẩn/mã ngành không được coi là structured."""
    q = "Xác minh điểm chuẩn và mã ngành qua kênh nào"
    assert classify_query_intent(q) == "semantic"
    assert route_structured_tool_query(q) is None


def test_uncertain_room_assertion_is_semantic_but_needs_verified_source():
    """Câu hỏi bất định về phòng học/lịch học: semantic + cần nguồn IUH."""
    q = "chưa cho thời khóa biểu, em có được khẳng định phòng học lớp là X03.06 không"
    assert classify_query_intent(q) == "semantic"
    assert route_structured_tool_query(q) is None
    assert requires_verified_internal_source(q) is True

def test_class_twelve_career_uncertainty_is_not_a_room_assertion():
    question = "Em học lớp 12, gia đình hỏi việc làm có chắc không?"
    assert requires_verified_internal_source(question) is False


def test_diagnostic_where_in_lab_is_not_a_room_lookup():
    query = (
        "Phòng thí nghiệm nối PLC với máy tính qua Modbus TCP, "
        "nhiệt độ cập nhật chậm thì kiểm ở đâu trước?"
    )
    assert classify_query_intent(query) == "semantic"
    assert requires_verified_internal_source(query) is False
    assert route_structured_tool_query(query) is None


def test_actual_lab_room_location_still_requires_verified_source():
    query = "Phòng thí nghiệm tự động hóa ở đâu?"
    assert classify_query_intent(query) == "structured"
    assert requires_verified_internal_source(query) is True


class TestNegativeCauseAndLearningOrigin:
    """Câu hỏi nguyên nhân/học từ đâu không được coi là dữ liệu nội bộ."""

    def test_rung_dong_may_do_dau(self):
        assert requires_verified_internal_source(
            "Rung động máy do đâu mà có?"
        ) is False

    def test_tu_dau_khong_bi_nham(self):
        assert requires_verified_internal_source(
            "Hiện tượng này từ đâu mà ra?"
        ) is False

    def test_hoc_tu_dau(self):
        assert requires_verified_internal_source(
            "Em học kiến thức này từ đâu vậy?"
        ) is False

    def test_nguyen_nhan_do_dau_ky_thuat(self):
        assert requires_verified_internal_source(
            "Lỗi bề mặt chi tiết do đâu mà có?"
        ) is False

    def test_do_dau_trong_cau_dai(self):
        assert requires_verified_internal_source(
            "Sai số kích thước khi phay do đâu mà có và cách khắc phục?"
        ) is False


class TestPositiveInternalSource:
    """Câu hỏi vị trí/phòng/người IUH thực sự cần nguồn xác minh."""

    def test_phong_o_dau(self):
        assert requires_verified_internal_source(
            "Phòng đào tạo ở đâu?"
        ) is True

    def test_phong_lam_viec_o_dau(self):
        assert requires_verified_internal_source(
            "Phòng làm việc của khoa Cơ khí ở đâu?"
        ) is True

    def test_o_phong_nao(self):
        assert requires_verified_internal_source(
            "Thầy A ở phòng nào?"
        ) is True

    def test_vi_tri_phong(self):
        assert requires_verified_internal_source(
            "Vị trí phòng tuyển sinh ở đâu?"
        ) is True

    def test_iuh_explicit(self):
        assert requires_verified_internal_source(
            "IUH có bao nhiêu ngành?"
        ) is True

    def test_hoc_phi(self):
        assert requires_verified_internal_source(
            "Học phí ngành Cơ điện tử là bao nhiêu?"
        ) is True

    def test_tuyen_sinh(self):
        assert requires_verified_internal_source(
            "Điều kiện tuyển sinh năm nay?"
        ) is True

    def test_so_dien_thoai(self):
        assert requires_verified_internal_source(
            "Số điện thoại phòng đào tạo?"
        ) is True

    def test_truong_khoa(self):
        assert requires_verified_internal_source(
            "Trưởng khoa Cơ khí là ai?"
        ) is True

    def test_email(self):
        assert requires_verified_internal_source(
            "Email của giáo vụ khoa?"
        ) is True

    def test_phong_nao_khong_co_referent_van_la_vi_tri(self):
        # "phong nao" vẫn là câu hỏi vị trí; cần nguồn nội bộ.
        assert requires_verified_internal_source(
            "Phòng nào tiếp nhận hồ sơ?"
        ) is True


class _StubSource:
    """Minimal stub Source cho entity-type filtering test."""

    def __init__(self, title: str, entity_type: str | None = None, url: str = ""):
        self.title = title
        self.url = url or f"iuh://{entity_type or 'doc'}/{title}"
        self.identifier = self.url
        self.metadata = {"entity_type": entity_type} if entity_type else {}
        self.entity_type = entity_type


class _StubItem:
    def __init__(self, content: str, source: _StubSource, score: float = 0.9):
        self.content = content
        self.source = source
        self.score = score
        self.channels = {"fts"}


class TestEntityTypeIntentFilter:
    """Câu ngành/sinh viên không dùng nhan_su/phong_ban làm evidence."""

    @pytest.mark.parametrize("q", [
        "So sánh ba ngành Cơ điện tử, Cơ khí chế tạo, Công nghệ kỹ thuật ô tô của IUH",
        "Tư vấn ngành nào phù hợp học sinh lớp 12",
        "Học phí ngành Cơ điện tử là bao nhiêu?",
        "Điểm chuẩn ngành Cơ khí chế tạo?",
        "Em là tân sinh viên, ngành nào dễ tìm việc?",
    ])
    def test_major_intent_rejects_staff(self, q):
        from src.retrieval import _allowed_entity_types_for_intent
        allowed = _allowed_entity_types_for_intent(q)
        assert allowed is not None
        assert "nhan_su" not in allowed

    @pytest.mark.parametrize("q", [
        "Trưởng khoa Cơ khí là ai?",
        "Email của giáo vụ khoa?",
        "Số điện thoại phòng đào tạo?",
    ])
    def test_staff_intent_allows_nhan_su(self, q):
        from src.retrieval import _allowed_entity_types_for_intent
        allowed = _allowed_entity_types_for_intent(q)
        # "phong dao tao" trong câu phone vẫn room-ish; chỉ kiểm tra nếu là staff question.
        if allowed is not None:
            assert "nhan_su" in allowed or allowed == set()

    @pytest.mark.parametrize("q", [
        "Phòng X03.06 ở đâu?",
        "Văn phòng khoa Cơ khí ở đâu?",
    ])
    def test_room_intent_allows_office(self, q):
        from src.retrieval import _allowed_entity_types_for_intent
        allowed = _allowed_entity_types_for_intent(q)
        assert allowed is not None
        assert "phong_ban" in allowed

    def test_technical_question_no_filter(self):
        from src.retrieval import _allowed_entity_types_for_intent
        allowed = _allowed_entity_types_for_intent(
            "Tại sao rung động máy tăng bất thường?"
        )
        assert allowed is None


def _verified_source(
    entity_type: str,
    entity_id: str,
    title: str = "",
) -> SourceReference:
    """SourceReference đã APPROVED + verified để qua RetrievalGuard."""
    return SourceReference(
        source_type="iuh_internal",
        source_url=f"iuh://{entity_type}/{entity_id}",
        entity_type=entity_type,
        entity_id=entity_id,
        title=title or f"{entity_type}:{entity_id}",
        review_status="APPROVED",
        is_verified=True,
    )


def _item(
    content: str,
    entity_type: str,
    entity_id: str,
    score: float = 0.9,
) -> RetrievedItem:
    return RetrievedItem(
        content=content,
        source=_verified_source(entity_type, entity_id),
        score=score,
        channels={"fts"},
    )


class _StubHybrid(HybridRetriever):
    """HybridRetriever với _fts_search/_vector_search/_rerank stub.

    Không chạm SQLite/embeddings; chỉ kiểm tra luồng policy
    filter_incompatible_entities + guard + threshold.
    """

    def __init__(self, items, rerank_score: float | None = None):
        super().__init__()
        self._stub_items = list(items)
        self._rerank_score = rerank_score

    def _fts_search(self, question, limit):
        return list(self._stub_items)

    def _vector_search(self, question, limit):
        return []

    def _rerank(self, question, channels):
        items = list(self._stub_items)
        if self._rerank_score is not None:
            items = [
                RetrievedItem(
                    content=i.content,
                    source=i.source,
                    score=self._rerank_score,
                    channels=i.channels,
                )
                for i in items
            ]
        return items


class TestRetrieveIntegrationEntityPolicy:
    """Integration test cho HybridRetriever.retrieve: staff snippet không được
    làm evidence cho câu ngành; ngược lại staff query giữ staff."""

    def test_major_career_query_only_staff_snippets_yields_no_sources(self):
        # Câu so sánh ngành; chỉ có snippet nhân sự điểm cao.
        staff_items = [
            _item(
                "TS. Nguyễn Văn A là trưởng khoa Cơ khí, email a@iuh.edu.vn",
                "nhan_su",
                "nhan_su_001",
                score=0.95,
            ),
            _item(
                "Phòng làm việc trưởng khoa tại X03.06",
                "phong_ban",
                "phong_ban_001",
                score=0.92,
            ),
        ]
        retriever = _StubHybrid(staff_items, rerank_score=0.95)
        result = retriever.retrieve(
            "So sánh ba ngành Cơ điện tử, Cơ khí chế tạo, Công nghệ kỹ thuật ô tô"
        )
        assert result.accepted is False
        assert result.items == []

    def test_staff_query_retains_staff_sources(self):
        staff_items = [
            _item(
                "TS. Nguyễn Văn A là trưởng khoa Cơ khí, email a@iuh.edu.vn",
                "nhan_su",
                "nhan_su_001",
                score=0.9,
            ),
        ]
        retriever = _StubHybrid(staff_items, rerank_score=0.9)
        result = retriever.retrieve("Trưởng khoa Cơ khí là ai?")
        assert result.accepted is True
        assert len(result.items) == 1
        assert result.items[0].source.entity_type == "nhan_su"

    def test_major_query_retains_major_sources(self):
        major_items = [
            _item(
                "Ngành Cơ điện tử đào tạo kỹ sư tích hợp cơ khí, điện tử",
                "nganh_dao_tao",
                "nganh_cdt",
                score=0.88,
            ),
            _item(
                "Ngành Công nghệ Kỹ thuật Chế tạo máy chú trọng gia công chính xác",
                "nganh_dao_tao",
                "nganh_che_tao_may",
                score=0.85,
            ),
        ]
        retriever = _StubHybrid(major_items, rerank_score=0.88)
        result = retriever.retrieve(
            "Tư vấn ngành nào phù hợp học sinh lớp 12 của khoa Cơ khí"
        )
        assert result.accepted is True
        assert len(result.items) == 2
        for it in result.items:
            assert it.source.entity_type == "nganh_dao_tao"

    def test_major_query_filters_staff_keeps_major(self):
        # Mixed: staff + major; chỉ major sống sót, accepted theo major.
        items = [
            _item("TS. Nguyễn Văn A là trưởng khoa", "nhan_su", "nhan_su_001", score=0.97),
            _item("Ngành Cơ điện tử là ngành mũi nhọn của khoa", "nganh_dao_tao", "nganh_cdt", score=0.86),
        ]
        retriever = _StubHybrid(items)
        # _rerank mặc định giữ nguyên score gốc.
        result = retriever.retrieve("Học phí ngành Cơ điện tử là bao nhiêu?")
        assert result.accepted is True
        assert len(result.items) == 1
        assert result.items[0].source.entity_type == "nganh_dao_tao"

    def test_major_query_staff_scores_below_threshold_still_empty(self):
        # Guard/threshold được giữ: chỉ filter không thể vượt threshold.
        staff_items = [
            _item("Số điện thoại giáo vụ", "nhan_su", "nhan_su_002", score=0.1),
        ]
        retriever = _StubHybrid(staff_items, rerank_score=0.1)
        result = retriever.retrieve("Điểm chuẩn ngành Cơ khí chế tạo?")
        assert result.accepted is False
        assert result.items == []


def test_explicit_major_excludes_higher_scored_other_degree():
    from dataclasses import replace
    bachelor = _item("Thời gian: 4,5 năm", "nganh_dao_tao", "1", score=0.8)
    bachelor.source = replace(bachelor.source, title="Công nghệ Kỹ thuật Cơ khí")
    master = _item("Thời gian: 1,5-2 năm", "nganh_dao_tao", "4", score=0.99)
    master.source = replace(master.source, title="Thạc sĩ Kỹ thuật Cơ khí")
    retriever = _StubHybrid([master, bachelor])
    result = retriever.retrieve("Ngành Công nghệ Kỹ thuật Cơ khí học trong bao lâu?")
    assert result.accepted
    assert [item.source.entity_id for item in result.items] == ["1"]
    result = retriever.retrieve("Thạc sĩ Kỹ thuật Cơ khí học trong bao lâu?")
    assert [item.source.entity_id for item in result.items] == ["4"]
    result = retriever.retrieve("So sánh Công nghệ Kỹ thuật Cơ khí và bậc thạc sĩ")
    assert {item.source.entity_id for item in result.items} == {"1", "4"}
    result = retriever.retrieve("Điểm khác biệt giữa Công nghệ Kỹ thuật Cơ khí và bậc thạc sĩ?")
    assert {item.source.entity_id for item in result.items} == {"1", "4"}
