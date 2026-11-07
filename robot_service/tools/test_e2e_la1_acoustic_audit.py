"""Offline stdlib checks; no ADB, SSH, playback or runtime mutation."""
import tempfile
import json
import time
import unittest
from unittest.mock import patch
from pathlib import Path
from types import SimpleNamespace

import e2e_la1_acoustic_run as wrapper


START = "2026-10-13T16:00:00+07:00"
CLOCK = {"tablet_clock_offset_s": 0.0, "clock_uncertainty_s": 0.0}


def log(at, text):
    return f"10-13 {at} 123 123 I flutter: [RobotSocket] {text}\n"


class AcousticAuditTest(unittest.TestCase):
    def test_post_wait_failure_preserves_snapshot_and_never_reads_pre_wait(self):
        for failure in ("original", "logcat"):
            with self.subTest(failure=failure), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                trial = root / "S1"
                trial.mkdir()
                backend, voice = root / "backend.log", root / "voice.log"
                backend.touch()
                voice.touch()
                pre_wait = trial / "tablet_logcat_full.txt"
                pre_wait.write_text(log("16:00:08.000",
                                        "In-session listening reminder activated (#FF007F)."))
                original_result = {"started": START, "raw_stt": "original STT", "gain": 0.7,
                                   "tablet_evidence": {"logcat_full_file": str(pre_wait)},
                                   "reminder": {"activated": False}}
                sink = {"dir": trial}

                def original():
                    self.assertEqual(json.loads((trial / "original_result.json").read_text()),
                                     original_result)  # Snapshot exists BEFORE post-wait capture.
                    if failure == "original":
                        raise RuntimeError("original capture failed")
                    return {"device_id": "tablet", "logcat_full_file": str(pre_wait)}

                def run(*args):
                    if "logcat" in args:
                        raise RuntimeError("post-wait logcat failed")
                    return SimpleNamespace(stdout="")

                runner = SimpleNamespace(
                    BACKEND_LOG=backend, VOICE_LOG=voice, PI="offline", run=run,
                    get_adb_cmd=lambda: "adb", collect_adb_evidence=original,
                    collect=lambda *args, **kwargs: json.loads(json.dumps(original_result)))
                runner.collect_adb_evidence = wrapper.make_adb_evidence(runner, sink)
                read_text = Path.read_text

                def guarded_read(path, *args, **kwargs):
                    self.assertNotEqual(path, pre_wait, "Pre-wait file must not be read for post-wait audit")
                    return read_text(path, *args, **kwargs)

                with patch.object(Path, "read_text", guarded_read):
                    result = wrapper.collect_trial(runner, "S1", "offline", root, sink, {"atempo": None})
                    self.assertEqual(json.loads((trial / "original_result.json").read_text()), original_result)
                audit = result["derived_audit"]
                self.assertIn("failed", audit["capture"]["logcat_full_error"])
                self.assertNotIn("logcat_full_file", audit["capture"])
                self.assertIsNone(audit["raw_sources"]["tablet"])
                self.assertEqual(audit["reminder_activated_lines"], [])
                self.assertEqual(audit["current_trial_lines"], 0)
                self.assertEqual(pre_wait.read_text(), log("16:00:08.000",
                                                          "In-session listening reminder activated (#FF007F)."))

    def test_post_wait_capture_includes_late_completed(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            backend, voice = root / "backend.log", root / "voice.log"
            backend.touch()
            voice.touch()
            sink = {"dir": root}
            commands = []
            late = False
            early = log("16:00:01.000", 'Subtitle buffered: msg_id=seg1 text="Full answer"')
            completed = log("16:00:10.000", 'Subtitle completed: msg_id=seg1 text="Full answer"')

            def run(*args):
                commands.append(args)
                if "date" in args:
                    return SimpleNamespace(stdout=str(time.time()))
                return SimpleNamespace(stdout=early + (completed if late else "")
                                       if "logcat" in args else
                                       "Sent ACK status=played message_id=seg1")

            runner = SimpleNamespace(
                BACKEND_LOG=backend, VOICE_LOG=voice, PI="offline",
                run=run, get_adb_cmd=lambda: "adb",
                collect_adb_evidence=lambda: {"device_id": "tablet", "available": True})
            runner.collect_adb_evidence = wrapper.make_adb_evidence(runner, sink)

            def collect(*args, **kwargs):
                nonlocal late
                runner.collect_adb_evidence()  # Before base runner's reminder wait.
                backend.write_text("[msg_id=seg1] PUBACK timeout (attempt 1/3).")
                late = True  # Simulate terminal evidence arriving during reminder wait.
                return {"started": START, "message_ids": [], "subtitle": {"exactness": "unknown"},
                        "reminder": {"activated": False}}

            runner.collect = collect
            result = wrapper.collect_trial(runner, "S1", "offline", root, sink, {"atempo": None})
            self.assertEqual(result["subtitle"], {"exactness": "unknown"})
            self.assertEqual(result["reminder"], {"activated": False})
            segment = result["derived_audit"]["segments"][0]
            self.assertTrue(segment["completed"])
            self.assertTrue(segment["played"])
            self.assertNotIn("completed:", (root / "S1/tablet_logcat_full.txt").read_text())
            self.assertIn("completed:", (root / "S1/tablet_logcat_post_wait.txt").read_text())
            for command in commands:
                if "logcat" in command:
                    self.assertEqual(command[-4:], ("-s", "flutter:V", "RobotSocket:V", "*:S"))
                    self.assertNotIn("-t", command)

    def test_old_reminder_ignored(self):
        tablet = log("15:59:59.999", "In-session listening reminder activated (#FF007F).")
        tablet += "undated In-session listening reminder activated (#FF007F).\n"
        audit = wrapper.audit_trial({"started": START}, "", "", tablet, CLOCK)
        self.assertEqual(audit["reminder_activated_lines"], [])
        current = log("16:00:08.000", "In-session listening reminder activated (#FF007F).")
        self.assertEqual(len(wrapper.audit_trial({"started": START}, "", "", tablet + current, CLOCK)
                             ["reminder_activated_lines"]), 1)
        self.assertEqual(wrapper.audit_trial({}, "", "", current, CLOCK)["reminder_activated_lines"], [])
        skewed = log("16:00:05.000", "In-session listening reminder activated (#FF007F).")
        skewed += log("16:00:14.000", "In-session listening reminder activated (#FF007F).")
        skew_clock = {"tablet_clock_offset_s": 6.0, "clock_uncertainty_s": 0.03}
        self.assertEqual(wrapper.audit_trial({"started": START}, "", "", skewed, skew_clock)
                         ["reminder_activated_lines"], [skewed.splitlines()[1]])
        for unknown_clock in ({}, {"tablet_clock_offset_s": float("nan"), "clock_uncertainty_s": 0}):
            self.assertEqual(wrapper.audit_trial({"started": START}, "", "", current, unknown_clock)
                             ["reminder_activated_lines"], [])
        old_december = "12-31 23:59:59.000 I flutter: In-session listening reminder activated (#FF007F)."
        self.assertEqual(wrapper.audit_trial({"started": "2026-01-01T00:00:00+07:00"},
                                             "", "", old_december, CLOCK)["reminder_activated_lines"], [])

    def test_failed_attempt_included_without_published_marker(self):
        backend = "[seq=1] [msg_id=failed1] PUBACK timeout (attempt 1/3)."
        audit = wrapper.audit_trial({"started": START, "message_ids": []}, backend,
                                    "Sent ACK status=played message_id=failed1", "", CLOCK)
        self.assertEqual([s["message_id"] for s in audit["segments"]], ["failed1"])
        self.assertTrue(audit["segments"][0]["played"])
        self.assertFalse(audit["segments"][0]["completed"])

    def test_full_progress_is_not_completed_or_lost_caption(self):
        tablet = log("16:00:01.000", 'Subtitle buffered: msg_id=seg1 text="Full answer"')
        tablet += log("16:00:02.000", 'Subtitle progress: msg_id=seg1 text="Full"')
        tablet += log("16:00:03.000", 'Subtitle progress: msg_id=seg1 text="Full answer"')
        audit = wrapper.audit_trial({"started": START}, "[msg_id=seg1] Published", "", tablet, CLOCK)
        segment = audit["segments"][0]
        self.assertTrue(segment["full_progress"])
        self.assertFalse(segment["completed"])
        self.assertFalse(segment["played"])
        self.assertEqual(audit["verdict"], "COLLECT_ONLY")


if __name__ == "__main__":
    unittest.main()
