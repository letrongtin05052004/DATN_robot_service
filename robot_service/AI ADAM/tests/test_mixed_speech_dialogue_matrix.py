"""Ma trận 5 cặp câu ngắn/dài: repair STT thật + routing thật, không fake LLM semantic."""
import unittest

from src.db_tools import route_structured_tool_query
from src.retrieval import classify_query_intent
from src.voice_listener import repair_stt_semantic

# (câu ngắn, câu dài cùng ý, token bắt buộc còn nguyên, route kỳ vọng None)
PAIRS = [
    (
        "Raspberry Pi là gì?",
        "Em cho anh biết Raspberry Pi là gì và dùng để làm gì trong robot tự hành?",
        ("Raspberry Pi",),
        True,
    ),
    (
        "cài app cho điện thoại Redmi chạy Android",
        "Anh muốn cài app Android trên điện thoại Redmi để điều khiển robot qua Bluetooth",
        ("Redmi", "Android"),
        True,
    ),
    (
        "Cơ điện tử và Tự động hóa khác nhau thế nào?",
        "Theo anh, nên chọn ngành Cơ điện tử hay Tự động hóa cho công việc chế tạo máy?",
        ("Cơ điện tử", "Tự động hóa"),
        False,
    ),
    (
        "PLC dùng làm gì?",
        "Trong dây chuyền tự động hóa, PLC dùng làm gì và nối với thiết bị nào?",
        ("PLC",),
        True,
    ),
    (
        "Cho anh hỏi học phí và học bổng ngành Cơ điện tử?",
        "Cho anh hỏi học phí ngành Cơ điện tử bao nhiêu và học bổng xét thế nào?",
        ("học phí", "học bổng"),
        True,
    ),
]


def repair(raw):
    return repair_stt_semantic(raw, alternatives=[raw], confidence=0.9)


class MatchedPairTests(unittest.TestCase):
    def test_short_and_long_keep_same_intent_without_truncation(self):
        for short, long, must_keep, _route_none in PAIRS:
            short_r, long_r = repair(short), repair(long)
            self.assertEqual(short_r["raw_stt"], short)
            self.assertEqual(long_r["raw_stt"], long)
            for raw, result in ((short, short_r), (long, long_r)):
                self.assertFalse(result["needs_clarification"], raw)
                self.assertEqual(result["normalized_query"], raw.strip(), raw)
                for token in must_keep:
                    self.assertIn(token, result["normalized_query"], raw)
            # Câu dài không bị ép/cắt thành câu ngắn.
            self.assertGreaterEqual(
                len(long_r["normalized_query"]), len(short_r["normalized_query"]), short
            )
            self.assertEqual(
                classify_query_intent(short_r["normalized_query"]),
                classify_query_intent(long_r["normalized_query"]),
                short,
            )
            self.assertEqual(classify_query_intent(long_r["normalized_query"]), "semantic", long)

    def test_routing_equal_for_both_lengths(self):
        for short, long, _must_keep, route_none in PAIRS:
            short_route = route_structured_tool_query(short)
            long_route = route_structured_tool_query(long)
            self.assertEqual(short_route is None, long_route is None, short)
            if route_none:
                self.assertIsNone(short_route, short)
                self.assertIsNone(long_route, long)
            else:
                # Phân tích ngành đi SQLite thật cho cả hai độ dài, không hạ cấp câu dài.
                self.assertEqual(short_route.get("tool_name"), long_route.get("tool_name"), short)


class NegativeGuardTests(unittest.TestCase):
    def test_redmi_robot_tech_without_phone_context_clarifies_not_pi(self):
        raw = "Redmi robot dùng GPIO điều khiển"
        result = repair(raw)
        self.assertEqual(result["raw_stt"], raw)
        self.assertTrue(result["needs_clarification"])
        self.assertEqual(result["normalization_confidence"], 0.0)
        self.assertNotIn("Raspberry Pi", result["normalized_query"])

    def test_plc_question_not_rewritten_to_raspberry_pi(self):
        raw = "PLC dùng làm gì trong robot tự hành?"
        result = repair(raw)
        self.assertEqual(result["normalized_query"], raw)
        self.assertIn("PLC", result["normalized_query"])
        self.assertNotIn("Raspberry Pi", result["normalized_query"])


if __name__ == "__main__":
    unittest.main()
