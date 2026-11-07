"""Ordering invariant test for camera ack notify callback.

Invariant: notify callback must run BEFORE the handler mutates the ack
cache / turn-segment status and before it signals the ack & playback
waiters, so consumers never observe terminal state before the mouth ID
is enqueued. MQTT I/O mocked; no threads, sleeps or network.
"""

import json
import threading
import unittest
from collections import OrderedDict
from types import SimpleNamespace
from unittest import mock

from src import camera_server

ACK_TOPIC = camera_server.config.MQTT_AUDIO_ACK_TOPIC


class CameraAckOrderingTest(unittest.TestCase):
    def test_cancel_request_targets_pending_ids_without_forging_terminal_ack(self):
        segments = [{'message_id':'active','status':'playing'},
                    {'message_id':'queued','status':'queued'},
                    {'message_id':'finished','status':'played'}]
        client = mock.MagicMock()
        with mock.patch.object(camera_server, '_CURRENT_TURN_SEGMENTS', segments), \
             mock.patch.object(camera_server, '_MQTT_CLIENT', client), \
             mock.patch.object(camera_server, '_ACK_RESULTS', OrderedDict()) as results:
            ids = camera_server.cancel_turn_audio()
            self.assertEqual(ids, ['active','queued'])
            self.assertTrue(segments[0]['cancel_requested'])
            self.assertEqual(segments[0]['status'], 'playing')
            self.assertFalse(results)
            packet = json.loads(client.publish.call_args.args[1])
            self.assertEqual(packet, {'status':'cancel','message_ids':ids})
            self.assertEqual(client.publish.call_args.kwargs['qos'], 1)

    def test_cancelled_playback_keeps_terminal_status_without_waiting(self):
        segments = [{'message_id': 'cancelled-segment', 'status': 'playing'}]
        with mock.patch.object(camera_server, '_CURRENT_TURN_SEGMENTS', segments), \
             mock.patch.object(camera_server, '_ACK_RESULTS', {'cancelled-segment': {'status': 'cancelled'}}), \
             mock.patch.object(camera_server.threading, 'Event') as event:
            self.assertFalse(camera_server.wait_for_turn_audio_playback())
            self.assertEqual(segments[0]['status'], 'cancelled')
            event.assert_not_called()

    def test_callback_observes_pre_terminal_state(self):
        for status in ("played", "failed", "cancelled"):
            with self.subTest(status=status):
                mid = "msg-%s" % status
                ack_waiter = threading.Event()
                play_waiter = threading.Event()
                observations = []

                def cb(seen_id, seen_status):
                    observations.append(
                        {
                            "id": seen_id,
                            "status": seen_status,
                            "cache": camera_server._ACK_RESULTS[seen_id]["status"],
                            "seg": camera_server.get_turn_segments()[0]["status"],
                            "ack": ack_waiter.is_set(),
                            "play": play_waiter.is_set(),
                        }
                    )

                ack_results = OrderedDict({mid: {"status": "playing"}})
                segments = [{"message_id": mid, "status": "playing"}]
                fake_client = mock.MagicMock(name="mqtt.Client()")

                with mock.patch.object(
                    camera_server.mqtt, "Client", return_value=fake_client
                ), mock.patch.object(camera_server, "_ACK_RESULTS", ack_results), \
                     mock.patch.object(camera_server, "_CURRENT_TURN_SEGMENTS", segments), \
                     mock.patch.object(camera_server, "_AUDIO_ACK_CALLBACKS", [cb]), \
                     mock.patch.object(camera_server, "_ACTIVE_PLAYING_SEGMENTS", set()), \
                     mock.patch.object(camera_server, "STATE", dict(camera_server.STATE)), \
                     mock.patch.object(camera_server, "_MQTT_CLIENT", None), \
                     mock.patch.object(camera_server, "_RUNNING", False), \
                     mock.patch.object(camera_server, "_ACK_WAITERS", {mid: ack_waiter}), \
                     mock.patch.object(
                         camera_server, "_PLAYBACK_WAITERS", {mid: play_waiter}
                     ):
                    camera_server.run_camera()
                    fake_client.on_message(
                        None,
                        None,
                        SimpleNamespace(
                            topic=ACK_TOPIC,
                            payload=json.dumps(
                                {"message_id": mid, "status": status}
                            ).encode("utf-8"),
                        ),
                    )

                self.assertEqual(len(observations), 1, observations)
                obs = observations[0]
                self.assertEqual(obs["id"], mid)
                self.assertEqual(obs["status"], status)
                self.assertEqual(obs["cache"], "playing", obs)
                self.assertEqual(obs["seg"], "playing", obs)
                self.assertFalse(obs["ack"], obs)
                self.assertFalse(obs["play"], obs)
                self.assertEqual(ack_results[mid]["status"], status)
                self.assertEqual(segments[0]["status"], status)
                self.assertTrue(ack_waiter.is_set())
                self.assertTrue(play_waiter.is_set())


if __name__ == "__main__":
    unittest.main()
