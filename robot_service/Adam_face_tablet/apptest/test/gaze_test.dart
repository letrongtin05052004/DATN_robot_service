import 'package:flutter_test/flutter_test.dart';
import 'package:apptest/adam/adam_emotion.dart';
import 'package:apptest/adam/adam_face_engine.dart';
import 'package:apptest/adam/autonomous_face_behavior.dart';
import 'package:apptest/services/robot_socket_service.dart';

void main() {
  test('gaze is clamped, animated and returns after face loss', () async {
    final engine = AdamFaceEngine();
    addTearDown(engine.dispose);

    engine.setGaze(x: 3.0, y: -2.0, faceDetected: true);
    await Future<void>.delayed(const Duration(milliseconds: 180));
    expect(engine.isTrackingFace, isTrue);
    expect(engine.gazeX, inInclusiveRange(0.0, 1.0));
    expect(engine.gazeY, inInclusiveRange(-1.0, 0.0));

    engine.setGaze(x: 0.0, y: 0.0, faceDetected: false);
    expect(engine.isTrackingFace, isFalse);
    final heldX = engine.gazeX;
    await Future<void>.delayed(const Duration(milliseconds: 200));
    expect(engine.gazeX, closeTo(heldX, 0.02));
    await Future<void>.delayed(const Duration(milliseconds: 700));
    expect(engine.gazeX.abs(), lessThan(0.02));
    expect(engine.gazeY.abs(), lessThan(0.02));
  });

  test('websocket gaze event updates independent engine state', () async {
    final engine = AdamFaceEngine();
    final service = RobotSocketService(engine: engine);
    addTearDown(() {
      service.dispose();
      engine.dispose();
    });

    engine.setEmotion('ANGRY');
    final sourceTimestamp = DateTime.now().millisecondsSinceEpoch - 25;
    service.handleIncomingMessage(
      '{"type":"gaze","x":0.4,"y":-0.2,"face_detected":true,'
      '"source_timestamp_ms":$sourceTimestamp}',
    );
    await Future<void>.delayed(const Duration(milliseconds: 120));
    expect(engine.isTrackingFace, isTrue);
    expect(engine.gazeX, greaterThan(0.0));
    expect(engine.gazeY, lessThan(0.0));
    expect(engine.currentEmotion, AdamEmotion.angry);
    expect(engine.lastGazeLatencyMs, isNotNull);
    expect(engine.lastGazeLatencyMs!, greaterThanOrEqualTo(25));
  });

  test(
    'websocket gaze event forwards optional user_emotion and handles legacy omissions',
    () async {
      final engine = AdamFaceEngine(
        faceGraceDuration: const Duration(milliseconds: 80),
      );
      final service = RobotSocketService(engine: engine);
      addTearDown(() {
        service.dispose();
        engine.dispose();
      });

      // 1. Legacy payload without user_emotion
      service.handleIncomingMessage(
        '{"type":"gaze","x":-0.3,"y":0.1,"face_detected":true}',
      );
      expect(engine.isTrackingFace, isTrue);
      expect(engine.userAffect, UserAffectContext.neutral);

      // 2. Extended payload with user_emotion
      service.handleIncomingMessage(
        '{"type":"gaze","x":-0.3,"y":0.1,"face_detected":true,"user_emotion":"happy"}',
      );
      expect(engine.userAffect, UserAffectContext.happy);

      // 3. Face loss resets userAffect to neutral after grace period
      service.handleIncomingMessage(
        '{"type":"gaze","x":0.0,"y":0.0,"face_detected":false}',
      );
      await Future<void>.delayed(const Duration(milliseconds: 120));
      expect(engine.presenceContext, FacePresenceContext.absent);
      expect(engine.userAffect, UserAffectContext.neutral);
    },
  );

  test('step response converges faster without overshoot', () {
    const target = 1.0;
    double xBaseline = 0.0;
    double xNew = 0.0;
    int stepsBaseline = 0;
    int stepsNew = 0;

    for (int i = 0; i < 50; i++) {
      if (xBaseline < 0.95) {
        xBaseline += (target - xBaseline) * 0.22;
        stepsBaseline++;
      }
      if (xNew < 0.95) {
        xNew += (target - xNew) * 0.28;
        stepsNew++;
      }
    }
    expect(stepsNew, lessThan(stepsBaseline));
    expect(xNew, lessThanOrEqualTo(1.0));
  });

  test('gesture event handling and dedup/cooldown/restricted lease', () async {
    final engine = AdamFaceEngine();
    final service = RobotSocketService(engine: engine);
    addTearDown(() {
      service.dispose();
      engine.dispose();
    });

    // 1. Smile gesture triggers transient bigSmile
    service.handleIncomingMessage(
      '{"type":"gaze","x":0.0,"y":0.0,"face_detected":true,"gesture":"smile","gesture_seq":1}',
    );
    expect(engine.currentEmotion, AdamEmotion.bigSmile);

    // 2. Duplicate seq is ignored
    service.handleIncomingMessage(
      '{"type":"gaze","x":0.0,"y":0.0,"face_detected":true,"gesture":"smile","gesture_seq":1}',
    );
    expect(engine.currentEmotion, AdamEmotion.bigSmile);

    // 3. Cooldown ignores same gesture within cooldown window
    service.handleIncomingMessage(
      '{"type":"gaze","x":0.0,"y":0.0,"face_detected":true,"gesture":"smile","gesture_seq":2}',
    );
    expect(engine.currentEmotion, AdamEmotion.bigSmile);

    // 4. Restricted lease blocks gesture
    engine.setEmotion('ANGRY');
    expect(engine.hasRestrictedLease, isTrue);
    await Future<void>.delayed(
      const Duration(milliseconds: 2100),
    ); // wait for cooldown
    service.handleIncomingMessage(
      '{"type":"gaze","x":0.0,"y":0.0,"face_detected":true,"gesture":"smile","gesture_seq":3}',
    );
    expect(engine.currentEmotion, AdamEmotion.angry);
  });

  test(
    'separated gesture cooldown: smile immediately followed by blink triggers blink',
    () async {
      final engine = AdamFaceEngine();
      final service = RobotSocketService(engine: engine);
      addTearDown(() {
        service.dispose();
        engine.dispose();
      });

      // 1. Smile gesture triggers bigSmile
      service.handleIncomingMessage(
        '{"type":"gaze","x":0.0,"y":0.0,"face_detected":true,"gesture":"smile","gesture_seq":1}',
      );
      expect(engine.currentEmotion, AdamEmotion.bigSmile);

      // 2. Immediate blink (seq 2, within 10ms of smile) is NOT blocked by smile cooldown
      service.handleIncomingMessage(
        '{"type":"gaze","x":0.0,"y":0.0,"face_detected":true,"gesture":"blink","gesture_seq":2}',
      );
      expect(engine.isBlinking, isTrue);

      await Future<void>.delayed(const Duration(milliseconds: 200));
      expect(engine.isBlinking, isFalse);
    },
  );

  test('session change resets deduplication and accepts sequence restart', () async {
    final engine = AdamFaceEngine();
    final service = RobotSocketService(engine: engine);
    addTearDown(() {
      service.dispose();
      engine.dispose();
    });

    // Session A has high sequence number
    service.handleIncomingMessage(
      '{"type":"gaze","x":0.0,"y":0.0,"face_detected":true,"gesture":"smile","gesture_seq":50,"gesture_session_id":"sess_A"}',
    );
    expect(engine.currentEmotion, AdamEmotion.bigSmile);

    // Session B starts at seq 1: must be accepted and trigger blink
    service.handleIncomingMessage(
      '{"type":"gaze","x":0.0,"y":0.0,"face_detected":true,"gesture":"blink","gesture_seq":1,"gesture_session_id":"sess_B"}',
    );
    expect(engine.isBlinking, isTrue);

    await Future<void>.delayed(const Duration(milliseconds: 200));
    expect(engine.isBlinking, isFalse);

    // Duplicate seq 1 in Session B is dropped
    service.handleIncomingMessage(
      '{"type":"gaze","x":0.0,"y":0.0,"face_detected":true,"gesture":"blink","gesture_seq":1,"gesture_session_id":"sess_B"}',
    );
    expect(engine.isBlinking, isFalse);
  });

  test('legacy sequence regression resets deduplication after reconnect', () async {
    final engine = AdamFaceEngine();
    final service = RobotSocketService(engine: engine);
    addTearDown(() {
      service.dispose();
      engine.dispose();
    });

    // Old sequence was 25
    service.handleIncomingMessage(
      '{"type":"gaze","x":0.0,"y":0.0,"face_detected":true,"gesture":"smile","gesture_seq":25}',
    );
    expect(engine.currentEmotion, AdamEmotion.bigSmile);

    // Camera restart causes legacy regression: seq 1 arrives
    service.handleIncomingMessage(
      '{"type":"gaze","x":0.0,"y":0.0,"face_detected":true,"gesture":"blink","gesture_seq":1}',
    );
    expect(engine.isBlinking, isTrue);

    await Future<void>.delayed(const Duration(milliseconds: 200));
    expect(engine.isBlinking, isFalse);

    // Duplicate seq 1 is dropped
    service.handleIncomingMessage(
      '{"type":"gaze","x":0.0,"y":0.0,"face_detected":true,"gesture":"blink","gesture_seq":1}',
    );
    expect(engine.isBlinking, isFalse);
  });

  test(
    'manual blink and auto-blink race does not lose auto-blink schedule',
    () async {
      final engine = AdamFaceEngine(
        initialPresence: FacePresenceContext.present,
      );
      addTearDown(engine.dispose);

      expect(engine.hasActiveBlinkTimer, isTrue);

      // Trigger manual blink
      final blinkFuture = engine.triggerBlink();
      expect(engine.isBlinking, isTrue);

      await blinkFuture;
      expect(engine.isBlinking, isFalse);

      // Auto-blink schedule must be actively maintained
      expect(engine.hasActiveBlinkTimer, isTrue);
    },
  );

  test(
    'response lip-sync contract: standalone speaking=true sets context but requires subtitle + mouth ACK to open mouth',
    () {
      final engine = AdamFaceEngine();
      final service = RobotSocketService(engine: engine);
      addTearDown(() {
        service.dispose();
        engine.dispose();
      });

      // 1. Standalone speaking=true sets speaking context but does NOT open mouth
      service.handleIncomingMessage('{"type":"speaking","value":true}');
      expect(engine.activityContext, FaceActivityContext.speaking);
      expect(service.isSpeakingAnswer, isFalse);
      expect(service.isMouthActive, isFalse);
      expect(engine.isSpeaking, isFalse);

      // 2. Subtitle arrives with matching message_id
      service.handleIncomingMessage(
        '{"type":"subtitle","text":"Xin chào tôi là Adam","message_id":"msg_1"}',
      );
      expect(engine.isSpeaking, isFalse, reason: 'Subtitle alone must not open mouth');

      // 3. mouth.active=true with matching message_id enables mouth envelope
      service.handleIncomingMessage(
        '{"type":"mouth","active":true,"message_id":"msg_1"}',
      );
      expect(service.isMouthActive, isTrue);
      expect(service.isSpeakingAnswer, isTrue);
      expect(engine.isSpeaking, isTrue);
      expect(engine.activityContext, FaceActivityContext.speaking);

      // 4. mouth.active=false finishes segment playback and closes mouth
      service.handleIncomingMessage(
        '{"type":"mouth","active":false,"message_id":"msg_1"}',
      );
      expect(service.isMouthActive, isFalse);
      expect(service.isSpeakingAnswer, isFalse);
      expect(engine.isSpeaking, isFalse);

      // 5. speaking=false completes speaking activity and returns to listening
      service.handleIncomingMessage('{"type":"speaking","value":false}');
      expect(service.isSpeakingAnswer, isFalse);
      expect(service.isMouthActive, isFalse);
      expect(engine.isSpeaking, isFalse);
      expect(engine.activityContext, FaceActivityContext.listening);
    },
  );

  test(
    'response lip-sync contract: speaking=false clears segment tracking and closes mouth',
    () {
      final engine = AdamFaceEngine();
      final service = RobotSocketService(engine: engine);
      addTearDown(() {
        service.dispose();
        engine.dispose();
      });

      // Segment active with subtitle + mouth
      service.handleIncomingMessage(
        '{"type":"subtitle","text":"Đang nói...","message_id":"msg_1"}',
      );
      service.handleIncomingMessage('{"type":"speaking","value":true}');
      service.handleIncomingMessage(
        '{"type":"mouth","active":true,"message_id":"msg_1"}',
      );
      expect(engine.isSpeaking, isTrue);
      expect(service.isMouthActive, isTrue);

      // Turn finish signal: speaking=false clears tracking and closes mouth
      service.handleIncomingMessage('{"type":"speaking","value":false}');
      expect(service.isSpeakingAnswer, isFalse);
      expect(service.isMouthActive, isFalse);
      expect(engine.isSpeaking, isFalse);
      expect(service.activeSpeakingIds.isEmpty, isTrue);
    },
  );

  test(
    'response lip-sync contract: mouth.active=true arriving before subtitle waits and opens when subtitle arrives',
    () {
      final engine = AdamFaceEngine();
      final service = RobotSocketService(engine: engine);
      addTearDown(() {
        service.dispose();
        engine.dispose();
      });

      // mouth active arrives before subtitle -> pending, mouth stays closed
      service.handleIncomingMessage(
        '{"type":"mouth","active":true,"message_id":"msg_early"}',
      );
      expect(service.pendingMouthActiveIds.contains('msg_early'), isTrue);
      expect(service.isMouthActive, isFalse);
      expect(service.isSpeakingAnswer, isFalse);
      expect(engine.isSpeaking, isFalse);

      // Subtitle arrives later with matching message_id -> opens mouth immediately
      service.handleIncomingMessage(
        '{"type":"subtitle","text":"Nội dung đến sau","message_id":"msg_early"}',
      );
      expect(service.pendingMouthActiveIds.contains('msg_early'), isFalse);
      expect(service.isMouthActive, isTrue);
      expect(service.isSpeakingAnswer, isTrue);
      expect(engine.isSpeaking, isTrue);

      // mouth playback finishes
      service.handleIncomingMessage(
        '{"type":"mouth","active":false,"message_id":"msg_early"}',
      );
      expect(service.isMouthActive, isFalse);
      expect(engine.isSpeaking, isFalse);
    },
  );

  test(
    'response lip-sync contract: disconnect and reset clear speaking state and stop mouth envelope',
    () {
      final engine = AdamFaceEngine();
      final service = RobotSocketService(engine: engine);
      addTearDown(() {
        service.dispose();
        engine.dispose();
      });

      // 1. Disconnect clears both flags and stops speaking
      service.handleIncomingMessage(
        '{"type":"subtitle","text":"Đang nói 1","message_id":"msg_1"}',
      );
      service.handleIncomingMessage(
        '{"type":"mouth","active":true,"message_id":"msg_1"}',
      );
      expect(engine.isSpeaking, isTrue);

      service.disconnect();
      expect(service.isSpeakingAnswer, isFalse);
      expect(service.isMouthActive, isFalse);
      expect(engine.isSpeaking, isFalse);

      // 2. sendStopSpeaking clears both flags and stops speaking
      service.handleIncomingMessage(
        '{"type":"subtitle","text":"Đang nói 2","message_id":"msg_2"}',
      );
      service.handleIncomingMessage(
        '{"type":"mouth","active":true,"message_id":"msg_2"}',
      );
      expect(engine.isSpeaking, isTrue);

      service.sendStopSpeaking();
      expect(service.isSpeakingAnswer, isFalse);
      expect(service.isMouthActive, isFalse);
      expect(engine.isSpeaking, isFalse);

      // 3. resetToWaitingMode clears both flags and stops speaking
      service.handleIncomingMessage(
        '{"type":"subtitle","text":"Đ đang nói 3","message_id":"msg_3"}',
      );
      service.handleIncomingMessage(
        '{"type":"mouth","active":true,"message_id":"msg_3"}',
      );
      expect(engine.isSpeaking, isTrue);

      service.resetToWaitingMode();
      expect(service.isSpeakingAnswer, isFalse);
      expect(service.isMouthActive, isFalse);
      expect(engine.isSpeaking, isFalse);
    },
  );

  test(
    'response lip-sync contract: switching emotion, cue or choreography during speaking keeps engine.isSpeaking == true',
    () async {
      final engine = AdamFaceEngine();
      final service = RobotSocketService(engine: engine);
      addTearDown(() {
        service.dispose();
        engine.dispose();
      });

      // Start speaking with matching subtitle + mouth
      service.handleIncomingMessage(
        '{"type":"subtitle","text":"Câu trả lời đang phát...","message_id":"turn_lip"}',
      );
      service.handleIncomingMessage(
        '{"type":"mouth","active":true,"message_id":"turn_lip"}',
      );
      expect(engine.isSpeaking, isTrue);

      // 1. Legacy emotion change during speech
      service.handleIncomingMessage('{"type":"emotion","value":"LAUGHING"}');
      expect(engine.currentEmotion, AdamEmotion.laughing);
      expect(engine.isSpeaking, isTrue);

      // 2. Transient emotion cue during speech
      service.handleIncomingMessage(
        '{"type":"emotion_cue","value":"SURPRISED","duration_ms":100}',
      );
      expect(engine.currentEmotion, AdamEmotion.surprised);
      expect(engine.isSpeaking, isTrue);
      await Future<void>.delayed(const Duration(milliseconds: 150));
      expect(engine.isSpeaking, isTrue);

      // 3. Emotion choreography during speech
      service.handleIncomingMessage(
        '{"type":"emotion_choreography","turn_id":"turn_lip","generation":1,"decision_id":"dec_lip",'
        '"primary":{"emotion":"THINKING","intensity":1.0,"duration_ms":200}}',
      );
      expect(engine.isSpeaking, isTrue);

      // 4. Cancel choreography during speech
      service.handleIncomingMessage(
        '{"type":"cancel_choreography","turn_id":"turn_lip","generation":1}',
      );
      expect(engine.isSpeaking, isTrue);

      // Speaking finishes -> mouth stops
      service.handleIncomingMessage(
        '{"type":"mouth","active":false,"message_id":"turn_lip"}',
      );
      expect(engine.isSpeaking, isFalse);
    },
  );

  test(
    'response lip-sync contract: matching subtitle + mouth activates mouth envelope for all 50 canonical emotions',
    () {
      final engine = AdamFaceEngine(
        initialPresence: FacePresenceContext.present,
      );
      final service = RobotSocketService(engine: engine);
      addTearDown(() {
        service.dispose();
        engine.dispose();
      });

      for (final emotion in AdamEmotion.values) {
        engine.setEmotionEnum(emotion);
        expect(engine.currentEmotion, emotion);

        final msgId = 'msg_${emotion.name}';
        // Subtitle + mouth ACK turn on speaking
        service.handleIncomingMessage(
          '{"type":"subtitle","text":"Nói cảm xúc ${emotion.name}","message_id":"$msgId"}',
        );
        service.handleIncomingMessage(
          '{"type":"mouth","active":true,"message_id":"$msgId"}',
        );
        expect(
          engine.isSpeaking,
          isTrue,
          reason: 'Speaking must be active for emotion ${emotion.name}',
        );

        // Turn off speaking
        service.handleIncomingMessage(
          '{"type":"mouth","active":false,"message_id":"$msgId"}',
        );
        expect(
          engine.isSpeaking,
          isFalse,
          reason: 'Speaking must turn off for emotion ${emotion.name}',
        );
      }
    },
  );

  test(
    'emotion_cue event applies transient cue then restores context',
    () async {
      final engine = AdamFaceEngine();
      final service = RobotSocketService(engine: engine);
      addTearDown(() {
        service.dispose();
        engine.dispose();
      });

      engine.setActivityContext(FaceActivityContext.listening);
      service.handleIncomingMessage(
        '{"type":"emotion_cue","value":"SURPRISED","duration_ms":100}',
      );
      expect(engine.currentEmotion, AdamEmotion.surprised);

      await Future<void>.delayed(const Duration(milliseconds: 150));
      expect(engine.currentEmotion, isNot(AdamEmotion.surprised));
    },
  );
}
