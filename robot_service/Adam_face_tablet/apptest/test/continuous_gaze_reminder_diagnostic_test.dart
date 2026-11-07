import 'package:fake_async/fake_async.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:apptest/adam/adam_face_engine.dart';
import 'package:apptest/services/robot_socket_service.dart';

void main() {
  test('5s reminder fires despite continuous face-only gaze every 80ms', () {
    fakeAsync((async) {
      final engine = AdamFaceEngine();
      final service = RobotSocketService(engine: engine);
      try {
        service.handleIncomingMessage('{"type":"state","conversation_active":true}');
        const gaze = '{"type":"gaze","face_detected":true,"x":0.0,"y":0.0}';
        service.handleIncomingMessage(gaze);
        service.handleIncomingMessage('{"type":"subtitle","text":"Câu trả lời đã phát.","message_id":"diagnostic_answer"}');
        service.handleIncomingMessage('{"type":"mouth","active":true,"message_id":"diagnostic_answer","duration_ms":1000}');
        service.handleIncomingMessage('{"type":"mouth","active":false,"message_id":"diagnostic_answer"}');
        service.handleIncomingMessage('{"type":"speaking","value":false}');
        expect(service.isInSessionReminderTimerActive, isTrue);
        expect(engine.isSpeaking, isFalse);

        var activeAt4s96 = false;
        var activeAt5s04 = false;
        for (var tick = 1; tick <= 113; tick++) {
          async.elapse(const Duration(milliseconds: 80));
          service.handleIncomingMessage(gaze); // No speech, gesture, session change or face loss.
          if (tick == 62) activeAt4s96 = service.isInSessionReminderActive; // 4.96s
          if (tick == 63) activeAt5s04 = service.isInSessionReminderActive; // 5.04s
        }
        expect(activeAt4s96, isFalse,
            reason: 'Face-only gaze must not shorten the 5s deadline after playback.');
        expect(activeAt5s04, isTrue,
            reason: 'Face-only gaze must not reset the 5s deadline after playback.');
        expect(service.isInSessionReminderActive, isTrue);
        expect(service.subtitleNotifier.value?.text, RobotSocketService.defaultInSessionReminderText);
      } finally {
        service.dispose();
        engine.dispose();
      }
    });
  });
}
