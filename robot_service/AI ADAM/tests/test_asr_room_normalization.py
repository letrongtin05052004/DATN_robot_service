import pytest
from src.assistant import normalize_asr_text, clean_voice_input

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
