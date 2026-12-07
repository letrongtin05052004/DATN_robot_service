import unittest
from gesture_detector import GestureDetector, GestureType

class TestGestureDetector(unittest.TestCase):
    def setUp(self):
        self.detector = GestureDetector()
        
    def test_no_event_on_noise(self):
        # Single frame spikes shouldn't trigger
        events = self.detector.update({'mouthSmileLeft': 1.0, 'mouthSmileRight': 1.0}, 0.0)
        self.assertEqual(len(events), 0)
        events = self.detector.update({'mouthSmileLeft': 0.0, 'mouthSmileRight': 0.0}, 0.1)
        self.assertEqual(len(events), 0)

    def test_smile_sustained_triggers(self):
        events = self.detector.update({'mouthSmileLeft': 1.0, 'mouthSmileRight': 1.0}, 0.0)
        self.assertEqual(len(events), 0)
        events = self.detector.update({'mouthSmileLeft': 1.0, 'mouthSmileRight': 1.0}, 0.1)
        self.assertEqual(len(events), 0)
        events = self.detector.update({'mouthSmileLeft': 1.0, 'mouthSmileRight': 1.0}, 0.2)
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0].gesture, GestureType.SMILE)

    def test_blink_both_eyes(self):
        # Only one eye
        self.detector.update({'eyeBlinkLeft': 1.0, 'eyeBlinkRight': 0.0}, 0.0)
        events = self.detector.update({'eyeBlinkLeft': 1.0, 'eyeBlinkRight': 0.0}, 0.1)
        self.assertEqual(len(events), 0) # No blink
        
        self.detector.reset()
        # Both eyes
        self.detector.update({'eyeBlinkLeft': 1.0, 'eyeBlinkRight': 1.0}, 0.0)
        events = self.detector.update({'eyeBlinkLeft': 1.0, 'eyeBlinkRight': 1.0}, 0.1)
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0].gesture, GestureType.BLINK)

    def test_wink_asymmetric(self):
        # Left wink
        self.detector.update({'eyeBlinkLeft': 1.0, 'eyeBlinkRight': 0.1}, 0.0)
        self.detector.update({'eyeBlinkLeft': 1.0, 'eyeBlinkRight': 0.1}, 0.1)
        events = self.detector.update({'eyeBlinkLeft': 1.0, 'eyeBlinkRight': 0.1}, 0.2)
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0].gesture, GestureType.WINK)

    def test_cooldown_prevents_repeat(self):
        self.detector.update({'mouthSmileLeft': 1.0, 'mouthSmileRight': 1.0}, 0.0)
        self.detector.update({'mouthSmileLeft': 1.0, 'mouthSmileRight': 1.0}, 0.1)
        events = self.detector.update({'mouthSmileLeft': 1.0, 'mouthSmileRight': 1.0}, 0.2)
        self.assertEqual(len(events), 1) # Triggered
        
        # Drop below threshold to reset state
        self.detector.update({'mouthSmileLeft': 0.0, 'mouthSmileRight': 0.0}, 0.3)
        
        # Smile again within cooldown
        self.detector.update({'mouthSmileLeft': 1.0, 'mouthSmileRight': 1.0}, 0.4)
        self.detector.update({'mouthSmileLeft': 1.0, 'mouthSmileRight': 1.0}, 0.5)
        events2 = self.detector.update({'mouthSmileLeft': 1.0, 'mouthSmileRight': 1.0}, 0.6)
        self.assertEqual(len(events2), 0) # Suppressed

    def test_cooldown_allows_after_expiry(self):
        self.detector.update({'mouthSmileLeft': 1.0, 'mouthSmileRight': 1.0}, 0.0)
        self.detector.update({'mouthSmileLeft': 1.0, 'mouthSmileRight': 1.0}, 0.1)
        events = self.detector.update({'mouthSmileLeft': 1.0, 'mouthSmileRight': 1.0}, 0.2)
        self.assertEqual(len(events), 1) # Triggered
        
        # Drop below threshold to reset state
        self.detector.update({'mouthSmileLeft': 0.0, 'mouthSmileRight': 0.0}, 0.3)
        
        # Smile again after cooldown (smile_cooldown = 2.0)
        self.detector.update({'mouthSmileLeft': 1.0, 'mouthSmileRight': 1.0}, 2.4)
        self.detector.update({'mouthSmileLeft': 1.0, 'mouthSmileRight': 1.0}, 2.5)
        events2 = self.detector.update({'mouthSmileLeft': 1.0, 'mouthSmileRight': 1.0}, 2.6)
        self.assertEqual(len(events2), 1) # Allowed

    def test_seq_monotonic(self):
        # Trigger smile
        self.detector.update({'mouthSmileLeft': 1.0, 'mouthSmileRight': 1.0}, 0.0)
        self.detector.update({'mouthSmileLeft': 1.0, 'mouthSmileRight': 1.0}, 0.1)
        ev1 = self.detector.update({'mouthSmileLeft': 1.0, 'mouthSmileRight': 1.0}, 0.2)[0]
        
        # Trigger blink
        self.detector.update({'eyeBlinkLeft': 1.0, 'eyeBlinkRight': 1.0}, 0.3)
        ev2 = self.detector.update({'eyeBlinkLeft': 1.0, 'eyeBlinkRight': 1.0}, 0.4)[0]
        
        self.assertGreater(ev2.seq, ev1.seq)
        
    def test_missing_blendshapes(self):
        # Empty dict should be fine
        events = self.detector.update({}, 0.0)
        self.assertEqual(len(events), 0)

    def test_hysteresis(self):
        # Go above ON threshold (0.55)
        self.detector.update({'mouthSmileLeft': 0.6, 'mouthSmileRight': 0.6}, 0.0)
        self.detector.update({'mouthSmileLeft': 0.6, 'mouthSmileRight': 0.6}, 0.1)
        events = self.detector.update({'mouthSmileLeft': 0.6, 'mouthSmileRight': 0.6}, 0.2)
        self.assertEqual(len(events), 1) # Triggered
        
        # Drop below ON but above OFF (0.35). State should remain active
        self.detector.update({'mouthSmileLeft': 0.4, 'mouthSmileRight': 0.4}, 3.0)
        self.detector.update({'mouthSmileLeft': 0.4, 'mouthSmileRight': 0.4}, 3.1)
        events2 = self.detector.update({'mouthSmileLeft': 0.4, 'mouthSmileRight': 0.4}, 3.2)
        self.assertEqual(len(events2), 0)
        
        # Drop below OFF
        self.detector.update({'mouthSmileLeft': 0.2, 'mouthSmileRight': 0.2}, 3.3)
        # Now we can trigger again
        self.detector.update({'mouthSmileLeft': 0.6, 'mouthSmileRight': 0.6}, 3.4)
        self.detector.update({'mouthSmileLeft': 0.6, 'mouthSmileRight': 0.6}, 3.5)
        events3 = self.detector.update({'mouthSmileLeft': 0.6, 'mouthSmileRight': 0.6}, 3.6)
        self.assertEqual(len(events3), 1)

    def test_session_id_included_in_events(self):
        detector = GestureDetector(session_id="session_test_123")
        self.assertEqual(detector.session_id, "session_test_123")
        detector.update({'mouthSmileLeft': 1.0, 'mouthSmileRight': 1.0}, 0.0)
        detector.update({'mouthSmileLeft': 1.0, 'mouthSmileRight': 1.0}, 0.1)
        events = detector.update({'mouthSmileLeft': 1.0, 'mouthSmileRight': 1.0}, 0.2)
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0].session_id, "session_test_123")

    def test_session_id_reset_allows_new_session(self):
        detector = GestureDetector(session_id="sess_a")
        detector.update({'eyeBlinkLeft': 1.0, 'eyeBlinkRight': 1.0}, 0.0)
        ev1 = detector.update({'eyeBlinkLeft': 1.0, 'eyeBlinkRight': 1.0}, 0.1)[0]
        self.assertEqual(ev1.seq, 1)

        detector.reset(new_session_id="sess_b")
        self.assertEqual(detector.session_id, "sess_b")
        detector.update({'eyeBlinkLeft': 1.0, 'eyeBlinkRight': 1.0}, 1.0)
        ev2 = detector.update({'eyeBlinkLeft': 1.0, 'eyeBlinkRight': 1.0}, 1.1)[0]
        self.assertEqual(ev2.session_id, "sess_b")
        self.assertEqual(ev2.seq, 1)

    def test_reset_without_new_session_preserves_monotonic_seq(self):
        """Face loss / IMX500 idle reset must keep seq monotonic within the same session_id."""
        detector = GestureDetector(session_id="sess_persist")

        # 1. Fire 3 gestures: smile, blink, wink
        detector.update({'mouthSmileLeft': 1.0, 'mouthSmileRight': 1.0}, 0.0)
        detector.update({'mouthSmileLeft': 1.0, 'mouthSmileRight': 1.0}, 0.1)
        ev1 = detector.update({'mouthSmileLeft': 1.0, 'mouthSmileRight': 1.0}, 0.2)[0]
        self.assertEqual(ev1.seq, 1)

        detector.update({'eyeBlinkLeft': 1.0, 'eyeBlinkRight': 1.0}, 0.3)
        ev2 = detector.update({'eyeBlinkLeft': 1.0, 'eyeBlinkRight': 1.0}, 0.4)[0]
        self.assertEqual(ev2.seq, 2)

        detector.update({'eyeBlinkLeft': 1.0, 'eyeBlinkRight': 0.0}, 0.5)
        detector.update({'eyeBlinkLeft': 1.0, 'eyeBlinkRight': 0.0}, 0.6)
        ev3 = detector.update({'eyeBlinkLeft': 1.0, 'eyeBlinkRight': 0.0}, 0.7)[0]
        self.assertEqual(ev3.seq, 3)

        # 2. Simulate face loss / IMX500 idle reset (no new_session_id)
        detector.reset()
        self.assertEqual(detector.session_id, "sess_persist")
        self.assertEqual(detector.last_seq, 3)

        # 3. Subsequent blink & wink must advance seq strictly above 3
        detector.update({'eyeBlinkLeft': 1.0, 'eyeBlinkRight': 1.0}, 1.0)
        ev4 = detector.update({'eyeBlinkLeft': 1.0, 'eyeBlinkRight': 1.0}, 1.1)[0]
        self.assertEqual(ev4.gesture, GestureType.BLINK)
        self.assertEqual(ev4.session_id, "sess_persist")
        self.assertEqual(ev4.seq, 4)

        detector.update({'eyeBlinkLeft': 0.0, 'eyeBlinkRight': 1.0}, 1.2)
        detector.update({'eyeBlinkLeft': 0.0, 'eyeBlinkRight': 1.0}, 1.3)
        ev5 = detector.update({'eyeBlinkLeft': 0.0, 'eyeBlinkRight': 1.0}, 1.4)[0]
        self.assertEqual(ev5.gesture, GestureType.WINK)
        self.assertEqual(ev5.session_id, "sess_persist")
        self.assertEqual(ev5.seq, 5)

    def test_reset_with_same_session_id_preserves_seq(self):
        detector = GestureDetector(session_id="sess_same")
        detector.update({'eyeBlinkLeft': 1.0, 'eyeBlinkRight': 1.0}, 0.0)
        ev1 = detector.update({'eyeBlinkLeft': 1.0, 'eyeBlinkRight': 1.0}, 0.1)[0]
        self.assertEqual(ev1.seq, 1)

        detector.reset(new_session_id="sess_same")
        detector.update({'eyeBlinkLeft': 1.0, 'eyeBlinkRight': 1.0}, 1.0)
        ev2 = detector.update({'eyeBlinkLeft': 1.0, 'eyeBlinkRight': 1.0}, 1.1)[0]
        self.assertEqual(ev2.session_id, "sess_same")
        self.assertEqual(ev2.seq, 2)

