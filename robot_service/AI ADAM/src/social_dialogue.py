"""Bộ câu thoại xã giao (Xin chào, Tạm biệt, Cảm ơn) theo khung giờ cho Robot Adam - Khoa Cơ khí IUH.

Cung cấp kho lời chào và lời tạm biệt phong phú, tự nhiên, văn minh, lịch sự
và phù hợp thời điểm trong ngày (sáng / trưa / chiều / tối / đêm khuya);
thực thi phản hồi trực tiếp khi phát hiện byeword / greeting, loại trừ hoàn toàn
rủi ro sinh CJK hoặc trễ từ LLM.
"""

from __future__ import annotations

from datetime import datetime
from itertools import chain
import random
import re

from src.database_schema import normalize_search_text
from src.time_context import DayPart, get_time_context


# --- 0. LỜI CHÀO ĐÁNH THỨC CỐ ĐỊNH THEO BUỔI (DÙNG CHO TTS CACHE) ---

WAKE_GREETING_NEUTRAL = (
    "Dạ xin chào! Em là Adam, Robot dịch vụ của Khoa Công nghệ Cơ khí IUH. "
    "Em có thể giúp gì cho anh/chị ạ?"
)

WAKE_GREETING_BY_PART: dict[DayPart, str] = {
    DayPart.MORNING: (
        "Dạ em chào buổi sáng anh/chị! Em là Adam, Robot dịch vụ của Khoa Công nghệ Cơ khí IUH. "
        "Em có thể giúp gì cho anh/chị ạ?"
    ),
    DayPart.NOON: (
        "Dạ em chào buổi trưa anh/chị! Em là Adam, Robot dịch vụ của Khoa Công nghệ Cơ khí IUH. "
        "Em có thể giúp gì cho anh/chị ạ?"
    ),
    DayPart.AFTERNOON: (
        "Dạ em chào buổi chiều anh/chị! Em là Adam, Robot dịch vụ của Khoa Công nghệ Cơ khí IUH. "
        "Em có thể giúp gì cho anh/chị ạ?"
    ),
    DayPart.EVENING: (
        "Dạ em chào buổi tối anh/chị! Em là Adam, Robot dịch vụ của Khoa Công nghệ Cơ khí IUH. "
        "Em có thể giúp gì cho anh/chị ạ?"
    ),
    DayPart.LATE_NIGHT: (
        "Dạ em chào anh/chị ạ! Em là Adam, Robot dịch vụ của Khoa Công nghệ Cơ khí IUH. "
        "Khuya rồi, em có thể giúp gì cho anh/chị ạ?"
    ),
}


# --- 1. KHO LỜI CHÀO (GREETINGS) ---

GREETING_NEUTRAL: list[str] = [
    "Chào bạn nhé! Rất vui được gặp bạn tại Khoa Cơ khí IUH. Bạn cần tra cứu thông tin gì nào?",
    "Dạ em chào anh/chị ạ! Em là Robot Adam. Anh/chị cần em hỗ trợ tìm thông tin ngành học, phòng ban hay thầy cô của khoa ạ?",
    "Xin chào bạn sinh viên năng động! Adam đã sẵn sàng giải đáp các thắc mắc về Khoa Cơ khí cho bạn rồi đây.",
    "Dạ xin chào quý thầy cô và các bạn! Em là Adam, robot dịch vụ thông minh của Khoa Công nghệ Cơ khí. Em có thể giúp gì cho mình ạ?",
    "Hello bạn! Chào mừng bạn đến với Khoa Công nghệ Cơ khí Trường Đại học Công nghiệp TP.HCM. Cần thông tin gì cứ bảo Adam nhé!",
    "Chào bạn! Mình là Adam đây. Bạn đang muốn tìm hiểu về ngành Cơ khí, Cơ điện tử hay Chế tạo máy của khoa vậy?",
    "Xin chào bạn! Rất vui được trò chuyện cùng bạn. Hãy nói cho Adam biết câu hỏi của bạn nhé!",
    "Chào bạn nhé! Bạn cần tìm vị trí phòng làm việc của các thầy cô hay thông tin bộ môn nào của Khoa Cơ khí không?",
    "Dạ xin chào bạn! Cảm ơn bạn đã ghé thăm Khoa Công nghệ Cơ khí. Bạn cần Adam hỗ trợ nội dung gì ạ?",
    "Dạ em chào anh/chị! Em là Adam, robot dịch vụ thông minh của Khoa Cơ khí. Em rất sẵn lòng hỗ trợ anh/chị.",
    "Xin chào bạn! Mình luôn ở đây để giúp bạn nắm bắt thông tin nhanh nhất về Khoa Cơ khí IUH. Bạn cần hỏi gì nào?",
    "Dạ xin chào anh/chị! Em là Adam đây ạ, rất sẵn lòng lắng nghe và giải đáp mọi câu hỏi của anh/chị về Khoa Cơ khí.",
]

GREETING_BY_PART: dict[DayPart, list[str]] = {
    DayPart.MORNING: [
        "Dạ em chào buổi sáng anh/chị ạ! Chúc anh/chị một ngày thật nhiều niềm vui. Em sẵn sàng giải đáp thắc mắc của mình rồi ạ.",
        "Chào buổi sáng bạn nha! Chúc bạn một ngày học tập và làm việc thật nhiều năng lượng. Bạn muốn hỏi Adam điều gì không?",
        "Chào bạn sinh viên! Ngày mới học tập tốt nhé. Cần tra cứu chương trình đào tạo hay môn học nào cứ hỏi mình nha.",
        "Dạ xin chào bạn! Mình là Adam, robot dịch vụ thông minh của Khoa Công nghệ Cơ khí IUH. Mình có thể hỗ trợ gì cho bạn hôm nay?",
        "Dạ em chào anh/chị! Rất hân hạnh được đồng hành cùng anh/chị hôm nay. Em có thể giúp gì cho anh/chị ạ?",
    ],
    DayPart.NOON: [
        "Dạ em chào buổi trưa anh/chị ạ! Anh/chị cần Adam hỗ trợ tra cứu thông tin gì trước giờ nghỉ trưa không ạ?",
        "Chào buổi trưa bạn nhé! Hôm nay bạn cần Adam hỗ trợ tra cứu lịch học, phòng thực hành hay thông tin tuyển sinh nào không?",
        "Dạ chào anh/chị buổi trưa! Em là Adam đây ạ, anh/chị cần tìm phòng ban hay thông tin bộ môn nào không ạ?",
        "Chào bạn nha! Buổi trưa mát mẻ, bạn cần Adam giải đáp thắc mắc gì về Khoa Cơ khí IUH nào?",
    ],
    DayPart.AFTERNOON: [
        "Dạ em chào buổi chiều anh/chị ạ! Em là Adam, rất sẵn lòng hỗ trợ anh/chị tra cứu thông tin Khoa Cơ khí hôm nay.",
        "Chào buổi chiều bạn nhé! Chúc bạn có những trải nghiệm thật thú vị tại IUH hôm nay. Bạn cần Adam giúp gì không?",
        "Hello bạn! Adam - robot dịch vụ thông minh Khoa Cơ khí IUH xin chào buổi chiều. Mình có thể hỗ trợ gì cho bạn hôm nay?",
        "Dạ chào bạn! Buổi chiều làm việc và học tập hiệu quả nhé, bạn muốn hỏi Adam thông tin gì nào?",
    ],
    DayPart.EVENING: [
        "Dạ em chào buổi tối anh/chị ạ! Em là Adam, em có thể hỗ trợ tra cứu thông tin gì cho anh/chị buổi tối nay ạ?",
        "Chào buổi tối bạn nhé! Rất vui được gặp bạn tại Khoa Cơ khí IUH. Bạn cần Adam giúp gì nào?",
        "Dạ em chào anh/chị buổi tối! Em luôn sẵn sàng giải đáp thắc mắc về Khoa Công nghệ Cơ khí cho anh/chị ạ.",
        "Chào buổi tối bạn sinh viên! Giờ này vẫn chăm chỉ quá, bạn cần tra cứu thông tin gì cứ hỏi Adam nhé!",
    ],
    DayPart.LATE_NIGHT: [
        "Dạ em chào anh/chị ạ! Khuya rồi mà anh/chị vẫn làm việc, em có thể hỗ trợ nhanh thông tin gì cho anh/chị ạ?",
        "Chào bạn nhé! Giờ cũng đã khuya rồi, bạn cần Adam tra cứu nhanh thông tin gì về Khoa Cơ khí không?",
        "Dạ em chào anh/chị! Em là Adam, em vẫn đang trực và sẵn sàng hỗ trợ nhanh cho anh/chị ạ.",
        "Xin chào bạn! Khuya rồi nhưng Adam vẫn sẵn sàng giúp bạn tìm thông tin cần thiết nhé!",
    ],
}


# --- 2. KHO LỜI TẠM BIỆT (FAREWELLS) ---

# Nhóm A: Khi người dùng cảm ơn hoặc báo đã đủ thông tin
FAREWELL_THANKS_NEUTRAL: list[str] = [
    "Dạ vâng, cảm ơn bạn rất nhiều! Chúc bạn học tập và công tác thật tốt. Hẹn gặp lại bạn lần sau tại Khoa Cơ khí IUH nha!",
    "Dạ em rất vui vì đã hỗ trợ được cho anh/chị! Khi nào cần thêm thông tin gì, anh/chị cứ ghé gặp em nhé. Tạm biệt anh/chị ạ!",
    "Tuyệt vời quá! Cảm ơn bạn đã trò chuyện cùng Adam. Chúc bạn luôn thành công và tràn đầy năng lượng nha. Tạm biệt bạn!",
    "Dạ em cảm ơn anh/chị đã quan tâm đến Khoa Công nghệ Cơ khí IUH! Chúc anh/chị luôn vui vẻ và thuận lợi trong công việc. Chào tạm biệt anh/chị ạ!",
    "Dạ, có đủ thông tin là tốt quá rồi ạ! Chúc bạn có những trải nghiệm thật tuyệt vời tại IUH nha. Bye bye bạn!",
    "Dạ vâng, em cảm ơn anh/chị rất nhiều ạ! Chúc anh/chị luôn dồi dào sức khỏe và hạnh phúc. Tạm biệt anh/chị!",
    "Cảm ơn bạn đã tương tác cùng Adam! Nếu có thêm thắc mắc nào khác thì cứ đến gặp mình nha. Chào tạm biệt bạn!",
    "Rất vui vì đã giúp bạn nắm rõ thông tin! Chúc bạn luôn giữ vững đam mê với ngành kỹ thuật nhé. Tạm biệt bạn nha!",
    "Dạ em rất vui khi được hỗ trợ anh/chị ạ! Chúc anh/chị mọi điều suôn sẻ. Em chào tạm biệt anh/chị!",
    "Tuyệt vời, chúc bạn áp dụng thông tin thật tốt vào học tập nha! Cảm ơn bạn và hẹn gặp lại bạn tại Khoa Cơ khí!",
    "Không có gì bạn ơi, đó là nhiệm vụ của Adam mà! Chúc bạn ngày càng tiến bộ và thành công nhé. Bye bye bạn!",
    "Dạ em xin cảm ơn và chúc anh/chị vạn sự như ý! Bất cứ lúc nào cần hỗ trợ, em luôn sẵn sàng đón tiếp anh/chị. Chào tạm biệt anh/chị ạ!",
]

FAREWELL_THANKS_BY_PART: dict[DayPart, list[str]] = {
    DayPart.MORNING: [
        "Dạ em cảm ơn anh/chị ạ! Chúc anh/chị một ngày tốt lành và mọi việc hanh thông. Hẹn gặp lại anh/chị sau ạ!",
        "Dạ vâng ạ! Rất vui được đồng hành cùng bạn hôm nay. Chúc bạn ngày mới may mắn, hẹn sớm gặp lại bạn nhé!",
        "Dạ không có gì ạ! Rất vui vì đã cung cấp đầy đủ thông tin cho bạn. Chúc bạn một ngày thật tuyệt vời và hẹn gặp lại bạn nhé!",
        "Dạ em cảm ơn anh/chị rất nhiều! Chúc anh/chị buổi sáng tràn đầy năng lượng và làm việc hiệu quả. Tạm biệt anh/chị ạ!",
        "Dạ vâng, cảm ơn bạn nhiều nhé! Chúc bạn một ngày tràn ngập niềm vui và tiếng cười. Hẹn gặp lại bạn sớm!",
    ],
    DayPart.NOON: [
        "Dạ em cảm ơn anh/chị ạ! Chúc anh/chị dùng bữa trưa ngon miệng và nghỉ trưa thật thoải mái. Tạm biệt anh/chị ạ!",
        "Rất vui được giải đáp thắc mắc cho bạn hôm nay! Chúc bạn buổi trưa vui vẻ và nạp đầy năng lượng nhé. Tạm biệt bạn!",
        "Dạ em rất vui được hỗ trợ anh/chị! Chúc anh/chị nghỉ trưa khỏe khoắn và hẹn gặp lại anh/chị nhé!",
        "Cảm ơn bạn nhiều nhé! Chúc bạn buổi trưa ngon miệng và học tập thật tốt. Hẹn gặp lại bạn sau!",
    ],
    DayPart.AFTERNOON: [
        "Dạ em cảm ơn anh/chị ạ! Chúc anh/chị có một buổi chiều làm việc thật hiệu quả. Hẹn gặp lại anh/chị vào dịp tới!",
        "Dạ vâng ạ, cảm ơn anh/chị đã tin tưởng hỏi em! Chúc anh/chị một buổi chiều thật suôn sẻ và an vui. Tạm biệt anh/chị!",
        "Rất vui được hỗ trợ bạn hôm nay! Chúc bạn buổi chiều học tập thật tốt và đạt kết quả cao nhé. Tạm biệt bạn!",
        "Dạ em cảm ơn anh/chị rất nhiều! Chúc anh/chị một buổi chiều thư thái và nhiều niềm vui. Hẹn gặp lại anh/chị ạ!",
    ],
    DayPart.EVENING: [
        "Dạ em cảm ơn anh/chị ạ! Chúc anh/chị một buổi tối ấm áp, thư giãn và về nhà an toàn. Tạm biệt anh/chị ạ!",
        "Rất vui vì đã giúp được bạn! Chúc bạn buổi tối vui vẻ và nghỉ ngơi thoải mái nhé. Hẹn gặp lại bạn sau!",
        "Dạ em cảm ơn anh/chị rất nhiều ạ! Chúc anh/chị buổi tối bình an bên gia đình. Em chào tạm biệt anh/chị!",
        "Cảm ơn bạn đã trò chuyện cùng Adam! Chúc bạn buổi tối nhẹ nhàng và về cẩn thận nha. Tạm biệt bạn!",
        "Dạ vâng, rất vui được hỗ trợ anh/chị! Chúc anh/chị một buổi tối thật dễ chịu và nhiều sức khỏe. Hẹn gặp lại anh/chị ạ!",
    ],
    DayPart.LATE_NIGHT: [
        "Dạ em cảm ơn anh/chị ạ! Khuya rồi, anh/chị về cẩn thận và nghỉ ngơi sớm nhé. Em chào tạm biệt anh/chị!",
        "Rất vui vì đã hỗ trợ được bạn! Giờ cũng khuya rồi, chúc bạn ngủ ngon và giữ gìn sức khỏe nha. Tạm biệt bạn!",
        "Dạ em cảm ơn anh/chị rất nhiều! Đêm đã khuya, chúc anh/chị nghỉ ngơi thật ngon giấc. Hẹn gặp lại anh/chị ạ!",
        "Cảm ơn bạn đã trò chuyện cùng Adam! Khuya rồi, bạn nhớ nghỉ sớm cho khỏe nhé. Chúc bạn ngủ ngon, tạm biệt bạn!",
        "Dạ vâng ạ, em rất vui được giúp anh/chị! Chúc anh/chị về nhà bình an và ngủ thật ngon giấc. Tạm biệt anh/chị ạ!",
    ],
}

# Nhóm B: Tạm biệt đơn thuần ("Tạm biệt", "Bye bye", "Đi đây", v.v.)
FAREWELL_STANDARD_NEUTRAL: list[str] = [
    "Tạm biệt bạn! Khi nào có thắc mắc gì về Khoa Cơ khí IUH thì cứ quay lại tìm Adam nhé!",
    "Dạ em chào tạm biệt anh/chị ạ! Chúc anh/chị vạn sự như ý và hẹn gặp lại anh/chị lần sau!",
    "Chào bạn nhé! Chúc bạn có những giờ học tập và nghiên cứu thật thú vị tại IUH. Hẹn gặp lại!",
    "Bye bạn nha! Chúc bạn luôn vui vẻ và thành công trên con đường học tập tại IUH!",
    "Dạ vâng, chào tạm biệt anh/chị ạ! Rất mong sẽ sớm được gặp lại anh/chị tại Khoa Cơ khí.",
    "Chào tạm biệt bạn nhé! Cần thông tin gì thêm thì cứ đến gặp Adam bất cứ lúc nào nha!",
    "Bye bye bạn! Chúc bạn luôn giữ vững tinh thần nhiệt huyết của sinh viên Cơ khí nhé!",
    "Dạ vâng, em chào tạm biệt anh/chị ạ! Chúc anh/chị công việc thuận buồm xuôi gió!",
    "Tạm biệt bạn nha! Hẹn gặp lại bạn trong những hoạt động sôi nổi sắp tới của Khoa Cơ khí!",
    "Chào bạn nhé! Chúc bạn luôn đạt kết quả xuất sắc trong học kỳ này nha. Hẹn gặp lại!",
    "Bye bạn! Hãy tiếp tục phát huy tinh thần sáng tạo kỹ thuật nhé. Hẹn gặp lại bạn sau!",
]

FAREWELL_STANDARD_BY_PART: dict[DayPart, list[str]] = {
    DayPart.MORNING: [
        "Dạ chào tạm biệt bạn nhé! Chúc bạn một ngày thật nhiều niềm vui và hẹn gặp lại bạn nha!",
        "Bye bye bạn nha! Chúc bạn một ngày học tập và làm việc thật hiệu quả và tràn đầy năng lượng!",
        "Dạ vâng, tạm biệt anh/chị! Chúc anh/chị ngày mới an lành, hẹn gặp lại anh/chị nhé!",
        "Dạ em chào tạm biệt anh/chị ạ! Chúc anh/chị nhiều sức khỏe và có một ngày thật tốt lành!",
        "Dạ chào anh/chị ạ! Em xin phép chào tạm biệt và chúc anh/chị buổi sáng thật an lành!",
    ],
    DayPart.NOON: [
        "Dạ em chào tạm biệt anh/chị ạ! Chúc anh/chị nghỉ trưa thoải mái và dùng bữa ngon miệng nhé!",
        "Tạm biệt bạn nhé! Rất vui được trò chuyện cùng bạn hôm nay. Chúc bạn buổi trưa vui vẻ nha!",
        "Dạ vâng, tạm biệt anh/chị! Chúc anh/chị có giờ nghỉ trưa thật thư giãn và hẹn gặp lại ạ!",
        "Bye bye bạn! Chúc bạn ăn trưa ngon miệng và nạp đầy năng lượng nhé. Hẹn gặp lại!",
    ],
    DayPart.AFTERNOON: [
        "Dạ em chào tạm biệt anh/chị! Chúc anh/chị một buổi chiều thật thư thái và ấm áp. Hẹn gặp lại anh/chị!",
        "Dạ em chào tạm biệt anh/chị ạ! Rất vui được phục vụ anh/chị hôm nay. Chúc anh/chị buổi chiều thuận lợi nhé!",
        "Tạm biệt bạn! Chúc bạn về cẩn thận và có một buổi chiều thật nhiều niềm vui nhé!",
        "Bye bye bạn nha! Chúc bạn buổi chiều học tập và làm việc thật hiệu quả. Hẹn gặp lại!",
    ],
    DayPart.EVENING: [
        "Dạ em chào tạm biệt anh/chị ạ! Chúc anh/chị một buổi tối thật bình an và thư thái. Hẹn gặp lại anh/chị!",
        "Tạm biệt bạn nhé! Chúc bạn buổi tối vui vẻ, ấm áp và về nhà an toàn nha!",
        "Dạ vâng, em chào tạm biệt anh/chị! Chúc anh/chị buổi tối nghỉ ngơi thoải mái và hẹn gặp lại anh/chị ạ!",
        "Bye bye bạn nha! Chúc bạn một buổi tối thật nhẹ nhàng và nhiều niềm vui. Hẹn gặp lại!",
        "Dạ chào tạm biệt anh/chị ạ! Tối rồi, anh/chị di chuyển cẩn thận nhé. Hẹn gặp lại anh/chị lần sau!",
    ],
    DayPart.LATE_NIGHT: [
        "Dạ em chào tạm biệt anh/chị ạ! Khuya rồi, anh/chị về cẩn thận và nghỉ ngơi sớm nhé!",
        "Tạm biệt bạn nhé! Đêm đã khuya, chúc bạn về an toàn và ngủ thật ngon giấc nha!",
        "Dạ vâng, em chào tạm biệt anh/chị! Chúc anh/chị ngủ ngon và giữ gìn sức khỏe. Hẹn gặp lại anh/chị ạ!",
        "Bye bye bạn nha! Khuya rồi, bạn nghỉ sớm đi nhé. Chúc bạn ngủ ngon và hẹn gặp lại!",
        "Dạ chào tạm biệt anh/chị ạ! Đêm khuya thanh vắng, chúc anh/chị một giấc ngủ thật ngon và bình an!",
    ],
}

# Alias tương thích ngược cho toàn bộ kho câu thoại
GREETING_RESPONSES: list[str] = GREETING_NEUTRAL + list(
    chain.from_iterable(GREETING_BY_PART.values())
)
FAREWELL_THANKS_RESPONSES: list[str] = FAREWELL_THANKS_NEUTRAL + list(
    chain.from_iterable(FAREWELL_THANKS_BY_PART.values())
)
FAREWELL_STANDARD_RESPONSES: list[str] = FAREWELL_STANDARD_NEUTRAL + list(
    chain.from_iterable(FAREWELL_STANDARD_BY_PART.values())
)


# Bộ nhớ vị trí câu đã dùng gần nhất theo từng (loại, buổi) để không lặp lại câu trước đó
_last_indices: dict[str, int] = {}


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


def _select_for_time(
    kind: str,
    by_part: dict[DayPart, list[str]],
    neutral: list[str],
    now: datetime | None = None,
) -> str:
    """Chọn câu thoại từ bucket đúng buổi + pool trung tính (hoặc chỉ trung tính nếu đồng hồ chưa tin cậy)."""
    ctx = get_time_context(now)
    if ctx.reliable:
        candidates = by_part.get(ctx.part, []) + neutral
        pool_key = f"{kind}:{ctx.part.value}"
    else:
        candidates = neutral
        pool_key = f"{kind}:neutral"
    return _select_non_repeating(candidates, pool_key)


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
    for bw in BYEWORDS_NORMALIZED:
        if bw in norm:
            return True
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
    if any(marker in norm for marker in TECHNICAL_AND_DOMAIN_MARKERS):
        return False
    has_greeting_word = any(
        re.search(r'\b' + re.escape(gp) + r'\b', norm) if len(gp.split()) == 1 else gp in norm
        for gp in GREETING_PATTERNS
    )
    if not has_greeting_word:
        has_greeting_word = bool(re.search(r'\bchao\b', norm))
    return has_greeting_word


def get_wake_greeting(now: datetime | None = None) -> str:
    """Trả về câu chào đánh thức cố định theo buổi (tối ưu hit TTS cache)."""
    ctx = get_time_context(now)
    if not ctx.reliable:
        return WAKE_GREETING_NEUTRAL
    return WAKE_GREETING_BY_PART.get(ctx.part, WAKE_GREETING_NEUTRAL)


def get_social_farewell_response(question: str, now: datetime | None = None) -> str:
    """Trả về câu tạm biệt phù hợp khung giờ hiện tại từ kho câu thoại phong phú."""
    norm_q = normalize_search_text(question)
    if has_thanks_intent(question) or "du thong tin" in norm_q or "xong" in norm_q:
        return _select_for_time(
            "farewell_thanks",
            FAREWELL_THANKS_BY_PART,
            FAREWELL_THANKS_NEUTRAL,
            now=now,
        )
    return _select_for_time(
        "farewell_standard",
        FAREWELL_STANDARD_BY_PART,
        FAREWELL_STANDARD_NEUTRAL,
        now=now,
    )


def get_social_greeting_response(question: str = "", now: datetime | None = None) -> str:
    """Trả về câu xin chào phù hợp khung giờ hiện tại từ kho câu thoại phong phú."""
    return _select_for_time(
        "greeting",
        GREETING_BY_PART,
        GREETING_NEUTRAL,
        now=now,
    )
