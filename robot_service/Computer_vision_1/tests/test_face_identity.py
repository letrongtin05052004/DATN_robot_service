import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from face_identity import FaceIdentity, MODEL_NAME


class FaceIdentityTests(unittest.TestCase):
    def setUp(self):
        # Mock descriptors exercise matching logic, not real face accuracy.
        self.identity = FaceIdentity.__new__(FaceIdentity)
        self.identity.recognizer = object()
        self.identity.templates = {}
        self.a, self.b = np.eye(128)[:2]

    def test_same_person_returns_after_gap_but_stranger_has_distinct_id(self):
        status, ids = self.identity.identify([self.a], 0)
        self.assertEqual(status, "ok")
        owner = ids[0]
        self.assertEqual(self.identity.identify([], 1), ("ok", []))
        self.assertEqual(self.identity.identify([self.a], 45), ("ok", [owner]))
        status, ids = self.identity.identify([self.b, self.a], 46)
        self.assertEqual(status, "ok")
        self.assertNotEqual(ids[0], owner)
        self.assertEqual(ids[1], owner)

    def test_ttl_and_capacity(self):
        old = self.identity.identify([self.a], 0)[1][0]
        self.assertNotEqual(self.identity.identify([self.a], 60)[1][0], old)
        self.identity.templates.clear()
        for vector in np.eye(128)[:16]:
            self.assertEqual(self.identity.identify([vector], 0)[0], "ok")
        self.assertEqual(self.identity.identify([np.eye(128)[16]], 1), ("ambiguous", []))

    def test_invalid_and_duplicate_detections_do_not_refresh_templates(self):
        self.identity.identify([self.a], 0)
        for features in ([None], [np.full(128, np.nan)], [np.zeros(128)],
                         [np.ones(2)], [self.a, self.a]):
            self.assertEqual(self.identity.identify(features, 10), ("ambiguous", []))
            self.assertEqual(next(iter(self.identity.templates.values()))[1], 0)

    def test_ambiguous_margin_and_borderline_match(self):
        self.identity.templates = {"a": (self.a, 0), "b": (self.b, 0)}
        self.assertEqual(self.identity.identify([self.a + self.b], 1), ("ambiguous", []))
        vector = 0.34 * self.a + (1 - 0.34 ** 2) ** 0.5 * np.eye(128)[2]
        self.assertEqual(self.identity.identify([vector], 1), ("ambiguous", []))

    def test_missing_model_fails_closed(self):
        identity = FaceIdentity(Path(__file__).with_name("not_present.onnx"))
        self.assertEqual(identity.identify([self.a], 0), ("unavailable", []))

    def test_pinned_native_model_loads(self):
        model = Path(__file__).resolve().parents[1] / MODEL_NAME
        if not model.exists():
            self.skipTest("SFace asset absent; runtime fails closed")
        identity = FaceIdentity(model)
        self.assertIsNotNone(identity.recognizer)
        feature = identity.recognizer.feature(np.zeros((112, 112, 3), dtype=np.uint8))
        self.assertEqual(feature.size, 128)
        self.assertTrue(np.isfinite(feature).all())
        landmarks = [SimpleNamespace(x=0.5, y=0.5)] * 468
        for indices, x, y in (((33, 133), 0.35, 0.4), ((362, 263), 0.65, 0.4),
                              ((1,), 0.5, 0.55), ((61,), 0.4, 0.7), ((291,), 0.6, 0.7)):
            for index in indices:
                landmarks[index] = SimpleNamespace(x=x, y=y)
        frame = np.zeros((112, 112, 3), dtype=np.uint8)
        aligned_feature = identity.feature(frame, landmarks, (20, 20, 70, 80), 1.0)
        self.assertEqual(aligned_feature.size, 128)
        self.assertTrue(np.isfinite(aligned_feature).all())
        self.assertIsNone(identity.feature(frame, landmarks, (20, 20, 70, 80), 0.5))


if __name__ == "__main__":
    unittest.main()
