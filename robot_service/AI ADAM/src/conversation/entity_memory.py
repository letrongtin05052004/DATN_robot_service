"""Trích xuất thực thể có cấu trúc từ SQLite để lưu trong phiên."""

import re
import sqlite3
import unicodedata

from .context_resolver import ContextResolver
from .session_state import SessionState


def _normalize(text: str) -> str:
    text = (text or "").lower().replace("đ", "d")
    text = "".join(
        char for char in unicodedata.normalize("NFD", text)
        if unicodedata.category(char) != "Mn"
    )
    text = re.sub(
        r"(?<![xv]\d)(?<=[a-z])(?=\d)|(?<!\b[xv]\d\d\.\d)(?<!\b[xv]\d\.\d)(?<=\d)(?=[a-z])",
        " ",
        text,
    )
    return re.sub(r"\s+", " ", text).strip()


class EntityMemory:
    def __init__(self, sqlite_path: str):
        self.sqlite_path = sqlite_path

    def _fetch_rows(self, table: str):
        connection = sqlite3.connect(self.sqlite_path)
        connection.row_factory = sqlite3.Row
        try:
            return [dict(row) for row in connection.execute(f"SELECT * FROM {table}")]
        finally:
            connection.close()

    def has_explicit_entity(self, query: str) -> bool:
        """Kiểm tra câu mới đã tự nêu một thực thể CSDL hay chưa.

        Resolver dùng tín hiệu này để phân biệt chuyển chủ đề với câu hỏi nối
        tiếp bị lược bỏ chủ thể. Đây chỉ là nhận diện thực thể, không lấy dữ liệu
        trong lịch sử làm câu trả lời.
        """
        normalized = _normalize(query)
        if not normalized:
            return False

        try:
            from src.entity_resolver import get_entity_resolver
            res = get_entity_resolver(self.sqlite_path).resolve_room(query)
            if res.is_confident_match or res.status == "AMBIGUOUS":
                return True
        except Exception:
            pass

        for person in self._fetch_rows("nhan_su"):
            name = _normalize(person.get("ho_ten", ""))
            role = _normalize(person.get("chuc_vu", ""))
            department = _normalize(person.get("bo_mon", ""))
            if name and name in normalized:
                return True
            parts = name.split()
            if len(parts) >= 2:
                last2 = f"{parts[-2]} {parts[-1]}"
                if last2 in normalized:
                    return True
                given = parts[-1]
                if len(given) >= 2 and re.search(rf"\b(?:thay|co|pgs|ts|ths)\s+{re.escape(given)}\b", normalized):
                    return True
            if role and role in normalized:
                # “Trưởng bộ môn” chỉ rõ người khi câu cũng chỉ rõ bộ môn.
                if role != "truong bo mon" or (department and department in normalized):
                    return True
            if department and len(department) >= 5 and department in normalized:
                return True

        for room in self._fetch_rows("phong_ban"):
            code = _normalize(room.get("ma_phong", ""))
            name = _normalize(room.get("ten_tieng_viet", ""))
            aliases = [_normalize(value) for value in (room.get("aliases", "") or "").split(",") if _normalize(value)]
            if code and code in normalized:
                return True
            if name and name in normalized:
                return True
            for alias in aliases:
                if len(alias) >= 3 and alias in normalized:
                    return True

        for major in self._fetch_rows("nganh_dao_tao"):
            names = (
                major.get("ten_tieng_viet", ""),
                major.get("ten_tieng_anh", ""),
                major.get("ma_nganh", ""),
            )
            for value in names:
                candidate = _normalize(value)
                if candidate and candidate in normalized:
                    return True
            short_name = _normalize(major.get("ten_tieng_viet", "")).replace(
                "cong nghe ky thuat ", ""
            )
            if short_name and short_name in normalized:
                return True

        return False

    @staticmethod
    def _best_person(rows, query: str, context: str):
        normalized_query = _normalize(query)
        candidates = []
        for row in rows:
            name = _normalize(row.get("ho_ten", ""))
            role = _normalize(row.get("chuc_vu", ""))
            department = _normalize(row.get("bo_mon", ""))
            score = 0
            if name and name in normalized_query:
                score += 120
            if role and role in normalized_query:
                score += 45
            if department and department in normalized_query:
                score += 55
            elif department:
                department_words = [w for w in department.split() if len(w) > 2 and w not in {"mon"}]
                score += sum(8 for word in department_words if re.search(rf"\b{re.escape(word)}\b", normalized_query))
            if score >= 45:
                candidates.append((score, row))
        candidates.sort(key=lambda item: item[0], reverse=True)
        return candidates[0][1] if candidates else None

    @staticmethod
    def _best_major(rows, query: str, context: str):
        haystack = _normalize(query)
        candidates = []
        for row in rows:
            names = [row.get("ten_tieng_viet", ""), row.get("ten_tieng_anh", ""), row.get("ma_nganh", "")]
            score = max((len(_normalize(name)) for name in names if _normalize(name) and _normalize(name) in haystack), default=0)
            short_name = _normalize(row.get("ten_tieng_viet", "")).replace("cong nghe ky thuat ", "")
            if short_name and short_name in haystack:
                score = max(score, len(short_name) + 10)
            if score:
                candidates.append((score, row))
        candidates.sort(key=lambda item: item[0], reverse=True)
        return candidates[0][1] if candidates else None

    @staticmethod
    def _best_room(rows, query: str, context: str):
        normalized_query = _normalize(query)
        has_room_cue = any(
            m in normalized_query
            for m in ("phong", "van phong", "ptn", "pth", "xuong", "lab", "o dau", "dan ", "den ", "toi ")
        )
        candidates = []
        for row in rows:
            code = _normalize(row.get("ma_phong", ""))
            name = _normalize(row.get("ten_tieng_viet", ""))
            aliases = [_normalize(value) for value in (row.get("aliases", "") or "").split(",") if _normalize(value)]
            score = 0
            if code and code in normalized_query:
                score += 120
            if name and name in normalized_query:
                score += 90
            for alias in aliases:
                if len(alias) < 5 or alias not in normalized_query:
                    continue
                alias_has_room_word = any(
                    w in alias for w in ("phong", "van phong", "ptn", "pth", "xuong", "lab", "x3", "x03", "x2", "x02")
                )
                if not alias_has_room_word and not has_room_cue:
                    continue
                score = max(score, 35 + min(20, len(alias)))
            if score:
                candidates.append((score, row))
        candidates.sort(key=lambda item: item[0], reverse=True)
        if candidates:
            return candidates[0][1]

        if has_room_cue:
            from src.entity_resolver import get_entity_resolver
            res = get_entity_resolver().resolve_room(query)
            if res.is_confident_match and res.primary:
                target_code = (res.primary.get("ma_phong") or "").upper()
                for row in rows:
                    if (row.get("ma_phong") or "").strip().upper() == target_code:
                        return row

        # Context chỉ được dùng khi query đã xác định đúng person và đang hỏi
        # vị trí/phòng của người đó. Không lấy room incidental từ RAG cho câu
        # hỏi kỹ thuật (ví dụ "còn máy CNC thì sao").
        if not context:
            return None
        if not EntityMemory._query_asks_room(normalized_query):
            return None
        # Query phải xác định được person cụ thể (tên/alias) trong chính query,
        # không chỉ dựa vào context. Nếu query chỉ có đại từ chung chung mà
        # không có antecedent rõ trong query thì không lấy room từ context.
        if not EntityMemory._query_has_explicit_person(normalized_query):
            return None

        normalized_context = _normalize(context)
        context_candidates = []
        for row in rows:
            code = _normalize(row.get("ma_phong", ""))
            name = _normalize(row.get("ten_tieng_viet", ""))
            aliases = [_normalize(value) for value in (row.get("aliases", "") or "").split(",")]
            score = 0
            if code and code in normalized_context:
                score += 120
            if name and name in normalized_context:
                score += 90
            score += max((35 for alias in aliases if len(alias) >= 5 and alias in normalized_context), default=0)
            if score:
                context_candidates.append((score, row))
        context_candidates.sort(key=lambda item: item[0], reverse=True)
        return context_candidates[0][1] if context_candidates else None

    @staticmethod
    def _query_has_explicit_person(normalized_query: str) -> bool:
        # True khi query chứa tên/alias person cụ thể (không chỉ đại từ).
        # Dùng để chặn việc lấy room incidental từ context cho câu hỏi
        # kỹ thuật hoặc câu hỏi không nêu người.
        if not normalized_query:
            return False
        # Đại từ chung chung không tính là explicit person.
        pronoun_markers = (
            "anh ay",
            "cô ấy",
            "co ay",
            "ông ấy",
            "ong ay",
            "bà ấy",
            "ba ay",
            "người đó",
            "nguoi do",
            "người ấy",
            "nguoi ay",
            "ho",
            "họ",
        )
        # Nếu query chỉ có đại từ mà không có tên riêng thì không explicit.
        # Tên riêng thường là chuỗi >= 2 token chữ cái viết hoa hoặc có dấu
        # tiếng Việt; kiểm tra thô bằng việc có ít nhất một token dài >= 3
        # không nằm trong danh sách đại từ/stopword phổ biến.
        stopwords = {
            "lam",
            "làm",
            "viec",
            "việc",
            "cong",
            "công",
            "tac",
            "tác",
            "thay",
            "thầy",
            "co",
            "cô",
            "anh",
            "chi",
            "chị",
            "em",
            "ong",
            "ông",
            "ba",
            "bà",
            "phong",
            "phòng",
            "o",
            "ở",
            "dau",
            "đâu",
            "nao",
            "nào",
            "gi",
            "gì",
            "the",
            "thế",
            "nay",
            "này",
            "do",
            "đó",
            "ay",
            "ấy",
            "cua",
            "của",
            "va",
            "và",
            "la",
            "là",
            "co",
            "có",
            "khong",
            "không",
            "duoc",
            "được",
            "thi",
            "thì",
            "sao",
            "con",
            "còn",
            "may",
            "máy",
            "cnc",
            "tai",
            "tại",
            "vi",
            "vì",
            "noi",
            "nói",
            "vay",
            "vậy",
        }
        tokens = [t for t in normalized_query.split() if t]
        for token in tokens:
            if token in stopwords:
                continue
            if token in pronoun_markers:
                continue
            if len(token) >= 3:
                return True
        return False

    @staticmethod
    def _query_mentions_person(normalized_query: str) -> bool:
        markers = (
            "lam viec",
            "làm việc",
            "cong tac",
            "công tác",
            "thay",
            "thầy",
            "co ay",
            "cô ấy",
            "anh ay",
            "anh ấy",
            "chi ay",
            "chị ấy",
            "ong ay",
            "ông ấy",
            "nguoi do",
            "người đó",
            "nguoi nay",
            "người này",
            "ho",
            "họ",
        )
        return any(marker in normalized_query for marker in markers)

    @staticmethod
    def _query_is_technical(normalized_query: str) -> bool:
        """Câu hỏi kỹ thuật (máy CNC, thiết bị, môn học...) không nên ghi
        entity người/phòng/ngành dù RAG context có nhắc tới các thực thể đó."""
        technical_terms = (
            "may cnc",
            "cnc",
            "may tien",
            "may phay",
            "dao phay",
            "may moc",
            "thiet bi",
            "robot",
            "cam bien",
            "vi dieu khien",
            "plc",
            "arduino",
            "in 3d",
            "he thong dien",
            "tu dong hoa",
            "co dien tu",
            "co khi",
        )
        return any(term in normalized_query for term in technical_terms)
        return any(marker in normalized_query for marker in markers)

    @staticmethod
    def _query_asks_room(normalized_query: str) -> bool:
        markers = (
            "o dau",
            "ở đâu",
            "phong nao",
            "phòng nào",
            "phong lam viec",
            "phòng làm việc",
            "van phong",
            "văn phòng",
            "dia chi",
            "địa chỉ",
            "cho nao",
            "chỗ nào",
            "o phong",
            "ở phòng",
        )
        return any(marker in normalized_query for marker in markers)

    @staticmethod
    def _query_has_person(normalized_query: str) -> bool:
        markers = (
            "anh ay",
            "anh ấy",
            "chi ay",
            "chị ấy",
            "ong ay",
            "ông ấy",
            "ba ay",
            "bà ấy",
            "thay ay",
            "thầy ấy",
            "co ay",
            "cô ấy",
            "nguoi do",
            "người đó",
            "nhan su",
            "nhân sự",
            "giang vien",
            "giảng viên",
            "truong khoa",
            "trưởng khoa",
            "truong bo mon",
            "trưởng bộ môn",
        )
        return any(marker in normalized_query for marker in markers)

    def update_state(self, state: SessionState, query: str, context: str = "") -> None:
        if not state:
            return

        people = self._fetch_rows("nhan_su")
        departments = self._fetch_rows("phong_ban")
        majors = self._fetch_rows("nganh_dao_tao")

        # Chỉ lấy entity từ chính câu hỏi của người dùng. Context RAG có thể
        # chứa tên người/phòng/ngành incidental (ví dụ câu trả lời trước đó)
        # và không được phép ghi vào bộ nhớ phiên khi query chuyên môn không
        # nêu rõ thực thể.
        person = self._best_person(people, query, "")
        if person:
            state.active_person = {
                "id": person["id"],
                "name": person["ho_ten"],
                "degree": person.get("hoc_ham_hoc_vi") or "",
                "role": person.get("chuc_vu") or "",
                "department": person.get("bo_mon") or "",
                "office": person.get("phong_lam_viec") or "",
            }
            if person.get("bo_mon"):
                state.active_department = {
                    "id": f"nhan_su.bo_mon:{_normalize(person['bo_mon'])}",
                    "name": person["bo_mon"],
                }

        major = self._best_major(majors, query, "")
        if major:
            state.active_major = {
                "id": major["id"],
                "code": major.get("ma_nganh") or "",
                "name": major["ten_tieng_viet"],
            }

        room = self._best_room(departments, query, context)
        if room:
            state.active_room = {
                "id": room["id"],
                "code": room.get("ma_phong") or "",
                "name": room["ten_tieng_viet"],
            }

        inferred_intent, inferred_group = ContextResolver.infer_intent_and_topic(query)
        state.last_intent = inferred_intent
        state.last_intent_group = inferred_group
        # Khi lượt hỏi mới nêu đích danh thực thể nhân sự/phòng/ngành mới,
        # xóa last_topic kỹ thuật cũ để tránh dính chủ đề sang thực thể mới.
        if person or room or major:
            state.last_topic = ""
        elif getattr(state, "last_topic", "") in {
            "kien_thuc",
            "phong_ban",
            "nhan_su",
            "nganh_dao_tao",
        }:
            state.last_topic = ""

    def update_state_from_verified_answer(
        self,
        state: SessionState,
        query: str,
        verified_answer: str,
        provider: str,
    ) -> None:
        """Trích xuất thực thể đơn trị từ câu trả lời đã xác minh (SQLite/verified).

        Bảo vệ chống nhiễm bẩn bộ nhớ phiên:
        1. Chỉ chạy khi provider thuộc nguồn xác thực cứng ('sqlite_tool',
           'context_resolver', 'recall_verified'). Không bao giờ chạy trên output
           tự sinh của LLM local hay DeepSeek.
        2. Không chạy trên câu hỏi làm rõ (clarification) hoặc từ chối.
        3. Chỉ điền thực thể khi câu hỏi của người dùng chưa tự nêu đích danh
           thực thể đó và câu trả lời khớp ĐÚNG 1 bản ghi duy nhất trong CSDL.
        """
        if not state or not verified_answer:
            return
        if provider not in {"sqlite_tool", "context_resolver", "recall_verified"}:
            return
        normalized_ans = _normalize(verified_answer)
        if not normalized_ans:
            return
        if any(
            marker in normalized_ans
            for marker in ContextResolver.SOCIAL_REFUSAL_MARKERS
        ) or "muon hoi lai ve nguoi" in normalized_ans:
            return

        people = self._fetch_rows("nhan_su")
        departments = self._fetch_rows("phong_ban")
        majors = self._fetch_rows("nganh_dao_tao")

        # 1. Nếu query chưa có tên giảng viên cụ thể nhưng câu trả lời nêu đúng 1 giảng viên
        if not self._best_person(people, query, ""):
            matched_people = []
            for row in people:
                name = _normalize(row.get("ho_ten", ""))
                if name and len(name.split()) >= 2 and re.search(rf"(?<!\w){re.escape(name)}(?!\w)", normalized_ans):
                    matched_people.append(row)
            if len(matched_people) == 1:
                person = matched_people[0]
                state.active_person = {
                    "id": person["id"],
                    "name": person["ho_ten"],
                    "degree": person.get("hoc_ham_hoc_vi") or "",
                    "role": person.get("chuc_vu") or "",
                    "department": person.get("bo_mon") or "",
                    "office": person.get("phong_lam_viec") or "",
                }
                if person.get("bo_mon"):
                    state.active_department = {
                        "id": f"nhan_su.bo_mon:{_normalize(person['bo_mon'])}",
                        "name": person["bo_mon"],
                    }

        # 2. Nếu query chưa có mã phòng cụ thể nhưng câu trả lời nêu đúng 1 mã phòng
        if not self._best_room(departments, query, ""):
            matched_rooms = []
            for row in departments:
                code = _normalize(row.get("ma_phong", ""))
                if code and len(code) >= 3 and re.search(rf"(?<!\w){re.escape(code)}(?!\w)", normalized_ans):
                    matched_rooms.append(row)
            if len(matched_rooms) == 1:
                room = matched_rooms[0]
                state.active_room = {
                    "id": room["id"],
                    "code": room.get("ma_phong") or "",
                    "name": room["ten_tieng_viet"],
                }

        # 3. Nếu query chưa nêu tên ngành nhưng câu trả lời nêu đúng 1 ngành
        if not self._best_major(majors, query, ""):
            matched_majors = []
            for row in majors:
                full_name = _normalize(row.get("ten_tieng_viet", ""))
                code = _normalize(row.get("ma_nganh", ""))
                if (full_name and re.search(rf"(?<!\w){re.escape(full_name)}(?!\w)", normalized_ans)) or (
                    code and len(code) >= 5 and re.search(rf"(?<!\w){re.escape(code)}(?!\w)", normalized_ans)
                ):
                    matched_majors.append(row)
            if len(matched_majors) == 1:
                major = matched_majors[0]
                state.active_major = {
                    "id": major["id"],
                    "code": major.get("ma_nganh") or "",
                    "name": major["ten_tieng_viet"],
                }
