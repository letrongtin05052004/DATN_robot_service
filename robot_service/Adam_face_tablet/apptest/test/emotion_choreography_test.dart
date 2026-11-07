import 'dart:convert';
import 'package:flutter_test/flutter_test.dart';
import 'package:apptest/adam/adam_emotion.dart';
import 'package:apptest/adam/adam_face_engine.dart';
import 'package:apptest/adam/face_pose.dart';
import 'package:apptest/services/robot_socket_service.dart';

void main() {
  group('Emotion Choreography & Lifecycle Tests', () {
    late AdamFaceEngine engine;

    setUp(() {
      engine = AdamFaceEngine();
    });

    tearDown(() {
      engine.dispose();
    });

    test('Engine parses and executes composite choreography steps', () async {
      final payload = {
        'type': 'emotion_choreography',
        'turn_id': 'turn_test_1',
        'generation': 1,
        'lead': {'emotion': 'THINKING', 'duration_ms': 100, 'intensity': 0.8},
        'primary': {'emotion': 'HAPPY', 'duration_ms': 150, 'intensity': 1.0},
        'settle': {'emotion': 'NORMAL', 'duration_ms': 100, 'intensity': 0.9},
      };

      engine.applyChoreography(payload);
      expect(engine.isExecutingChoreography, isTrue);
      expect(engine.currentChoreographyGeneration, equals(1));
      expect(engine.currentChoreographyTurnId, equals('turn_test_1'));
      expect(engine.currentEmotion, equals(AdamEmotion.thinking));

      // Chờ bước lead hoàn tất (100ms) chuyển sang primary (happy)
      await Future<void>.delayed(const Duration(milliseconds: 120));
      expect(engine.currentEmotion, equals(AdamEmotion.happy));

      // Chờ bước primary hoàn tất (150ms) chuyển sang settle (normal)
      await Future<void>.delayed(const Duration(milliseconds: 160));
      expect(engine.currentEmotion, equals(AdamEmotion.normal));

      // Chờ bước settle hoàn tất (100ms)
      await Future<void>.delayed(const Duration(milliseconds: 120));
      expect(engine.isExecutingChoreography, isFalse);
    });

    test('Stale generation choreography packets are safely ignored', () async {
      final payload1 = {
        'type': 'emotion_choreography',
        'turn_id': 'turn_1',
        'generation': 5,
        'primary': {
          'emotion': 'BIG_SMILE',
          'duration_ms': 200,
          'intensity': 1.0,
        },
      };
      engine.applyChoreography(payload1);
      expect(engine.currentEmotion, equals(AdamEmotion.bigSmile));
      expect(engine.currentChoreographyGeneration, equals(5));

      // Packet cũ với generation 3 phải bị bỏ qua
      final stalePayload = {
        'type': 'emotion_choreography',
        'turn_id': 'turn_old',
        'generation': 3,
        'primary': {'emotion': 'SAD', 'duration_ms': 200, 'intensity': 1.0},
      };
      engine.applyChoreography(stalePayload);
      expect(engine.currentEmotion, equals(AdamEmotion.bigSmile));
      expect(engine.currentChoreographyGeneration, equals(5));
    });

    test(
      'cancelChoreography cancels active sequence and settles safely',
      () async {
        final payload = {
          'type': 'emotion_choreography',
          'turn_id': 'turn_2',
          'generation': 10,
          'lead': {
            'emotion': 'SURPRISED',
            'duration_ms': 300,
            'intensity': 1.0,
          },
          'primary': {
            'emotion': 'CELEBRATING',
            'duration_ms': 500,
            'intensity': 1.0,
          },
        };

        engine.applyChoreography(payload);
        expect(engine.isExecutingChoreography, isTrue);
        expect(engine.currentEmotion, equals(AdamEmotion.surprised));

        // Hủy sequence
        engine.cancelChoreography(generation: 10, turnId: 'turn_2');
        expect(engine.isExecutingChoreography, isFalse);

        // Chờ một khoảng thời gian dài hơn duration ban đầu, đảm bảo không tự ý nhảy sang CELEBRATING
        await Future<void>.delayed(const Duration(milliseconds: 350));
        expect(engine.currentEmotion, isNot(equals(AdamEmotion.celebrating)));
      },
    );

    test(
      'Stale cancel does not interrupt newer generation choreography',
      () async {
        final payload = {
          'type': 'emotion_choreography',
          'turn_id': 'turn_new',
          'generation': 20,
          'primary': {
            'emotion': 'ENCOURAGING',
            'duration_ms': 300,
            'intensity': 1.0,
          },
        };
        engine.applyChoreography(payload);
        expect(engine.isExecutingChoreography, isTrue);

        // Cancel từ generation cũ (15) không được hủy gen 20
        engine.cancelChoreography(generation: 15, turnId: 'turn_old');
        expect(engine.isExecutingChoreography, isTrue);
        expect(engine.currentEmotion, equals(AdamEmotion.encouraging));
      },
    );

    test(
      'Restricted semantic lease protects against normal choreography',
      () async {
        // Giả sử backend đang giữ restricted lease ANGRY
        engine.setEmotionEnum(AdamEmotion.angry);
        expect(engine.hasRestrictedLease, isTrue);

        // Gửi choreography thông thường
        final normalChoreography = {
          'type': 'emotion_choreography',
          'turn_id': 'turn_normal',
          'generation': 30,
          'primary': {'emotion': 'HAPPY', 'duration_ms': 200, 'intensity': 1.0},
        };
        engine.applyChoreography(normalChoreography);

        // Vẫn giữ ANGRY, không bị ghi đè
        expect(engine.currentEmotion, equals(AdamEmotion.angry));
      },
    );

    test('Intensity blends pose with neutral pose without rig crash', () {
      final happyFull = FacePoseLibrary.get(AdamEmotion.happy);
      final normalPose = FacePoseLibrary.get(AdamEmotion.normal);
      final blended = FacePose.lerp(normalPose, happyFull, 0.5);

      expect(blended.emotion, equals(AdamEmotion.happy));
      // Kiểm tra interpolation các thông số mắt, miệng, lông mày không bị NaN hoặc null
      expect(blended.brow.leftOffsetY, isNotNull);
      expect(blended.leftEye.height, isNotNull);
      expect(blended.mouth.width, isNotNull);

      // Apply choreography với intensity 0.6
      final payload = {
        'type': 'emotion_choreography',
        'turn_id': 'turn_blend',
        'generation': 40,
        'primary': {
          'emotion': 'BIG_SMILE',
          'duration_ms': 100,
          'intensity': 0.6,
        },
      };
      engine.applyChoreography(payload);
      expect(engine.currentEmotion, equals(AdamEmotion.bigSmile));
    });

    test(
      'RobotSocketService dedupes production 3-payload chain leaving only choreography lifecycle',
      () async {
        final socketService = RobotSocketService(engine: engine);
        const decisionId = 'dec_prod_123';

        // 1. Legacy emotion payload phát từ backend
        final rawEmotion = jsonEncode({
          'type': 'emotion',
          'value': 'WELCOMING',
          'decision_id': decisionId,
          'has_choreography': true,
        });

        // 2. Legacy emotion_cue payload phát từ backend
        final rawCue = jsonEncode({
          'type': 'emotion_cue',
          'value': 'WELCOMING',
          'duration_ms': 3000,
          'source': 'greeting',
          'decision_id': decisionId,
          'has_choreography': true,
        });

        // 3. Versioned emotion_choreography payload
        final rawChoreo = jsonEncode({
          'type': 'emotion_choreography',
          'turn_id': 'turn_100',
          'generation': 1,
          'decision_id': decisionId,
          'primary': {
            'emotion': 'WELCOMING',
            'duration_ms': 120,
            'intensity': 1.0,
          },
          'settle': {'emotion': 'HAPPY', 'duration_ms': 100, 'intensity': 0.8},
        });

        // Gửi rawEmotion -> Phải bị dedupe, không gán backendEmotion tĩnh
        socketService.handleIncomingMessage(rawEmotion);
        expect(engine.backendEmotion, isNull);
        expect(engine.hasRestrictedLease, isFalse);

        // Gửi rawCue -> Phải bị dedupe, không tạo transient cue timer
        socketService.handleIncomingMessage(rawCue);
        expect(engine.backendEmotion, isNull);

        // Gửi rawChoreo -> Thực thi duy nhất một choreography lifecycle
        socketService.handleIncomingMessage(rawChoreo);
        expect(engine.isExecutingChoreography, isTrue);
        expect(engine.currentEmotion, equals(AdamEmotion.welcoming));

        // Chờ bước primary hoàn thành -> chuyển sang settle
        await Future<void>.delayed(const Duration(milliseconds: 140));
        expect(engine.currentEmotion, equals(AdamEmotion.happy));

        // Chờ bước settle hoàn thành
        await Future<void>.delayed(const Duration(milliseconds: 120));
        expect(engine.isExecutingChoreography, isFalse);
        // Đảm bảo không có legacy backendEmotion hoặc lease còn sót
        expect(engine.backendEmotion, isNull);
        expect(engine.hasRestrictedLease, isFalse);
      },
    );

    test(
      'RobotSocketService dedupes legacy messages when choreography arrives first',
      () {
        final socketService = RobotSocketService(engine: engine);
        const decisionId = 'dec_order_test_456';

        final rawChoreo = jsonEncode({
          'type': 'emotion_choreography',
          'turn_id': 'turn_200',
          'generation': 2,
          'decision_id': decisionId,
          'primary': {
            'emotion': 'CELEBRATING',
            'duration_ms': 200,
            'intensity': 1.0,
          },
        });
        final rawEmotion = jsonEncode({
          'type': 'emotion',
          'value': 'CELEBRATING',
          'decision_id': decisionId,
          'has_choreography': true,
        });
        final rawCue = jsonEncode({
          'type': 'emotion_cue',
          'value': 'CELEBRATING',
          'duration_ms': 2000,
          'decision_id': decisionId,
          'has_choreography': true,
        });

        socketService.handleIncomingMessage(rawChoreo);
        expect(engine.isExecutingChoreography, isTrue);
        expect(engine.currentEmotion, equals(AdamEmotion.celebrating));
        expect(engine.backendEmotion, isNull);

        // Gửi legacy sau -> đều bị bỏ qua an toàn vì decisionId đã được xử lý qua choreography
        socketService.handleIncomingMessage(rawEmotion);
        socketService.handleIncomingMessage(rawCue);
        expect(engine.backendEmotion, isNull);
      },
    );

    test(
      'RobotSocketService executes legacy emotion and cue when no choreography attached',
      () {
        final socketService = RobotSocketService(engine: engine);

        // Legacy emotion thuần túy (không có has_choreography)
        final rawEmotion = jsonEncode({'type': 'emotion', 'value': 'HAPPY'});
        socketService.handleIncomingMessage(rawEmotion);
        expect(engine.backendEmotion, equals(AdamEmotion.happy));
        expect(engine.currentEmotion, equals(AdamEmotion.happy));

        // Legacy emotion cue thuần túy
        final rawCue = jsonEncode({
          'type': 'emotion_cue',
          'value': 'SURPRISED',
          'duration_ms': 1000,
        });
        socketService.handleIncomingMessage(rawCue);
        expect(engine.currentEmotion, equals(AdamEmotion.surprised));
      },
    );
  });
}
