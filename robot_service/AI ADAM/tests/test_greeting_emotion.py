import ast
import os
import unittest


class GreetingEmotionTests(unittest.TestCase):
    def test_greeting_uses_welcoming_emotion(self):
        backend_path = os.path.join(
            os.path.dirname(__file__), "..", "robot_backend.py"
        )
        with open(backend_path, "r", encoding="utf-8") as f:
            source = f.read()

        tree = ast.parse(source)

        greeting_found = False
        welcoming_found = False

        for node in ast.walk(tree):
            if isinstance(node, ast.Compare):
                # Look for query == "__greeting__"
                for comparator in node.comparators:
                    if (
                        isinstance(comparator, ast.Constant)
                        and comparator.value == "__greeting__"
                    ):
                        greeting_found = True

            if isinstance(node, ast.Call):
                func = getattr(node.func, "attr", None)
                if func == "speak_text":
                    for keyword in node.keywords:
                        if (
                            keyword.arg == "emotion_before"
                            and isinstance(keyword.value, ast.Constant)
                            and keyword.value.value == "WELCOMING"
                        ):
                            welcoming_found = True

        self.assertTrue(
            greeting_found, "query == '__greeting__' check not found"
        )
        self.assertTrue(
            welcoming_found,
            "speak_text with emotion_before='WELCOMING' not found in robot_backend.py",
        )


if __name__ == "__main__":
    unittest.main()
