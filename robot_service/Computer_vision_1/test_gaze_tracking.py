import unittest

from gaze_tracking import FaceTargetSelector, GazeSignalProcessor


class FaceTargetSelectorTests(unittest.TestCase):
    def test_prefers_largest_face_then_keeps_target_when_order_changes(self):
        selector = FaceTargetSelector()
        small_left = (40, 100, 80, 80)
        large_right = (380, 80, 180, 180)
        self.assertEqual(selector.select([small_left, large_right], 640, 480), 1)
        moved_target = (370, 85, 175, 175)
        self.assertEqual(selector.select([moved_target, small_left], 640, 480), 0)

    def test_speaker_hint_has_highest_priority(self):
        selector = FaceTargetSelector()
        large_left = (20, 80, 240, 240)
        speaking_right = (480, 140, 80, 80)
        self.assertEqual(
            selector.select([large_left, speaking_right], 640, 480, speaker_x=0.65),
            1,
        )


class GazeSignalProcessorTests(unittest.TestCase):
    def test_applies_ema_dead_zone_and_amplitude_limit(self):
        gaze = GazeSignalProcessor(alpha=0.5, dead_zone=0.1, max_amplitude=0.8)
        first = gaze.update(0.05, -0.05, now=0.0)
        self.assertEqual((first.x, first.y), (0.0, 0.0))
        second = gaze.update(3.0, -3.0, now=0.1)
        self.assertLessEqual(abs(second.x), 0.8)
        self.assertLessEqual(abs(second.y), 0.8)

    def test_limits_updates_to_configured_rate_but_emits_transitions(self):
        gaze = GazeSignalProcessor(send_hz=12.0)
        self.assertTrue(gaze.update(0.2, 0.1, now=0.0).should_emit)
        self.assertFalse(gaze.update(0.2, 0.1, now=0.02).should_emit)
        self.assertTrue(gaze.update(0.2, 0.1, now=0.09).should_emit)
        self.assertTrue(gaze.missing(now=0.10).should_emit)
        self.assertFalse(gaze.missing(now=0.11).should_emit)


if __name__ == "__main__":
    unittest.main()
