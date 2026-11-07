import 'dart:math' as math;
import 'dart:ui';
import 'package:fake_async/fake_async.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:apptest/adam/adam_emotion.dart';
import 'package:apptest/adam/adam_face_engine.dart';
import 'package:apptest/adam/autonomous_face_behavior.dart';
import 'package:apptest/adam/face_pose.dart';
import 'package:apptest/adam/painters/accessory_painter.dart';
import 'package:apptest/adam/painters/eye_painter.dart';
import 'package:apptest/adam/painters/mouth_painter.dart';

void main() {
  group('AccessoryPose & Painter sleepZzz tests', () {
    test(
      'AccessoryPose supports sleepZzzOpacity with copyWith, lerp, and isFinite',
      () {
        const poseA = AccessoryPose(sleepZzzOpacity: 0.0);
        const poseB = AccessoryPose(sleepZzzOpacity: 1.0);

        expect(poseA.isFinite, isTrue);
        expect(poseB.isFinite, isTrue);
        expect(poseA.sleepZzzOpacity, equals(0.0));
        expect(poseB.sleepZzzOpacity, equals(1.0));

        final poseLerp = AccessoryPose.lerp(poseA, poseB, 0.5);
        expect(poseLerp.isFinite, isTrue);
        expect(poseLerp.sleepZzzOpacity, closeTo(0.5, 0.001));

        final poseCopy = poseA.copyWith(sleepZzzOpacity: 0.8);
        expect(poseCopy.sleepZzzOpacity, equals(0.8));
      },
    );

    test(
      'FacePoseLibrary SLEEPY pose has closed eyes and sleepZzzOpacity 1.0',
      () {
        final sleepyPose = FacePoseLibrary.get(AdamEmotion.sleepy);
        expect(sleepyPose.emotion, equals(AdamEmotion.sleepy));
        expect(sleepyPose.accessory.sleepZzzOpacity, equals(1.0));
        expect(sleepyPose.leftEye.openness, equals(0.0));
        expect(sleepyPose.rightEye.openness, equals(0.0));
        expect(sleepyPose.leftEye.height, equals(12.0));
        expect(sleepyPose.rightEye.height, equals(12.0));
      },
    );

    test(
      'AccessoryPainter renders Zzz when sleepZzzOpacity > 0 without throwing',
      () {
        final recorder = PictureRecorder();
        final canvas = Canvas(recorder);
        const size = Size(1152, 720);

        final painter = AccessoryPainter(
          canvas: canvas,
          canvasSize: size,
          accessory: const AccessoryPose(sleepZzzOpacity: 1.0),
          animValue: 0.35,
        );

        expect(() => painter.paint(), returnsNormally);
        final picture = recorder.endRecording();
        expect(picture, isNotNull);
      },
    );

    test(
      'EyePainter renders closed blink slit when sleepy eye openness is zero',
      () {
        final recorder = PictureRecorder();
        final canvas = Canvas(recorder);
        const size = Size(1152, 720);

        final sleepyPose = FacePoseLibrary.get(AdamEmotion.sleepy);
        final painter = EyePainter(
          canvas: canvas,
          canvasSize: size,
          leftEye: sleepyPose.leftEye,
          rightEye: sleepyPose.rightEye,
          isBlinking: false,
          animValue: 0.5,
        );

        expect(() => painter.paint(), returnsNormally);
        final picture = recorder.endRecording();
        expect(picture, isNotNull);
      },
    );

    test(
      'computeSleepZParticles generates 3 phase-staggered finite particles',
      () {
        const canvasSize = Size(1152, 720);
        final particles = computeSleepZParticles(
          canvasSize: canvasSize,
          animValue: 0.1,
          baseOpacity: 1.0,
        );

        expect(particles.length, equals(3));
        for (final p in particles) {
          expect(p.isFinite, isTrue);
          expect(p.progress, greaterThanOrEqualTo(0.0));
          expect(p.progress, lessThanOrEqualTo(1.0));
          expect(p.opacity, greaterThanOrEqualTo(0.0));
          expect(p.opacity, lessThanOrEqualTo(1.0));
          expect(p.size, greaterThan(0.0));
          expect(p.strokeWidth, greaterThan(0.0));
        }

        // Ba hạt phải lệch pha rõ ràng
        expect(particles[0].progress, isNot(equals(particles[1].progress)));
        expect(particles[1].progress, isNot(equals(particles[2].progress)));
      },
    );

    test(
      'SleepZParticle lifecycle: spawn, midpoint, and out-of-bounds fadeout with modulo respawn',
      () {
        const canvasSize = Size(1152, 720);

        // 1. Đầu lifecycle (progress = 0.0 cho particle index 0 khi animValue = 0.0)
        final spawnList = computeSleepZParticles(
          canvasSize: canvasSize,
          animValue: 0.0,
        );
        final pSpawn = spawnList[0];
        expect(pSpawn.progress, closeTo(0.0, 0.001));
        expect(pSpawn.opacity, equals(0.0)); // Vừa sinh, fade-in từ 0
        expect(
          pSpawn.position.dx,
          greaterThan(canvasSize.width / 2),
        ); // Nằm bên phải đầu
        expect(pSpawn.position.dy, greaterThan(0));

        // 2. Giữa lifecycle (progress = 0.5 khi animValue = 0.5)
        final midList = computeSleepZParticles(
          canvasSize: canvasSize,
          animValue: 0.5,
        );
        final pMid = midList[0];
        expect(pMid.progress, closeTo(0.5, 0.001));
        expect(pMid.opacity, equals(1.0)); // Giữa chu kỳ alpha tối đa
        expect(pMid.size, greaterThan(pSpawn.size));

        // 3. Cuối lifecycle (progress = 0.98 khi animValue = 0.98)
        final endList = computeSleepZParticles(
          canvasSize: canvasSize,
          animValue: 0.98,
        );
        final pEnd = endList[0];
        expect(pEnd.progress, closeTo(0.98, 0.001));
        // Đã bay dốc vượt qua viền trên màn hình với dx dương, không yêu cầu vượt mép phải
        expect(pEnd.position.dx, greaterThan(pSpawn.position.dx));
        expect(pEnd.position.dy, lessThan(0.0));
        // Đang fade-out gần 0 khi rời màn hình
        expect(pEnd.opacity, lessThan(0.15));

        // 4. Modulo an toàn: khi animValue loop về 1.0 (tương đương 0.0), hạt respawn lại
        final loopList = computeSleepZParticles(
          canvasSize: canvasSize,
          animValue: 1.0,
        );
        expect(loopList[0].progress, closeTo(0.0, 0.001));
        expect(loopList[0].position.dx, closeTo(pSpawn.position.dx, 0.01));
        expect(loopList[0].position.dy, closeTo(pSpawn.position.dy, 0.01));
      },
    );

    test(
      'computeSleepZParticles trajectory angle is steep (between 60° and 65°) on 1152x720 canvas',
      () {
        const canvasSize = Size(1152, 720);
        final p0 = computeSleepZParticles(
          canvasSize: canvasSize,
          animValue: 0.0,
        )[0];
        final pEnd = computeSleepZParticles(
          canvasSize: canvasSize,
          animValue: 0.98,
        )[0];

        final dx = pEnd.position.dx - p0.position.dx;
        final dy = pEnd.position.dy - p0.position.dy;

        // Quỹ đạo phải có dx dương và dy âm (hướng lên trên và sang phải nhẹ)
        expect(dx, greaterThan(0.0));
        expect(dy, lessThan(0.0));

        // Góc bay so với phương ngang: arctan(|dy| / dx)
        final angleRad = math.atan2(dy.abs(), dx);
        final angleDeg = angleRad * 180.0 / math.pi;

        // Góc bay nằm trong khoảng 60°..65°
        expect(angleDeg, inInclusiveRange(60.0, 65.0));

        // Kiểm tra tỷ lệ |dy|/dx tương ứng với góc 60°..65°:
        // tan(60°) ≈ 1.732, tan(65°) ≈ 2.145
        final slope = dy.abs() / dx;
        expect(slope, greaterThanOrEqualTo(1.70));
        expect(slope, lessThanOrEqualTo(2.20));
      },
    );

    test(
      'Visible particles in badge vertical band (y ≈ 35..110) strictly avoid the top-right connection badge',
      () {
        const canvasSize = Size(1152, 720);
        const badgeTop = 35.0;
        const badgeBottom = 110.0;
        // Vùng an toàn: badge nằm ở góc trên phải (right: 35, width ~160px => x >= 957)
        // Cạnh phải của glyph (p.position.dx + p.size) phải luôn nằm bên trái vùng badge (< 900.0)
        const badgeSafeXLimit = 900.0;

        for (var step = 0; step <= 100; step++) {
          final anim = step / 100.0;
          final particles = computeSleepZParticles(
            canvasSize: canvasSize,
            animValue: anim,
          );

          for (final p in particles) {
            // Chỉ xét particle còn nhìn thấy được
            if (p.opacity > 0.05) {
              final inBadgeYRange =
                  p.position.dy >= (badgeTop - 10.0) &&
                  p.position.dy <= (badgeBottom + 10.0);
              if (inBadgeYRange) {
                final rightEdge = p.position.dx + p.size;
                expect(
                  rightEdge,
                  lessThan(badgeSafeXLimit),
                  reason:
                      'Particle index ${p.index} at anim $anim has right edge $rightEdge '
                      'entering badge zone (limit: $badgeSafeXLimit) at dy=${p.position.dy}',
                );
              }
            }
          }
        }
      },
    );

    test(
      'AccessoryPainter renders across various canvas sizes without throwing or NaN',
      () {
        final recorder = PictureRecorder();
        final canvas = Canvas(recorder);

        for (final size in [
          const Size(1152, 720),
          const Size(800, 480),
          const Size(400, 300),
        ]) {
          for (final anim in [0.0, 0.25, 0.5, 0.75, 1.0]) {
            final painter = AccessoryPainter(
              canvas: canvas,
              canvasSize: size,
              accessory: const AccessoryPose(sleepZzzOpacity: 1.0),
              animValue: anim,
            );
            expect(() => painter.paint(), returnsNormally);
          }
        }
        recorder.endRecording();
      },
    );
  });

  group('Breathing & Yawn mouth tests', () {
    test(
      'resolveYawnMouthDimensions applies bounded sinusoidal breathing scale when not speaking',
      () {
        const baseW = 60.0;
        const baseH = 45.0;

        // animValue = 0.0: sin(0) = 0 -> scale = 1.0
        final d0 = resolveYawnMouthDimensions(
          baseWidth: baseW,
          baseHeight: baseH,
          animValue: 0.0,
          isSpeaking: false,
          speechOpen: 0.0,
        );
        expect(d0.isFinite, isTrue);
        expect(d0.scale, closeTo(1.0, 0.001));
        expect(d0.width, closeTo(baseW, 0.001));
        expect(d0.height, closeTo(baseH, 0.001));

        // animValue = 0.25: sin(pi/2) = 1 -> scale max = 1.15
        final dMax = resolveYawnMouthDimensions(
          baseWidth: baseW,
          baseHeight: baseH,
          animValue: 0.25,
          isSpeaking: false,
          speechOpen: 0.0,
        );
        expect(dMax.isFinite, isTrue);
        expect(dMax.scale, closeTo(1.15, 0.001));
        expect(dMax.width, closeTo(baseW * 1.15, 0.001));
        expect(dMax.height, closeTo(baseH * 1.15, 0.001));

        // animValue = 0.75: sin(3pi/2) = -1 -> scale min = 0.85
        final dMin = resolveYawnMouthDimensions(
          baseWidth: baseW,
          baseHeight: baseH,
          animValue: 0.75,
          isSpeaking: false,
          speechOpen: 0.0,
        );
        expect(dMin.isFinite, isTrue);
        expect(dMin.scale, closeTo(0.85, 0.001));
        expect(dMin.width, closeTo(baseW * 0.85, 0.001));
        expect(dMin.height, closeTo(baseH * 0.85, 0.001));
      },
    );

    test(
      'When isSpeaking == true, lip-sync mouthOpenness takes priority and scale remains 1.0',
      () {
        const baseW = 60.0;
        const baseH = 45.0;

        for (final anim in [0.0, 0.25, 0.5, 0.75, 1.0]) {
          final dSpeak = resolveYawnMouthDimensions(
            baseWidth: baseW,
            baseHeight: baseH,
            animValue: anim,
            isSpeaking: true,
            speechOpen: 0.8,
          );
          expect(dSpeak.isFinite, isTrue);
          expect(dSpeak.scale, equals(1.0));
          expect(dSpeak.width, equals(baseW + 0.8 * 15.0));
          expect(dSpeak.height, equals(baseH + 0.8 * 20.0));
        }
      },
    );

    test(
      'MouthPainter renders yawn mouth with breathing and speaking without throwing',
      () {
        final recorder = PictureRecorder();
        final canvas = Canvas(recorder);
        const size = Size(1152, 720);

        final painterBreathing = MouthPainter(
          canvas: canvas,
          canvasSize: size,
          mouth: const MouthPose(kind: MouthKind.yawn, width: 60, height: 45),
          isSpeaking: false,
          animValue: 0.35,
        );
        expect(() => painterBreathing.paint(), returnsNormally);

        final painterSpeaking = MouthPainter(
          canvas: canvas,
          canvasSize: size,
          mouth: const MouthPose(kind: MouthKind.yawn, width: 60, height: 45),
          isSpeaking: true,
          mouthOpenness: 0.6,
          animValue: 0.35,
        );
        expect(() => painterSpeaking.paint(), returnsNormally);

        recorder.endRecording();
      },
    );
  });

  group('AdamFaceEngine Idle Sleep Zzz & Peek Gaze State Machine tests', () {
    test(
      'restrictedEmotions contains exactly 6 emotions: crying, angry, superAngry, eyeRoll, dizzy, sweating',
      () {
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
        expect(
          AdamFaceEngine.restrictedEmotions.contains(AdamEmotion.eyeRoll),
          isTrue,
        );
        expect(
          AdamFaceEngine.restrictedEmotions.contains(AdamEmotion.dizzy),
          isTrue,
        );
        expect(
          AdamFaceEngine.restrictedEmotions.contains(AdamEmotion.sweating),
          isTrue,
        );
      },
    );

    test(
      'Engine initialized in idle + absent enters SLEEPY with closed eyes and sleepZzzOpacity > 0',
      () {
        final engine = AdamFaceEngine(
          initialPresence: FacePresenceContext.absent,
        );
        addTearDown(engine.dispose);

        expect(engine.activityContext, equals(FaceActivityContext.idle));
        expect(engine.presenceContext, equals(FacePresenceContext.absent));
        expect(engine.isIdleSleepEligible, isTrue);
        expect(engine.currentEmotion, equals(AdamEmotion.sleepy));
        expect(engine.currentFacePose.leftEye.openness, equals(0.0));
        expect(engine.currentFacePose.rightEye.openness, equals(0.0));
        expect(engine.currentFacePose.accessory.sleepZzzOpacity, equals(1.0));
        expect(engine.gazeX, equals(0.0));
        expect(engine.gazeY, equals(0.0));
        expect(engine.isPeeking, isFalse);
      },
    );

    test(
      'Auto-blink and manual blink are strictly blocked during SLEEPY',
      () async {
        final engine = AdamFaceEngine(
          initialPresence: FacePresenceContext.absent,
        );
        addTearDown(engine.dispose);

        expect(engine.currentEmotion, equals(AdamEmotion.sleepy));
        expect(engine.isBlinkAllowed, isFalse);

        await engine.triggerBlink();
        expect(engine.isBlinking, isFalse);
      },
    );

    test(
      'Engine completes sleep -> peek -> sleep cycle and returns gaze to center',
      () async {
        final engine = AdamFaceEngine(
          initialPresence: FacePresenceContext.absent,
          idleSleepDuration: const Duration(milliseconds: 100),
          idlePeekDuration: const Duration(milliseconds: 80),
        );
        addTearDown(engine.dispose);

        // 1. Initial sleep state
        expect(engine.currentEmotion, equals(AdamEmotion.sleepy));
        expect(engine.isPeeking, isFalse);

        // 2. Wait for sleep interval to trigger peek (100ms)
        await Future<void>.delayed(const Duration(milliseconds: 140));

        // Must have entered peek: left SLEEPY, gaze directed up (y < 0) and angled (x != 0)
        expect(engine.isPeeking, isTrue);
        expect(engine.currentEmotion, isNot(equals(AdamEmotion.sleepy)));
        expect(engine.currentEmotion, equals(AdamEmotion.normal));
        expect(engine.currentFacePose.accessory.sleepZzzOpacity, equals(0.0));
        expect(engine.gazeY, lessThan(0.0));
        expect(engine.gazeX != 0.0, isTrue);

        // 3. Wait for peek interval to settle gaze and return to sleep (80ms + gaze animation)
        await Future<void>.delayed(const Duration(milliseconds: 250));

        // Returned to SLEEPY and gaze restored to center
        expect(engine.isPeeking, isFalse);
        expect(engine.currentEmotion, equals(AdamEmotion.sleepy));
        expect(engine.gazeX.abs(), lessThan(0.05));
        expect(engine.gazeY.abs(), lessThan(0.05));
      },
    );

    test(
      'Face presence cancellation immediately stops idle sleep cycle and stale timer is ignored',
      () async {
        final engine = AdamFaceEngine(
          initialPresence: FacePresenceContext.absent,
          idleSleepDuration: const Duration(milliseconds: 120),
          idlePeekDuration: const Duration(milliseconds: 80),
        );
        addTearDown(engine.dispose);

        expect(engine.currentEmotion, equals(AdamEmotion.sleepy));

        // User face appears before sleep interval expires
        await Future<void>.delayed(const Duration(milliseconds: 40));
        engine.setGaze(x: 0.2, y: 0.1, faceDetected: true);

        expect(engine.presenceContext, equals(FacePresenceContext.present));
        expect(engine.isIdleSleepEligible, isFalse);
        expect(engine.currentEmotion, equals(AdamEmotion.welcoming));

        // Wait past the original 120ms deadline
        await Future<void>.delayed(const Duration(milliseconds: 150));

        // Must NOT be dragged back to SLEEPY or execute peek
        expect(engine.isIdleSleepEligible, isFalse);
        expect(engine.currentEmotion, isNot(equals(AdamEmotion.sleepy)));
        expect(engine.isPeeking, isFalse);
      },
    );

    test(
      'Activity context change to listening/thinking/speaking cancels idle sleep',
      () async {
        for (final activeContext in [
          FaceActivityContext.listening,
          FaceActivityContext.thinking,
          FaceActivityContext.speaking,
        ]) {
          final engine = AdamFaceEngine(
            initialPresence: FacePresenceContext.absent,
            idleSleepDuration: const Duration(milliseconds: 100),
          );
          addTearDown(engine.dispose);

          expect(engine.isIdleSleepEligible, isTrue);

          engine.setActivityContext(activeContext);
          expect(engine.isIdleSleepEligible, isFalse);
          expect(engine.isPeeking, isFalse);

          await Future<void>.delayed(const Duration(milliseconds: 150));
          expect(engine.isIdleSleepEligible, isFalse);
          expect(engine.isPeeking, isFalse);
        }
      },
    );

    test(
      'Backend semantic lease cancels idle sleep and takes priority',
      () async {
        final engine = AdamFaceEngine(
          initialPresence: FacePresenceContext.absent,
          idleSleepDuration: const Duration(milliseconds: 100),
          backendLeaseDuration: const Duration(milliseconds: 200),
        );
        addTearDown(engine.dispose);

        engine.setEmotion('HAPPY');
        expect(engine.isIdleSleepEligible, isFalse);
        expect(engine.currentEmotion, equals(AdamEmotion.happy));

        // Wait past sleep interval
        await Future<void>.delayed(const Duration(milliseconds: 130));
        expect(engine.currentEmotion, equals(AdamEmotion.happy));

        // Wait for backend lease to expire -> should resume idle sleep
        await Future<void>.delayed(const Duration(milliseconds: 120));
        expect(engine.backendEmotion, isNull);
        expect(engine.isIdleSleepEligible, isTrue);
        expect(engine.currentEmotion, equals(AdamEmotion.sleepy));
      },
    );

    test(
      'Choreography cancels idle sleep and resumes sleep cycle when finished',
      () async {
        final engine = AdamFaceEngine(
          initialPresence: FacePresenceContext.absent,
          idleSleepDuration: const Duration(milliseconds: 100),
        );
        addTearDown(engine.dispose);

        engine.applyChoreography({
          'generation': 1,
          'turn_id': 'turn_1',
          'primary': {'emotion': 'CELEBRATING', 'duration_ms': 80},
        });

        expect(engine.isExecutingChoreography, isTrue);
        expect(engine.isIdleSleepEligible, isFalse);

        await Future<void>.delayed(const Duration(milliseconds: 130));
        expect(engine.isExecutingChoreography, isFalse);
        expect(engine.isIdleSleepEligible, isTrue);
        expect(engine.currentEmotion, equals(AdamEmotion.sleepy));
      },
    );

    test(
      'Returning to idle + absent starts exactly one new cycle without timer multiplication',
      () async {
        final engine = AdamFaceEngine(
          initialPresence: FacePresenceContext.absent,
          idleSleepDuration: const Duration(milliseconds: 100),
          idlePeekDuration: const Duration(milliseconds: 80),
        );
        addTearDown(engine.dispose);

        // Cycle 1: interrupt
        engine.setActivityContext(FaceActivityContext.listening);
        expect(engine.isIdleSleepEligible, isFalse);

        // Return to idle
        engine.setActivityContext(FaceActivityContext.idle);
        expect(engine.isIdleSleepEligible, isTrue);
        expect(engine.currentEmotion, equals(AdamEmotion.sleepy));

        // Wait for sleep -> peek
        await Future<void>.delayed(const Duration(milliseconds: 140));
        expect(engine.isPeeking, isTrue);

        // Wait for peek -> sleep
        await Future<void>.delayed(const Duration(milliseconds: 250));
        expect(engine.isPeeking, isFalse);
        expect(engine.currentEmotion, equals(AdamEmotion.sleepy));
      },
    );

    test(
      'Multi-glance peek records at least two opposing gaze directions with y < 0 before returning to (0,0) and SLEEPY',
      () {
        fakeAsync((async) {
          final engine = AdamFaceEngine(
            initialPresence: FacePresenceContext.absent,
            idleSleepDuration: const Duration(milliseconds: 60),
            idlePeekDuration: const Duration(milliseconds: 180),
          );
          try {
            // Ban đầu ngủ
            expect(engine.currentEmotion, equals(AdamEmotion.sleepy));

            // 1. Chờ vào peek glance 1 (60ms sleep + buffer)
            async.elapse(const Duration(milliseconds: 90));
            expect(engine.isPeeking, isTrue);
            expect(engine.peekGlances.length, greaterThanOrEqualTo(1));
            expect(engine.peekGlances.first.dy, lessThan(0.0));
            final firstX = engine.peekGlances.first.dx;
            expect(firstX != 0.0, isTrue);

            // 2. Chờ nhịp glance 2 kích hoạt qua _idlePeekMotionTimer (45% của 180ms ~ 81ms)
            async.elapse(const Duration(milliseconds: 90));
            expect(engine.isPeeking, isTrue);
            expect(engine.peekGlances.length, greaterThanOrEqualTo(2));
            final secondX = engine.peekGlances[1].dx;
            final secondY = engine.peekGlances[1].dy;
            expect(secondY, lessThan(0.0));

            // Hai hướng glance 1 và glance 2 phải đối nghịch nhau (trái dấu)
            expect(firstX * secondX, lessThan(0.0));

            // 3. Chờ peek kết thúc hoàn toàn và trả gaze về giữa (0,0) rồi nhắm mắt ngủ
            async.elapse(const Duration(milliseconds: 220));
            expect(engine.isPeeking, isFalse);
            expect(engine.currentEmotion, equals(AdamEmotion.sleepy));
            expect(engine.gazeX.abs(), lessThan(0.05));
            expect(engine.gazeY.abs(), lessThan(0.05));
          } finally {
            engine.dispose();
          }
        });
      },
    );

    test(
      'Face presence during peek cancels peek motion timer and prevents stale gaze updates',
      () async {
        final engine = AdamFaceEngine(
          initialPresence: FacePresenceContext.absent,
          idleSleepDuration: const Duration(milliseconds: 60),
          idlePeekDuration: const Duration(milliseconds: 250),
        );
        addTearDown(engine.dispose);

        // Chờ vào peek
        await Future<void>.delayed(const Duration(milliseconds: 90));
        expect(engine.isPeeking, isTrue);

        // Mặt người xuất hiện giữa peek -> ngắt ngay chu kỳ sleep/peek
        engine.setGaze(x: 0.15, y: 0.1, faceDetected: true);
        expect(engine.isPeeking, isFalse);
        expect(engine.presenceContext, equals(FacePresenceContext.present));
        expect(engine.currentEmotion, equals(AdamEmotion.welcoming));

        // Chờ quá hạn tổng peek để chứng minh không có stale callback kéo về SLEEPY
        await Future<void>.delayed(const Duration(milliseconds: 300));
        expect(engine.isPeeking, isFalse);
        expect(engine.presenceContext, equals(FacePresenceContext.present));
        expect(engine.currentEmotion, isNot(equals(AdamEmotion.sleepy)));
      },
    );

    test(
      'Idle sleep and peek cycle excludes SWEATING and explicit SWEATING returns to sleep after lease',
      () {
        fakeAsync((async) {
          final engine = AdamFaceEngine(
            initialPresence: FacePresenceContext.absent,
            idleSleepDuration: const Duration(milliseconds: 100),
            idlePeekDuration: const Duration(milliseconds: 100),
            sweatingLeaseDuration: const Duration(milliseconds: 80),
          );
          try {
            // Ban đầu ở trạng thái ngủ
            expect(engine.currentEmotion, equals(AdamEmotion.sleepy));

            // Kích hoạt explicit SWEATING demo
            engine.setEmotion('SWEATING');
            expect(engine.currentEmotion, equals(AdamEmotion.sweating));
            expect(engine.hasRestrictedLease, isTrue);

            // Chờ lease hết hạn -> vì absent nên tự động trở lại chu kỳ idle sleep
            async.elapse(const Duration(milliseconds: 120));
            expect(engine.hasRestrictedLease, isFalse);
            expect(engine.currentEmotion, equals(AdamEmotion.sleepy));
          } finally {
            engine.dispose();
          }
        });
      },
    );
  });
}
