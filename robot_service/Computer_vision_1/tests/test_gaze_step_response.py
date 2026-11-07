import unittest
import math
import sys
from pathlib import Path

# Add parent directory to path so gaze_tracking can be imported
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from gaze_tracking import GazeSignalProcessor


class TestGazeStepResponse(unittest.TestCase):
    def test_step_response_faster_convergence_without_overshoot(self):
        """Chứng minh alpha 0.42 hội tụ nhanh hơn baseline 0.34, không overshoot và bounded [-1, 1]."""
        baseline_alpha = 0.34
        new_alpha = 0.42
        target_step = 0.70

        proc_baseline = GazeSignalProcessor(alpha=baseline_alpha, dead_zone=0.06, max_amplitude=0.85, send_hz=12.0)
        proc_new = GazeSignalProcessor(alpha=new_alpha, dead_zone=0.06, max_amplitude=0.85, send_hz=15.0)

        # Đưa cả 2 về trạng thái 0
        proc_baseline.update(0.0, 0.0, now=0.0)
        proc_new.update(0.0, 0.0, now=0.0)

        threshold_95 = 0.95 * target_step
        baseline_frames_to_settle = None
        new_frames_to_settle = None

        new_max_x = 0.0

        for frame in range(1, 30):
            t = frame * 0.05
            sample_base = proc_baseline.update(target_step, 0.0, now=t)
            sample_new = proc_new.update(target_step, 0.0, now=t)

            new_max_x = max(new_max_x, sample_new.x)

            # Kiểm tra bounded trong [-1, 1] và <= max_amplitude
            self.assertGreaterEqual(sample_new.x, -1.0)
            self.assertLessEqual(sample_new.x, 0.85)

            # Kiểm tra không có overshoot: sample_new.x không được vượt quá target_step
            self.assertLessEqual(sample_new.x, target_step + 1e-6, f"Overshoot detected at frame {frame}")

            if baseline_frames_to_settle is None and sample_base.x >= threshold_95:
                baseline_frames_to_settle = frame

            if new_frames_to_settle is None and sample_new.x >= threshold_95:
                new_frames_to_settle = frame

        self.assertIsNotNone(baseline_frames_to_settle)
        self.assertIsNotNone(new_frames_to_settle)

        # Hội tụ nhanh hơn: số frame đạt 95% ít hơn baseline
        self.assertLess(new_frames_to_settle, baseline_frames_to_settle)
        expected_steady = proc_new._apply_dead_zone(target_step)
        self.assertAlmostEqual(new_max_x, expected_steady, places=2)


if __name__ == "__main__":
    unittest.main()
