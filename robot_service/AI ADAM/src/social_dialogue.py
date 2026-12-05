"""Bộ câu thoại xã giao (Xin chào, Tạm biệt, Cảm ơn) cho Robot Adam - Khoa Cơ khí IUH.

Cung cấp kho lời chào và lời tạm biệt phong phú, tự nhiên, văn minh, lịch sự;
thực thi phản hồi trực tiếp khi phát hiện byeword / greeting, loại trừ hoàn toàn
rủi ro sinh CJK hoặc trễ từ LLM.
"""

from __future__ import annotations

import re
import random
from typing import Tuple

from src.database_schema import normalize_search_text


# --- 1. KHO LỜI CHÀO (GREETINGS) ---
GREETING_RESPONSES = [
    "Dạ xin chào bạn! Mình là Adam, trợ lý của Khoa Công nghệ Cơ khí IUH. Mình có thể hỗ trợ gì cho bạn hôm nay?",
    "Chào bạn nhé! Rất vui được gặp bạn tại Khoa Cơ khí IUH. Bạn cần tra cứu thông tin gì nào?",
    "Dạ em chào anh/chị ạ! Em là Robot Adam. Anh/chị cần em hỗ trợ tìm thông tin ngành học, phòng ban hay thầy cô của khoa ạ?",
    "Xin chào bạn sinh viên năng động! Adam đã sẵn sàng giải đáp các thắc mắc về Khoa Cơ khí cho bạn rồi đây.",
    "Chào bạn nha! Chúc bạn một ngày học tập và làm việc thật nhiều năng lượng. Bạn muốn hỏi Adam điều gì không?",
    "Dạ xin chào quý thầy cô và các bạn! Em là Adam, robot dịch vụ thông minh của Khoa Công nghệ Cơ khí. Em có thể giúp gì cho mình ạ?",
    "Hello bạn! Chào mừng bạn đến với Khoa Công nghệ Cơ khí Trường Đại học Công nghiệp TP.HCM. Cần thông tin gì cứ bảo Adam nhé!",
    "Dạ em chào anh/chị! Rất hân hạnh được đồng hành cùng anh/chị hôm nay. Em có thể giúp gì cho anh/chị ạ?",
    "Chào bạn! Mình là Adam đây. Bạn đang muốn tìm hiểu về ngành Cơ khí, Cơ điện tử hay Chế tạo máy của khoa vậy?",
    "Dạ chào bạn! Hôm nay bạn cần Adam hỗ trợ tra cứu lịch học, phòng thực hành hay thông tin tuyển sinh nào không?",
    "Xin chào bạn! Rất vui được trò chuyện cùng bạn. Hãy nói cho Adam biết câu hỏi của bạn nhé!",
    "Dạ em chào anh/chị ạ! Chúc anh/chị một ngày thật nhiều niềm vui. Em sẵn sàng giải đáp thắc mắc của mình rồi ạ.",
    "Chào bạn nhé! Bạn cần tìm vị trí phòng làm việc của các thầy cô hay thông tin bộ môn nào của Khoa Cơ khí không?",
    "Hello bạn! Adam - robot dịch vụ thông minh Khoa Cơ khí IUH xin chào bạn. Mình có thể hỗ trợ gì cho bạn hôm nay?",
    "Dạ xin chào bạn! Cảm ơn bạn đã ghé thăm Khoa Công nghệ Cơ khí. Bạn cần Adam hỗ trợ nội dung gì ạ?",
    "Chào bạn sinh viên! Ngày mới học tập tốt nhé. Cần tra cứu chương trình đào tạo hay môn học nào cứ hỏi mình nha.",
    "Dạ em chào anh/chị! Em là Adam, robot dịch vụ thông minh của Khoa Cơ khí. Em rất sẵn lòng hỗ trợ anh/chị.",
    "Xin chào bạn! Mình luôn ở đây để giúp bạn nắm bắt thông tin nhanh nhất về Khoa Cơ khí IUH. Bạn cần hỏi gì nào?",
    "Chào bạn nhé! Chúc bạn có những trải nghiệm thật thú vị tại IUH hôm nay. Bạn cần Adam giúp gì không?",
    "Dạ xin chào anh/chị! Em là Adam đây ạ, rất sẵn lòng lắng nghe và giải đáp mọi câu hỏi của anh/chị về Khoa Cơ khí.",
]


# --- 2. KHO LỜI TẠM BIỆT (FAREWELLS) ---

# Nhóm A: Khi người dùng cảm ơn hoặc báo đã đủ thông tin ("có đủ thông tin rồi", "cảm ơn bạn và tạm biệt", v.v.)
FAREWELL_THANKS_RESPONSES = [
    "Dạ không có gì ạ! Rất vui vì đã cung cấp đầy đủ thông tin cho bạn. Chúc bạn một ngày thật tuyệt vời và hẹn gặp lại bạn nhé!",
    "Dạ vâng, cảm ơn bạn rất nhiều! Chúc bạn học tập và công tác thật tốt. Hẹn gặp lại bạn lần sau tại Khoa Cơ khí IUH nha!",
    "Dạ em rất vui vì đã hỗ trợ được cho anh/chị! Khi nào cần thêm thông tin gì, anh/chị cứ ghé gặp em nhé. Tạm biệt anh/chị ạ!",
    "Tuyệt vời quá! Cảm ơn bạn đã trò chuyện cùng Adam. Chúc bạn luôn thành công và tràn đầy năng lượng nha. Tạm biệt bạn!",
    "Dạ vâng ạ! Rất vui được đồng hành cùng bạn hôm nay. Chúc bạn ngày mới may mắn, hẹn sớm gặp lại bạn nhé!",
    "Dạ em cảm ơn anh/chị đã quan tâm đến Khoa Công nghệ Cơ khí IUH! Chúc anh/chị luôn vui vẻ và thuận lợi trong công việc. Chào tạm biệt anh/chị ạ!",
    "Dạ, có đủ thông tin là tốt quá rồi ạ! Chúc bạn có những trải nghiệm thật tuyệt vời tại IUH nha. Bye bye bạn!",
    "Dạ em rất vinh hạnh được hỗ trợ anh/chị! Chúc anh/chị một ngày tốt lành và mọi việc hanh thông. Hẹn gặp lại anh/chị sau ạ!",
    "Rất vui được giải đáp thắc mắc cho bạn hôm nay! Chúc bạn học tập thật tốt và đạt kết quả cao nhé. Tạm biệt bạn!",
    "Dạ vâng, em cảm ơn anh/chị rất nhiều ạ! Chúc anh/chị luôn dồi dào sức khỏe và hạnh phúc. Tạm biệt anh/chị!",
    "Dạ không có chi đâu ạ, giúp được bạn là niềm vui của Adam rồi! Chúc bạn ngày mới an lành và hẹn gặp lại bạn nhé!",
    "Cảm ơn bạn đã tương tác cùng Adam! Nếu có thêm thắc mắc nào khác thì cứ đến gặp mình nha. Chào tạm biệt bạn!",
    "Dạ em cảm ơn anh/chị ạ! Chúc anh/chị có một buổi làm việc thật hiệu quả. Hẹn gặp lại anh/chị vào dịp tới!",
    "Rất vui vì đã giúp bạn nắm rõ thông tin! Chúc bạn luôn giữ vững đam mê với ngành kỹ thuật nhé. Tạm biệt bạn nha!",
    "Dạ vâng, cảm ơn bạn nhiều nhé! Chúc bạn một ngày tràn ngập niềm vui và tiếng cười. Hẹn gặp lại bạn sớm!",
    "Dạ em rất vui khi được hỗ trợ anh/chị ạ! Chúc anh/chị mọi điều suôn sẻ. Em chào tạm biệt anh/chị!",
    "Tuyệt vời, chúc bạn áp dụng thông tin thật tốt vào học tập nha! Cảm ơn bạn và hẹn gặp lại bạn tại Khoa Cơ khí!",
    "Dạ vâng ạ, cảm ơn anh/chị đã tin tưởng hỏi em! Chúc anh/chị một ngày thật trọn vẹn và an vui. Tạm biệt anh/chị!",
    "Không có gì bạn ơi, đó là nhiệm vụ của Adam mà! Chúc bạn ngày càng tiến bộ và thành công nhé. Bye bye bạn!",
    "Dạ em xin cảm ơn và chúc anh/chị vạn sự như ý! Bất cứ lúc nào cần hỗ trợ, em luôn sẵn sàng đón tiếp anh/chị. Chào tạm biệt anh/chị ạ!",
]

# Nhóm B: Tạm biệt đơn thuần ("Tạm biệt", "Bye bye", "Đi đây", v.v.)
FAREWELL_STANDARD_RESPONSES = [
    "Dạ chào tạm biệt bạn nhé! Chúc bạn một ngày thật nhiều niềm vui và hẹn gặp lại bạn nha!",
    "Tạm biệt bạn! Khi nào có thắc mắc gì về Khoa Cơ khí IUH thì cứ quay lại tìm Adam nhé!",
    "Dạ em chào tạm biệt anh/chị ạ! Chúc anh/chị vạn sự như ý và hẹn gặp lại anh/chị lần sau!",
    "Bye bye bạn nha! Chúc bạn một ngày học tập và làm việc thật hiệu quả và tràn đầy năng lượng!",
    "Dạ vâng, tạm biệt anh/chị! Chúc anh/chị ngày mới an lành, hẹn gặp lại anh/chị nhé!",
    "Tạm biệt bạn nhé! Rất vui được trò chuyện cùng bạn hôm nay. Hẹn gặp lại bạn sớm nha!",
    "Dạ em chào tạm biệt anh/chị ạ! Chúc anh/chị nhiều sức khỏe và có một ngày thật tốt lành!",
    "Chào bạn nhé! Chúc bạn có những giờ học tập và nghiên cứu thật thú vị tại IUH. Hẹn gặp lại!",
    "Bye bạn nha! Chúc bạn luôn vui vẻ và thành công trên con đường học tập tại IUH!",
    "Dạ vâng, chào tạm biệt anh/chị ạ! Rất mong sẽ sớm được gặp lại anh/chị tại Khoa Cơ khí.",
    "Tạm biệt bạn! Chúc bạn về cẩn thận và có một ngày thật may mắn nhé!",
    "Dạ em chào anh/chị! Chúc anh/chị một buổi chiều thật thư thái và ấm áp. Hẹn gặp lại anh/chị!",
    "Chào tạm biệt bạn nhé! Cần thông tin gì thêm thì cứ đến gặp Adam bất cứ lúc nào nha!",
    "Bye bye bạn! Chúc bạn luôn giữ vững tinh thần nhiệt huyết của sinh viên Cơ khí nhé!",
    "Dạ vâng, em chào tạm biệt anh/chị ạ! Chúc anh/chị công việc thuận buồm xuôi gió!",
    "Tạm biệt bạn nha! Hẹn gặp lại bạn trong những hoạt động sôi nổi sắp tới của Khoa Cơ khí!",
    "Dạ chào anh/chị ạ! Em xin phép chào tạm biệt và chúc anh/chị một ngày thật an lành!",
    "Chào bạn nhé! Chúc bạn luôn đạt kết quả xuất sắc trong học kỳ này nha. Hẹn gặp lại!",
    "Bye bạn! Hãy tiếp tục phát huy tinh thần sáng tạo kỹ thuật nhé. Hẹn gặp lại bạn sau!",
    "Dạ em chào tạm biệt anh/chị ạ! Rất vui được phục vụ anh/chị hôm nay. Hẹn gặp lại anh/chị nhé!",
]


# Bộ nhớ vị trí câu đã dùng gần nhất để không lặp lại câu trước đó
_last_indices = {
    "greeting": -1,
    "farewell_thanks": -1,
    "farewell_standard": -1,
}


def _select_non_repeating(pool: list[str], pool_key: str) -> str:
    """Chọn ngẫu nhiên một câu trong danh sách nhưng không trùng câu vừa chọn ngay trước đó."""
    if not pool:
        return ""
    if len(pool) == 1:
        return pool[0]
    last_idx = _last_indices.get(pool_key, -1)
    available_indices = [i for i in range(len(pool)) if i != last_idx]
    chosen_idx = random.choice(available_indices)
    _last_indices[pool_key] = chosen_idx
    return pool[chosen_idx]


# --- 3. PATTERNS NHẬN DIỆN BYEWORD VÀ GREETING ---

BYEWORDS_NORMALIZED = [
    # Nhóm trực tiếp
    "tam biet", "chao tam biet", "hen gap lai", "gap lai sau",
    "bye", "goodbye", "good bye", "bye bye",
    # Nhóm rời đi
    "di day", "di ve", "ve day", "nghi nhe", "nghi day",
    # Nhóm kết thúc / dừng
    "ket thuc", "dung lai", "dung o day", "dung cuoc tro chuyen", "ket thuc cuoc tro chuyen",
    # Nhóm đã đủ thông tin / xong việc (trọng tâm theo yêu cầu của user)
    "du thong tin", "du roi", "khong can hoi them", "het roi", "xong roi",
    "vay thoi", "the thoi", "vay duoc roi", "the duoc roi",
    "chi vay thoi", "vay la du", "the la du",
]

THANKS_NORMALIZED = [
    "cam on", "cam ơn", "thanks", "thank you", "tuyet voi", "tot qua", "ok cam on"
]

GREETING_PATTERNS = [
    "xin chao", "chao ban", "chao robot", "chao adam", "hello", "hi", "alo",
    "chao em", "chao anh", "chao chi", "chao thay", "chao co", "e adam", "adam oi",
    "chao buoi sang", "chao buoi chieu", "chao buoi toi",
    "xin chao robot", "xin chao adam", "chao robot adam", "xin chao robot adam",
]

TECHNICAL_AND_DOMAIN_MARKERS = [
    "nganh", "mon", "hoc phan", "tin chi", "plc", "scada", "cnc",
    "robot cong nghiep", "canh tay robot",
    "phong", "khoa", "thay", "co", "diem chuan", "hoc phi", "tuyen sinh",
    "o dau", "cho nao", "nhu the nao", "la gi", "tai sao", "the nao", "may nam",
    "gioi thieu", "ban la ai", "may la ai", "ai la"
]


def is_byeword_or_closure(text: str) -> bool:
    """Kiểm tra câu người dùng có chứa byeword hoặc ý định kết thúc/đã đủ thông tin không."""
    if not text:
        return False
    norm = normalize_search_text(text)
    # Kiểm tra khớp từ hoặc cụm từ
    for bw in BYEWORDS_NORMALIZED:
        if bw in norm:
            return True
        # Thử regex ranh giới từ nếu là từ ngắn
        if len(bw.split()) == 1 and re.search(r'\b' + re.escape(bw) + r'\b', norm):
            return True
    return False


def has_thanks_intent(text: str) -> bool:
    """Kiểm tra có yếu tố cảm ơn hoặc hài lòng không."""
    if not text:
        return False
    norm = normalize_search_text(text)
    return any(th in norm for th in THANKS_NORMALIZED)


def is_pure_greeting(text: str) -> bool:
    """Kiểm tra câu người dùng có phải là lời chào hỏi đơn thuần không."""
    if not text:
        return False
    norm = normalize_search_text(text)
    # Nếu câu chứa câu hỏi kỹ thuật hoặc câu hỏi thông tin cụ thể thì không phải chào đơn thuần
    if any(marker in norm for marker in TECHNICAL_AND_DOMAIN_MARKERS):
        return False
    # Kiểm tra xem có từ chào không
    has_greeting_word = any(
        re.search(r'\b' + re.escape(gp) + r'\b', norm) if len(gp.split()) == 1 else gp in norm
        for gp in GREETING_PATTERNS
    )
    if not has_greeting_word:
        # Kiểm tra từ "chao" đơn lẻ
        has_greeting_word = bool(re.search(r'\bchao\b', norm))
    return has_greeting_word


def get_social_farewell_response(question: str) -> str:
    """Trả về câu tạm biệt phù hợp từ kho câu thoại phong phú."""
    if has_thanks_intent(question) or "du thong tin" in normalize_search_text(question) or "xong" in normalize_search_text(question):
        return _select_non_repeating(FAREWELL_THANKS_RESPONSES, "farewell_thanks")
    else:
        return _select_non_repeating(FAREWELL_STANDARD_RESPONSES, "farewell_standard")


def get_social_greeting_response(question: str = "") -> str:
    """Trả về câu xin chào phù hợp từ kho câu thoại phong phú."""
    return _select_non_repeating(GREETING_RESPONSES, "greeting")
