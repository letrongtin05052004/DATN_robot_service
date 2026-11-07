import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:fake_async/fake_async.dart';
import 'package:apptest/adam/adam_emotion.dart';
import 'package:apptest/adam/adam_face_engine.dart';
import 'package:apptest/adam/autonomous_face_behavior.dart';
import 'package:apptest/services/robot_socket_service.dart';
import 'package:apptest/widgets/subtitle_widget.dart';

void main() {
  testWidgets('11 completed segments render pink reminder at 5s with gaze, then null-color answer inherits pink', (tester) async {
    final engine = AdamFaceEngine();
    final service = RobotSocketService(engine: engine);
    try {
      await tester.pumpWidget(MaterialApp(
        home: Scaffold(body: SubtitleWidget(subtitleNotifier: service.subtitleNotifier)),
      ));
      service.handleIncomingMessage('{"type":"state","conversation_active":true}');
      const gaze = '{"type":"gaze","face_detected":true,"x":0.0,"y":0.0}';
      service.handleIncomingMessage(gaze);
      for (var segment = 1; segment <= 11; segment++) {
        service.handleIncomingMessage('{"type":"subtitle","text":"Answer segment $segment","message_id":"widget_$segment"}');
        service.handleIncomingMessage('{"type":"mouth","active":true,"message_id":"widget_$segment","duration_ms":1000}');
        service.handleIncomingMessage('{"type":"mouth","active":false,"message_id":"widget_$segment"}');
      }
      await tester.pump();
      expect(find.text('Answer segment 11'), findsOneWidget);
      for (var tick = 1; tick <= 100; tick++) {
        await tester.pump(const Duration(milliseconds: 80));
        service.handleIncomingMessage(gaze);
        if (tick == 62) expect(service.isInSessionReminderActive, isFalse); // 4.96s: chưa tới hạn 5s
        if (tick == 63) expect(service.isInSessionReminderActive, isTrue); // 5.04s: đã qua hạn 5s
      }
      expect(service.isInSessionReminderActive, isTrue);
      await tester.pump(const Duration(milliseconds: 160)); // AnimatedSwitcher transition.
      final reminder = find.text(RobotSocketService.defaultInSessionReminderText);
      expect(reminder, findsOneWidget);
      expect(tester.widget<Text>(reminder).style?.color, const Color(0xFFFF007F));
      expect(find.text('Answer segment 11'), findsNothing);

      service.handleIncomingMessage('{"type":"subtitle","text":"New answer","message_id":"widget_new"}');
      service.handleIncomingMessage('{"type":"mouth","active":true,"message_id":"widget_new","duration_ms":1000}');
      service.handleIncomingMessage('{"type":"mouth","active":false,"message_id":"widget_new"}');
      expect(service.subtitleNotifier.value?.color, isNull);
      expect(service.isInSessionReminderActive, isFalse);
      await tester.pump();
      await tester.pump(const Duration(milliseconds: 160));
      final answer = find.text('New answer');
      expect(answer, findsOneWidget);
      expect(tester.widget<Text>(answer).style?.color, const Color(0xFFFF007F));
      expect(reminder, findsNothing);
    } finally {
      await tester.pumpWidget(const SizedBox.shrink());
      service.dispose();
      engine.dispose();
      await tester.pump(const Duration(milliseconds: 160));
    }
  });

  group('RobotSocketService Audio Event & Speaking Delivery Tests', () {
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

    test('Subtitle does NOT infer speaking state', () {
      // 1. Initial state
      expect(engine.isSpeaking, isFalse);
      expect(service.isSpeakingAnswer, isFalse);
      expect(service.isMouthActive, isFalse);

      // 2. Untagged subtitle with typing = true updates subtitle and sets thinking, but NOT speaking
      service.handleIncomingMessage(
        '{"type":"subtitle","text":"Cơ điện tử là sự kết hợp...","typing":true}',
      );
      expect(service.subtitleNotifier.value?.text, 'Cơ điện tử là sự kết hợp...');
      expect(service.subtitleNotifier.value?.typing, isTrue);
      expect(service.subtitleNotifier.value?.messageId, isNull);
      expect(engine.isSpeaking, isFalse, reason: 'Subtitle must never infer speaking');
      expect(service.isSpeakingAnswer, isFalse);
      expect(service.isMouthActive, isFalse);
      expect(engine.activityContext, FaceActivityContext.thinking);

      // 3. Subtitle with typing = false updates subtitle, but still NOT speaking
      service.handleIncomingMessage(
        '{"type":"subtitle","text":"Cơ điện tử là sự kết hợp giữa cơ khí và điện tử.","typing":false}',
      );
      expect(service.subtitleNotifier.value?.typing, isFalse);
      expect(engine.isSpeaking, isFalse);
      expect(engine.activityContext, FaceActivityContext.listening);

      // 4. Pre-published subtitle with message_id is buffered and NOT shown before ACK playing
      service.handleIncomingMessage(
        '{"type":"subtitle","text":"Câu chuẩn bị chưa phát...","typing":false,"message_id":"prep_msg_1"}',
      );
      expect(service.readySubtitles['prep_msg_1'], 'Câu chuẩn bị chưa phát...');
      expect(service.subtitleNotifier.value?.text, isNot('Câu chuẩn bị chưa phát...'),
          reason: 'Pre-published caption must NOT appear on screen before ACK playing');
      expect(engine.isSpeaking, isFalse);
    });

    test('speaking=true standalone event does NOT open mouth', () {
      expect(engine.isSpeaking, isFalse);
      expect(service.isSpeakingAnswer, isFalse);
      expect(service.isMouthActive, isFalse);

      // speaking event without message_id or mouth pair
      service.handleIncomingMessage('{"type":"speaking","value":true}');

      expect(engine.isSpeaking, isFalse, reason: 'Standalone speaking=true must not open mouth');
      expect(service.isSpeakingAnswer, isFalse);
      expect(service.isMouthActive, isFalse);
      expect(engine.mouthOpenness, 0.0);
    });

    test('Event ordering: subtitle -> audio playing ACK -> audio played ACK (matching message_id)', () {
      // Step 1: Subtitle arrives before/at start of segment
      service.handleIncomingMessage(
        '{"type":"subtitle","text":"Tự động hóa tập trung vào hệ thống điều khiển.","typing":true,"message_id":"seg_101"}',
      );
      expect(engine.isSpeaking, isFalse);
      expect(engine.activityContext, FaceActivityContext.thinking);
      expect(service.readySubtitles.containsKey('seg_101'), isTrue);

      // Step 2: Backend receives Pi ACK "playing" and emits mouth with matching message_id
      service.handleIncomingMessage('{"type":"mouth","active":true,"message_id":"seg_101"}');
      service.handleIncomingMessage('{"type":"speaking","value":true}');

      expect(engine.isSpeaking, isTrue, reason: 'Mouth opens when matching subtitle and mouth ACK arrive');
      expect(service.isSpeakingAnswer, isTrue);
      expect(service.isMouthActive, isTrue);
      expect(service.activeSpeakingIds.contains('seg_101'), isTrue);
      expect(engine.activityContext, FaceActivityContext.speaking);

      // Step 3: Segment finishes playback (ACK "played"), backend emits mouth off with matching message_id
      service.handleIncomingMessage('{"type":"mouth","active":false,"message_id":"seg_101"}');
      service.handleIncomingMessage('{"type":"speaking","value":false}');

      expect(engine.isSpeaking, isFalse);
      expect(service.isSpeakingAnswer, isFalse);
      expect(service.isMouthActive, isFalse);
      expect(service.activeSpeakingIds.isEmpty, isTrue);
      expect(service.readySubtitles.containsKey('seg_101'), isFalse);
      expect(engine.activityContext, FaceActivityContext.listening);
    });

    test('Inverted ordering: ACK playing arrives BEFORE subtitle -> waits and opens when subtitle arrives', () {
      // Step 1: Pi ACK playing arrives early before backend publishes subtitle
      service.handleIncomingMessage('{"type":"mouth","active":true,"message_id":"seg_early"}');
      expect(engine.isSpeaking, isFalse, reason: 'Mouth must NOT open before subtitle is ready');
      expect(service.pendingMouthActiveIds.contains('seg_early'), isTrue);
      expect(service.activeSpeakingIds.isEmpty, isTrue);

      // Step 2: Subtitle arrives with matching message_id
      service.handleIncomingMessage(
        '{"type":"subtitle","text":"Nội dung đến sau nhưng khớp ID","message_id":"seg_early","typing":true}',
      );
      expect(engine.isSpeaking, isTrue, reason: 'Mouth opens immediately when matching subtitle arrives for pending ACK');
      expect(service.pendingMouthActiveIds.contains('seg_early'), isFalse);
      expect(service.activeSpeakingIds.contains('seg_early'), isTrue);
      expect(engine.activityContext, FaceActivityContext.speaking);

      // Step 3: Clean up on finish
      service.handleIncomingMessage('{"type":"mouth","active":false,"message_id":"seg_early"}');
      expect(engine.isSpeaking, isFalse);
    });

    test('Mismatched or stale message_id does NOT open mouth', () {
      // Subtitle for seg_A arrives
      service.handleIncomingMessage(
        '{"type":"subtitle","text":"Nội dung của câu A","message_id":"seg_A"}',
      );
      expect(engine.isSpeaking, isFalse);

      // ACK arrives for completely different seg_B
      service.handleIncomingMessage('{"type":"mouth","active":true,"message_id":"seg_B"}');
      expect(engine.isSpeaking, isFalse, reason: 'Mismatched ID must not open mouth');
      expect(service.pendingMouthActiveIds.contains('seg_B'), isTrue);
      expect(service.activeSpeakingIds.isEmpty, isTrue);

      // Mouth active without message_id does NOT open mouth
      service.handleIncomingMessage('{"type":"mouth","active":true}');
      expect(engine.isSpeaking, isFalse, reason: 'Mouth active without ID must not open mouth');
    });

    test('Clear tentative subtitle with empty text closes mouth and purges pending ACK', () {
      // 1. Pending ACK arrives for seg_fail
      service.handleIncomingMessage('{"type":"mouth","active":true,"message_id":"seg_fail"}');
      expect(service.pendingMouthActiveIds.contains('seg_fail'), isTrue);

      // 2. TTS fails or empty, backend sends empty subtitle to clear tentative caption
      service.handleIncomingMessage(
        '{"type":"subtitle","text":"","message_id":"seg_fail"}',
      );
      expect(service.pendingMouthActiveIds.contains('seg_fail'), isFalse, reason: 'Empty subtitle clears pending ACK');
      expect(engine.isSpeaking, isFalse);

      // 3. Even if subtitle arrived non-empty first, clear subtitle shuts mouth immediately
      service.handleIncomingMessage(
        '{"type":"subtitle","text":"Câu chuẩn bị nói...","message_id":"seg_retry"}',
      );
      service.handleIncomingMessage('{"type":"mouth","active":true,"message_id":"seg_retry"}');
      expect(engine.isSpeaking, isTrue);

      // Backend clears tentative subtitle on publish failure
      service.handleIncomingMessage(
        '{"type":"subtitle","text":"","message_id":"seg_retry"}',
      );
      expect(engine.isSpeaking, isFalse, reason: 'Empty subtitle clears active speaking immediately');
      expect(service.activeSpeakingIds.contains('seg_retry'), isFalse);
      expect(service.readySubtitles.containsKey('seg_retry'), isFalse);
    });

    test('Interrupted long response: abort/failed/error stops speaking immediately and purges tracking', () {
      for (final interruptType in ['abort', 'pause', 'stop', 'interrupted', 'failed', 'error']) {
        // Start speaking turn with active subtitle and matching mouth
        service.handleIncomingMessage(
          '{"type":"subtitle","text":"Câu trả lời rất dài đang được phát...","typing":true,"message_id":"seg_int"}',
        );
        service.handleIncomingMessage('{"type":"mouth","active":true,"message_id":"seg_int"}');
        service.handleIncomingMessage('{"type":"speaking","value":true}');

        expect(engine.isSpeaking, isTrue);
        expect(service.isSpeakingAnswer, isTrue);
        expect(service.isMouthActive, isTrue);
        expect(service.subtitleNotifier.value?.typing, isTrue);

        // Receive interruption signal
        service.handleIncomingMessage('{"type":"$interruptType"}');

        expect(engine.isSpeaking, isFalse, reason: 'Must stop speaking immediately on $interruptType');
        expect(service.isSpeakingAnswer, isFalse);
        expect(service.isMouthActive, isFalse);
        expect(service.activeSpeakingIds.isEmpty, isTrue, reason: 'Must purge active speaking IDs on $interruptType');
        expect(service.pendingMouthActiveIds.isEmpty, isTrue, reason: 'Must purge pending mouth IDs on $interruptType');
        expect(engine.mouthOpenness, 0.0, reason: 'Mouth openness must reset to 0 immediately on $interruptType');
        expect(engine.activityContext, FaceActivityContext.listening);
        expect(service.subtitleNotifier.value?.typing, isFalse, reason: 'Subtitle typing must finalize on $interruptType');
      }
    });

    test('Interrupted response with replacement text finalizes subtitle with new text', () {
      service.handleIncomingMessage(
        '{"type":"subtitle","text":"Đang trả lời dở...","typing":true,"message_id":"seg_rep"}',
      );
      service.handleIncomingMessage('{"type":"mouth","active":true,"message_id":"seg_rep"}');

      expect(engine.isSpeaking, isTrue);
      expect(service.subtitleNotifier.value?.typing, isTrue);

      service.handleIncomingMessage(
        '{"type":"failed","text":"Có lỗi xảy ra khi phát âm thanh."}',
      );

      expect(engine.isSpeaking, isFalse);
      expect(service.subtitleNotifier.value?.text, 'Có lỗi xảy ra khi phát âm thanh.');
      expect(service.subtitleNotifier.value?.typing, isFalse);
      expect(engine.activityContext, FaceActivityContext.listening);
    });

    test('State speaking=false shuts off speaking immediately', () {
      service.handleIncomingMessage(
        '{"type":"subtitle","text":"Đang nói...","message_id":"seg_st"}',
      );
      service.handleIncomingMessage('{"type":"mouth","active":true,"message_id":"seg_st"}');
      expect(engine.isSpeaking, isTrue);

      service.handleIncomingMessage('{"type":"state","speaking":false,"conversation_active":true}');

      expect(engine.isSpeaking, isFalse);
      expect(service.isSpeakingAnswer, isFalse);
      expect(service.isMouthActive, isFalse);
      expect(service.activeSpeakingIds.isEmpty, isTrue);
      expect(engine.mouthOpenness, 0.0);
    });

    test('Disconnect while speaking shuts off speaking immediately and purges tracking', () {
      service.handleIncomingMessage(
        '{"type":"subtitle","text":"Đang nói trước khi rớt mạng...","typing":true,"message_id":"seg_disc"}',
      );
      service.handleIncomingMessage('{"type":"mouth","active":true,"message_id":"seg_disc"}');
      service.handleIncomingMessage('{"type":"speaking","value":true}');

      expect(engine.isSpeaking, isTrue);

      service.disconnect();

      expect(engine.isSpeaking, isFalse);
      expect(service.isSpeakingAnswer, isFalse);
      expect(service.isMouthActive, isFalse);
      expect(service.activeSpeakingIds.isEmpty, isTrue);
      expect(service.pendingMouthActiveIds.isEmpty, isTrue);
      expect(engine.mouthOpenness, 0.0);
      expect(service.subtitleNotifier.value?.typing, isFalse);
      expect(service.isConnected.value, isFalse);
    });

    test('Bounded memory tracking: tracking collections do not exceed 100 entries', () {
      // Add 110 different pending mouth ACKs
      for (int i = 0; i < 110; i++) {
        service.handleIncomingMessage('{"type":"mouth","active":true,"message_id":"overflow_ack_$i"}');
      }
      expect(service.pendingMouthActiveIds.length, lessThanOrEqualTo(100));
      expect(service.pendingMouthActiveIds.contains('overflow_ack_0'), isFalse, reason: 'Oldest should be evicted');
      expect(service.pendingMouthActiveIds.contains('overflow_ack_109'), isTrue, reason: 'Newest should be retained');

      // Add 110 different ready subtitles
      for (int i = 0; i < 110; i++) {
        service.handleIncomingMessage('{"type":"subtitle","text":"Sub $i","message_id":"overflow_sub_$i"}');
      }
      expect(service.readySubtitles.length, lessThanOrEqualTo(100));
      expect(service.readySubtitles.containsKey('overflow_sub_0'), isFalse, reason: 'Oldest should be evicted');
      expect(service.readySubtitles.containsKey('overflow_sub_109'), isTrue, reason: 'Newest should be retained');
    });

    test('Direct wakeword greeting lifecycle: pre-published subtitle and audio ACK sync', () {
      const greetingId = 'greet_msg_direct_1';
      const greetingText =
          'Dạ xin chào! Em là Adam, Trợ lý ảo của Khoa Công nghệ Cơ khí IUH. Em có thể giúp gì cho anh/chị hôm nay ạ?';

      // 1. Backend dispatch WELCOMING emotion on wake word
      service.handleIncomingMessage('{"type":"emotion","value":"WELCOMING"}');
      expect(engine.currentEmotion, AdamEmotion.welcoming);
      expect(engine.isSpeaking, isFalse);

      // 2. Pre-published subtitle arrives before MQTT publish
      service.handleIncomingMessage(
        '{"type":"subtitle","text":"$greetingText","color":"#00F3FF","typing":false,"message_id":"$greetingId"}',
      );
      expect(service.readySubtitles.containsKey(greetingId), isTrue);
      expect(service.subtitleNotifier.value?.text, isNot(greetingText),
          reason: 'Pre-published subtitle alone must not appear on screen before audio plays');
      expect(engine.isSpeaking, isFalse, reason: 'Pre-published subtitle alone must not open mouth before audio plays');

      // 3. Audio ACK "playing" arrives from Pi -> mouth opens immediately and starts subtitle
      service.handleIncomingMessage('{"type":"mouth","active":true,"message_id":"$greetingId"}');
      service.handleIncomingMessage('{"type":"speaking","value":true}');
      expect(engine.isSpeaking, isTrue, reason: 'Mouth must open when ACK playing arrives for ready greeting subtitle');
      expect(service.isSpeakingAnswer, isTrue);
      expect(service.isMouthActive, isTrue);
      expect(service.activeSpeakingIds.contains(greetingId), isTrue);
      expect(service.subtitleNotifier.value?.messageId, greetingId);
      expect(engine.activityContext, FaceActivityContext.speaking);

      // 4. Word-by-word typing updates subtitle while audio continues playing
      service.handleIncomingMessage(
        '{"type":"subtitle","text":"Dạ xin chào! Em là Adam...","color":"#00F3FF","typing":true,"message_id":"$greetingId"}',
      );
      expect(engine.isSpeaking, isTrue, reason: 'Mouth must remain open during word typing');
      expect(service.subtitleNotifier.value?.typing, isTrue);

      // 5. Final full subtitle with typing=false
      service.handleIncomingMessage(
        '{"type":"subtitle","text":"$greetingText","color":"#00F3FF","typing":false,"message_id":"$greetingId"}',
      );
      expect(engine.isSpeaking, isTrue, reason: 'Mouth remains open until audio playback completes');

      // 6. Audio ACK "played" arrives from Pi -> mouth closes cleanly
      service.handleIncomingMessage('{"type":"mouth","active":false,"message_id":"$greetingId"}');
      service.handleIncomingMessage('{"type":"speaking","value":false}');
      expect(engine.isSpeaking, isFalse, reason: 'Mouth must close when audio finishes playing');
      expect(service.isSpeakingAnswer, isFalse);
      expect(service.isMouthActive, isFalse);
      expect(service.activeSpeakingIds.isEmpty, isTrue);
      expect(engine.activityContext, FaceActivityContext.listening);

      // 7. Backend dispatches NORMAL emotion and updates state
      service.handleIncomingMessage('{"type":"emotion","value":"NORMAL"}');
      service.handleIncomingMessage('{"type":"state","listening":true,"conversation_active":true}');
      expect(engine.currentEmotion, AdamEmotion.normal);
      expect(engine.isSpeaking, isFalse);
    });

    test('Wakeword failure: clear tentative subtitle prevents mouth from opening without audio', () {
      const greetingId = 'greet_msg_fail_1';
      const greetingText = 'Dạ xin chào! Em là Adam...';

      // Pre-published subtitle is sent
      service.handleIncomingMessage(
        '{"type":"subtitle","text":"$greetingText","color":"#00F3FF","typing":false,"message_id":"$greetingId"}',
      );
      expect(service.readySubtitles.containsKey(greetingId), isTrue);

      // TTS or MQTT publish fails: backend clears tentative subtitle
      service.handleIncomingMessage(
        '{"type":"subtitle","text":"","color":"#00F3FF","typing":false,"message_id":"$greetingId"}',
      );
      service.handleIncomingMessage('{"type":"mouth","active":false}');

      expect(service.readySubtitles.containsKey(greetingId), isFalse);
      expect(engine.isSpeaking, isFalse);

      // Even if a delayed stale ACK playing arrives later, it cannot open mouth
      service.handleIncomingMessage('{"type":"mouth","active":true,"message_id":"$greetingId"}');
      expect(engine.isSpeaking, isFalse, reason: 'Stale ACK must not open mouth when subtitle was cleared');
    });

    test('Multi-turn sequential flow: stale ACK from previous turn does not affect new turn', () {
      // Turn 1
      service.handleIncomingMessage(
        '{"type":"subtitle","text":"Câu trả lời lượt 1","typing":true,"message_id":"turn1_seg1"}',
      );
      service.handleIncomingMessage('{"type":"mouth","active":true,"message_id":"turn1_seg1"}');
      expect(engine.isSpeaking, isTrue);

      // Turn 1 finishes
      service.handleIncomingMessage('{"type":"mouth","active":false,"message_id":"turn1_seg1"}');
      expect(engine.isSpeaking, isFalse);

      // Turn 2 begins
      service.handleIncomingMessage(
        '{"type":"subtitle","text":"Câu trả lời lượt 2","typing":true,"message_id":"turn2_seg1"}',
      );
      expect(engine.isSpeaking, isFalse);

      // Delayed duplicate ACK played/failed from Turn 1 arrives
      service.handleIncomingMessage('{"type":"mouth","active":false,"message_id":"turn1_seg1"}');
      expect(service.readySubtitles.containsKey('turn2_seg1'), isTrue, reason: 'Turn 2 subtitle must remain intact');

      // Turn 2 playing ACK arrives
      service.handleIncomingMessage('{"type":"mouth","active":true,"message_id":"turn2_seg1"}');
      expect(engine.isSpeaking, isTrue, reason: 'Turn 2 mouth opens normally');
      expect(service.activeSpeakingIds.contains('turn2_seg1'), isTrue);

      // Turn 2 played ACK arrives
      service.handleIncomingMessage('{"type":"mouth","active":false,"message_id":"turn2_seg1"}');
      expect(engine.isSpeaking, isFalse);
      expect(service.activeSpeakingIds.isEmpty, isTrue);
    });

    test('Wakeword greeting preserves pre-published full caption when short typing prefixes are suppressed', () {
      const greetingId = 'greet_prefix_repair_1';
      const fullGreeting = 'Dạ xin chào! Em là Adam, Trợ lý ảo của Khoa Công nghệ Cơ khí IUH.';

      // 1. Full caption is pre-published before audio playback
      service.handleIncomingMessage(
        '{"type":"subtitle","text":"$fullGreeting","color":"#00F3FF","typing":false,"message_id":"$greetingId"}',
      );
      expect(service.readySubtitles[greetingId], fullGreeting);
      expect(service.subtitleNotifier.value?.text, isNot(fullGreeting),
          reason: 'Pre-published caption must NOT display before ACK playing arrives');

      // 2. Short prefix typing (e.g., 'Dạ') was suppressed by ws_server so NO invalid apology message arrives.
      // Pi ACK playing arrives: mouth opens using the pre-published caption.
      service.handleIncomingMessage('{"type":"mouth","active":true,"message_id":"$greetingId"}');
      service.handleIncomingMessage('{"type":"speaking","value":true}');

      expect(engine.isSpeaking, isTrue);
      expect(service.activeSpeakingIds.contains(greetingId), isTrue);
      expect(service.subtitleNotifier.value?.messageId, greetingId);

      // 3. Later typing prefix with sufficient signal arrives and updates caption progressively
      const progressivePrefix = 'Dạ xin chào! Em là Adam...';
      service.handleIncomingMessage(
        '{"type":"subtitle","text":"$progressivePrefix","color":"#00F3FF","typing":true,"message_id":"$greetingId"}',
      );
      expect(service.subtitleNotifier.value?.text, progressivePrefix);
      expect(service.subtitleNotifier.value?.typing, isTrue);
      expect(engine.isSpeaking, isTrue);

      // 4. Playback finishes cleanly
      service.handleIncomingMessage('{"type":"mouth","active":false,"message_id":"$greetingId"}');
      service.handleIncomingMessage('{"type":"speaking","value":false}');
      expect(engine.isSpeaking, isFalse);
      expect(service.activeSpeakingIds.isEmpty, isTrue);
      expect(service.subtitleNotifier.value?.text, fullGreeting);
      expect(service.subtitleNotifier.value?.typing, isFalse);
    });

    test('Pre-published subtitle activates progression without full flash and finalizes single completion on played', () {
      const segId = 'seg_progress_test_1';
      const segText = 'Trí tuệ nhân tạo đang phát triển rất mạnh mẽ.'; // 9 words
      const segDurationMs = 2700;

      // 1. Pre-published subtitle is sent before playback
      service.handleIncomingMessage(
        '{"type":"subtitle","text":"$segText","color":"#00F3FF","typing":false,"message_id":"$segId"}',
      );
      expect(service.readySubtitles[segId], segText);
      expect(service.subtitleNotifier.value?.text, isNot(segText),
          reason: 'Subtitle must NOT be displayed before audio starts playing');
      expect(engine.isSpeaking, isFalse);

      // 2. Pi ACK playing arrives with duration_ms -> activates progression, no full flash
      service.handleIncomingMessage(
        '{"type":"mouth","active":true,"message_id":"$segId","duration_ms":$segDurationMs}',
      );
      expect(engine.isSpeaking, isTrue);
      expect(service.activeSpeakingIds.contains(segId), isTrue);
      expect(service.subtitleNotifier.value?.messageId, segId);
      expect(service.subtitleNotifier.value?.typing, isTrue);
      expect(service.subtitleNotifier.value?.text, isNot(segText),
          reason: 'Must not full flash before audio played');
      expect(service.isProgressionTimerActive, isTrue);

      // 3. Playback finishes (ACK played): full sentence finalized with typing=false, mouth closes
      service.handleIncomingMessage('{"type":"mouth","active":false,"message_id":"$segId"}');
      expect(engine.isSpeaking, isFalse);
      expect(service.activeSpeakingIds.isEmpty, isTrue);
      expect(service.subtitleNotifier.value?.text, segText);
      expect(service.subtitleNotifier.value?.typing, isFalse);
    });

    test('Multi-segment turn: segment B pre-published caption does NOT clobber segment A active playback', () {
      const segA = 'seg_A_turn_1';
      const textA = 'Đây là nội dung của câu thứ nhất.';
      const segB = 'seg_B_turn_1';
      const textB = 'Đây là câu thứ hai nối tiếp theo sau.';

      // Seg A pre-published and begins playing
      service.handleIncomingMessage(
        '{"type":"subtitle","text":"$textA","message_id":"$segA"}',
      );
      service.handleIncomingMessage(
        '{"type":"mouth","active":true,"message_id":"$segA","duration_ms":3000}',
      );
      expect(engine.isSpeaking, isTrue);
      expect(service.subtitleNotifier.value?.messageId, segA);

      // While Seg A is actively playing audio, backend pre-publishes Seg B caption
      service.handleIncomingMessage(
        '{"type":"subtitle","text":"$textB","message_id":"$segB"}',
      );
      expect(service.readySubtitles[segB], textB);
      // Active display MUST STILL BE Seg A, NOT Seg B!
      expect(service.subtitleNotifier.value?.messageId, segA,
          reason: 'Pre-published Seg B caption must not clobber actively playing Seg A');

      // Seg A finishes playback
      service.handleIncomingMessage('{"type":"mouth","active":false,"message_id":"$segA"}');
      service.handleIncomingMessage('{"type":"speaking","value":false}');
      expect(service.subtitleNotifier.value?.text, textA);
      expect(service.subtitleNotifier.value?.typing, isFalse);

      // Now Pi ACK playing arrives for Seg B -> Seg B begins playing
      service.handleIncomingMessage(
        '{"type":"mouth","active":true,"message_id":"$segB","duration_ms":3000}',
      );
      service.handleIncomingMessage('{"type":"speaking","value":true}');
      expect(engine.isSpeaking, isTrue);
      expect(service.subtitleNotifier.value?.messageId, segB);

      // Seg B finishes playback
      service.handleIncomingMessage('{"type":"mouth","active":false,"message_id":"$segB"}');
      service.handleIncomingMessage('{"type":"speaking","value":false}');
      expect(engine.isSpeaking, isFalse);
      expect(service.subtitleNotifier.value?.text, textB);
      expect(service.subtitleNotifier.value?.typing, isFalse);
    });

    test('Multi-segment sequential ordering with speaking=false: subtitle A -> mouth A true -> subtitle B -> mouth A false -> speaking false -> mouth B true -> mouth B false', () {
      const segA = 'seg_A_chain_order';
      const textA = 'Đây là nội dung của câu thứ nhất.';
      const segB = 'seg_B_chain_order';
      const textB = 'Đây là câu thứ hai nối tiếp theo sau.';

      // 1. subtitle A
      service.handleIncomingMessage(
        '{"type":"subtitle","text":"$textA","message_id":"$segA"}',
      );
      expect(service.readySubtitles[segA], textA);
      expect(engine.isSpeaking, isFalse);

      // 2. mouth A true
      service.handleIncomingMessage(
        '{"type":"mouth","active":true,"message_id":"$segA","duration_ms":3000}',
      );
      service.handleIncomingMessage('{"type":"speaking","value":true}');
      expect(engine.isSpeaking, isTrue);
      expect(service.subtitleNotifier.value?.messageId, segA);
      expect(service.subtitleNotifier.value?.typing, isTrue);

      // 3. subtitle B (pre-published while A is actively playing)
      service.handleIncomingMessage(
        '{"type":"subtitle","text":"$textB","message_id":"$segB"}',
      );
      expect(service.readySubtitles[segB], textB);
      expect(service.subtitleNotifier.value?.messageId, segA,
          reason: 'Display must remain on Seg A while A is still playing');

      // 4. mouth A false (A finishes on Pi)
      service.handleIncomingMessage('{"type":"mouth","active":false,"message_id":"$segA"}');
      expect(engine.isSpeaking, isFalse);
      expect(service.subtitleNotifier.value?.text, textA);
      expect(service.subtitleNotifier.value?.typing, isFalse);
      expect(service.readySubtitles.containsKey(segA), isFalse);
      expect(service.readySubtitles.containsKey(segB), isTrue);

      // 5. speaking false (backend sends speaking false after mouth false A)
      service.handleIncomingMessage('{"type":"speaking","value":false}');
      expect(engine.isSpeaking, isFalse);
      expect(service.activeSpeakingIds.isEmpty, isTrue);
      // CRITICAL: speaking false must preserve ready caption and pending for Seg B!
      expect(service.readySubtitles.containsKey(segB), isTrue,
          reason: 'speaking=false must NOT clear buffered subtitle of segment B');
      expect(service.readySubtitles[segB], textB);

      // 6. mouth B true (Pi starts playing B)
      service.handleIncomingMessage(
        '{"type":"mouth","active":true,"message_id":"$segB","duration_ms":3000}',
      );
      service.handleIncomingMessage('{"type":"speaking","value":true}');
      expect(engine.isSpeaking, isTrue,
          reason: 'Mouth B must open when ACK playing arrives for Seg B');
      expect(service.isSpeakingAnswer, isTrue);
      expect(service.isMouthActive, isTrue);
      expect(service.activeSpeakingIds.contains(segB), isTrue);
      expect(service.subtitleNotifier.value?.messageId, segB,
          reason: 'Caption B must be displayed when Seg B begins');
      expect(service.subtitleNotifier.value?.typing, isTrue);

      // 7. mouth B false (B finishes playback)
      service.handleIncomingMessage('{"type":"mouth","active":false,"message_id":"$segB"}');
      service.handleIncomingMessage('{"type":"speaking","value":false}');
      expect(engine.isSpeaking, isFalse,
          reason: 'Mouth must close when Seg B finishes');
      expect(service.subtitleNotifier.value?.text, textB);
      expect(service.subtitleNotifier.value?.typing, isFalse);
      expect(service.activeSpeakingIds.isEmpty, isTrue);
      expect(service.readySubtitles.containsKey(segB), isFalse);
    });

    test('Multi-segment sequential ordering with state speaking=false: preserves segment B caption and pending', () {
      const segA = 'seg_A_state_order';
      const textA = 'Nội dung câu thứ nhất qua state.';
      const segB = 'seg_B_state_order';
      const textB = 'Nội dung câu thứ hai qua state.';

      // Subtitle A and mouth A true
      service.handleIncomingMessage('{"type":"subtitle","text":"$textA","message_id":"$segA"}');
      service.handleIncomingMessage('{"type":"mouth","active":true,"message_id":"$segA","duration_ms":3000}');
      service.handleIncomingMessage('{"type":"speaking","value":true}');
      expect(engine.isSpeaking, isTrue);

      // Pre-publish subtitle B
      service.handleIncomingMessage('{"type":"subtitle","text":"$textB","message_id":"$segB"}');
      expect(service.readySubtitles[segB], textB);

      // Seg A mouth false
      service.handleIncomingMessage('{"type":"mouth","active":false,"message_id":"$segA"}');
      expect(engine.isSpeaking, isFalse);

      // Backend sends state broadcast with speaking: false, conversation_active: true
      service.handleIncomingMessage('{"type":"state","speaking":false,"conversation_active":true}');
      expect(engine.isSpeaking, isFalse);
      expect(service.readySubtitles.containsKey(segB), isTrue,
          reason: 'state speaking=false must NOT clear buffered subtitle of segment B');

      // Seg B mouth true
      service.handleIncomingMessage('{"type":"mouth","active":true,"message_id":"$segB","duration_ms":3000}');
      service.handleIncomingMessage('{"type":"speaking","value":true}');
      expect(engine.isSpeaking, isTrue);
      expect(service.subtitleNotifier.value?.messageId, segB);

      // Seg B finishes
      service.handleIncomingMessage('{"type":"mouth","active":false,"message_id":"$segB"}');
      service.handleIncomingMessage('{"type":"speaking","value":false}');
      expect(engine.isSpeaking, isFalse);
      expect(service.subtitleNotifier.value?.text, textB);
    });

    test('Untagged typing subtitle is ignored during active audio playback to prevent ghost captions', () {
      const segId = 'seg_speech_1';
      const segText = 'Robot đang phát câu trả lời thực tế.';

      service.handleIncomingMessage(
        '{"type":"subtitle","text":"$segText","message_id":"$segId"}',
      );
      service.handleIncomingMessage(
        '{"type":"mouth","active":true,"message_id":"$segId","duration_ms":2000}',
      );
      expect(engine.isSpeaking, isTrue);
      expect(service.subtitleNotifier.value?.messageId, segId);

      // Stray typing event without message_id arrives during active audio playback
      service.handleIncomingMessage(
        '{"type":"subtitle","text":"ghost untagged typing...","typing":true}',
      );

      // Must be ignored: display remains on active segment
      expect(service.subtitleNotifier.value?.messageId, segId);
      expect(service.subtitleNotifier.value?.text, isNot('ghost untagged typing...'),
          reason: 'Untagged typing during audio playback must be ignored');

      service.handleIncomingMessage('{"type":"mouth","active":false,"message_id":"$segId"}');
      expect(engine.isSpeaking, isFalse);
      expect(service.subtitleNotifier.value?.text, segText);
    });

    test('Failed or clear subtitle cancels timer and does not show unplayed tentative caption', () {
      const segFail = 'seg_fail_before_play';
      const segText = 'Câu này sẽ bị hủy vì lỗi publish MQTT.';

      // Pre-published caption
      service.handleIncomingMessage(
        '{"type":"subtitle","text":"$segText","message_id":"$segFail"}',
      );
      expect(service.readySubtitles[segFail], segText);

      // Backend publish fails: sends clear subtitle with empty text and correct $segFail
      service.handleIncomingMessage(
        '{"type":"subtitle","text":"","message_id":"$segFail"}',
      );

      // Assert ngay sau clear trước global failure
      expect(service.readySubtitles.containsKey(segFail), isFalse,
          reason: 'Clear subtitle must remove segment from readySubtitles immediately');
      expect(service.subtitleNotifier.value?.text, isNot(segText),
          reason: 'Failed tentative caption must never be displayed');
      expect(engine.isSpeaking, isFalse);

      // If backend sends failed event
      service.handleIncomingMessage('{"type":"failed"}');

      expect(engine.isSpeaking, isFalse);
      expect(service.readySubtitles.containsKey(segFail), isFalse);
      expect(service.subtitleNotifier.value?.text, isNot(segText),
          reason: 'Failed tentative caption must never be displayed');
    });

    test('Failed before playing: clear subtitle prevents caption from ever displaying', () {
      const segId = 'seg_fail_pre_play';
      const segText = 'Câu này bị lỗi trên Pi trước khi loa bắt đầu phát.';

      // 1. Pre-published caption buffered
      service.handleIncomingMessage(
        '{"type":"subtitle","text":"$segText","message_id":"$segId"}',
      );
      expect(service.readySubtitles[segId], segText);
      expect(service.subtitleNotifier.value?.text, isNot(segText),
          reason: 'Pre-published caption must not appear on screen before playback');
      expect(engine.isSpeaking, isFalse);

      // 2. Audio ACK failed arrives before playing: backend sends clear subtitle and mouth false
      service.handleIncomingMessage(
        '{"type":"subtitle","text":"","message_id":"$segId"}',
      );
      expect(service.readySubtitles.containsKey(segId), isFalse);
      expect(service.subtitleNotifier.value?.text, isNot(segText));

      service.handleIncomingMessage('{"type":"mouth","active":false,"message_id":"$segId"}');
      expect(service.subtitleNotifier.value?.text, isNot(segText),
          reason: 'Mouth false must not display unplayed caption');
      expect(engine.isSpeaking, isFalse);

      // 3. Delayed stale playing ACK arrives later: cannot open mouth or display caption
      service.handleIncomingMessage('{"type":"mouth","active":true,"message_id":"$segId"}');
      expect(engine.isSpeaking, isFalse);
      expect(service.subtitleNotifier.value?.text, isNot(segText));
    });

    test('Failed during playing: clears subtitle and does not finalize full unplayed sentence', () {
      const segId = 'seg_fail_during_play';
      const segText = 'Trí tuệ nhân tạo đang xử lý thông tin phức tạp.'; // 9 words
      const durationMs = 3000;

      // 1. Pre-publish and begin playing
      service.handleIncomingMessage(
        '{"type":"subtitle","text":"$segText","message_id":"$segId"}',
      );
      service.handleIncomingMessage(
        '{"type":"mouth","active":true,"message_id":"$segId","duration_ms":$durationMs}',
      );

      expect(engine.isSpeaking, isTrue);
      expect(service.activePlaybackMessageId, segId);
      expect(service.subtitleNotifier.value?.typing, isTrue);

      // 2. Playback fails mid-stream on Pi: backend sends clear subtitle THEN mouth false
      service.handleIncomingMessage(
        '{"type":"subtitle","text":"","message_id":"$segId"}',
      );

      expect(engine.isSpeaking, isFalse,
          reason: 'Mouth must close immediately on clear subtitle of active segment');
      expect(service.subtitleNotifier.value?.text, '',
          reason: 'Display must be cleared and NOT contain partial or full sentence');
      expect(service.activeSpeakingIds.contains(segId), isFalse);

      // 3. Backend emits mouth false for the failed segment
      service.handleIncomingMessage('{"type":"mouth","active":false,"message_id":"$segId"}');

      // Crucial: mouth false must NOT finalize full sentence because segment failed
      expect(service.subtitleNotifier.value?.text, isNot(segText),
          reason: 'Failed segment must NEVER finalize full unplayed sentence on mouth false');
      expect(engine.isSpeaking, isFalse);
      expect(service.activeSpeakingIds.isEmpty, isTrue);
    });

    test('Segment A active, Segment B prepared/clear, stale terminal ACK for A after B start', () {
      const segA = 'seg_A_chain';
      const textA = 'Đây là nội dung câu A đang phát thực sự.';
      const segB = 'seg_B_chain';
      const textB = 'Đây là nội dung câu B kế tiếp theo sau.';

      // 1. Seg A begins active playback
      service.handleIncomingMessage(
        '{"type":"subtitle","text":"$textA","message_id":"$segA"}',
      );
      service.handleIncomingMessage(
        '{"type":"mouth","active":true,"message_id":"$segA","duration_ms":3000}',
      );

      expect(engine.isSpeaking, isTrue);
      expect(service.activePlaybackMessageId, segA);
      expect(service.subtitleNotifier.value?.messageId, segA);
      expect(service.subtitleNotifier.value?.typing, isTrue);

      // 2. While Seg A is actively playing, Seg B caption is prepared (pre-published)
      service.handleIncomingMessage(
        '{"type":"subtitle","text":"$textB","message_id":"$segB"}',
      );
      expect(service.readySubtitles[segB], textB);
      expect(service.activePlaybackMessageId, segA);
      expect(service.subtitleNotifier.value?.messageId, segA,
          reason: 'Display must remain on Seg A');

      // 3. Seg B publish is cancelled / failed before playing -> clear subtitle for Seg B arrives
      service.handleIncomingMessage(
        '{"type":"subtitle","text":"","message_id":"$segB"}',
      );
      expect(service.readySubtitles.containsKey(segB), isFalse);

      // CRITICAL: Clearing prepared Seg B must NOT touch Seg A display!
      expect(service.activePlaybackMessageId, segA);
      expect(service.subtitleNotifier.value?.messageId, segA);
      expect(service.subtitleNotifier.value?.typing, isTrue);
      expect(engine.isSpeaking, isTrue);

      // Terminal mouth false for Seg B arrives while Seg A is still playing
      service.handleIncomingMessage('{"type":"mouth","active":false,"message_id":"$segB"}');
      expect(service.activePlaybackMessageId, segA);
      expect(service.subtitleNotifier.value?.messageId, segA);
      expect(engine.isSpeaking, isTrue);

      // 4. Seg A finishes playing normally
      service.handleIncomingMessage('{"type":"mouth","active":false,"message_id":"$segA"}');
      expect(engine.isSpeaking, isFalse);
      expect(service.subtitleNotifier.value?.text, textA);
      expect(service.subtitleNotifier.value?.typing, isFalse);
      expect(service.activePlaybackMessageId, isNull);

      // 5. Seg B is re-published and starts active playback
      service.handleIncomingMessage(
        '{"type":"subtitle","text":"$textB","message_id":"$segB"}',
      );
      service.handleIncomingMessage(
        '{"type":"mouth","active":true,"message_id":"$segB","duration_ms":3000}',
      );
      expect(engine.isSpeaking, isTrue);
      expect(service.activePlaybackMessageId, segB);
      expect(service.subtitleNotifier.value?.messageId, segB);
      expect(service.subtitleNotifier.value?.typing, isTrue);

      // 6. Delayed / stale terminal ACK for Seg A arrives AFTER Seg B has already started
      service.handleIncomingMessage('{"type":"mouth","active":false,"message_id":"$segA"}');

      // CRITICAL: Stale terminal ACK for Seg A must NOT overwrite Seg B subtitle!
      expect(service.activePlaybackMessageId, segB,
          reason: 'Active playback messageId must remain Seg B');
      expect(service.subtitleNotifier.value?.messageId, segB,
          reason: 'Subtitle display must not be overwritten by stale Seg A');
      expect(service.subtitleNotifier.value?.typing, isTrue);
      expect(engine.isSpeaking, isTrue,
          reason: 'Mouth speaking state must continue for Seg B');

      // 7. Seg B finishes normally
      service.handleIncomingMessage('{"type":"mouth","active":false,"message_id":"$segB"}');
      expect(engine.isSpeaking, isFalse);
      expect(service.subtitleNotifier.value?.text, textB);
      expect(service.subtitleNotifier.value?.typing, isFalse);
    });
  });

  group('RobotSocketService In-Session Listening Reminder (5s) Tests', () {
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

    test('5s in-session reminder transitions subtitle to pink #FF007F and avoids 15s idle reset in active session', () {
      fakeAsync((async) {
        // 1. Activate session with user face detected
        service.handleIncomingMessage('{"type":"state","listening":true,"conversation_active":true}');
        service.handleIncomingMessage('{"type":"gaze","face_detected":true,"x":0.0,"y":0.0}');

        expect(service.isConversationActive, isTrue);
        expect(service.isFaceDetected, isTrue);
        expect(service.isInSessionReminderTimerActive, isFalse);

        // 2. Play answer segment
        const segId = 'seg_answer_complete';
        const segText = 'Khoa Cơ khí IUH có nhiều phòng thí nghiệm hiện đại.';
        service.handleIncomingMessage('{"type":"subtitle","text":"$segText","message_id":"$segId"}');
        service.handleIncomingMessage('{"type":"mouth","active":true,"message_id":"$segId","duration_ms":2000}');
        service.handleIncomingMessage('{"type":"speaking","value":true}');

        expect(engine.isSpeaking, isTrue);
        expect(service.isInSessionReminderTimerActive, isFalse);

        // 3. Answer segment completes playback
        service.handleIncomingMessage('{"type":"mouth","active":false,"message_id":"$segId"}');
        service.handleIncomingMessage('{"type":"speaking","value":false}');

        expect(engine.isSpeaking, isFalse);
        expect(service.subtitleNotifier.value?.text, segText);
        expect(service.isInSessionReminderTimerActive, isTrue,
            reason: '5s reminder timer must start after final answer ends in active session');
        expect(service.isInSessionReminderActive, isFalse);

        // 4. Elapse 2 seconds (before deadline): reminder has not fired yet
        async.elapse(const Duration(seconds: 2));
        expect(service.isInSessionReminderTimerActive, isTrue);
        expect(service.isInSessionReminderActive, isFalse);
        expect(service.subtitleNotifier.value?.text, segText);

        // 5. Elapse remaining 3 seconds (total 5s): transitions to neon pink #FF007F
        async.elapse(const Duration(seconds: 3));
        expect(service.isInSessionReminderActive, isTrue);
        expect(service.subtitleNotifier.value?.color, RobotSocketService.inSessionReminderColor);
        expect(service.subtitleNotifier.value?.color, const Color(0xFFFF007F));
        expect(service.subtitleNotifier.value?.text, RobotSocketService.defaultInSessionReminderText);
        expect(service.subtitleNotifier.value?.typing, isFalse);

        // 6. Elapse an additional 15s, 30s: CRITICAL verify 15s idle timer does NOT reset to #FFA500 in active session
        async.elapse(const Duration(seconds: 30));
        expect(service.isConversationActive, isTrue);
        expect(service.subtitleNotifier.value?.color, const Color(0xFFFF007F),
            reason: 'Must avoid 15s idle reset during active conversation');
        expect(service.subtitleNotifier.value?.text, RobotSocketService.defaultInSessionReminderText);
      });
    });

    test('Out-of-session waiting mode preserves orange #FFA500 and does NOT trigger 5s reminder', () {
      fakeAsync((async) {
        // Face is present, but session is NOT active (conversation_active = false)
        service.handleIncomingMessage('{"type":"gaze","face_detected":true,"x":0.0,"y":0.0}');
        expect(service.isConversationActive, isFalse);

        // Play an out-of-session sound or utterance
        service.handleIncomingMessage('{"type":"subtitle","text":"Âm thanh ngoài phiên","message_id":"out_1"}');
        service.handleIncomingMessage('{"type":"mouth","active":true,"message_id":"out_1","duration_ms":1000}');
        service.handleIncomingMessage('{"type":"mouth","active":false,"message_id":"out_1"}');

        // 5s reminder timer must NOT start
        expect(service.isInSessionReminderTimerActive, isFalse);
        expect(service.isIdleTimerActive, isTrue, reason: '15s idle timer must run outside active session');

        // After 15s idle timeout, resets to orange #FFA500 default waiting text
        async.elapse(const Duration(seconds: 15));
        expect(service.subtitleNotifier.value?.color, RobotSocketService.defaultWaitingColor);
        expect(service.subtitleNotifier.value?.color, const Color(0xFFFFA500));
        expect(service.subtitleNotifier.value?.text, RobotSocketService.defaultWaitingText);

        // Contract 5s: session end TRƯỚC deadline -> elapse qua 5s vẫn KHÔNG được hiện pink.
        service.handleIncomingMessage('{"type":"state","listening":true,"conversation_active":true}');
        service.handleIncomingMessage('{"type":"gaze","face_detected":true,"x":0.0,"y":0.0}');
        service.handleIncomingMessage('{"type":"subtitle","text":"Lượt mới","message_id":"seg_end2"}');
        service.handleIncomingMessage('{"type":"mouth","active":true,"message_id":"seg_end2","duration_ms":1000}');
        service.handleIncomingMessage('{"type":"mouth","active":false,"message_id":"seg_end2"}');
        expect(service.isInSessionReminderTimerActive, isTrue);

        async.elapse(const Duration(milliseconds: 4999));
        expect(service.isInSessionReminderActive, isFalse,
            reason: 'Chưa tới 5s: chưa có pink');

        service.handleIncomingMessage('{"type":"state","listening":false,"conversation_active":false}');
        expect(service.isConversationActive, isFalse);
        expect(service.isInSessionReminderActive, isFalse);
        expect(service.isInSessionReminderTimerActive, isFalse);

        async.elapse(const Duration(seconds: 10));
        expect(service.isInSessionReminderActive, isFalse,
            reason: 'Session end trước deadline: elapse qua 5s vẫn không được hiện pink');
        expect(service.isInSessionReminderTimerActive, isFalse);
        expect(service.subtitleNotifier.value?.color, const Color(0xFFFFA500));
        expect(service.subtitleNotifier.value?.text, RobotSocketService.defaultWaitingText);
      });
    });

    test('Multi-segment turn does NOT start 5s timer between intermediate segments', () {
      fakeAsync((async) {
        service.handleIncomingMessage('{"type":"state","listening":true,"conversation_active":true}');
        service.handleIncomingMessage('{"type":"gaze","face_detected":true,"x":0.0,"y":0.0}');

        // Seg A playing
        service.handleIncomingMessage('{"type":"subtitle","text":"Câu 1...","message_id":"seg_A"}');
        service.handleIncomingMessage('{"type":"mouth","active":true,"message_id":"seg_A","duration_ms":2000}');

        // Seg B pre-published while Seg A is still playing
        service.handleIncomingMessage('{"type":"subtitle","text":"Câu 2 tiếp nối...","message_id":"seg_B"}');

        // Seg A finishes
        service.handleIncomingMessage('{"type":"mouth","active":false,"message_id":"seg_A"}');
        service.handleIncomingMessage('{"type":"speaking","value":false}');

        // CRITICAL: 5s timer must NOT start because Seg B is buffered in readySubtitles
        expect(service.isInSessionReminderTimerActive, isFalse,
            reason: 'Intermediate segment finish must NOT trigger 5s reminder timer');

        // Seg B plays
        service.handleIncomingMessage('{"type":"mouth","active":true,"message_id":"seg_B","duration_ms":2000}');
        service.handleIncomingMessage('{"type":"speaking","value":true}');

        // Seg B finishes (final segment)
        service.handleIncomingMessage('{"type":"mouth","active":false,"message_id":"seg_B"}');
        service.handleIncomingMessage('{"type":"speaking","value":false}');

        // Now final segment is done -> 5s timer starts!
        expect(service.isInSessionReminderTimerActive, isTrue);

        async.elapse(const Duration(seconds: 5));
        expect(service.isInSessionReminderActive, isTrue);
        expect(service.subtitleNotifier.value?.color, const Color(0xFFFF007F));
      });
    });

    test('New user speech or subtitle cancels 5s timer before firing and displays new speech', () {
      fakeAsync((async) {
        service.handleIncomingMessage('{"type":"state","listening":true,"conversation_active":true}');
        service.handleIncomingMessage('{"type":"gaze","face_detected":true,"x":0.0,"y":0.0}');

        service.handleIncomingMessage('{"type":"subtitle","text":"Câu trả lời vừa xong","message_id":"seg_ans"}');
        service.handleIncomingMessage('{"type":"mouth","active":true,"message_id":"seg_ans","duration_ms":1000}');
        service.handleIncomingMessage('{"type":"mouth","active":false,"message_id":"seg_ans"}');

        expect(service.isInSessionReminderTimerActive, isTrue);

        // At t=4s, user starts speaking new sentence
        async.elapse(const Duration(seconds: 4));
        service.handleIncomingMessage('{"type":"subtitle","text":"Người dùng đang hỏi...","typing":true}');

        // 5s timer must be cancelled immediately
        expect(service.isInSessionReminderTimerActive, isFalse);
        expect(service.isInSessionReminderActive, isFalse);
        expect(service.subtitleNotifier.value?.text, 'Người dùng đang hỏi...');

        // Elapse past 5s: pink reminder must NOT appear
        async.elapse(const Duration(seconds: 10));
        expect(service.isInSessionReminderActive, isFalse);
        expect(service.subtitleNotifier.value?.color, isNot(const Color(0xFFFF007F)));
      });
    });

    // Contract 14/10/2026: 5s tính từ lúc audio cuối kết thúc, không phụ thuộc mặt/owner.
    test('Owner absence does not delay the 5s reminder; pink appears at 5s and persists', () {
      fakeAsync((async) {
        service.handleIncomingMessage('{"type":"state","listening":true,"conversation_active":true}');
        service.handleIncomingMessage('{"type":"gaze","face_detected":true,"x":0.0,"y":0.0}');

        service.handleIncomingMessage('{"type":"subtitle","text":"Câu trả lời trước khi quay mặt đi","message_id":"seg_ans"}');
        service.handleIncomingMessage('{"type":"mouth","active":true,"message_id":"seg_ans","duration_ms":1000}');
        service.handleIncomingMessage('{"type":"mouth","active":false,"message_id":"seg_ans"}');

        expect(service.isInSessionReminderTimerActive, isTrue);

        // t=2s: owner quay mặt đi -> KHÔNG hủy, KHÔNG dời deadline 5s.
        async.elapse(const Duration(seconds: 2));
        service.handleIncomingMessage('{"type":"gaze","face_detected":false,"x":0.0,"y":0.0}');
        expect(service.isInSessionReminderTimerActive, isTrue,
            reason: 'Owner absence must NOT cancel/delay the 5s deadline');
        expect(service.isInSessionReminderElapsed, isFalse);
        expect(service.isInSessionReminderActive, isFalse);

        // t=5s: deadline hết khi owner vẫn vắng -> pink HIỆN, không gate theo mặt.
        async.elapse(const Duration(seconds: 3));
        expect(service.isInSessionReminderElapsed, isTrue,
            reason: 'Deadline counts from audio end, independent of presence');
        expect(service.isInSessionReminderActive, isTrue,
            reason: 'Pink must appear at 5s even with owner absent');
        expect(service.subtitleNotifier.value?.color, const Color(0xFFFF007F));
        expect(service.subtitleNotifier.value?.text,
            RobotSocketService.defaultInSessionReminderText);
        expect(service.isInSessionReminderTimerActive, isFalse,
            reason: 'Deadline reached must not create a new timer');

        // Owner trở lại khi pink đang active -> không restart timer, pink giữ nguyên.
        service.handleIncomingMessage('{"type":"gaze","face_detected":true,"x":0.0,"y":0.0}');
        expect(service.isInSessionReminderTimerActive, isFalse,
            reason: 'Return while pink active must not restart the 5s timer');
        expect(service.isInSessionReminderActive, isTrue);
        expect(service.subtitleNotifier.value?.color, const Color(0xFFFF007F));
      });
    });

    test('Inverted ACK ordering: mouth false arrives before state conversation_active true', () {
      fakeAsync((async) {
        service.handleIncomingMessage('{"type":"gaze","face_detected":true,"x":0.0,"y":0.0}');

        // Greeting plays before state broadcast
        service.handleIncomingMessage('{"type":"subtitle","text":"Lời chào Adam","message_id":"seg_greet"}');
        service.handleIncomingMessage('{"type":"mouth","active":true,"message_id":"seg_greet","duration_ms":1000}');
        service.handleIncomingMessage('{"type":"mouth","active":false,"message_id":"seg_greet"}');

        // At mouth false, conversation_active was still false
        expect(service.isInSessionReminderTimerActive, isFalse);

        // Backend broadcasts state conversation_active: true
        service.handleIncomingMessage('{"type":"state","listening":true,"conversation_active":true}');
        expect(service.isInSessionReminderTimerActive, isTrue,
            reason: 'Should start 5s timer when conversation_active true arrives after speech finished');

        async.elapse(const Duration(seconds: 5));
        expect(service.isInSessionReminderActive, isTrue);
        expect(service.subtitleNotifier.value?.color, const Color(0xFFFF007F));
      });
    });

    test('Session end conversation_active=false resets to orange #FFA500 immediately and purges reminder', () {
      fakeAsync((async) {
        service.handleIncomingMessage('{"type":"state","listening":true,"conversation_active":true}');
        service.handleIncomingMessage('{"type":"gaze","face_detected":true,"x":0.0,"y":0.0}');

        service.handleIncomingMessage('{"type":"subtitle","text":"Câu trả lời","message_id":"seg_end"}');
        service.handleIncomingMessage('{"type":"mouth","active":true,"message_id":"seg_end","duration_ms":1000}');
        service.handleIncomingMessage('{"type":"mouth","active":false,"message_id":"seg_end"}');

        async.elapse(const Duration(seconds: 5));
        expect(service.isInSessionReminderActive, isTrue);
        expect(service.subtitleNotifier.value?.color, const Color(0xFFFF007F));

        // Session ended by backend
        service.handleIncomingMessage('{"type":"state","listening":false,"conversation_active":false}');

        expect(service.isConversationActive, isFalse);
        expect(service.isInSessionReminderActive, isFalse);
        expect(service.isInSessionReminderTimerActive, isFalse);
        expect(service.subtitleNotifier.value?.color, const Color(0xFFFFA500));
        expect(service.subtitleNotifier.value?.text, RobotSocketService.defaultWaitingText);
      });
    });

    test('Disconnect or dispose cancels 5s reminder and purges state', () {
      fakeAsync((async) {
        service.handleIncomingMessage('{"type":"state","listening":true,"conversation_active":true}');
        service.handleIncomingMessage('{"type":"gaze","face_detected":true,"x":0.0,"y":0.0}');

        service.handleIncomingMessage('{"type":"subtitle","text":"Câu trả lời","message_id":"seg_disc"}');
        service.handleIncomingMessage('{"type":"mouth","active":true,"message_id":"seg_disc","duration_ms":1000}');
        service.handleIncomingMessage('{"type":"mouth","active":false,"message_id":"seg_disc"}');

        expect(service.isInSessionReminderTimerActive, isTrue);

        service.disconnect();

        expect(service.isInSessionReminderTimerActive, isFalse);
        expect(service.isInSessionReminderActive, isFalse);
        expect(service.isConversationActive, isFalse);
        expect(service.isFaceDetected, isFalse);

        async.elapse(const Duration(seconds: 10));
        expect(service.isInSessionReminderActive, isFalse);
      });
    });

    test('New mouth active or speaking cancels pink reminder immediately', () {
      fakeAsync((async) {
        service.handleIncomingMessage('{"type":"state","listening":true,"conversation_active":true}');
        service.handleIncomingMessage('{"type":"gaze","face_detected":true,"x":0.0,"y":0.0}');

        service.handleIncomingMessage('{"type":"subtitle","text":"Câu 1","message_id":"seg_turn1"}');
        service.handleIncomingMessage('{"type":"mouth","active":true,"message_id":"seg_turn1","duration_ms":1000}');
        service.handleIncomingMessage('{"type":"mouth","active":false,"message_id":"seg_turn1"}');

        async.elapse(const Duration(seconds: 5));
        expect(service.isInSessionReminderActive, isTrue);
        expect(service.subtitleNotifier.value?.color, const Color(0xFFFF007F));

        // Robot begins turn 2
        service.handleIncomingMessage('{"type":"subtitle","text":"Câu 2","message_id":"seg_turn2"}');
        expect(service.isInSessionReminderActive, isFalse,
            reason: 'New subtitle buffered cancels pink reminder');

        service.handleIncomingMessage('{"type":"mouth","active":true,"message_id":"seg_turn2","duration_ms":1000}');
        service.handleIncomingMessage('{"type":"speaking","value":true}');

        expect(engine.isSpeaking, isTrue);
        expect(service.isInSessionReminderActive, isFalse);
        expect(service.subtitleNotifier.value?.color, isNot(const Color(0xFFFF007F)));
      });
    });

    test('5s reminder deadline is NOT reset by continuous ~12Hz gaze after playback', () {
      fakeAsync((async) {
        service.handleIncomingMessage('{"type":"state","listening":true,"conversation_active":true}');
        service.handleIncomingMessage('{"type":"gaze","face_detected":true,"x":0.0,"y":0.0}');

        service.handleIncomingMessage(
          '{"type":"subtitle","text":"Câu trả lời đã phát xong","message_id":"seg_keep_deadline"}',
        );
        service.handleIncomingMessage(
          '{"type":"mouth","active":true,"message_id":"seg_keep_deadline","duration_ms":1000}',
        );
        service.handleIncomingMessage(
          '{"type":"mouth","active":false,"message_id":"seg_keep_deadline"}',
        );

        expect(service.isInSessionReminderTimerActive, isTrue);

        const gaze = '{"type":"gaze","face_detected":true,"x":0.0,"y":0.0}';
        var activeAt62 = false;
        var activeAt63 = false;
        for (var tick = 1; tick <= 113; tick++) {
          async.elapse(const Duration(milliseconds: 80));
          service.handleIncomingMessage(gaze); // Face-only traffic every 80ms, no speech/session change.
          if (tick == 62) activeAt62 = service.isInSessionReminderActive; // 4.96s
          if (tick == 63) activeAt63 = service.isInSessionReminderActive; // 5.04s
        }

        expect(activeAt62, isFalse,
            reason: 'Gaze-only traffic must not shorten the 5s reminder deadline.');
        expect(activeAt63, isTrue,
            reason: 'Gaze-only traffic must not extend the 5s reminder deadline.');
        expect(service.isInSessionReminderActive, isTrue);
        expect(service.subtitleNotifier.value?.color, const Color(0xFFFF007F));
      });
    });

    test('Legit cancellation unchanged: new speech and session end cancel 5s reminder; face loss does not', () {
      fakeAsync((async) {
        service.handleIncomingMessage('{"type":"state","listening":true,"conversation_active":true}');
        service.handleIncomingMessage('{"type":"gaze","face_detected":true,"x":0.0,"y":0.0}');

        service.handleIncomingMessage('{"type":"subtitle","text":"Câu trả lời 1","message_id":"seg_c1"}');
        service.handleIncomingMessage(
          '{"type":"mouth","active":true,"message_id":"seg_c1","duration_ms":1000}',
        );
        service.handleIncomingMessage('{"type":"mouth","active":false,"message_id":"seg_c1"}');
        expect(service.isInSessionReminderTimerActive, isTrue);

        // New user speech at t=3s cancels the pending reminder (genuine cancellation).
        async.elapse(const Duration(seconds: 3));
        service.handleIncomingMessage('{"type":"subtitle","text":"Người dùng hỏi tiếp","typing":true}');
        expect(service.isInSessionReminderTimerActive, isFalse);
        expect(service.isInSessionReminderElapsed, isFalse,
            reason: 'Genuine speech cancellation must clear pending 5s state');
        async.elapse(const Duration(seconds: 10));
        expect(service.isInSessionReminderActive, isFalse);

        // Next answer finishes -> fresh 5s deadline.
        service.handleIncomingMessage('{"type":"subtitle","text":"Câu trả lời 2","message_id":"seg_c2"}');
        service.handleIncomingMessage(
          '{"type":"mouth","active":true,"message_id":"seg_c2","duration_ms":1000}',
        );
        service.handleIncomingMessage('{"type":"mouth","active":false,"message_id":"seg_c2"}');
        expect(service.isInSessionReminderTimerActive, isTrue);

        // Face loss KHÔNG cancel và KHÔNG chặn hiển thị: deadline 5s giữ nguyên.
        async.elapse(const Duration(seconds: 2));
        service.handleIncomingMessage('{"type":"gaze","face_detected":false,"x":0.0,"y":0.0}');
        expect(service.isInSessionReminderTimerActive, isTrue,
            reason: 'Face loss must keep the original 5s deadline');
        expect(service.isInSessionReminderActive, isFalse);

        // Deadline gốc hết trong lúc owner vắng -> pink HIỆN (không gate theo mặt).
        async.elapse(const Duration(seconds: 2)); // audio end + 4s
        expect(service.isInSessionReminderActive, isFalse,
            reason: 'Must not show before the original 5s deadline');
        async.elapse(const Duration(seconds: 1)); // audio end + 5s
        expect(service.isInSessionReminderActive, isTrue,
            reason: 'Pink must appear at 5s even with owner absent');
        expect(service.subtitleNotifier.value?.color, const Color(0xFFFF007F));

        // Session end resets to orange and purges reminder.
        service.handleIncomingMessage('{"type":"state","listening":false,"conversation_active":false}');
        expect(service.isInSessionReminderActive, isFalse);
        expect(service.isInSessionReminderTimerActive, isFalse);
        expect(service.subtitleNotifier.value?.color, const Color(0xFFFFA500));
      });
    });

    test('Duplicate terminal mouth=false while quiet does not reset the 5s deadline', () {
      fakeAsync((async) {
        service.handleIncomingMessage('{"type":"state","listening":true,"conversation_active":true}');
        service.handleIncomingMessage('{"type":"gaze","face_detected":true,"x":0.0,"y":0.0}');

        service.handleIncomingMessage('{"type":"subtitle","text":"Câu trả lời đã phát","message_id":"seg_dup"}');
        service.handleIncomingMessage(
          '{"type":"mouth","active":true,"message_id":"seg_dup","duration_ms":1000}',
        );
        service.handleIncomingMessage('{"type":"mouth","active":false,"message_id":"seg_dup"}');
        expect(service.isInSessionReminderTimerActive, isTrue);

        // t=3s: backend replays the duplicate terminal (played) ACK while tablet is quiet.
        async.elapse(const Duration(seconds: 3));
        service.handleIncomingMessage('{"type":"mouth","active":false,"message_id":"seg_dup"}');
        service.handleIncomingMessage('{"type":"gaze","face_detected":true,"x":0.0,"y":0.0}');
        expect(service.isInSessionReminderActive, isFalse);

        // t=4.5s: still before the ORIGINAL deadline -> proves no restart happened.
        async.elapse(const Duration(milliseconds: 1500));
        expect(service.isInSessionReminderActive, isFalse,
            reason: 'Duplicate played ACK must not restart the 5s deadline');

        // t=5.0s: original deadline reached -> reminder fires.
        async.elapse(const Duration(milliseconds: 500));
        expect(service.isInSessionReminderActive, isTrue);
        expect(service.subtitleNotifier.value?.color, const Color(0xFFFF007F));
      });
    });

    test('Owner absence/stranger keeps active pink; repeated terminal ACK and state do not flicker', () {
      fakeAsync((async) {
        service.handleIncomingMessage(
          '{"type":"state","listening":true,"conversation_active":true,"session_id":"sess_1"}',
        );
        service.handleIncomingMessage(
          '{"type":"gaze","face_detected":true,"session_face_present":true,"session_id":"sess_1","x":0.0,"y":0.0}',
        );

        service.handleIncomingMessage('{"type":"subtitle","text":"Câu trả lời","message_id":"seg_persist"}');
        service.handleIncomingMessage('{"type":"mouth","active":true,"message_id":"seg_persist","duration_ms":1000}');
        service.handleIncomingMessage('{"type":"mouth","active":false,"message_id":"seg_persist"}');
        expect(service.isInSessionReminderTimerActive, isTrue);

        async.elapse(const Duration(seconds: 5));
        expect(service.isInSessionReminderActive, isTrue);
        expect(service.subtitleNotifier.value?.color, const Color(0xFFFF007F));

        // Brief owner absence (raw face lost, owner false) then stranger (raw face true, owner false).
        service.handleIncomingMessage(
          '{"type":"gaze","face_detected":false,"session_face_present":false,"session_id":"sess_1","x":0.0,"y":0.0}',
        );
        expect(service.isInSessionReminderActive, isTrue);
        service.handleIncomingMessage(
          '{"type":"gaze","face_detected":true,"session_face_present":false,"session_id":"sess_1","x":0.0,"y":0.0}',
        );
        expect(service.isFaceDetected, isTrue, reason: 'raw face still drives gaze motion');
        expect(service.isSessionFacePresent, isFalse);
        expect(service.isInSessionReminderActive, isTrue);
        expect(service.subtitleNotifier.value?.color, const Color(0xFFFF007F));
        expect(service.subtitleNotifier.value?.text,
            RobotSocketService.defaultInSessionReminderText);

        // Repeated terminal replays / speaking=false while quiet must NOT revert to cached answer.
        service.handleIncomingMessage('{"type":"mouth","active":false,"message_id":"seg_persist"}');
        service.handleIncomingMessage('{"type":"state","speaking":false}');
        service.handleIncomingMessage(
          '{"type":"gaze","face_detected":true,"session_face_present":true,"session_id":"sess_1","x":0.0,"y":0.0}',
        );
        expect(service.isInSessionReminderActive, isTrue,
            reason: 'Repeated terminal ACK/state must not flicker pink back to cached answer');
        expect(service.subtitleNotifier.value?.text,
            RobotSocketService.defaultInSessionReminderText);
        expect(service.subtitleNotifier.value?.color, const Color(0xFFFF007F));
        expect(service.isInSessionReminderTimerActive, isFalse,
            reason: 'Return while pink active must not restart the 5s timer');
      });
    });

    test('Audio ending while owner absent fires pink at 5s without owner verification', () {
      fakeAsync((async) {
        service.handleIncomingMessage(
          '{"type":"state","listening":true,"conversation_active":true,"session_id":"sess_1"}',
        );
        service.handleIncomingMessage(
          '{"type":"gaze","face_detected":true,"session_face_present":false,"session_id":"sess_1","x":0.0,"y":0.0}',
        );
        expect(service.isFaceDetected, isTrue);
        expect(service.isSessionFacePresent, isFalse);

        service.handleIncomingMessage('{"type":"subtitle","text":"Câu trả lời","message_id":"seg_ownerless"}');
        service.handleIncomingMessage('{"type":"mouth","active":true,"message_id":"seg_ownerless","duration_ms":1000}');
        service.handleIncomingMessage('{"type":"mouth","active":false,"message_id":"seg_ownerless"}');
        expect(service.isInSessionReminderTimerActive, isTrue,
            reason: 'Speech ending while owner absent still counts 5s from audio end');

        async.elapse(const Duration(seconds: 5));
        expect(service.isInSessionReminderElapsed, isTrue);
        expect(service.isInSessionReminderActive, isTrue,
            reason: 'Pink must appear at 5s despite owner absent and unverified');
        expect(service.subtitleNotifier.value?.color, const Color(0xFFFF007F));
        expect(service.isInSessionReminderTimerActive, isFalse,
            reason: 'Deadline reached must not create a new 5s timer');
        expect(service.isSessionFacePresent, isFalse,
            reason: 'Identity state must stay unverified; only the reminder is ungated');
        expect(service.subtitleNotifier.value?.text,
            RobotSocketService.defaultInSessionReminderText);
      });
    });

    test('Stale gaze does not flip owner state and no longer blocks the 5s pink', () {
      fakeAsync((async) {
        service.handleIncomingMessage(
          '{"type":"state","listening":true,"conversation_active":true,"session_id":"sess_new"}',
        );
        service.handleIncomingMessage(
          '{"type":"gaze","face_detected":false,"session_face_present":false,"session_id":"sess_new","x":0.0,"y":0.0}',
        );

        service.handleIncomingMessage('{"type":"subtitle","text":"Câu trả lời","message_id":"seg_stale"}');
        service.handleIncomingMessage('{"type":"mouth","active":true,"message_id":"seg_stale","duration_ms":1000}');
        service.handleIncomingMessage('{"type":"mouth","active":false,"message_id":"seg_stale"}');
        expect(service.isInSessionReminderTimerActive, isTrue,
            reason: 'Deadline 5s tính từ lúc audio kết thúc, chạy độc lập với presence');

        // Stale gaze from a previous session claims owner present -> must be ignored entirely.
        service.handleIncomingMessage(
          '{"type":"gaze","face_detected":true,"session_face_present":true,"session_id":"sess_old","x":0.0,"y":0.0}',
        );
        expect(service.isSessionFacePresent, isFalse,
            reason: 'Stale-session gaze must not flip owner presence');
        expect(service.isInSessionReminderTimerActive, isTrue,
            reason: 'Stale-session gaze must not touch the running deadline');
        expect(service.isInSessionReminderActive, isFalse,
            reason: 'Chưa tới 5s: chưa có pink');

        async.elapse(const Duration(seconds: 5));
        expect(service.isInSessionReminderElapsed, isTrue);
        expect(service.isInSessionReminderActive, isTrue,
            reason: 'Pink fires at 5s regardless of owner verification');
        expect(service.isSessionFacePresent, isFalse,
            reason: 'Stale gaze must not flip owner state even when pink shows');
        expect(service.subtitleNotifier.value?.color, const Color(0xFFFF007F));

        async.elapse(const Duration(seconds: 10));
        expect(service.isInSessionReminderActive, isTrue,
            reason: 'Pink must persist past the deadline');
      });
    });

    test('session_face_present invalid/null/missing => false with known session ID', () {
      fakeAsync((async) {
        service.handleIncomingMessage(
          '{"type":"state","listening":true,"conversation_active":true,"session_id":"sess_1"}',
        );
        // Non-bool flag (string) must be treated as NOT present even though raw face is true.
        service.handleIncomingMessage(
          '{"type":"gaze","face_detected":true,"session_face_present":"true","session_id":"sess_1","x":0.0,"y":0.0}',
        );
        expect(service.isSessionFacePresent, isFalse);

        // Explicit null flag => not present.
        service.handleIncomingMessage(
          '{"type":"gaze","face_detected":true,"session_face_present":null,"session_id":"sess_1","x":0.0,"y":0.0}',
        );
        expect(service.isSessionFacePresent, isFalse);

        // Missing owner flag cannot downgrade a known modern session to raw presence.
        service.handleIncomingMessage('{"type":"gaze","face_detected":true,"x":0.0,"y":0.0}');
        expect(service.isSessionFacePresent, isFalse);
        service.handleIncomingMessage('{"type":"gaze","face_detected":false,"x":0.0,"y":0.0}');
        expect(service.isSessionFacePresent, isFalse);
      });
    });

    test('Legacy raw fallback requires no state ID and no gaze ID', () {
      service.handleIncomingMessage('{"type":"state","conversation_active":true}');
      service.handleIncomingMessage('{"type":"gaze","face_detected":true}');
      expect(service.isSessionFacePresent, isTrue);
      service.handleIncomingMessage('{"type":"gaze","face_detected":false}');
      expect(service.isSessionFacePresent, isFalse);
      service.handleIncomingMessage('{"type":"gaze","face_detected":true,"session_id":"modern"}');
      expect(service.isFaceDetected, isTrue);
      expect(service.isSessionFacePresent, isFalse);
    });

    test('Missing owner flag with matching modern ID keeps the 5s deadline and still shows pink', () {
      fakeAsync((async) {
        service.handleIncomingMessage('{"type":"state","conversation_active":true,"session_id":"modern"}');
        service.handleIncomingMessage('{"type":"gaze","face_detected":true,"session_face_present":true,"session_id":"modern"}');
        service.handleIncomingMessage('{"type":"subtitle","text":"Answer","message_id":"modern_answer"}');
        service.handleIncomingMessage('{"type":"mouth","active":true,"message_id":"modern_answer"}');
        service.handleIncomingMessage('{"type":"mouth","active":false,"message_id":"modern_answer"}');
        expect(service.isInSessionReminderTimerActive, isTrue);
        service.handleIncomingMessage('{"type":"gaze","face_detected":true,"session_id":"modern"}');
        expect(service.isFaceDetected, isTrue);
        expect(service.isSessionFacePresent, isFalse);
        expect(service.isInSessionReminderTimerActive, isTrue,
            reason: 'Thiếu cờ owner không hủy deadline 5s');
        async.elapse(const Duration(seconds: 5));
        expect(service.isInSessionReminderElapsed, isTrue);
        expect(service.isInSessionReminderActive, isTrue,
            reason: 'Missing owner flag no longer gates pink after 5s');
        expect(service.subtitleNotifier.value?.color, const Color(0xFFFF007F));

        // Owner xác minh quay lại -> không restart timer, pink giữ nguyên.
        service.handleIncomingMessage(
          '{"type":"gaze","face_detected":true,"session_face_present":true,"session_id":"modern"}',
        );
        expect(service.isSessionFacePresent, isTrue);
        expect(service.isInSessionReminderActive, isTrue);
        expect(service.isInSessionReminderTimerActive, isFalse);
      });
    });

    test('First explicit session ID clears legacy owner but preserves valid caption', () {
      fakeAsync((async) {
        service.handleIncomingMessage('{"type":"state","conversation_active":true}');
        service.handleIncomingMessage('{"type":"gaze","face_detected":true}');
        service.handleIncomingMessage('{"type":"subtitle","text":"Legacy answer","message_id":"legacy_answer"}');
        service.handleIncomingMessage('{"type":"mouth","active":true,"message_id":"legacy_answer"}');
        service.handleIncomingMessage('{"type":"mouth","active":false,"message_id":"legacy_answer"}');
        expect(service.isSessionFacePresent, isTrue);
        final caption = service.subtitleNotifier.value;
        service.handleIncomingMessage('{"type":"state","conversation_active":true,"session_id":"first_id"}');
        expect(service.isSessionFacePresent, isFalse);
        expect(service.subtitleNotifier.value, same(caption));
        expect(service.lastAnswerSubtitle, same(caption));
        expect(service.isInSessionReminderTimerActive, isTrue,
            reason: 'Deadline 5s giữ nguyên, chạy độc lập với owner presence');
        async.elapse(const Duration(seconds: 5));
        expect(service.isInSessionReminderElapsed, isTrue);
        expect(service.isInSessionReminderActive, isTrue,
            reason: 'Pink hiện tại 5s dù legacy owner đã bị clear');
        expect(service.isSessionFacePresent, isFalse);
        service.handleIncomingMessage('{"type":"gaze","face_detected":true,"session_face_present":true,"session_id":"first_id"}');
        expect(service.isSessionFacePresent, isTrue);
        expect(service.isInSessionReminderTimerActive, isFalse);
        expect(service.subtitleNotifier.value?.color, const Color(0xFFFF007F));
      });
    });

    test('Stale terminal state (old session_id) does not close the new active session', () {
      fakeAsync((async) {
        service.handleIncomingMessage(
          '{"type":"state","listening":true,"conversation_active":true,"session_id":"sess_new"}',
        );
        service.handleIncomingMessage(
          '{"type":"gaze","face_detected":true,"session_face_present":true,"session_id":"sess_new","x":0.0,"y":0.0}',
        );
        service.handleIncomingMessage('{"type":"subtitle","text":"Câu trả lời","message_id":"seg_ns"}');
        service.handleIncomingMessage('{"type":"mouth","active":true,"message_id":"seg_ns","duration_ms":1000}');
        service.handleIncomingMessage('{"type":"mouth","active":false,"message_id":"seg_ns"}');
        async.elapse(const Duration(seconds: 5));
        expect(service.isInSessionReminderActive, isTrue);

        // Stale terminal state from a previous session must be ignored entirely.
        service.handleIncomingMessage(
          '{"type":"state","listening":false,"conversation_active":false,"session_id":"sess_old"}',
        );
        expect(service.isConversationActive, isTrue,
            reason: 'Stale terminal state must not close the new active session');
        expect(service.isInSessionReminderActive, isTrue,
            reason: 'Stale terminal state must not purge new pink');
        expect(service.subtitleNotifier.value?.color, const Color(0xFFFF007F));

        // It also must not stop a fresh mouth segment of the current session.
        service.handleIncomingMessage('{"type":"subtitle","text":"Câu mới","message_id":"seg_ns2"}');
        service.handleIncomingMessage('{"type":"mouth","active":true,"message_id":"seg_ns2","duration_ms":1000}');
        expect(engine.isSpeaking, isTrue);
      });
    });

    test('New state with a different session_id clears old pink/owner then activates fresh', () {
      fakeAsync((async) {
        service.handleIncomingMessage(
          '{"type":"state","listening":true,"conversation_active":true,"session_id":"sess_a"}',
        );
        service.handleIncomingMessage(
          '{"type":"gaze","face_detected":true,"session_face_present":true,"session_id":"sess_a","x":0.0,"y":0.0}',
        );
        expect(service.isSessionFacePresent, isTrue);
        service.handleIncomingMessage('{"type":"subtitle","text":"Câu trả lời cũ","message_id":"seg_a"}');
        service.handleIncomingMessage('{"type":"mouth","active":true,"message_id":"seg_a","duration_ms":1000}');
        service.handleIncomingMessage('{"type":"mouth","active":false,"message_id":"seg_a"}');
        async.elapse(const Duration(seconds: 5));
        expect(service.isInSessionReminderActive, isTrue);

        service.handleIncomingMessage(
          '{"type":"state","listening":true,"conversation_active":true,"session_id":"sess_b"}',
        );
        expect(service.isConversationActive, isTrue);
        expect(service.isInSessionReminderActive, isFalse,
            reason: 'Old pink must be cleared when a new session activates');
        expect(service.isSessionFacePresent, isFalse,
            reason: 'Owner must be untrusted until a matching gaze arrives');
        expect(service.subtitleNotifier.value?.text,
            RobotSocketService.defaultWaitingText,
            reason: 'No old caption must leak into the new session');
        expect(service.subtitleNotifier.value?.color, const Color(0xFFFFA500));

        // Matching gaze for the new session re-establishes owner presence.
        service.handleIncomingMessage(
          '{"type":"gaze","face_detected":true,"session_face_present":true,"session_id":"sess_b","x":0.0,"y":0.0}',
        );
        expect(service.isSessionFacePresent, isTrue);
      });
    });

    test('Idle/reset clears session owner presence and legacy no-ID end still closes', () {
      fakeAsync((async) {
        service.handleIncomingMessage(
          '{"type":"state","listening":true,"conversation_active":true,"session_id":"sess_x"}',
        );
        service.handleIncomingMessage(
          '{"type":"gaze","face_detected":true,"session_face_present":true,"session_id":"sess_x","x":0.0,"y":0.0}',
        );
        expect(service.isSessionFacePresent, isTrue);

        // Explicit reset must clear owner presence so it cannot leak into a later session.
        service.handleIncomingMessage('{"type":"reset"}');
        expect(service.isConversationActive, isFalse);
        expect(service.isSessionFacePresent, isFalse,
            reason: 'resetToWaitingMode must clear owner presence');

        // Legacy end state without session_id still closes a live session (backward-compat).
        service.handleIncomingMessage(
          '{"type":"state","listening":true,"conversation_active":true,"session_id":"sess_legacy"}',
        );
        service.handleIncomingMessage(
          '{"type":"gaze","face_detected":true,"session_face_present":true,"session_id":"sess_legacy","x":0.0,"y":0.0}',
        );
        expect(service.isConversationActive, isTrue);
        service.handleIncomingMessage('{"type":"state","listening":false,"conversation_active":false}');
        expect(service.isConversationActive, isFalse);
        expect(service.isSessionFacePresent, isFalse);
      });
    });

    test('Clarify playback events then owner jitter at t=2/t=4 keeps one deadline; pink exactly at t=5', () {
      fakeAsync((async) {
        service.handleIncomingMessage(
          '{"type":"state","listening":true,"conversation_active":true,"session_id":"cafe"}',
        );
        service.handleIncomingMessage(
          '{"type":"gaze","face_detected":true,"session_face_present":true,"session_id":"cafe","x":0.0,"y":0.0}',
        );

        // Chuỗi playback clarify (synthetic events): subtitle + mouth true/false.
        service.handleIncomingMessage(
          '{"type":"subtitle","text":"Dạ em chưa nghe rõ ý anh/chị. Anh/chị vui lòng nói lại giúp em được không ạ?","message_id":"clarify_1"}',
        );
        service.handleIncomingMessage(
          '{"type":"mouth","active":true,"message_id":"clarify_1","duration_ms":2600}',
        );
        service.handleIncomingMessage('{"type":"mouth","active":false,"message_id":"clarify_1"}');
        expect(service.isInSessionReminderTimerActive, isTrue);

        // t=2.0s -> owner jitter 100ms absents rồi trở lại: deadline không đổi.
        async.elapse(const Duration(seconds: 2));
        service.handleIncomingMessage(
          '{"type":"gaze","face_detected":false,"session_face_present":false,"session_id":"cafe","x":0.0,"y":0.0}',
        );
        async.elapse(const Duration(milliseconds: 100));
        service.handleIncomingMessage(
          '{"type":"gaze","face_detected":true,"session_face_present":true,"session_id":"cafe","x":0.0,"y":0.0}',
        );

        // t=4.0s -> jitter thứ hai giống hệt.
        async.elapse(const Duration(milliseconds: 1900));
        service.handleIncomingMessage(
          '{"type":"gaze","face_detected":false,"session_face_present":false,"session_id":"cafe","x":0.0,"y":0.0}',
        );
        async.elapse(const Duration(milliseconds: 100));
        service.handleIncomingMessage(
          '{"type":"gaze","face_detected":true,"session_face_present":true,"session_id":"cafe","x":0.0,"y":0.0}',
        );
        expect(service.isInSessionReminderTimerActive, isTrue,
            reason: 'Owner jitter must not restart the 5s deadline');

        async.elapse(const Duration(milliseconds: 800)); // t=4.9s
        expect(service.isInSessionReminderActive, isFalse);
        async.elapse(const Duration(milliseconds: 100)); // t=5.0s
        expect(service.isInSessionReminderActive, isTrue,
            reason: 'Pink must appear exactly 5s after clarify audio end');
        expect(service.subtitleNotifier.value?.color, const Color(0xFFFF007F));
        expect(service.subtitleNotifier.value?.text,
            RobotSocketService.defaultInSessionReminderText);
      });
    });

    test('Boundary while absent: no pink at 4.999s, pink at 5.000s despite stranger/malformed/stale gaze', () {
      fakeAsync((async) {
        service.handleIncomingMessage(
          '{"type":"state","listening":true,"conversation_active":true,"session_id":"cafe2"}',
        );
        service.handleIncomingMessage(
          '{"type":"gaze","face_detected":true,"session_face_present":true,"session_id":"cafe2","x":0.0,"y":0.0}',
        );
        service.handleIncomingMessage('{"type":"subtitle","text":"Dạ vâng ạ","message_id":"ans_1"}');
        service.handleIncomingMessage('{"type":"mouth","active":true,"message_id":"ans_1","duration_ms":1200}');
        service.handleIncomingMessage('{"type":"mouth","active":false,"message_id":"ans_1"}');

        // Owner rời đi ngay sau khi audio kết thúc.
        service.handleIncomingMessage(
          '{"type":"gaze","face_detected":false,"session_face_present":false,"session_id":"cafe2","x":0.0,"y":0.0}',
        );
        async.elapse(const Duration(milliseconds: 4999));
        expect(service.isInSessionReminderElapsed, isFalse);
        expect(service.isInSessionReminderActive, isFalse,
            reason: 'Không được hiện sớm trước 5s');

        // Malformed owner flag / stranger / stale session không đổi identity, không chặn pink.
        service.handleIncomingMessage(
          '{"type":"gaze","face_detected":true,"session_face_present":"true","session_id":"cafe2","x":0.0,"y":0.0}',
        );
        expect(service.isSessionFacePresent, isFalse);
        service.handleIncomingMessage(
          '{"type":"gaze","face_detected":true,"session_face_present":false,"session_id":"cafe2","x":0.0,"y":0.0}',
        );
        expect(service.isSessionFacePresent, isFalse);
        service.handleIncomingMessage(
          '{"type":"gaze","face_detected":true,"session_face_present":true,"session_id":"stale_sess","x":0.0,"y":0.0}',
        );
        expect(service.isSessionFacePresent, isFalse,
            reason: 'Stale gaze must not flip owner state');

        async.elapse(const Duration(milliseconds: 1)); // 5.000s
        expect(service.isInSessionReminderElapsed, isTrue);
        expect(service.isInSessionReminderActive, isTrue,
            reason: 'Pink hiện tại 5.000s dù owner absent/stranger');
        expect(service.subtitleNotifier.value?.color, const Color(0xFFFF007F));
        expect(service.isSessionFacePresent, isFalse,
            reason: 'Identity vẫn unverified; reminder không còn gate theo owner');
        expect(service.isInSessionReminderTimerActive, isFalse);
      });
    });

    test('Boundary with no gaze ever: no pink at 4.999s, pink at 5.000s while session active', () {
      fakeAsync((async) {
        // Chưa từng nhận gaze -> owner false, raw face false.
        service.handleIncomingMessage(
          '{"type":"state","listening":true,"conversation_active":true,"session_id":"dark"}',
        );
        expect(service.isSessionFacePresent, isFalse);
        expect(service.isFaceDetected, isFalse);

        service.handleIncomingMessage('{"type":"subtitle","text":"Câu trả lời","message_id":"seg_dark"}');
        service.handleIncomingMessage('{"type":"mouth","active":true,"message_id":"seg_dark","duration_ms":1000}');
        service.handleIncomingMessage('{"type":"mouth","active":false,"message_id":"seg_dark"}');
        expect(service.isInSessionReminderTimerActive, isTrue);

        async.elapse(const Duration(milliseconds: 4999));
        expect(service.isInSessionReminderActive, isFalse,
            reason: 'Không được hiện sớm ở 4.999s');
        expect(service.isInSessionReminderElapsed, isFalse);

        async.elapse(const Duration(milliseconds: 1));
        expect(service.isInSessionReminderElapsed, isTrue);
        expect(service.isInSessionReminderActive, isTrue,
            reason: 'Phải hiện tại 5.000s dù chưa từng có gaze và owner absent');
        expect(service.subtitleNotifier.value?.color, const Color(0xFFFF007F));
        expect(service.subtitleNotifier.value?.text,
            RobotSocketService.defaultInSessionReminderText);
        expect(service.isSessionFacePresent, isFalse,
            reason: 'Identity vẫn unverified; chỉ reminder bỏ gate');
      });
    });

    test('Pending segment before the 5s deadline cancels the reminder (no pink)', () {
      fakeAsync((async) {
        service.handleIncomingMessage(
          '{"type":"state","listening":true,"conversation_active":true,"session_id":"pend"}',
        );
        service.handleIncomingMessage('{"type":"subtitle","text":"Câu trả lời","message_id":"seg_pend1"}');
        service.handleIncomingMessage('{"type":"mouth","active":true,"message_id":"seg_pend1","duration_ms":1000}');
        service.handleIncomingMessage('{"type":"mouth","active":false,"message_id":"seg_pend1"}');
        expect(service.isInSessionReminderTimerActive, isTrue);

        // Segment kế tiếp ACK trước khi subtitle tới -> pending, chưa phát.
        async.elapse(const Duration(seconds: 2));
        service.handleIncomingMessage('{"type":"mouth","active":true,"message_id":"seg_pend2","duration_ms":1000}');
        expect(service.pendingMouthActiveIds.contains('seg_pend2'), isTrue);
        expect(service.isInSessionReminderTimerActive, isFalse,
            reason: 'Mouth ACK mới (pending segment) là cancellation thật');
        expect(service.isInSessionReminderElapsed, isFalse);

        async.elapse(const Duration(seconds: 10));
        expect(service.isInSessionReminderActive, isFalse,
            reason: 'Pending segment mới không được phép hiện pink cũ');
        expect(service.subtitleNotifier.value?.color, isNot(const Color(0xFFFF007F)));
      });
    });

    test('Expired deadline is cleared by genuine audio, session rollover, session end and disconnect', () {
      fakeAsync((async) {
        void activateOwner(String sessionId) {
          service.handleIncomingMessage(
            '{"type":"state","listening":true,"conversation_active":true,"session_id":"$sessionId"}',
          );
          service.handleIncomingMessage(
            '{"type":"gaze","face_detected":true,"session_face_present":true,"session_id":"$sessionId","x":0.0,"y":0.0}',
          );
        }

        void answerThenExpireWhileAbsent(String sessionId, String segId) {
          service.handleIncomingMessage('{"type":"subtitle","text":"Câu trả lời","message_id":"$segId"}');
          service.handleIncomingMessage('{"type":"mouth","active":true,"message_id":"$segId","duration_ms":1000}');
          service.handleIncomingMessage('{"type":"mouth","active":false,"message_id":"$segId"}');
          service.handleIncomingMessage(
            '{"type":"gaze","face_detected":false,"session_face_present":false,"session_id":"$sessionId","x":0.0,"y":0.0}',
          );
          async.elapse(const Duration(seconds: 5));
          expect(service.isInSessionReminderElapsed, isTrue);
          expect(service.isInSessionReminderActive, isTrue,
              reason: 'Pink hiện tại 5s dù owner vắng');
        }

        // (a) Audio mới (subtitle + mouth true) xóa trạng thái đã hết deadline.
        activateOwner('cafe_a');
        answerThenExpireWhileAbsent('cafe_a', 'seg_a1');
        service.handleIncomingMessage('{"type":"subtitle","text":"Câu hỏi mới","message_id":"seg_a2"}');
        expect(service.isInSessionReminderElapsed, isFalse,
            reason: 'New subtitle is genuine cancellation and clears expired deadline');
        service.handleIncomingMessage('{"type":"mouth","active":true,"message_id":"seg_a2","duration_ms":1000}');
        service.handleIncomingMessage(
          '{"type":"gaze","face_detected":true,"session_face_present":true,"session_id":"cafe_a","x":0.0,"y":0.0}',
        );
        expect(service.isInSessionReminderActive, isFalse,
            reason: 'Stale overdue state must not surface after genuine new audio');
        service.handleIncomingMessage('{"type":"mouth","active":false,"message_id":"seg_a2"}');

        // (b) Session rollover xóa sạch deadline đã hết của phiên cũ.
        answerThenExpireWhileAbsent('cafe_a', 'seg_a3');
        service.handleIncomingMessage(
          '{"type":"state","listening":true,"conversation_active":true,"session_id":"cafe_b"}',
        );
        expect(service.isInSessionReminderElapsed, isFalse);
        expect(service.isInSessionReminderActive, isFalse);
        expect(service.isInSessionReminderTimerActive, isFalse);
        expect(service.subtitleNotifier.value?.color, const Color(0xFFFFA500));

        // (c) Session end về waiting mode và xóa deadline.
        activateOwner('cafe_b');
        answerThenExpireWhileAbsent('cafe_b', 'seg_b1');
        service.handleIncomingMessage('{"type":"state","listening":false,"conversation_active":false}');
        expect(service.isInSessionReminderElapsed, isFalse);
        expect(service.isInSessionReminderActive, isFalse);
        expect(service.isInSessionReminderTimerActive, isFalse);
        expect(service.subtitleNotifier.value?.color, const Color(0xFFFFA500));

        // (d) Disconnect xóa deadline đã hết.
        activateOwner('cafe_c');
        answerThenExpireWhileAbsent('cafe_c', 'seg_c1');
        service.disconnect();
        expect(service.isInSessionReminderElapsed, isFalse);
        expect(service.isInSessionReminderActive, isFalse);
        expect(service.isInSessionReminderTimerActive, isFalse);
        expect(service.isConversationActive, isFalse);
      });
    });
  });
}
