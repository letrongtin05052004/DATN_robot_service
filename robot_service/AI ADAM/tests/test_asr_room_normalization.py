import unicodedata
import pytest
from src.assistant import normalize_asr_text, clean_voice_input
from src.speech_terms import canon_khoa

def test_room_normalization_variations():
    cases = [
        # 1. Direct standard names
        ("Cho em hỏi phòng X03.01A nằm ở đâu trong trường IUH?", "Cho em hỏi phòng X03.01A nằm ở đâu trong trường IUH?"),
        # 2. Spoken numbers
        ("phòng X không ba chấm không một A ở đâu", "phòng X03.01A ở đâu"),
        # 3. B/Đ phonetic confusion
        ("phòng ít 03.01đ là phòng của ai", "phòng X03.01B là phòng của ai"),
        ("phòng X03.01 đ là phòng nào", "phòng X03.01B là phòng nào"),
        ("phòng X03.01 d là phòng nào", "phòng X03.01B là phòng nào"),
        ("phòng X03.02, B là phòng nào", "phòng X03.02B là phòng nào"),
        # 4. Spoken phonetic A: 'ba', 'ây', '3'
        ("phòng làm việc ít hơn 3.02, A đặt ở tầng mấy", "phòng làm việc X03.02A đặt ở tầng mấy"),
        ("phòng X03.02, ba ở đâu", "phòng X03.02A ở đâu"),
        ("phòng X03.02 ây ở đâu", "phòng X03.02A ở đâu"),
        # 5. Rooms without suffix: MUST PRESERVE trailing whitespace!
        ("phòng thí nghiệm X03.03 chuyên về mảng kỹ thuật gì?", "phòng thí nghiệm X03.03 chuyên về mảng kỹ thuật gì?"),
        ("phòng X03.05 thực hành nội dung gì?", "phòng X03.05 thực hành nội dung gì?"),
        ("phòng X03.04 nằm ở đâu?", "phòng X03.04 nằm ở đâu?"),
        # 6. Misheard 'còn' / 'phần' before room / lab
        ("vị trí còn ít hơn 3.02B Khoa Cơ khí là ở đâu?", "vị trí phòng X03.02B Khoa Cơ khí là ở đâu?"),
        ("còn ít hơn 3.05 thực hành nội dung gì vậy bạn?", "phòng X03.05 thực hành nội dung gì vậy bạn?"),
        ("phần X03.01A nằm ở đâu", "phòng X03.01A nằm ở đâu"),
        # 7. Separated spaces: X 03 . 02 B
        ("phòng X 03 . 02 B", "phòng X03.02B"),
        ("phòng X03 . 02 A", "phòng X03.02A"),
        # 8. Stutter 'phòng phòng'
        ("phòng phòng thí nghiệm tự động hóa", "phòng thí nghiệm tự động hóa"),
    ]
    for inp, expected in cases:
        norm = normalize_asr_text(inp)
        assert norm == expected, f"Failed on input: {inp!r} -> Got: {norm!r}, Expected: {expected!r}"


def test_canon_khoa_academic_positives_and_idempotency():
    positive_cases = [
        ("cho em hỏi kho cơ khí ở đâu", "cho em hỏi khoa cơ khí ở đâu"),
        ("Kho công nghệ cơ khí có mấy ngành", "Khoa công nghệ cơ khí có mấy ngành"),
        ("văn phòng kho nằm ở tầng mấy", "văn phòng khoa nằm ở tầng mấy"),
        ("phòng giáo vụ kho ở đâu", "phòng giáo vụ khoa ở đâu"),
        ("trưởng kho cơ khí là ai", "trưởng khoa cơ khí là ai"),
        ("trưởng kho là ai?", "trưởng khoa là ai?"),
        ("phó trưởng kho phụ trách học vụ", "phó trưởng khoa phụ trách học vụ"),
        ("phòng làm việc của trưởng kho ở đâu", "phòng làm việc của trưởng khoa ở đâu"),
        ("website của kho là gì", "website của khoa là gì"),
        ("sinh viên trong kho học mấy năm", "sinh viên trong khoa học mấy năm"),
        ("kho cơ khí tuyển sinh hàng năm bao nhiêu chỉ tiêu", "khoa cơ khí tuyển sinh hàng năm bao nhiêu chỉ tiêu"),
        ("kho cơ khí có thiết bị thực hành gì", "khoa cơ khí có thiết bị thực hành gì"),
    ]
    for raw_inp, expected_norm in positive_cases:
        once = canon_khoa(raw_inp)
        twice = canon_khoa(once)
        assert once == twice, f"canon_khoa must be idempotent: {once!r} != {twice!r}"
        assert once == expected_norm, f"Expected {expected_norm!r}, got {once!r}"
        assert "khoa" in normalize_asr_text(raw_inp).lower()
        assert "khoa" in clean_voice_input(raw_inp).lower()


def test_canon_khoa_industrial_and_nfd_negatives_untouched():
    negative_cases = [
        "xuất kho phôi thép cho xưởng thực hành",
        "nhà kho của xưởng cơ khí ở đâu",
        "nhà kho cơ khí",
        "xuất kho cơ khí",
        "nhập kho cơ khí",
        "tồn kho cơ khí",
        "thủ kho cơ khí là ai",
        "kho chế tạo máy còn phôi không",
        "kho cơ khí còn hàng không",
        "kho vật tư còn dao phay không",
        "kho dụng cụ và kho thiết bị",
        "kho linh kiện điện tử",
        "hệ thống kho tự động và kho thông minh",
        "kiểm tra tồn kho nguyên liệu",
        "thủ kho xưởng cơ khí",
        "trưởng kho vật tư của nhà máy",
        "kho mình còn phôi nhôm không",
        "môn dung sai lắp ghép này khó không",
        "sinh viên khóa K19 làm khóa luận tốt nghiệp",
        "nghiên cứu khoa học sinh viên",
    ]
    for sentence in negative_cases:
        nfc_out = canon_khoa(sentence)
        assert nfc_out == unicodedata.normalize("NFC", sentence), f"Corrupted negative case: {sentence!r} -> {nfc_out!r}"
        # Test NFD decomposed input ("khó", "khô", "khóa" decomposed into kho + combining mark)
        nfd_input = unicodedata.normalize("NFD", sentence)
        nfd_out = canon_khoa(nfd_input)
        assert nfd_out == unicodedata.normalize("NFC", sentence), f"Corrupted NFD input: {sentence!r} -> {nfd_out!r}"

