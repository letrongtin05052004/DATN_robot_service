import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:fake_async/fake_async.dart';
import 'package:apptest/adam/adam_face_engine.dart';
import 'package:apptest/adam/autonomous_face_behavior.dart';
import 'package:apptest/services/robot_socket_service.dart';
import 'package:apptest/widgets/subtitle_widget.dart';

void main() {
  group('Subtitle Segment Sync & Audio ACK Alignment Tests (Track C)', () {
    late AdamFaceEngine engine;
    late RobotSocketService service;

    setUp(() {
      engine = AdamFaceEngine();
      service = RobotSocketService(engine: engine);
    });

    tearDown(() {
      service.dispose();
      engine.dispose();
    });

    test('Pre-published subtitle is buffered and NOT displayed before ACK playing', () {
      const msgId = 'seg_buffer_1';
      const text = 'Khoa Công nghệ Cơ khí Trường Đại học Công nghiệp TP.HCM (IUH).';

      service.handleIncomingMessage(
        '{"type":"subtitle","text":"$text","message_id":"$msgId","typing":false}',
      );

      // Must be recorded in readySubtitles buffer
      expect(service.readySubtitles[msgId], text);
      // Screen subtitle MUST NOT display this pre-published text yet
      expect(service.subtitleNotifier.value?.text, isNot(text));
      expect(service.activePlaybackMessageId, isNull);
      expect(engine.isSpeaking, isFalse);
    });

    test('ACK playing activates progression without full flash and finalizes single completion on played', () {
      const msgId = 'seg_play_full_1';
      const text = 'Chương trình đào tạo ngành Cơ điện tử kết hợp cơ khí, điện tử và công nghệ thông tin.';

      // Pre-publish
      service.handleIncomingMessage(
        '{"type":"subtitle","text":"$text","message_id":"$msgId","typing":false}',
      );
      expect(service.readySubtitles[msgId], text);

      // ACK playing arrives from Pi
      service.handleIncomingMessage(
        '{"type":"mouth","active":true,"message_id":"$msgId","duration_ms":3500}',
      );

      expect(engine.isSpeaking, isTrue);
      expect(service.activePlaybackMessageId, msgId);
      expect(service.subtitleNotifier.value?.messageId, msgId);
      expect(service.subtitleNotifier.value?.typing, isTrue);
      expect(service.subtitleNotifier.value?.text, isNot(text),
          reason: 'Full segment text must not flash immediately on ACK playing');
      expect(service.isProgressionTimerActive, isTrue,
          reason: 'Progression timer must be active');

      // ACK played arrives
      service.handleIncomingMessage(
        '{"type":"mouth","active":false,"message_id":"$msgId"}',
      );
      expect(engine.isSpeaking, isFalse);
      expect(service.subtitleNotifier.value?.text, text);
      expect(service.subtitleNotifier.value?.typing, isFalse);
      expect(service.isProgressionTimerActive, isFalse);
    });

    test('ACK played produces exact single completion (typing=false) and is idempotent on duplicate ACK', () {
      const msgId = 'seg_single_comp_1';
      const text = 'Adam có thể hỗ trợ giải đáp các thắc mắc về tuyển sinh.';

      service.handleIncomingMessage(
        '{"type":"subtitle","text":"$text","message_id":"$msgId"}',
      );
      service.handleIncomingMessage(
        '{"type":"mouth","active":true,"message_id":"$msgId","duration_ms":2000}',
      );

      expect(service.activePlaybackMessageId, msgId);
      expect(service.subtitleNotifier.value?.typing, isTrue);

      int notifyCount = 0;
      void listener() {
        notifyCount++;
      }

      service.subtitleNotifier.addListener(listener);

      // ACK played arrives
      service.handleIncomingMessage(
        '{"type":"mouth","active":false,"message_id":"$msgId"}',
      );

      expect(engine.isSpeaking, isFalse);
      expect(service.subtitleNotifier.value?.text, text);
      expect(service.subtitleNotifier.value?.typing, isFalse,
          reason: 'Subtitle should finalize to typing=false upon ACK played');
      expect(service.activePlaybackMessageId, isNull);
      expect(service.readySubtitles.containsKey(msgId), isFalse);
      final countAfterPlayed = notifyCount;
      expect(countAfterPlayed, 1, reason: 'Single completion event must be emitted');

      // Stale / duplicate ACK played for the same message_id arrives
      service.handleIncomingMessage(
        '{"type":"mouth","active":false,"message_id":"$msgId"}',
      );

      expect(notifyCount, countAfterPlayed,
          reason: 'Duplicate ACK played must NOT emit repeated completion events');
      expect(service.subtitleNotifier.value?.text, text);
      expect(service.subtitleNotifier.value?.typing, isFalse);

      service.subtitleNotifier.removeListener(listener);
    });

    test('Out-of-order arrival: ACK playing arrives BEFORE subtitle -> buffers and renders full caption on played', () {
      const msgId = 'seg_ooo_1';
      const text = 'Thứ tự gói tin đảo chiều được xử lý an toàn.';

      // 1. Pi ACK playing arrives first
      service.handleIncomingMessage(
        '{"type":"mouth","active":true,"message_id":"$msgId","duration_ms":2500}',
      );

      expect(engine.isSpeaking, isFalse,
          reason: 'Mouth must not open without subtitle text');
      expect(service.pendingMouthActiveIds.contains(msgId), isTrue);
      expect(service.activeSpeakingIds.isEmpty, isTrue);

      // 2. Subtitle arrives later
      service.handleIncomingMessage(
        '{"type":"subtitle","text":"$text","message_id":"$msgId"}',
      );

      expect(engine.isSpeaking, isTrue);
      expect(service.pendingMouthActiveIds.contains(msgId), isFalse);
      expect(service.activeSpeakingIds.contains(msgId), isTrue);
      expect(service.activePlaybackMessageId, msgId);
      expect(service.subtitleNotifier.value?.messageId, msgId);
      expect(service.subtitleNotifier.value?.typing, isTrue);

      // 3. Complete
      service.handleIncomingMessage(
        '{"type":"mouth","active":false,"message_id":"$msgId"}',
      );
      expect(engine.isSpeaking, isFalse);
      expect(service.subtitleNotifier.value?.text, text);
      expect(service.subtitleNotifier.value?.typing, isFalse);
    });

    test('Multi-segment sequence: Segment B pre-published during Segment A playback does not clobber Segment A', () {
      const msgA = 'seg_multi_A';
      const textA = 'Đây là câu thứ nhất của câu trả lời.';
      const msgB = 'seg_multi_B';
      const textB = 'Và đây là câu thứ hai nối tiếp câu thứ nhất.';

      // Pre-publish A and play A
      service.handleIncomingMessage('{"type":"subtitle","text":"$textA","message_id":"$msgA"}');
      service.handleIncomingMessage('{"type":"mouth","active":true,"message_id":"$msgA","duration_ms":2000}');

      expect(service.subtitleNotifier.value?.messageId, msgA);
      expect(service.subtitleNotifier.value?.typing, isTrue);

      // Pre-publish B while A is still playing
      service.handleIncomingMessage('{"type":"subtitle","text":"$textB","message_id":"$msgB"}');
      expect(service.readySubtitles[msgB], textB);

      // Screen MUST remain showing Seg A!
      expect(service.subtitleNotifier.value?.messageId, msgA);
      expect(service.subtitleNotifier.value?.typing, isTrue);

      // Seg A played
      service.handleIncomingMessage('{"type":"mouth","active":false,"message_id":"$msgA"}');
      service.handleIncomingMessage('{"type":"speaking","value":false}');

      expect(service.subtitleNotifier.value?.messageId, msgA);
      expect(service.subtitleNotifier.value?.text, textA);
      expect(service.subtitleNotifier.value?.typing, isFalse);

      // Seg B starts playing
      service.handleIncomingMessage('{"type":"mouth","active":true,"message_id":"$msgB","duration_ms":2500}');
      service.handleIncomingMessage('{"type":"speaking","value":true}');

      expect(engine.isSpeaking, isTrue);
      expect(service.subtitleNotifier.value?.messageId, msgB);
      expect(service.subtitleNotifier.value?.typing, isTrue);

      // Stale terminal ACK for Seg A arrives while Seg B is playing
      service.handleIncomingMessage('{"type":"mouth","active":false,"message_id":"$msgA"}');

      // MUST NOT overwrite Seg B!
      expect(service.subtitleNotifier.value?.messageId, msgB);
      expect(service.subtitleNotifier.value?.typing, isTrue);
      expect(engine.isSpeaking, isTrue);

      // Seg B played
      service.handleIncomingMessage('{"type":"mouth","active":false,"message_id":"$msgB"}');
      service.handleIncomingMessage('{"type":"speaking","value":false}');

      expect(engine.isSpeaking, isFalse);
      expect(service.subtitleNotifier.value?.messageId, msgB);
      expect(service.subtitleNotifier.value?.text, textB);
      expect(service.subtitleNotifier.value?.typing, isFalse);
    });

    test('Clear subtitle cancels playback and suppresses completion on mouth false', () {
      const msgId = 'seg_cancelled_1';
      const text = 'Câu này sẽ bị hủy do lỗi truyền phát.';

      service.handleIncomingMessage('{"type":"subtitle","text":"$text","message_id":"$msgId"}');
      service.handleIncomingMessage('{"type":"mouth","active":true,"message_id":"$msgId","duration_ms":3000}');

      expect(service.activePlaybackMessageId, msgId);
      expect(service.subtitleNotifier.value?.typing, isTrue);
      expect(engine.isSpeaking, isTrue);

      // Failure on Pi -> backend sends clear subtitle
      service.handleIncomingMessage('{"type":"subtitle","text":"","message_id":"$msgId"}');

      expect(service.subtitleNotifier.value?.text, '');
      expect(service.activePlaybackMessageId, isNull);
      expect(engine.isSpeaking, isFalse);

      // Terminal mouth false arrives for cancelled segment
      service.handleIncomingMessage('{"type":"mouth","active":false,"message_id":"$msgId"}');

      expect(service.subtitleNotifier.value?.text, isNot(text),
          reason: 'Cancelled segment must not finalize to original text on mouth false');
    });

    test('Interruption (abort/stop/error) clears active speaking and finalizes typing immediately', () {
      const msgId = 'seg_interrupted_1';
      const text = 'Đang phát thì bị người dùng ngắt lời...';

      service.handleIncomingMessage('{"type":"subtitle","text":"$text","message_id":"$msgId"}');
      service.handleIncomingMessage('{"type":"mouth","active":true,"message_id":"$msgId","duration_ms":3000}');
      service.handleIncomingMessage('{"type":"speaking","value":true}');

      expect(engine.isSpeaking, isTrue);
      expect(service.subtitleNotifier.value?.typing, isTrue);

      service.handleIncomingMessage('{"type":"stop"}');

      expect(engine.isSpeaking, isFalse);
      expect(service.activeSpeakingIds.isEmpty, isTrue);
      expect(service.activePlaybackMessageId, isNull);
      expect(service.subtitleNotifier.value?.typing, isFalse);
      expect(engine.activityContext, FaceActivityContext.listening);
    });

    test('In-session 5s reminder integrates cleanly: does NOT fire between intermediate segments, fires after last segment', () {
      fakeAsync((async) {
        service.handleIncomingMessage('{"type":"state","listening":true,"conversation_active":true}');
        service.handleIncomingMessage('{"type":"gaze","face_detected":true,"x":0.0,"y":0.0}');

        const msg1 = 'seg_turn_1';
        const text1 = 'Đoạn 1 của câu trả lời.';
        const msg2 = 'seg_turn_2';
        const text2 = 'Đoạn 2 là đoạn kết thúc câu trả lời.';

        // Segment 1 plays
        service.handleIncomingMessage('{"type":"subtitle","text":"$text1","message_id":"$msg1"}');
        service.handleIncomingMessage('{"type":"mouth","active":true,"message_id":"$msg1","duration_ms":1000}');

        // Pre-publish segment 2 while 1 is playing
        service.handleIncomingMessage('{"type":"subtitle","text":"$text2","message_id":"$msg2"}');

        // Segment 1 finishes
        service.handleIncomingMessage('{"type":"mouth","active":false,"message_id":"$msg1"}');
        service.handleIncomingMessage('{"type":"speaking","value":false}');

        // 5s timer must NOT be active because segment 2 is pending in readySubtitles
        expect(service.isInSessionReminderTimerActive, isFalse);

        // Segment 2 plays
        service.handleIncomingMessage('{"type":"mouth","active":true,"message_id":"$msg2","duration_ms":1000}');
        service.handleIncomingMessage('{"type":"speaking","value":true}');

        // Segment 2 finishes (final segment of turn)
        service.handleIncomingMessage('{"type":"mouth","active":false,"message_id":"$msg2"}');
        service.handleIncomingMessage('{"type":"speaking","value":false}');

        // Now 5s reminder timer MUST be active!
        expect(service.isInSessionReminderTimerActive, isTrue);
        expect(service.isInSessionReminderActive, isFalse);

        async.elapse(const Duration(seconds: 5));

        expect(service.isInSessionReminderActive, isTrue);
        expect(service.subtitleNotifier.value?.color, RobotSocketService.inSessionReminderColor);
        expect(service.subtitleNotifier.value?.text, RobotSocketService.defaultInSessionReminderText);
      });
    });
  });

  testWidgets('SubtitleWidget renders full segment text and transitions to pink reminder via AnimatedSwitcher', (tester) async {
    final engine = AdamFaceEngine();
    final service = RobotSocketService(engine: engine);

    try {
      await tester.pumpWidget(
        MaterialApp(
          home: Scaffold(
            body: SubtitleWidget(subtitleNotifier: service.subtitleNotifier),
          ),
        ),
      );

      service.handleIncomingMessage('{"type":"state","conversation_active":true}');
      service.handleIncomingMessage('{"type":"gaze","face_detected":true,"x":0.0,"y":0.0}');

      const segId = 'widget_sync_1';
      const text = 'Chào mừng bạn đến với Khoa Công nghệ Cơ khí!';

      service.handleIncomingMessage('{"type":"subtitle","text":"$text","message_id":"$segId"}');
      service.handleIncomingMessage('{"type":"mouth","active":true,"message_id":"$segId","duration_ms":2000}');

      await tester.pump();
      await tester.pump(const Duration(milliseconds: 160)); // AnimatedSwitcher fade

      expect(service.subtitleNotifier.value?.typing, isTrue,
          reason: 'SubtitleWidget is actively progressing with typing=true during playback');

      // Finish segment
      service.handleIncomingMessage('{"type":"mouth","active":false,"message_id":"$segId"}');
      await tester.pump();
      await tester.pump(const Duration(milliseconds: 160));

      expect(find.text(text), findsOneWidget,
          reason: 'SubtitleWidget must render full segment text without cursor upon ACK played');

      // Chờ 5 giây không có lời nói mới để kích hoạt nhắc nhở hồng trong phiên
      for (int i = 0; i < 55; i++) {
        await tester.pump(const Duration(milliseconds: 100));
      }
      await tester.pump(const Duration(milliseconds: 160));

      expect(service.isInSessionReminderActive, isTrue);
      final reminder = find.text(RobotSocketService.defaultInSessionReminderText);
      expect(reminder, findsOneWidget);
      expect(tester.widget<Text>(reminder).style?.color, const Color(0xFFFF007F));
    } finally {
      await tester.pumpWidget(const SizedBox.shrink());
      service.dispose();
      engine.dispose();
      await tester.pump(const Duration(milliseconds: 160));
    }
  });
}
