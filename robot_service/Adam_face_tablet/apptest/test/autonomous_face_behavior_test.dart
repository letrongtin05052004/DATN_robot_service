import 'dart:math' as math;
import 'package:fake_async/fake_async.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:apptest/adam/adam_emotion.dart';
import 'package:apptest/adam/adam_face_engine.dart';
import 'package:apptest/adam/autonomous_face_behavior.dart';
import 'package:apptest/services/robot_socket_service.dart';

void main() {
  group('AutonomousFaceBehavior tests', () {
    test('Palettes never include forbidden negative emotions', () {
      final behavior = AutonomousFaceBehavior();

      // Kiểm tra tập restrictedEmotions gồm đúng 6 cảm xúc
      expect(
        AdamFaceEngine.restrictedEmotions,
        equals({
          AdamEmotion.crying,
          AdamEmotion.angry,
          AdamEmotion.superAngry,
          AdamEmotion.eyeRoll,
          AdamEmotion.dizzy,
          AdamEmotion.sweating,
        }),
      );

      for (final activity in FaceActivityContext.values) {
        final palette = behavior.getPaletteFor(activity);
        expect(palette, isNotEmpty);
        for (final emotion in palette) {
          expect(
            AutonomousFaceBehavior.excludedNegativeEmotions.contains(emotion),
            isFalse,
            reason:
                'Emotion $emotion is forbidden in friendly autonomous palette for $activity',
          );
          expect(
            AdamFaceEngine.restrictedEmotions.contains(emotion),
            isFalse,
            reason:
                'Restricted emotion $emotion must never be in autonomous palette for $activity',
          );
        }
      }

      // Kiểm tra qua toàn bộ các phối hợp ngữ cảnh hiện diện & sắc thái
      for (final activity in FaceActivityContext.values) {
        for (final presence in FacePresenceContext.values) {
          for (final affect in UserAffectContext.values) {
            final ctxPalette = behavior.getPaletteFor(
              activity,
              presence: presence,
              userAffect: affect,
            );
            for (final emotion in ctxPalette) {
              expect(
                AdamFaceEngine.restrictedEmotions.contains(emotion),
                isFalse,
                reason:
                    'Restricted emotion $emotion found in context palette ($activity, $presence, $affect)',
              );
            }
          }
        }
      }
    });

    test('Anti-repeat rule avoids immediately selecting the current emotion', () {
      final random = math.Random(42);
      final behavior = AutonomousFaceBehavior(random: random);

      for (final activity in FaceActivityContext.values) {
        final palette = behavior.getPaletteFor(activity);
        for (final current in palette) {
          for (var i = 0; i < 20; i++) {
            final decision = behavior.nextDecision(
              activity: activity,
              currentEmotion: current,
            );
            expect(
              decision.emotion,
              isNot(equals(current)),
              reason:
                  'Decision must not repeat $current immediately when alternatives exist in $activity',
            );
          }
        }
      }
    });

    test('Hold duration falls within specified ranges for each activity', () {
      final random = math.Random(12345);
      final behavior = AutonomousFaceBehavior(random: random);

      for (final activity in FaceActivityContext.values) {
        final (minMs, maxMs) = behavior.getDurationRangeFor(activity);
        for (var i = 0; i < 50; i++) {
          final decision = behavior.nextDecision(
            activity: activity,
            currentEmotion: AdamEmotion.normal,
          );
          final ms = decision.holdDuration.inMilliseconds;
          expect(ms, greaterThanOrEqualTo(minMs));
          expect(ms, lessThanOrEqualTo(maxMs));
        }
      }
    });

    test(
      'Seeded decisions produce deterministic results and varied timing',
      () {
        final behaviorA = AutonomousFaceBehavior(random: math.Random(999));
        final behaviorB = AutonomousFaceBehavior(random: math.Random(999));

        final decisionsA = List.generate(
          10,
          (i) => behaviorA.nextDecision(
            activity: FaceActivityContext.idle,
            currentEmotion: AdamEmotion.normal,
          ),
        );
        final decisionsB = List.generate(
          10,
          (i) => behaviorB.nextDecision(
            activity: FaceActivityContext.idle,
            currentEmotion: AdamEmotion.normal,
          ),
        );

        for (var i = 0; i < 10; i++) {
          expect(decisionsA[i].emotion, equals(decisionsB[i].emotion));
          expect(
            decisionsA[i].holdDuration,
            equals(decisionsB[i].holdDuration),
          );
        }

        final uniqueEmotions = decisionsA.map((d) => d.emotion).toSet();
        final uniqueDurations = decisionsA.map((d) => d.holdDuration).toSet();
        expect(uniqueEmotions.length, greaterThan(1));
        expect(uniqueDurations.length, greaterThan(1));
      },
    );

    test(
      'Blink schedule produces varying intervals and occasional double blinks',
      () {
        final behavior = AutonomousFaceBehavior(random: math.Random(2026));
        final intervals = <Duration>[];
        var doubleBlinkCount = 0;

        for (var i = 0; i < 100; i++) {
          final (duration, isDouble) = behavior.nextBlinkSchedule();
          intervals.add(duration);
          if (isDouble) doubleBlinkCount++;
          expect(duration.inMilliseconds, inInclusiveRange(2500, 5500));
        }

        expect(intervals.toSet().length, greaterThan(5));
        expect(doubleBlinkCount, greaterThan(0));
        expect(doubleBlinkCount, lessThan(35));
      },
    );

    test('Autonomous gaze and micro-saccade ranges stay bounded', () {
      final behavior = AutonomousFaceBehavior(random: math.Random(777));
      for (var i = 0; i < 50; i++) {
        final (dx, dy) = behavior.nextMicroSaccade();
        expect(dx, inInclusiveRange(-0.04, 0.04));
        expect(dy, inInclusiveRange(-0.03, 0.03));

        final (tx, ty) = behavior.nextAutonomousGazeTarget();
        expect(tx, inInclusiveRange(-0.25, 0.25));
        expect(ty, inInclusiveRange(-0.15, 0.15));

        final gazeDuration = behavior.nextAutonomousGazeDuration();
        expect(gazeDuration.inMilliseconds, inInclusiveRange(2000, 4500));
      }
    });
  });

  group('AdamFaceEngine Integration tests', () {
    test(
      'Emotion transition creates smooth progress and retains previousEmotion',
      () async {
        final engine = AdamFaceEngine(
          initialPresence: FacePresenceContext.present,
        );
        addTearDown(engine.dispose);

        expect(engine.currentEmotion, AdamEmotion.normal);
        expect(engine.previousEmotion, isNull);
        expect(engine.transitionProgress, 1.0);

        engine.setEmotionEnum(AdamEmotion.happy);
        // Ngay sau khi set, transition bắt đầu
        expect(engine.currentEmotion, AdamEmotion.happy);
        expect(engine.previousEmotion, AdamEmotion.normal);
        expect(engine.transitionProgress, inInclusiveRange(0.0, 1.0));

        // Chờ hoàn tất transition (~620ms)
        await Future<void>.delayed(const Duration(milliseconds: 700));
        expect(engine.currentEmotion, AdamEmotion.happy);
        expect(engine.previousEmotion, isNull);
        expect(engine.transitionProgress, 1.0);
      },
    );

    test(
      'Semantic emotion lease respects backend and releases back to autonomous',
      () async {
        // Lease ngắn 200ms để kiểm thử lease expiration
        final engine = AdamFaceEngine(
          backendLeaseDuration: const Duration(milliseconds: 200),
        );
        addTearDown(engine.dispose);

        engine.setEmotion('ANGRY');
        expect(engine.currentEmotion, AdamEmotion.angry);
        expect(engine.backendEmotion, AdamEmotion.angry);

        // Chờ lease hết hạn
        await Future<void>.delayed(const Duration(milliseconds: 250));
        expect(engine.backendEmotion, isNull);
      },
    );

    test(
      'NORMAL emotion from backend immediately clears semantic lease',
      () async {
        final engine = AdamFaceEngine(
          initialPresence: FacePresenceContext.present,
          backendLeaseDuration: const Duration(seconds: 10),
        );
        addTearDown(engine.dispose);

        engine.setEmotion('ANGRY');
        expect(engine.backendEmotion, AdamEmotion.angry);

        engine.setEmotion('NORMAL');
        expect(engine.backendEmotion, isNull);
        expect(engine.currentEmotion, AdamEmotion.normal);
      },
    );

    test(
      'Speaking mouth envelope generates variable openness and returns to rest',
      () async {
        final engine = AdamFaceEngine();
        addTearDown(engine.dispose);

        expect(engine.mouthOpenness, 0.0);
        engine.setSpeaking(true);
        expect(engine.isSpeaking, isTrue);

        final opennessSamples = <double>[];
        for (var i = 0; i < 8; i++) {
          await Future<void>.delayed(const Duration(milliseconds: 50));
          opennessSamples.add(engine.mouthOpenness);
        }

        // Có ít nhất 2 mức độ mở khác nhau (envelope biến thiên)
        final distinctSamples = opennessSamples.toSet();
        expect(distinctSamples.length, greaterThanOrEqualTo(2));
        for (final val in opennessSamples) {
          expect(val, inInclusiveRange(0.0, 1.0));
        }

        // Ngừng nói -> ease về 0 (rest)
        engine.setSpeaking(false);
        expect(engine.isSpeaking, isFalse);
        await Future<void>.delayed(const Duration(milliseconds: 250));
        expect(engine.mouthOpenness, closeTo(0.0, 0.02));
      },
    );

    test('Safe disposal does not throw and halts timers', () async {
      final engine = AdamFaceEngine();
      engine.setSpeaking(true);
      engine.setEmotion('HAPPY');
      engine.setGaze(x: 0.5, y: 0.5, faceDetected: true);

      // Dispose ngay khi các timer đang chạy dở dang
      expect(() => engine.dispose(), returnsNormally);
      expect(engine.isDisposed, isTrue);

      // Các thao tác sau dispose không gây crash
      expect(() => engine.setSpeaking(false), returnsNormally);
      expect(() => engine.setEmotion('SAD'), returnsNormally);
      expect(
        () => engine.setGaze(x: 0, y: 0, faceDetected: false),
        returnsNormally,
      );
    });
  });

  group('RobotSocketService Context Mapping tests', () {
    test('Maps incoming messages to appropriate FaceActivityContext', () {
      final engine = AdamFaceEngine();
      final service = RobotSocketService(engine: engine);
      addTearDown(() {
        service.dispose();
        engine.dispose();
      });

      // Default ban đầu
      expect(engine.activityContext, FaceActivityContext.idle);

      // Speaking = true -> speaking
      service.handleIncomingMessage('{"type":"speaking","value":true}');
      expect(engine.activityContext, FaceActivityContext.speaking);

      // Speaking = false -> listening
      service.handleIncomingMessage('{"type":"speaking","value":false}');
      expect(engine.activityContext, FaceActivityContext.listening);

      // Subtitle typing = true -> thinking
      service.handleIncomingMessage(
        '{"type":"subtitle","text":"Đang nghĩ...","typing":true}',
      );
      expect(engine.activityContext, FaceActivityContext.thinking);

      // Subtitle default waiting text -> idle
      service.handleIncomingMessage(
        '{"type":"subtitle","text":"${RobotSocketService.defaultWaitingText}","typing":false}',
      );
      expect(engine.activityContext, FaceActivityContext.idle);

      // Conversation active -> listening
      service.handleIncomingMessage(
        '{"type":"state","conversation_active":true}',
      );
      expect(engine.activityContext, FaceActivityContext.listening);

      // Conversation inactive -> idle via resetToWaitingMode
      service.handleIncomingMessage(
        '{"type":"state","conversation_active":false}',
      );
      expect(engine.activityContext, FaceActivityContext.idle);

      // wake_up -> listening
      service.sendWakeUp();
      expect(engine.activityContext, FaceActivityContext.listening);

      // resetToWaitingMode -> idle
      service.resetToWaitingMode();
      expect(engine.activityContext, FaceActivityContext.idle);
    });
  });

  group('Camera Presence & Social Emotion Coordination tests', () {
    test(
      'Curious is strictly excluded from all autonomous palettes across all contexts',
      () {
        final behavior = AutonomousFaceBehavior();
        for (final activity in FaceActivityContext.values) {
          for (final presence in FacePresenceContext.values) {
            final palette = behavior.getPaletteFor(
              activity,
              presence: presence,
            );
            expect(
              palette.contains(AdamEmotion.curious),
              isFalse,
              reason:
                  'curious must not be in palette for $activity / $presence',
            );
            expect(
              behavior.isEmotionValid(
                activity: activity,
                presence: presence,
                emotion: AdamEmotion.curious,
              ),
              isFalse,
            );
          }
        }
      },
    );

    test('Extensive seeded sampling never chooses curious', () {
      final random = math.Random(54321);
      final behavior = AutonomousFaceBehavior(random: random);

      for (var seed = 0; seed < 5; seed++) {
        for (final activity in FaceActivityContext.values) {
          for (final presence in FacePresenceContext.values) {
            for (final curEmotion in AdamEmotion.values) {
              for (var i = 0; i < 20; i++) {
                final decision = behavior.nextDecision(
                  activity: activity,
                  presence: presence,
                  currentEmotion: curEmotion,
                );
                expect(decision.emotion, isNot(equals(AdamEmotion.curious)));
              }
            }
          }
        }
      }
    });

    test(
      'Speaking palette contains friendly expressions with at least 5 options and no negative emotions',
      () {
        final behavior = AutonomousFaceBehavior();

        for (final presence in FacePresenceContext.values) {
          final palette = behavior.getPaletteFor(
            FaceActivityContext.speaking,
            presence: presence,
          );
          expect(palette.length, greaterThanOrEqualTo(5));
          expect(palette.contains(AdamEmotion.curious), isFalse);
          expect(palette.contains(AdamEmotion.angry), isFalse);
          expect(palette.contains(AdamEmotion.superAngry), isFalse);
          expect(palette.contains(AdamEmotion.crying), isFalse);
          expect(palette.contains(AdamEmotion.dizzy), isFalse);
          expect(palette.contains(AdamEmotion.refusing), isFalse);
          expect(palette.contains(AdamEmotion.eyeRoll), isFalse);
          expect(palette.contains(AdamEmotion.sleepy), isFalse);
        }
      },
    );

    test(
      'Transitioning to speaking early-invalidates non-speaking emotion',
      () async {
        final engine = AdamFaceEngine(
          backendLeaseDuration: const Duration(milliseconds: 60),
        );
        addTearDown(engine.dispose);

        // Đặt biểu cảm SLEEPY (không thuộc bảng speaking)
        engine.setEmotion('SLEEPY');
        expect(engine.currentEmotion, AdamEmotion.sleepy);

        // Chờ lease hết hạn để trở về tự chủ
        await Future<void>.delayed(const Duration(milliseconds: 90));
        expect(engine.backendEmotion, isNull);

        // Chuyển sang speaking -> phải lập tức chuyển sang entry emotion hoặc loại bỏ biểu cảm không hợp lệ
        engine.setActivityContext(FaceActivityContext.speaking);
        expect(engine.currentEmotion, isNot(equals(AdamEmotion.sleepy)));
      },
    );

    test(
      'Face detection updates presence and grace period buffers detector flicker',
      () async {
        final engine = AdamFaceEngine(
          faceGraceDuration: const Duration(milliseconds: 150),
          acknowledgementCooldown: const Duration(milliseconds: 500),
        );
        addTearDown(engine.dispose);

        expect(engine.presenceContext, FacePresenceContext.absent);

        // Phát hiện mặt
        engine.setGaze(x: 0.2, y: 0.1, faceDetected: true);
        expect(engine.presenceContext, FacePresenceContext.present);
        expect(engine.isFacePresent, isTrue);

        // Detector flicker: mất mặt tạm thời (50ms < 150ms grace duration)
        engine.setGaze(x: 0.0, y: 0.0, faceDetected: false);
        expect(engine.isPresenceGraceTimerActive, isTrue);
        expect(engine.presenceContext, FacePresenceContext.present);

        await Future<void>.delayed(const Duration(milliseconds: 50));
        // Mặt quay lại trước khi grace timer nổ
        engine.setGaze(x: 0.2, y: 0.1, faceDetected: true);
        expect(engine.isPresenceGraceTimerActive, isFalse);
        expect(engine.presenceContext, FacePresenceContext.present);

        // Giờ mất mặt thật (> 150ms)
        engine.setGaze(x: 0.0, y: 0.0, faceDetected: false);
        expect(engine.isPresenceGraceTimerActive, isTrue);
        await Future<void>.delayed(const Duration(milliseconds: 200));
        expect(engine.presenceContext, FacePresenceContext.absent);
        expect(engine.isFacePresent, isFalse);
      },
    );

    test(
      'Absent-to-present transition triggers acknowledgement with cooldown',
      () async {
        final engine = AdamFaceEngine(
          faceGraceDuration: const Duration(milliseconds: 80),
          acknowledgementCooldown: const Duration(milliseconds: 300),
        );
        addTearDown(engine.dispose);

        expect(engine.presenceContext, FacePresenceContext.absent);
        expect(engine.lastAcknowledgementTime, isNull);

        // Lần đầu nhận diện mặt -> trigger acknowledgement (welcoming)
        engine.setGaze(x: 0.1, y: 0.1, faceDetected: true);
        expect(engine.presenceContext, FacePresenceContext.present);
        expect(engine.lastAcknowledgementTime, isNotNull);
        expect(engine.currentEmotion, AdamEmotion.welcoming);

        final firstAckTime = engine.lastAcknowledgementTime;

        // Mất mặt quá grace period
        engine.setGaze(x: 0, y: 0, faceDetected: false);
        await Future<void>.delayed(const Duration(milliseconds: 100));
        expect(engine.presenceContext, FacePresenceContext.absent);

        // Thấy lại mặt ngay khi cooldown chưa hết (100ms < 300ms)
        engine.setGaze(x: 0.1, y: 0.1, faceDetected: true);
        expect(engine.presenceContext, FacePresenceContext.present);
        expect(engine.lastAcknowledgementTime, equals(firstAckTime));

        // Mất mặt lại và chờ cooldown hết
        engine.setGaze(x: 0, y: 0, faceDetected: false);
        await Future<void>.delayed(const Duration(milliseconds: 250));
        expect(engine.presenceContext, FacePresenceContext.absent);

        // Thấy lại mặt sau khi cooldown đã hết
        engine.setGaze(x: 0.1, y: 0.1, faceDetected: true);
        expect(engine.presenceContext, FacePresenceContext.present);
        expect(engine.lastAcknowledgementTime!.isAfter(firstAckTime!), isTrue);
      },
    );

    test(
      'Acknowledgement is suppressed during speaking and thinking activities',
      () async {
        final engineSpeaking = AdamFaceEngine();
        addTearDown(engineSpeaking.dispose);

        engineSpeaking.setActivityContext(FaceActivityContext.speaking);
        engineSpeaking.setGaze(x: 0.2, y: 0.2, faceDetected: true);
        expect(engineSpeaking.presenceContext, FacePresenceContext.present);
        expect(engineSpeaking.lastAcknowledgementTime, isNull);

        final engineThinking = AdamFaceEngine();
        addTearDown(engineThinking.dispose);
        engineThinking.setActivityContext(FaceActivityContext.thinking);
        engineThinking.setGaze(x: 0.2, y: 0.2, faceDetected: true);
        expect(engineThinking.presenceContext, FacePresenceContext.present);
        expect(engineThinking.lastAcknowledgementTime, isNull);
      },
    );

    test(
      'Backend QUESTION emotion displays immediately and preserves lease across context changes',
      () async {
        final engine = AdamFaceEngine(
          backendLeaseDuration: const Duration(milliseconds: 250),
        );
        addTearDown(engine.dispose);

        // Backend chủ động gửi QUESTION
        engine.setEmotion('QUESTION');
        expect(engine.currentEmotion, AdamEmotion.curious);
        expect(engine.backendEmotion, AdamEmotion.curious);

        // Thay đổi activity sang speaking trong thời gian lease
        engine.setActivityContext(FaceActivityContext.speaking);
        expect(engine.currentEmotion, AdamEmotion.curious);
        expect(engine.backendEmotion, AdamEmotion.curious);

        // Gaze presence thay đổi trong thời gian lease
        engine.setGaze(x: 0.5, y: -0.5, faceDetected: true);
        expect(engine.currentEmotion, AdamEmotion.curious);

        // Chờ lease hết hạn
        await Future<void>.delayed(const Duration(milliseconds: 300));
        final behavior = AutonomousFaceBehavior();
        expect(
          behavior.isEmotionValid(
            activity: FaceActivityContext.speaking,
            emotion: engine.currentEmotion,
          ),
          isTrue,
        );
        expect(engine.currentEmotion, isNot(equals(AdamEmotion.curious)));
      },
    );

    test(
      'Disposal properly cancels grace timer without leaking callbacks',
      () async {
        final engine = AdamFaceEngine(
          faceGraceDuration: const Duration(milliseconds: 200),
        );
        engine.setGaze(x: 0.1, y: 0.1, faceDetected: true);
        expect(engine.presenceContext, FacePresenceContext.present);

        // Bắt đầu grace timer
        engine.setGaze(x: 0, y: 0, faceDetected: false);
        expect(engine.isPresenceGraceTimerActive, isTrue);

        // Dispose ngay trong grace period
        engine.dispose();
        expect(engine.isDisposed, isTrue);

        await Future<void>.delayed(const Duration(milliseconds: 250));
      },
    );
  });

  group('User Affect Context & Affect-Aware Behavior tests', () {
    test(
      'UserAffectContext fromString correctly parses aliases and fallbacks',
      () {
        expect(UserAffectContext.fromString('happy'), UserAffectContext.happy);
        expect(UserAffectContext.fromString('JOY'), UserAffectContext.happy);
        expect(
          UserAffectContext.fromString('smiling'),
          UserAffectContext.happy,
        );
        expect(UserAffectContext.fromString('sad'), UserAffectContext.sad);
        expect(UserAffectContext.fromString('sorrow'), UserAffectContext.sad);
        expect(UserAffectContext.fromString('crying'), UserAffectContext.sad);
        expect(UserAffectContext.fromString('angry'), UserAffectContext.angry);
        expect(UserAffectContext.fromString('anger'), UserAffectContext.angry);
        expect(UserAffectContext.fromString('mad'), UserAffectContext.angry);
        expect(
          UserAffectContext.fromString('surprise'),
          UserAffectContext.surprise,
        );
        expect(
          UserAffectContext.fromString('surprised'),
          UserAffectContext.surprise,
        );
        expect(UserAffectContext.fromString('fear'), UserAffectContext.fear);
        expect(UserAffectContext.fromString('scared'), UserAffectContext.fear);
        expect(
          UserAffectContext.fromString('disgust'),
          UserAffectContext.disgust,
        );
        expect(
          UserAffectContext.fromString('disgusted'),
          UserAffectContext.disgust,
        );
        expect(
          UserAffectContext.fromString('neutral'),
          UserAffectContext.neutral,
        );
        expect(UserAffectContext.fromString('calm'), UserAffectContext.neutral);
        expect(UserAffectContext.fromString(null), UserAffectContext.neutral);
        expect(UserAffectContext.fromString(''), UserAffectContext.neutral);
        expect(
          UserAffectContext.fromString('non_existent'),
          UserAffectContext.neutral,
        );
      },
    );

    test('Each user affect produces distinct friendly palettes', () {
      final behavior = AutonomousFaceBehavior();

      final happyPalette = behavior.getPaletteFor(
        FaceActivityContext.idle,
        presence: FacePresenceContext.present,
        userAffect: UserAffectContext.happy,
      );
      expect(happyPalette.contains(AdamEmotion.happy), isTrue);
      expect(happyPalette.contains(AdamEmotion.bigSmile), isTrue);
      expect(happyPalette.contains(AdamEmotion.winking), isTrue);

      final sadPalette = behavior.getPaletteFor(
        FaceActivityContext.idle,
        presence: FacePresenceContext.present,
        userAffect: UserAffectContext.sad,
      );
      expect(sadPalette.contains(AdamEmotion.empathetic), isTrue);
      expect(sadPalette.contains(AdamEmotion.reassuring), isTrue);
      expect(sadPalette.contains(AdamEmotion.scrutinizing), isTrue);
      expect(sadPalette.contains(AdamEmotion.crying), isFalse);

      final angryPalette = behavior.getPaletteFor(
        FaceActivityContext.idle,
        presence: FacePresenceContext.present,
        userAffect: UserAffectContext.angry,
      );
      expect(angryPalette.contains(AdamEmotion.normal), isTrue);
      expect(angryPalette.contains(AdamEmotion.scrutinizing), isTrue);
      expect(angryPalette.contains(AdamEmotion.thinking), isTrue);
      expect(angryPalette.contains(AdamEmotion.angry), isFalse);
      expect(angryPalette.contains(AdamEmotion.refusing), isFalse);
      expect(angryPalette.contains(AdamEmotion.eyeRoll), isFalse);

      final surprisePalette = behavior.getPaletteFor(
        FaceActivityContext.idle,
        presence: FacePresenceContext.present,
        userAffect: UserAffectContext.surprise,
      );
      expect(surprisePalette.contains(AdamEmotion.surprised), isTrue);
      expect(surprisePalette.contains(AdamEmotion.happy), isTrue);

      final fearPalette = behavior.getPaletteFor(
        FaceActivityContext.idle,
        presence: FacePresenceContext.present,
        userAffect: UserAffectContext.fear,
      );
      expect(fearPalette.contains(AdamEmotion.reassuring), isTrue);
      expect(fearPalette.contains(AdamEmotion.empathetic), isTrue);
      expect(fearPalette.contains(AdamEmotion.normal), isTrue);
      expect(fearPalette.contains(AdamEmotion.angry), isFalse);

      // Verify palettes for different affects differ measurably
      expect(happyPalette.toSet(), isNot(equals(sadPalette.toSet())));
      expect(sadPalette.toSet(), isNot(equals(angryPalette.toSet())));
      expect(happyPalette.toSet(), isNot(equals(surprisePalette.toSet())));
    });

    test(
      'Excluded negative emotions contains exactly the 6 restricted emotions',
      () {
        expect(
          AutonomousFaceBehavior.excludedNegativeEmotions,
          equals(AdamFaceEngine.restrictedEmotions),
        );
        expect(
          AutonomousFaceBehavior.excludedNegativeEmotions,
          equals({
            AdamEmotion.angry,
            AdamEmotion.superAngry,
            AdamEmotion.crying,
            AdamEmotion.eyeRoll,
            AdamEmotion.dizzy,
            AdamEmotion.sweating,
          }),
        );
        expect(
          AutonomousFaceBehavior.excludedNegativeEmotions.contains(
            AdamEmotion.eyeRoll,
          ),
          isTrue,
        );
        expect(
          AutonomousFaceBehavior.excludedNegativeEmotions.contains(
            AdamEmotion.dizzy,
          ),
          isTrue,
        );
        expect(
          AutonomousFaceBehavior.excludedNegativeEmotions.contains(
            AdamEmotion.sweating,
          ),
          isTrue,
        );
      },
    );

    test(
      'All 44 autonomous emotions are present in at least one palette and 6 restricted never appear',
      () {
        final allAutonomous = AdamEmotion.values
            .where((e) => !AdamFaceEngine.restrictedEmotions.contains(e))
            .toSet();
        expect(allAutonomous.length, equals(44));

        final foundInPalettes = <AdamEmotion>{};
        for (final entry in AutonomousFaceBehavior.paletteMap.entries) {
          for (final ew in entry.value) {
            expect(
              AdamFaceEngine.restrictedEmotions.contains(ew.emotion),
              isFalse,
              reason:
                  'Restricted ${ew.emotion} must never appear in palette ${entry.key}',
            );
            foundInPalettes.add(ew.emotion);
          }
        }

        for (final autoEmotion in allAutonomous) {
          expect(
            foundInPalettes.contains(autoEmotion),
            isTrue,
            reason:
                'Autonomous emotion $autoEmotion must appear in at least one palette',
          );
        }
        expect(foundInPalettes.length, equals(44));
      },
    );

    test('All palettes in paletteMap sum to exactly 100 weight', () {
      for (final entry in AutonomousFaceBehavior.paletteMap.entries) {
        final sum = entry.value.fold<int>(0, (prev, e) => prev + e.weight);
        expect(
          sum,
          equals(100),
          reason: 'Palette ${entry.key} must sum to 100, got $sum',
        );
      }
    });

    test(
      'eyeRoll, dizzy, and sweating are strictly excluded from all palettes',
      () {
        final behavior = AutonomousFaceBehavior();

        // eyeRoll is NEVER in idle present happy
        final happyIdle = behavior.getPaletteFor(
          FaceActivityContext.idle,
          presence: FacePresenceContext.present,
          userAffect: UserAffectContext.happy,
        );
        expect(happyIdle.contains(AdamEmotion.eyeRoll), isFalse);

        // dizzy is NEVER in thinking present neutral
        final neutralThinking = behavior.getPaletteFor(
          FaceActivityContext.thinking,
          presence: FacePresenceContext.present,
          userAffect: UserAffectContext.neutral,
        );
        expect(neutralThinking.contains(AdamEmotion.dizzy), isFalse);

        // sweating is NEVER in disgust for speaking, listening, or idle
        for (final act in [
          FaceActivityContext.speaking,
          FaceActivityContext.listening,
          FaceActivityContext.idle,
        ]) {
          final disgustPalette = behavior.getPaletteFor(
            act,
            presence: FacePresenceContext.present,
            userAffect: UserAffectContext.disgust,
          );
          expect(disgustPalette.contains(AdamEmotion.sweating), isFalse);
        }

        // None of the 6 restricted appears in any affect or activity palettes
        for (final affect in UserAffectContext.values) {
          for (final activity in FaceActivityContext.values) {
            for (final presence in FacePresenceContext.values) {
              final palette = behavior.getPaletteFor(
                activity,
                presence: presence,
                userAffect: affect,
              );
              for (final restricted in AdamFaceEngine.restrictedEmotions) {
                expect(
                  palette.contains(restricted),
                  isFalse,
                  reason:
                      'Restricted emotion $restricted found in context palette ($activity, $presence, $affect)',
                );
              }
            }
          }
        }
      },
    );

    test('Autonomous decisions never select eyeRoll, dizzy, or sweating', () {
      final selectedHappyIdle = <AdamEmotion>{};
      final behaviorA = AutonomousFaceBehavior(random: math.Random(100));
      for (var i = 0; i < 200; i++) {
        final dec = behaviorA.nextDecision(
          activity: FaceActivityContext.idle,
          presence: FacePresenceContext.present,
          userAffect: UserAffectContext.happy,
          currentEmotion: AdamEmotion.normal,
        );
        selectedHappyIdle.add(dec.emotion);
      }
      expect(selectedHappyIdle.contains(AdamEmotion.eyeRoll), isFalse);

      final selectedNeutralThinking = <AdamEmotion>{};
      final behaviorB = AutonomousFaceBehavior(random: math.Random(100));
      for (var i = 0; i < 200; i++) {
        final dec = behaviorB.nextDecision(
          activity: FaceActivityContext.thinking,
          presence: FacePresenceContext.present,
          userAffect: UserAffectContext.neutral,
          currentEmotion: AdamEmotion.normal,
        );
        selectedNeutralThinking.add(dec.emotion);
      }
      expect(selectedNeutralThinking.contains(AdamEmotion.dizzy), isFalse);

      final selectedDisgust = <AdamEmotion>{};
      final behaviorC = AutonomousFaceBehavior(random: math.Random(100));
      for (var i = 0; i < 300; i++) {
        for (final act in FaceActivityContext.values) {
          final dec = behaviorC.nextDecision(
            activity: act,
            presence: FacePresenceContext.present,
            userAffect: UserAffectContext.disgust,
            currentEmotion: AdamEmotion.normal,
          );
          selectedDisgust.add(dec.emotion);
        }
      }
      expect(selectedDisgust.contains(AdamEmotion.sweating), isFalse);

      // Extensive sampling across all contexts never selects any of 6 restricted emotions
      final behaviorAll = AutonomousFaceBehavior(random: math.Random(2026));
      for (var seed = 0; seed < 3; seed++) {
        for (final act in FaceActivityContext.values) {
          for (final pres in FacePresenceContext.values) {
            for (final aff in UserAffectContext.values) {
              for (var i = 0; i < 15; i++) {
                final dec = behaviorAll.nextDecision(
                  activity: act,
                  presence: pres,
                  userAffect: aff,
                  currentEmotion: AdamEmotion.normal,
                );
                expect(
                  AdamFaceEngine.restrictedEmotions.contains(dec.emotion),
                  isFalse,
                  reason:
                      'Sampled restricted ${dec.emotion} in ($act, $pres, $aff)',
                );
              }
            }
          }
        }
      }
    });

    test(
      'Absent presence is strictly resting neutral regardless of userAffect',
      () {
        final behavior = AutonomousFaceBehavior();
        final baselineAbsent = behavior.getPaletteFor(
          FaceActivityContext.idle,
          presence: FacePresenceContext.absent,
          userAffect: UserAffectContext.neutral,
        );

        for (final affect in UserAffectContext.values) {
          final absentPalette = behavior.getPaletteFor(
            FaceActivityContext.idle,
            presence: FacePresenceContext.absent,
            userAffect: affect,
          );
          expect(absentPalette, equals(baselineAbsent));
        }
      },
    );

    test(
      'Speaking activity palette has at least 5 friendly emotions for all user affects',
      () {
        final behavior = AutonomousFaceBehavior();

        for (final affect in UserAffectContext.values) {
          final palette = behavior.getPaletteFor(
            FaceActivityContext.speaking,
            presence: FacePresenceContext.present,
            userAffect: affect,
          );
          expect(palette.length, greaterThanOrEqualTo(5));
          for (final excluded
              in AutonomousFaceBehavior.excludedNegativeEmotions) {
            expect(palette.contains(excluded), isFalse);
          }
        }
      },
    );

    test(
      'Surprise affect produces bounded shorter hold durations during interaction',
      () {
        final behavior = AutonomousFaceBehavior(random: math.Random(111));
        final (minMs, maxMs) = behavior.getDurationRangeFor(
          FaceActivityContext.idle,
          presence: FacePresenceContext.present,
          userAffect: UserAffectContext.surprise,
        );
        expect(minMs, equals(2500));
        expect(maxMs, equals(4500));
      },
    );

    test(
      'Engine early-invalidates emotion when affect changes to incompatible palette',
      () async {
        final engine = AdamFaceEngine();
        addTearDown(engine.dispose);

        // User is sad -> engine adopts sad
        engine.setGaze(
          x: 0.1,
          y: 0.1,
          faceDetected: true,
          userEmotion: UserAffectContext.sad,
        );
        engine.setEmotion('SAD');
        expect(engine.currentEmotion, AdamEmotion.sad);
        expect(engine.userAffect, UserAffectContext.sad);

        // Clear lease by transitioning to normal
        engine.setEmotion('NORMAL');
        expect(engine.backendEmotion, isNull);

        // Switch user affect to happy: sad is invalid in happy idle palette
        engine.setGaze(
          x: 0.1,
          y: 0.1,
          faceDetected: true,
          userEmotion: UserAffectContext.happy,
        );
        expect(engine.userAffect, UserAffectContext.happy);
        const happyIdleEmotions = {
          AdamEmotion.happy,
          AdamEmotion.bigSmile,
          AdamEmotion.winking,
          AdamEmotion.normal,
          AdamEmotion.laughing,
          AdamEmotion.welcoming,
          AdamEmotion.celebrating,
        };
        expect(happyIdleEmotions.contains(engine.currentEmotion), isTrue);
      },
    );

    test(
      'Backend semantic lease is preserved even when user affect updates',
      () async {
        final engine = AdamFaceEngine(
          backendLeaseDuration: const Duration(milliseconds: 300),
        );
        addTearDown(engine.dispose);

        // Backend sends QUESTION
        engine.setEmotion('QUESTION');
        expect(engine.currentEmotion, AdamEmotion.curious);
        expect(engine.backendEmotion, AdamEmotion.curious);

        // Gaze event arrives with user affect
        engine.setGaze(
          x: 0.2,
          y: 0.2,
          faceDetected: true,
          userEmotion: UserAffectContext.happy,
        );
        expect(engine.userAffect, UserAffectContext.happy);
        // Backend lease MUST NOT be overridden by affect update
        expect(engine.currentEmotion, AdamEmotion.curious);
        expect(engine.backendEmotion, AdamEmotion.curious);

        await Future<void>.delayed(const Duration(milliseconds: 350));
        expect(engine.backendEmotion, isNull);
        expect(engine.currentEmotion, isNot(equals(AdamEmotion.curious)));
      },
    );

    test(
      'Autonomous decision scheduled under old affect is canceled/rescheduled and cannot fire invalid emotion when affect changes with valid current emotion',
      () async {
        final behavior = _ControlledDecisionBehavior();
        final engine = AdamFaceEngine(
          behavior: behavior,
          transitionDuration: const Duration(milliseconds: 10),
        );
        addTearDown(engine.dispose);

        // Under happy, queue bigSmile (valid in happy, invalid in angry idle) with 80ms delay
        behavior.nextScheduledDecision = const FaceBehaviorDecision(
          emotion: AdamEmotion.bigSmile,
          holdDuration: Duration(milliseconds: 80),
        );
        engine.setGaze(
          x: 0.1,
          y: 0.1,
          faceDetected: true,
          userEmotion: UserAffectContext.happy,
        );
        engine.setEmotion('NORMAL');
        expect(engine.currentEmotion, AdamEmotion.normal);
        expect(engine.userAffect, UserAffectContext.happy);

        // Schedule the 80ms bigSmile decision
        behavior.nextScheduledDecision = const FaceBehaviorDecision(
          emotion: AdamEmotion.bigSmile,
          holdDuration: Duration(milliseconds: 80),
        );
        engine.setGaze(
          x: 0.1,
          y: 0.1,
          faceDetected: true,
          userEmotion: UserAffectContext.happy,
        );

        // At 30ms (<80ms), user affect changes to angry.
        // Current emotion is normal, which is valid in both happy and angry!
        await Future<void>.delayed(const Duration(milliseconds: 30));
        behavior.nextScheduledDecision = const FaceBehaviorDecision(
          emotion: AdamEmotion.scrutinizing,
          holdDuration: Duration(milliseconds: 120),
        );
        engine.setGaze(
          x: 0.1,
          y: 0.1,
          faceDetected: true,
          userEmotion: UserAffectContext.angry,
        );
        expect(engine.userAffect, UserAffectContext.angry);

        // Wait past the original 80ms mark
        await Future<void>.delayed(const Duration(milliseconds: 70));

        // bigSmile MUST NOT have been applied because old timer was canceled/rescheduled
        expect(engine.currentEmotion, isNot(equals(AdamEmotion.bigSmile)));
      },
    );

    test(
      'Autonomous timer callback re-checks emotion validity against current context and rejects stale invalid decision',
      () {
        final behavior = AutonomousFaceBehavior();
        expect(
          behavior.isEmotionValid(
            activity: FaceActivityContext.idle,
            presence: FacePresenceContext.present,
            userAffect: UserAffectContext.angry,
            emotion: AdamEmotion.bigSmile,
          ),
          isFalse,
        );
        expect(
          behavior.isEmotionValid(
            activity: FaceActivityContext.idle,
            presence: FacePresenceContext.present,
            userAffect: UserAffectContext.happy,
            emotion: AdamEmotion.bigSmile,
          ),
          isTrue,
        );
      },
    );

    test(
      'Social acknowledgement is affect-aware: welcoming for neutral/positive, empathetic for sad, reassuring for negative',
      () {
        final behavior = AutonomousFaceBehavior();
        expect(
          behavior.acknowledgementEmotionFor(UserAffectContext.sad),
          equals(AdamEmotion.empathetic),
        );
        expect(
          behavior.acknowledgementEmotionFor(UserAffectContext.angry),
          equals(AdamEmotion.reassuring),
        );
        expect(
          behavior.acknowledgementEmotionFor(UserAffectContext.fear),
          equals(AdamEmotion.reassuring),
        );
        expect(
          behavior.acknowledgementEmotionFor(UserAffectContext.disgust),
          equals(AdamEmotion.reassuring),
        );
        expect(
          behavior.acknowledgementEmotionFor(UserAffectContext.neutral),
          equals(AdamEmotion.welcoming),
        );
        expect(
          behavior.acknowledgementEmotionFor(UserAffectContext.happy),
          equals(AdamEmotion.welcoming),
        );
        expect(
          behavior.acknowledgementEmotionFor(UserAffectContext.surprise),
          equals(AdamEmotion.welcoming),
        );
      },
    );

    test(
      'Absent to present transition with negative affect acknowledges without smiling',
      () {
        final negativeMap = {
          UserAffectContext.sad: AdamEmotion.empathetic,
          UserAffectContext.angry: AdamEmotion.reassuring,
          UserAffectContext.fear: AdamEmotion.reassuring,
          UserAffectContext.disgust: AdamEmotion.reassuring,
        };

        for (final entry in negativeMap.entries) {
          final engine = AdamFaceEngine(
            initialPresence: FacePresenceContext.absent,
          );
          addTearDown(engine.dispose);

          engine.setGaze(
            x: 0.1,
            y: 0.1,
            faceDetected: true,
            userEmotion: entry.key,
          );

          expect(engine.presenceContext, equals(FacePresenceContext.present));
          expect(engine.userAffect, equals(entry.key));
          expect(engine.currentEmotion, isNot(equals(AdamEmotion.happy)));
          expect(engine.currentEmotion, isNot(equals(AdamEmotion.bigSmile)));
          expect(engine.currentEmotion, equals(entry.value));
        }
      },
    );

    test(
      'Absent to present transition with neutral/happy acknowledges with welcoming',
      () {
        for (final friendlyAffect in [
          UserAffectContext.neutral,
          UserAffectContext.happy,
          UserAffectContext.surprise,
        ]) {
          final engine = AdamFaceEngine(
            initialPresence: FacePresenceContext.absent,
          );
          addTearDown(engine.dispose);

          engine.setGaze(
            x: 0.1,
            y: 0.1,
            faceDetected: true,
            userEmotion: friendlyAffect,
          );

          expect(engine.presenceContext, equals(FacePresenceContext.present));
          expect(engine.currentEmotion, equals(AdamEmotion.welcoming));
        }
      },
    );

    test(
      'Listening + absent to faceDetected happy/surprise acknowledges with welcoming without being overridden by entry',
      () {
        for (final friendlyAffect in [
          UserAffectContext.happy,
          UserAffectContext.surprise,
        ]) {
          final engine = AdamFaceEngine(
            initialPresence: FacePresenceContext.absent,
          );
          addTearDown(engine.dispose);

          engine.setActivityContext(FaceActivityContext.listening);

          engine.setGaze(
            x: 0.1,
            y: 0.1,
            faceDetected: true,
            userEmotion: friendlyAffect,
          );

          expect(engine.presenceContext, equals(FacePresenceContext.present));
          expect(engine.currentEmotion, equals(AdamEmotion.welcoming));
        }
      },
    );

    test(
      'Backend semantic lease prioritizes over social acknowledgement on face appearance',
      () {
        final engine = AdamFaceEngine(
          initialPresence: FacePresenceContext.absent,
        );
        addTearDown(engine.dispose);

        engine.setEmotion('QUESTION');
        expect(engine.currentEmotion, equals(AdamEmotion.curious));
        expect(engine.backendEmotion, equals(AdamEmotion.curious));

        engine.setGaze(
          x: 0.1,
          y: 0.1,
          faceDetected: true,
          userEmotion: UserAffectContext.happy,
        );

        expect(engine.currentEmotion, equals(AdamEmotion.curious));
        expect(engine.backendEmotion, equals(AdamEmotion.curious));
      },
    );
  });

  group('School Emotion Entry Policy & Behavior Tests', () {
    test('entryEmotionFor produces specified school emotion mappings', () {
      final behavior = AutonomousFaceBehavior();

      // Absent or idle return null
      expect(
        behavior.entryEmotionFor(
          FaceActivityContext.idle,
          presence: FacePresenceContext.present,
        ),
        isNull,
      );
      expect(
        behavior.entryEmotionFor(
          FaceActivityContext.listening,
          presence: FacePresenceContext.absent,
        ),
        isNull,
      );

      // Listening
      expect(
        behavior.entryEmotionFor(
          FaceActivityContext.listening,
          userAffect: UserAffectContext.neutral,
        ),
        equals(AdamEmotion.attentive),
      );
      expect(
        behavior.entryEmotionFor(
          FaceActivityContext.listening,
          userAffect: UserAffectContext.happy,
        ),
        equals(AdamEmotion.attentive),
      );
      expect(
        behavior.entryEmotionFor(
          FaceActivityContext.listening,
          userAffect: UserAffectContext.surprise,
        ),
        equals(AdamEmotion.attentive),
      );
      expect(
        behavior.entryEmotionFor(
          FaceActivityContext.listening,
          userAffect: UserAffectContext.sad,
        ),
        equals(AdamEmotion.empathetic),
      );
      expect(
        behavior.entryEmotionFor(
          FaceActivityContext.listening,
          userAffect: UserAffectContext.angry,
        ),
        equals(AdamEmotion.reassuring),
      );
      expect(
        behavior.entryEmotionFor(
          FaceActivityContext.listening,
          userAffect: UserAffectContext.fear,
        ),
        equals(AdamEmotion.reassuring),
      );
      expect(
        behavior.entryEmotionFor(
          FaceActivityContext.listening,
          userAffect: UserAffectContext.disgust,
        ),
        equals(AdamEmotion.reassuring),
      );

      // Thinking -> focused
      for (final affect in UserAffectContext.values) {
        expect(
          behavior.entryEmotionFor(
            FaceActivityContext.thinking,
            userAffect: affect,
          ),
          equals(AdamEmotion.focused),
        );
      }

      // Speaking
      expect(
        behavior.entryEmotionFor(
          FaceActivityContext.speaking,
          userAffect: UserAffectContext.neutral,
        ),
        equals(AdamEmotion.explaining),
      );
      expect(
        behavior.entryEmotionFor(
          FaceActivityContext.speaking,
          userAffect: UserAffectContext.happy,
        ),
        equals(AdamEmotion.encouraging),
      );
      expect(
        behavior.entryEmotionFor(
          FaceActivityContext.speaking,
          userAffect: UserAffectContext.surprise,
        ),
        equals(AdamEmotion.celebrating),
      );
      expect(
        behavior.entryEmotionFor(
          FaceActivityContext.speaking,
          userAffect: UserAffectContext.sad,
        ),
        equals(AdamEmotion.empathetic),
      );
      expect(
        behavior.entryEmotionFor(
          FaceActivityContext.speaking,
          userAffect: UserAffectContext.angry,
        ),
        equals(AdamEmotion.reassuring),
      );
      expect(
        behavior.entryEmotionFor(
          FaceActivityContext.speaking,
          userAffect: UserAffectContext.fear,
        ),
        equals(AdamEmotion.reassuring),
      );
      expect(
        behavior.entryEmotionFor(
          FaceActivityContext.speaking,
          userAffect: UserAffectContext.disgust,
        ),
        equals(AdamEmotion.reassuring),
      );
    });

    test(
      'Activity change triggers entry emotion immediately without backend lease',
      () {
        final engine = AdamFaceEngine(
          initialPresence: FacePresenceContext.present,
        );
        addTearDown(engine.dispose);

        // When switching to listening -> attentive
        engine.setActivityContext(FaceActivityContext.listening);
        expect(engine.currentEmotion, equals(AdamEmotion.attentive));

        // Setting same activity does NOT retrigger or change
        engine.setActivityContext(FaceActivityContext.listening);
        expect(engine.currentEmotion, equals(AdamEmotion.attentive));

        // When switching to thinking -> focused
        engine.setActivityContext(FaceActivityContext.thinking);
        expect(engine.currentEmotion, equals(AdamEmotion.focused));

        // When switching to speaking -> explaining
        engine.setActivityContext(FaceActivityContext.speaking);
        expect(engine.currentEmotion, equals(AdamEmotion.explaining));
      },
    );

    test(
      'Affect change triggers entry emotion when active context benefits from it',
      () {
        final engine = AdamFaceEngine(
          initialPresence: FacePresenceContext.present,
        );
        addTearDown(engine.dispose);

        // In listening with neutral affect -> attentive
        engine.setActivityContext(FaceActivityContext.listening);
        expect(engine.currentEmotion, equals(AdamEmotion.attentive));

        // Affect changes to sad -> empathetic
        engine.setGaze(
          x: 0.1,
          y: 0.1,
          faceDetected: true,
          userEmotion: UserAffectContext.sad,
        );
        expect(engine.currentEmotion, equals(AdamEmotion.empathetic));

        // Affect changes to angry -> reassuring
        engine.setGaze(
          x: 0.1,
          y: 0.1,
          faceDetected: true,
          userEmotion: UserAffectContext.angry,
        );
        expect(engine.currentEmotion, equals(AdamEmotion.reassuring));
      },
    );

    test('Backend semantic lease blocks entry emotion transitions', () async {
      final engine = AdamFaceEngine(
        initialPresence: FacePresenceContext.present,
        backendLeaseDuration: const Duration(milliseconds: 150),
      );
      addTearDown(engine.dispose);

      engine.setEmotion('QUESTION');
      expect(engine.currentEmotion, equals(AdamEmotion.curious));
      expect(engine.backendEmotion, equals(AdamEmotion.curious));

      // Activity changes to speaking during lease -> must remain curious
      engine.setActivityContext(FaceActivityContext.speaking);
      expect(engine.currentEmotion, equals(AdamEmotion.curious));

      // Wait for lease to expire -> returns to speaking palette
      await Future<void>.delayed(const Duration(milliseconds: 200));
      expect(engine.backendEmotion, isNull);
      expect(engine.currentEmotion, isNot(equals(AdamEmotion.curious)));
    });

    test(
      'All 8 school emotions appear in palettes and are selected by decisions',
      () {
        const schoolEmotions = [
          AdamEmotion.welcoming,
          AdamEmotion.attentive,
          AdamEmotion.focused,
          AdamEmotion.explaining,
          AdamEmotion.encouraging,
          AdamEmotion.empathetic,
          AdamEmotion.reassuring,
          AdamEmotion.celebrating,
        ];

        final behavior = AutonomousFaceBehavior(random: math.Random(1337));

        // Verify each school emotion is present in at least one palette
        for (final school in schoolEmotions) {
          var foundInPalette = false;
          for (final activity in FaceActivityContext.values) {
            for (final presence in FacePresenceContext.values) {
              for (final affect in UserAffectContext.values) {
                final palette = behavior.getPaletteFor(
                  activity,
                  presence: presence,
                  userAffect: affect,
                );
                if (palette.contains(school)) {
                  foundInPalette = true;
                  break;
                }
              }
              if (foundInPalette) break;
            }
            if (foundInPalette) break;
          }
          expect(
            foundInPalette,
            isTrue,
            reason: '$school must be used in at least one palette',
          );
        }

        // Verify sampling generates all 8 emotions across varied contexts
        final sampledEmotions = <AdamEmotion>{};
        final contexts = [
          (FaceActivityContext.idle, UserAffectContext.happy),
          (FaceActivityContext.idle, UserAffectContext.neutral),
          (FaceActivityContext.listening, UserAffectContext.neutral),
          (FaceActivityContext.listening, UserAffectContext.sad),
          (FaceActivityContext.thinking, UserAffectContext.neutral),
          (FaceActivityContext.speaking, UserAffectContext.neutral),
          (FaceActivityContext.speaking, UserAffectContext.happy),
          (FaceActivityContext.speaking, UserAffectContext.sad),
          (FaceActivityContext.speaking, UserAffectContext.angry),
          (FaceActivityContext.idle, UserAffectContext.surprise),
        ];

        for (final (activity, affect) in contexts) {
          for (var i = 0; i < 40; i++) {
            final decision = behavior.nextDecision(
              activity: activity,
              presence: FacePresenceContext.present,
              userAffect: affect,
              currentEmotion: AdamEmotion.normal,
            );
            sampledEmotions.add(decision.emotion);
          }
        }

        for (final school in schoolEmotions) {
          expect(
            sampledEmotions.contains(school),
            isTrue,
            reason: '$school should be sampled across realistic contexts',
          );
        }
      },
    );

    group('Speaking Dwell & Dynamic Affect Tests', () {
      test(
        'Speaking dwell duration range is 2.0-4.0s (>=1800ms) for present and absent',
        () {
          final behavior = AutonomousFaceBehavior();
          final (presentMin, presentMax) = behavior.getDurationRangeFor(
            FaceActivityContext.speaking,
            presence: FacePresenceContext.present,
          );
          expect(presentMin, equals(2000));
          expect(presentMax, equals(4000));
          expect(presentMin, greaterThanOrEqualTo(1800));

          final (absentMin, absentMax) = behavior.getDurationRangeFor(
            FaceActivityContext.speaking,
            presence: FacePresenceContext.absent,
          );
          expect(absentMin, equals(2000));
          expect(absentMax, equals(4000));
        },
      );

      test(
        'During speaking, affect changes trigger correct entry poses while mouth envelope and speaking state continue',
        () async {
          final engine = AdamFaceEngine();
          addTearDown(engine.dispose);

          engine.setActivityContext(FaceActivityContext.speaking);
          engine.setSpeaking(true);
          expect(engine.isSpeaking, isTrue);

          // When user is present with neutral affect, speaking entry is explaining
          engine.setGaze(
            x: 0.0,
            y: 0.0,
            faceDetected: true,
            userEmotion: UserAffectContext.neutral,
          );
          expect(engine.currentEmotion, AdamEmotion.explaining);

          // User smiles -> happy -> encouraging entry pose
          engine.setGaze(
            x: 0.1,
            y: 0.1,
            faceDetected: true,
            userEmotion: UserAffectContext.happy,
          );
          expect(engine.currentEmotion, AdamEmotion.encouraging);
          expect(engine.isSpeaking, isTrue);

          // Allow some time for mouth envelope to produce non-zero openness
          await Future<void>.delayed(const Duration(milliseconds: 100));
          expect(engine.isSpeaking, isTrue);
          expect(engine.mouthOpenness, greaterThan(0.0));

          // User surprised -> surprise -> celebrating entry pose
          engine.setGaze(
            x: 0.1,
            y: 0.1,
            faceDetected: true,
            userEmotion: UserAffectContext.surprise,
          );
          expect(engine.currentEmotion, AdamEmotion.celebrating);
          expect(engine.isSpeaking, isTrue);

          // User sad -> empathetic entry pose
          engine.setGaze(
            x: 0.1,
            y: 0.1,
            faceDetected: true,
            userEmotion: UserAffectContext.sad,
          );
          expect(engine.currentEmotion, AdamEmotion.empathetic);
          expect(engine.isSpeaking, isTrue);

          // User angry -> reassuring entry pose
          engine.setGaze(
            x: 0.1,
            y: 0.1,
            faceDetected: true,
            userEmotion: UserAffectContext.angry,
          );
          expect(engine.currentEmotion, AdamEmotion.reassuring);
          expect(engine.isSpeaking, isTrue);

          // Stop speaking smoothly closes mouth
          engine.setSpeaking(false);
          expect(engine.isSpeaking, isFalse);
        },
      );

      test(
        'SWEATING can be triggered via backend lease, sets hasRestrictedLease, and renders valid pose',
        () async {
          final engine = AdamFaceEngine(
            initialPresence: FacePresenceContext.present,
            backendLeaseDuration: const Duration(milliseconds: 150),
          );
          addTearDown(engine.dispose);

          engine.setEmotion('SWEATING');
          expect(engine.currentEmotion, equals(AdamEmotion.sweating));
          expect(engine.backendEmotion, equals(AdamEmotion.sweating));
          expect(engine.hasRestrictedLease, isTrue);

          final pose = engine.currentFacePose;
          expect(pose.isFinite, isTrue);

          // Normal choreography is blocked during restricted lease
          engine.applyChoreography({
            'generation': 1,
            'turn_id': 'turn_1',
            'primary': {'emotion': 'CELEBRATING', 'duration_ms': 80},
          });
          expect(engine.currentEmotion, equals(AdamEmotion.sweating));

          // After lease expires, returns to autonomous and specifically NORMAL
          await Future<void>.delayed(const Duration(milliseconds: 200));
          expect(engine.backendEmotion, isNull);
          expect(engine.hasRestrictedLease, isFalse);
          expect(engine.currentEmotion, equals(AdamEmotion.normal));
        },
      );

      test(
        'SWEATING is in restrictedEmotions and excluded from all autonomous palettes across all contexts',
        () {
          expect(
            AdamFaceEngine.restrictedEmotions.contains(AdamEmotion.sweating),
            isTrue,
          );
          final behavior = AutonomousFaceBehavior();
          for (final activity in FaceActivityContext.values) {
            for (final presence in FacePresenceContext.values) {
              for (final affect in UserAffectContext.values) {
                final palette = behavior.getPaletteFor(
                  activity,
                  presence: presence,
                  userAffect: affect,
                );
                expect(
                  palette.contains(AdamEmotion.sweating),
                  isFalse,
                  reason:
                      'SWEATING must not be in palette for $activity, $presence, $affect',
                );
                expect(
                  behavior.isEmotionValid(
                    activity: activity,
                    presence: presence,
                    userAffect: affect,
                    emotion: AdamEmotion.sweating,
                  ),
                  isFalse,
                );
              }
            }
          }
        },
      );

      test(
        'SWEATING lease duration defaults to at most 2 seconds and returns to NORMAL',
        () {
          fakeAsync((async) {
            final engine = AdamFaceEngine(
              initialPresence: FacePresenceContext.present,
            );
            try {
              expect(
                engine.sweatingLeaseDuration,
                equals(const Duration(seconds: 2)),
              );

              engine.setEmotion('SWEATING');
              expect(engine.currentEmotion, equals(AdamEmotion.sweating));
              expect(engine.backendEmotion, equals(AdamEmotion.sweating));
              expect(engine.hasRestrictedLease, isTrue);

              // Advance virtual time by 1.9 seconds: lease should still be active
              async.elapse(const Duration(milliseconds: 1900));
              expect(engine.currentEmotion, equals(AdamEmotion.sweating));
              expect(engine.backendEmotion, equals(AdamEmotion.sweating));
              expect(engine.hasRestrictedLease, isTrue);

              // Advance past 2.0 seconds: lease expires and immediately returns to NORMAL
              async.elapse(const Duration(milliseconds: 200));
              expect(engine.backendEmotion, isNull);
              expect(engine.hasRestrictedLease, isFalse);
              expect(engine.currentEmotion, equals(AdamEmotion.normal));
            } finally {
              engine.dispose();
            }
          });
        },
      );

      test(
        'Repeated SWEATING payloads do not create infinite lease and return to NORMAL within 2s after transmission stops',
        () {
          fakeAsync((async) {
            final engine = AdamFaceEngine(
              initialPresence: FacePresenceContext.present,
            );
            try {
              // Simulate streaming/repeated SWEATING payloads every 300ms
              for (int i = 0; i < 5; i++) {
                engine.setEmotion('SWEATING');
                async.elapse(const Duration(milliseconds: 300));
                expect(engine.currentEmotion, equals(AdamEmotion.sweating));
                expect(engine.hasRestrictedLease, isTrue);
              }

              // Sending stops. At 1.5s after last payload, lease is still active
              async.elapse(const Duration(milliseconds: 1500));
              expect(engine.currentEmotion, equals(AdamEmotion.sweating));
              expect(engine.hasRestrictedLease, isTrue);

              // At 2.1s after last payload (> 2s), lease has expired and state is NORMAL
              async.elapse(const Duration(milliseconds: 600));
              expect(engine.backendEmotion, isNull);
              expect(engine.hasRestrictedLease, isFalse);
              expect(engine.currentEmotion, equals(AdamEmotion.normal));
            } finally {
              engine.dispose();
            }
          });
        },
      );

      test(
        'Sleep peek always transitions to NORMAL and never to EYE_ROLL or SWEATING',
        () async {
          final engine = AdamFaceEngine(
            initialPresence: FacePresenceContext.absent,
            idleSleepDuration: const Duration(milliseconds: 50),
            idlePeekDuration: const Duration(milliseconds: 50),
          );
          addTearDown(engine.dispose);

          expect(engine.currentEmotion, equals(AdamEmotion.sleepy));
          await Future<void>.delayed(const Duration(milliseconds: 80));

          expect(engine.isPeeking, isTrue);
          expect(engine.currentEmotion, equals(AdamEmotion.normal));
          expect(engine.currentEmotion, isNot(equals(AdamEmotion.eyeRoll)));
          expect(engine.currentEmotion, isNot(equals(AdamEmotion.sweating)));
        },
      );
    });
  });
}

class _ControlledDecisionBehavior extends AutonomousFaceBehavior {
  FaceBehaviorDecision? nextScheduledDecision;

  @override
  FaceBehaviorDecision nextDecision({
    required FaceActivityContext activity,
    FacePresenceContext presence = FacePresenceContext.present,
    UserAffectContext userAffect = UserAffectContext.neutral,
    required AdamEmotion currentEmotion,
  }) {
    if (nextScheduledDecision != null) {
      final d = nextScheduledDecision!;
      nextScheduledDecision = null;
      return d;
    }
    return super.nextDecision(
      activity: activity,
      presence: presence,
      userAffect: userAffect,
      currentEmotion: currentEmotion,
    );
  }
}
