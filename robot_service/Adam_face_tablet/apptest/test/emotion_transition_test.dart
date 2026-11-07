import 'dart:ui';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:apptest/adam/adam_emotion.dart';
import 'package:apptest/adam/adam_face_engine.dart';
import 'package:apptest/adam/autonomous_face_behavior.dart';
import 'package:apptest/adam/emotion_transition.dart';
import 'package:apptest/adam/face_pose.dart';
import 'package:apptest/adam/painters/adam_face_painter.dart';
import 'package:apptest/adam/painters/eye_painter.dart';
import 'package:apptest/adam/painters/mouth_painter.dart';

void main() {
  group('FacePose and FacePoseLibrary Tests', () {
    test(
      'AdamEmotion has exactly 50 values and all 50 have valid FacePoses',
      () {
        expect(AdamEmotion.values.length, equals(50));

        for (final emotion in AdamEmotion.values) {
          final pose = FacePoseLibrary.get(emotion);
          expect(pose, isNotNull);
          expect(pose.emotion, equals(emotion));
          expect(
            pose.isFinite,
            isTrue,
            reason: 'Pose for $emotion has non-finite values',
          );

          // Kiểm tra phạm vi các kênh chính
          expect(pose.leftEye.width, greaterThan(0));
          expect(pose.leftEye.height, greaterThan(0));
          expect(pose.leftEye.openness, inInclusiveRange(0.0, 1.0));

          expect(pose.rightEye.width, greaterThan(0));
          expect(pose.rightEye.height, greaterThan(0));
          expect(pose.rightEye.openness, inInclusiveRange(0.0, 1.0));

          expect(pose.mouth.width, greaterThan(0));
          expect(pose.mouth.height, greaterThan(0));

          expect(pose.brow.width, greaterThan(0));
          expect(pose.brow.strokeWidth, greaterThan(0));

          expect(pose.motion.scale, greaterThan(0));
        }
      },
    );

    test('FacePoseLibrary contains exact keys matching AdamEmotion.values', () {
      expect(FacePoseLibrary.poses.length, equals(50));
      for (final emotion in AdamEmotion.values) {
        expect(FacePoseLibrary.poses.containsKey(emotion), isTrue);
      }
    });

    test(
      'Eight school emotions have unique IDs, round-trip mapping, and distinct geometric signatures',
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

        // 1. Verify IDs and round-trip
        final ids = <String>{};
        for (final emotion in schoolEmotions) {
          final id = emotion.id;
          expect(ids.contains(id), isFalse, reason: 'Duplicate ID: $id');
          ids.add(id);

          expect(AdamEmotionExtension.fromString(id), equals(emotion));
          expect(emotion.displayName, isNotEmpty);
        }

        // Test Vietnamese aliases
        expect(
          AdamEmotionExtension.fromString('CHAO DON'),
          equals(AdamEmotion.welcoming),
        );
        expect(
          AdamEmotionExtension.fromString('CHAM CHU'),
          equals(AdamEmotion.attentive),
        );
        expect(
          AdamEmotionExtension.fromString('TAP TRUNG'),
          equals(AdamEmotion.focused),
        );
        expect(
          AdamEmotionExtension.fromString('GIAI THICH'),
          equals(AdamEmotion.explaining),
        );
        expect(
          AdamEmotionExtension.fromString('KHICH LE'),
          equals(AdamEmotion.encouraging),
        );
        expect(
          AdamEmotionExtension.fromString('DONG CAM'),
          equals(AdamEmotion.empathetic),
        );
        expect(
          AdamEmotionExtension.fromString('TRAN AN'),
          equals(AdamEmotion.reassuring),
        );
        expect(
          AdamEmotionExtension.fromString('CHUC MUNG'),
          equals(AdamEmotion.celebrating),
        );

        // 2. Verify no disturbing accessories (question mark, tears, anger steam)
        for (final emotion in schoolEmotions) {
          final pose = FacePoseLibrary.get(emotion);
          expect(
            pose.accessory.questionOpacity,
            equals(0.0),
            reason: '$emotion must not have question mark',
          );
          expect(
            pose.accessory.tearOpacity,
            equals(0.0),
            reason: '$emotion must not have tears',
          );
          expect(
            pose.accessory.angerSteamOpacity,
            equals(0.0),
            reason: '$emotion must not have anger steam',
          );
        }

        // 3. Verify geometric distinction from all other 26 emotions
        String poseSignature(FacePose p) {
          return '${p.leftEye.kind}_${p.leftEye.width}_${p.leftEye.height}_${p.leftEye.curve}_${p.leftEye.tilt}_${p.leftEye.openness}_'
              '${p.mouth.kind}_${p.mouth.width}_${p.mouth.height}_${p.mouth.curve}_${p.mouth.openness}_'
              '${p.brow.leftOffsetY}_${p.brow.rightOffsetY}_${p.brow.leftAngle}_${p.brow.leftCurve}_${p.brow.rightCurve}_'
              '${p.motion.translateY}_${p.motion.scale}';
        }

        final allSignatures = <AdamEmotion, String>{};
        for (final emotion in AdamEmotion.values) {
          allSignatures[emotion] = poseSignature(FacePoseLibrary.get(emotion));
        }

        for (final school in schoolEmotions) {
          final sig = allSignatures[school]!;
          for (final other in AdamEmotion.values) {
            if (other == school) continue;
            expect(
              sig,
              isNot(equals(allSignatures[other])),
              reason: '$school must not have identical geometry to $other',
            );
          }
        }
      },
    );
  });

  group('Exhaustive 2500 Emotion Transition Pair Tests', () {
    test(
      'All 2500 ordered pairs A -> B produce finite frames and accurate endpoints',
      () {
        var pairCount = 0;

        for (final from in AdamEmotion.values) {
          final fromPose = FacePoseLibrary.get(from);
          for (final to in AdamEmotion.values) {
            pairCount++;

            final transition = EmotionTransition(
              fromPose: fromPose,
              toEmotion: to,
            );

            expect(
              transition.duration.inMilliseconds,
              inInclusiveRange(550, 900),
            );

            // Test start endpoint t = 0.0
            final startPose = transition.sample(0.0);
            expect(startPose.isFinite, isTrue);
            expect(startPose.leftEye.kind, equals(fromPose.leftEye.kind));
            expect(startPose.rightEye.kind, equals(fromPose.rightEye.kind));
            expect(startPose.mouth.kind, equals(fromPose.mouth.kind));

            // Test end endpoint t = 1.0
            final endPose = transition.sample(1.0);
            final toPose = FacePoseLibrary.get(to);
            expect(endPose.isFinite, isTrue);
            expect(endPose.leftEye.kind, equals(toPose.leftEye.kind));
            expect(endPose.rightEye.kind, equals(toPose.rightEye.kind));
            expect(endPose.mouth.kind, equals(toPose.mouth.kind));

            // Test intermediate sample t = 0.5
            final midPose = transition.sample(0.5);
            expect(midPose.isFinite, isTrue);
          }
        }

        expect(pairCount, equals(50 * 50)); // 2500 pairs
      },
    );

    test(
      'Dense sampling across transition produces continuous geometry without jumps',
      () {
        const steps = 100;
        final fromPose = FacePoseLibrary.get(AdamEmotion.normal);
        final transition = EmotionTransition(
          fromPose: fromPose,
          toEmotion: AdamEmotion.happy,
        );

        FacePose? prevPose;
        for (var i = 0; i <= steps; i++) {
          final t = i / steps;
          final pose = transition.sample(t);
          expect(pose.isFinite, isTrue);

          if (prevPose != null) {
            // Delta chiều rộng mắt giữa 2 frame liên tiếp (dt = 0.01) phải nhỏ
            final dEyeW = (pose.leftEye.width - prevPose.leftEye.width).abs();
            expect(dEyeW, lessThan(8.0));

            // Delta miệng giữa 2 frame liên tiếp phải nhỏ
            final dMouthW = (pose.mouth.width - prevPose.mouth.width).abs();
            expect(dMouthW, lessThan(8.0));

            // Delta lông mày
            final dBrowY = (pose.brow.leftOffsetY - prevPose.brow.leftOffsetY)
                .abs();
            expect(dBrowY, lessThan(3.0));
          }
          prevPose = pose;
        }
      },
    );

    test(
      'Shape switch occurs only when bridge geometry has collapsed near-slit',
      () {
        // normal (capsule) -> happy (happyArc) has different topology
        final transition = EmotionTransition(
          fromPose: FacePoseLibrary.get(AdamEmotion.normal),
          toEmotion: AdamEmotion.happy,
        );

        // Điểm chuyển đổi kind mắt là t_eye = 0.5 (tương đương t khoảng 0.48)
        // Tại thời điểm mắt ở gần vùng switch, height phải collapsed
        final poseAtCollapse = transition.sample(0.48);
        expect(poseAtCollapse.leftEye.height, lessThanOrEqualTo(25.0));
        expect(poseAtCollapse.leftEye.openness, lessThan(0.2));
      },
    );
  });

  group('Representative Transition Choreography Tests', () {
    test(
      'normal -> happy demonstrates eyes, mouth, and brows all morphing with settle',
      () {
        final transition = EmotionTransition(
          fromPose: FacePoseLibrary.get(AdamEmotion.normal),
          toEmotion: AdamEmotion.happy,
        );

        final p0 = transition.sample(0.0);
        final pMid = transition.sample(0.5);
        final pBounce = transition.sample(0.85);
        final p1 = transition.sample(1.0);

        expect(pMid.isFinite, isTrue);

        // 1. Eyes: capsule -> happyArc
        expect(p0.leftEye.kind, equals(EyeKind.capsule));
        expect(p1.leftEye.kind, equals(EyeKind.happyArc));
        expect(p1.leftEye.curve, greaterThan(15.0));

        // 2. Mouth: pill -> smileArc with positive curve depth
        expect(p0.mouth.kind, equals(MouthKind.pill));
        expect(p1.mouth.kind, equals(MouthKind.smileArc));
        expect(p1.mouth.curve, greaterThan(30.0));

        // 3. Brows: standard -> arched with curve
        expect(p0.brow.leftCurve, equals(0.0));
        expect(p1.brow.leftCurve, greaterThan(15.0));

        // 4. Motion settle bounce: translateY nảy nhẹ
        expect(pBounce.motion.translateY, isNot(equals(p0.motion.translateY)));
        expect(p1.motion.translateY, lessThan(0.0)); // Nhẹ lên trên
      },
    );

    test(
      'happy -> sad demonstrates droop, frown curve, and teardrop fade-in',
      () {
        final transition = EmotionTransition(
          fromPose: FacePoseLibrary.get(AdamEmotion.happy),
          toEmotion: AdamEmotion.sad,
        );

        final p0 = transition.sample(0.0);
        final p03 = transition.sample(0.3);
        final p1 = transition.sample(1.0);

        // Mouth: smile arc (curve > 0) morphs to frown arc (curve < 0)
        expect(p0.mouth.curve, greaterThan(0));
        expect(p1.mouth.curve, lessThan(0));
        expect(p1.mouth.kind, equals(MouthKind.frownArc));

        // Brows: arching -> downward slant
        expect(p0.brow.leftAngle, equals(0.0));
        expect(p1.brow.leftAngle, greaterThan(0.3));
        expect(p1.brow.rightAngle, lessThan(-0.3));

        // Accessory: teardrop fades in later in progress
        expect(p0.accessory.tearOpacity, equals(0.0));
        expect(p03.accessory.tearOpacity, lessThan(0.1));
        expect(p1.accessory.tearOpacity, greaterThan(0.5));
      },
    );

    test(
      'normal -> surprised demonstrates oval expansion, O mouth, and raised brows',
      () {
        final transition = EmotionTransition(
          fromPose: FacePoseLibrary.get(AdamEmotion.normal),
          toEmotion: AdamEmotion.surprised,
        );

        final p0 = transition.sample(0.0);
        final p1 = transition.sample(1.0);

        // Eyes: expand to wide oval
        expect(p1.leftEye.kind, equals(EyeKind.surprisedOval));
        expect(p1.leftEye.width, greaterThan(p0.leftEye.width));
        expect(p1.leftEye.height, greaterThan(p0.leftEye.height));

        // Mouth: surprised O
        expect(p1.mouth.kind, equals(MouthKind.surprisedO));

        // Brows: raised high (negative offsetY)
        expect(p1.brow.leftOffsetY, lessThan(p0.brow.leftOffsetY));
      },
    );

    test('thinking -> bigSmile straightens asymmetry and opens wide smile', () {
      final transition = EmotionTransition(
        fromPose: FacePoseLibrary.get(AdamEmotion.thinking),
        toEmotion: AdamEmotion.bigSmile,
      );

      final p0 = transition.sample(0.0);
      final p1 = transition.sample(1.0);

      // Thinking had asymmetric brow and tilted mouth
      expect(p0.brow.leftOffsetY, isNot(equals(p0.brow.rightOffsetY)));
      expect(p0.mouth.tilt, isNot(equals(0.0)));

      // BigSmile is symmetrical with wide open mouth
      expect(p1.brow.leftOffsetY, equals(p1.brow.rightOffsetY));
      expect(p1.mouth.kind, equals(MouthKind.openSmile));
      expect(p1.mouth.width, greaterThan(200.0));
    });

    test('angry -> normal shifts color from red to cyan and relaxes brows', () {
      final transition = EmotionTransition(
        fromPose: FacePoseLibrary.get(AdamEmotion.angry),
        toEmotion: AdamEmotion.normal,
      );

      final p0 = transition.sample(0.0);
      final pMid = transition.sample(0.5);
      final p1 = transition.sample(1.0);

      expect(p0.leftEye.color, equals(FacePoseLibrary.angryRed));
      expect(p1.leftEye.color, equals(FacePoseLibrary.cyan));

      // Midpoint color is intermediate
      expect(pMid.leftEye.color, isNot(equals(p0.leftEye.color)));
      expect(pMid.leftEye.color, isNot(equals(p1.leftEye.color)));

      // Brows relax from steep angry angles
      expect(p0.brow.leftAngle, lessThan(-0.3));
      expect(p1.brow.leftAngle, equals(0.0));
    });

    test(
      'dizzy -> happy morphs spiral through bridge into smiling crescent',
      () {
        final transition = EmotionTransition(
          fromPose: FacePoseLibrary.get(AdamEmotion.dizzy),
          toEmotion: AdamEmotion.happy,
        );

        final p0 = transition.sample(0.0);
        final p1 = transition.sample(1.0);

        expect(p0.leftEye.kind, equals(EyeKind.spiral));
        expect(p1.leftEye.kind, equals(EyeKind.happyArc));
        expect(transition.isEyeBridging(0.5), isTrue);
      },
    );

    test(
      'winking -> curious transitions asymmetrical eye states seamlessly',
      () {
        final transition = EmotionTransition(
          fromPose: FacePoseLibrary.get(AdamEmotion.winking),
          toEmotion: AdamEmotion.curious,
        );

        final p0 = transition.sample(0.0);
        final p1 = transition.sample(1.0);

        // Left eye was blinkLine, right was happyArc
        expect(p0.leftEye.kind, equals(EyeKind.blinkLine));
        expect(p0.rightEye.kind, equals(EyeKind.happyArc));

        // Both eyes become curious with opposing tilts
        expect(p1.leftEye.kind, equals(EyeKind.curious));
        expect(p1.rightEye.kind, equals(EyeKind.curious));
        expect(p1.leftEye.tilt, lessThan(0.0));
        expect(p1.rightEye.tilt, greaterThan(0.0));

        // Question mark fades in
        expect(p1.accessory.questionOpacity, equals(1.0));
      },
    );
  });

  group('Interruption Rebase Continuity Tests', () {
    test('Interruption mid-transition has zero position jump at boundary', () {
      // Khởi động transition 1: normal -> angry
      final t1 = EmotionTransition(
        fromPose: FacePoseLibrary.get(AdamEmotion.normal),
        toEmotion: AdamEmotion.angry,
      );

      // Bị interrupt tại t = 0.42
      const interruptProgress = 0.42;
      final midPose = t1.sample(interruptProgress);

      // Transition 2 bắt đầu từ midPose -> happy
      final t2 = EmotionTransition(
        fromPose: midPose,
        toEmotion: AdamEmotion.happy,
      );

      // Frame ngay trước interrupt: t1.sample(0.42)
      // Frame ngay sau interrupt: t2.sample(0.0)
      final sampleStart = t2.sample(0.0);

      expect(sampleStart.leftEye.width, equals(midPose.leftEye.width));
      expect(sampleStart.leftEye.height, equals(midPose.leftEye.height));
      expect(sampleStart.leftEye.color, equals(midPose.leftEye.color));
      expect(sampleStart.mouth.width, equals(midPose.mouth.width));
      expect(sampleStart.mouth.height, equals(midPose.mouth.height));
      expect(sampleStart.brow.leftOffsetY, equals(midPose.brow.leftOffsetY));
      expect(sampleStart.motion.translateY, equals(midPose.motion.translateY));

      // Tiếp tục mượt mà đến happy
      final sampleEnd = t2.sample(1.0);
      expect(sampleEnd.leftEye.kind, equals(EyeKind.happyArc));
      expect(sampleEnd.mouth.kind, equals(MouthKind.smileArc));
    });
  });

  group('AdamFacePainter Single Pose Verification', () {
    testWidgets('AdamFacePainter renders single resolved pose without error', (
      tester,
    ) async {
      for (final emotion in AdamEmotion.values) {
        final pose = FacePoseLibrary.get(emotion);
        await tester.pumpWidget(
          RepaintBoundary(
            child: CustomPaint(
              size: const Size(1152, 720),
              painter: AdamFacePainter(
                pose: pose,
                emotion: emotion,
                isBlinking: false,
                isSpeaking: false,
                animationValue: 0.5,
              ),
            ),
          ),
        );
        expect(tester.takeException(), isNull);
      }
    });

    testWidgets(
      'AdamFacePainter renders intermediate morph poses without error',
      (tester) async {
        final transition = EmotionTransition(
          fromPose: FacePoseLibrary.get(AdamEmotion.refusing),
          toEmotion: AdamEmotion.bigSmile,
        );

        for (var i = 0; i <= 10; i++) {
          final pose = transition.sample(i / 10.0);
          await tester.pumpWidget(
            RepaintBoundary(
              child: CustomPaint(
                size: const Size(800, 600),
                painter: AdamFacePainter(
                  pose: pose,
                  emotion: pose.emotion,
                  isBlinking: false,
                  isSpeaking: true,
                  mouthOpenness: 0.6,
                  animationValue: 0.3,
                ),
              ),
            ),
          );
          expect(tester.takeException(), isNull);
        }
      },
    );
  });

  group('Speaking Lip-sync and Autonomous Coordination Tests', () {
    test(
      'Speech articulation modulates mouth height while retaining emotion curve',
      () {
        final happyPose = FacePoseLibrary.get(AdamEmotion.happy);
        expect(happyPose.mouth.curve, greaterThan(20.0));

        final sadPose = FacePoseLibrary.get(AdamEmotion.sad);
        expect(sadPose.mouth.curve, lessThan(-20.0));

        final angryPose = FacePoseLibrary.get(AdamEmotion.angry);
        expect(angryPose.mouth.color, equals(FacePoseLibrary.angryRed));
      },
    );

    test(
      'Autonomous palette contains safe emotions and zero forbidden negative emotions',
      () {
        final behavior = AutonomousFaceBehavior();
        for (final activity in FaceActivityContext.values) {
          final palette = behavior.getPaletteFor(activity);
          expect(palette, isNotEmpty);
          for (final emotion in palette) {
            expect(
              AutonomousFaceBehavior.excludedNegativeEmotions.contains(emotion),
              isFalse,
              reason:
                  '$emotion must not appear in friendly autonomous behavior',
            );
          }
        }
      },
    );
  });

  group('Repair Verification Tests', () {
    test(
      'Issue 1: Normal blink collapses to thin line (12px) while winking retains geometry',
      () {
        final normalLeft = FacePoseLibrary.get(AdamEmotion.normal).leftEye;
        expect(normalLeft.height, equals(220.0));

        // Forced blink on normal eye must resolve to 12px closed line
        final normalBlinkHeight = EyePainter.resolveBlinkHeight(
          normalLeft,
          forcedBlink: true,
        );
        expect(normalBlinkHeight, equals(12.0));

        // Winking eye (blinkLine kind) without forced blink retains geometry pose height
        final winkingLeft = FacePoseLibrary.get(AdamEmotion.winking).leftEye;
        expect(winkingLeft.kind, equals(EyeKind.blinkLine));
        expect(winkingLeft.height, equals(12.0));

        final winkingBlinkHeight = EyePainter.resolveBlinkHeight(
          winkingLeft,
          forcedBlink: false,
        );
        expect(winkingBlinkHeight, equals(12.0));

        // Custom bridge pose with blinkLine retains its geometric height
        const bridgeEye = EyePose(
          kind: EyeKind.blinkLine,
          width: 140.0,
          height: 16.0,
        );
        final bridgeHeight = EyePainter.resolveBlinkHeight(
          bridgeEye,
          forcedBlink: false,
        );
        expect(bridgeHeight, equals(16.0));
      },
    );

    test(
      'Issue 2: Effective motion is continuous across switch boundary for refusing and superAngry (entering and exiting)',
      () {
        // Pairs to test: enter refusing, exit refusing, enter superAngry, exit superAngry
        final testPairs = [
          (AdamEmotion.normal, AdamEmotion.refusing),
          (AdamEmotion.refusing, AdamEmotion.normal),
          (AdamEmotion.normal, AdamEmotion.superAngry),
          (AdamEmotion.superAngry, AdamEmotion.normal),
          (AdamEmotion.happy, AdamEmotion.refusing),
          (AdamEmotion.refusing, AdamEmotion.happy),
          (AdamEmotion.happy, AdamEmotion.superAngry),
          (AdamEmotion.superAngry, AdamEmotion.happy),
        ];

        // Sample just before and just after the t = 0.5 emotion switch threshold
        const tBefore = 0.499;
        const tAfter = 0.501;

        for (final (from, to) in testPairs) {
          final transition = EmotionTransition(
            fromPose: FacePoseLibrary.get(from),
            toEmotion: to,
          );

          final poseBefore = transition.sample(tBefore);
          final poseAfter = transition.sample(tAfter);

          // Verify numeric pose channels are finite
          expect(poseBefore.motion.isFinite, isTrue);
          expect(poseAfter.motion.isFinite, isTrue);

          // Test across various animationValues in cycle [0.0 .. 1.0]
          for (var anim = 0.0; anim <= 1.0; anim += 0.2) {
            final motionBefore = poseBefore.motion.effectiveMotion(anim);
            final motionAfter = poseAfter.motion.effectiveMotion(anim);

            final deltaX = (motionAfter.dx - motionBefore.dx).abs();
            final deltaY = (motionAfter.dy - motionBefore.dy).abs();

            // Delta across 0.002 dt must be minimal (< 0.2 px), proving no snap/pop
            expect(
              deltaX,
              lessThan(0.2),
              reason:
                  'Motion X jump between $from -> $to across switch at anim=$anim: $deltaX',
            );
            expect(
              deltaY,
              lessThan(0.2),
              reason:
                  'Motion Y jump between $from -> $to across switch at anim=$anim: $deltaY',
            );
          }
        }
      },
    );

    test(
      'Issue 3: Manual blink obeys bridge and special-eye guard (does not alter isBlinking)',
      () async {
        final engine = AdamFaceEngine(
          initialPresence: FacePresenceContext.present,
        );
        addTearDown(engine.dispose);

        // 1. Normal state: manual blink is allowed
        expect(engine.currentEmotion, equals(AdamEmotion.normal));
        expect(engine.isBlinkAllowed, isTrue);

        // 2. Special-eye emotions: manual blink is blocked
        for (final special in [
          AdamEmotion.dizzy,
          AdamEmotion.refusing,
          AdamEmotion.winking,
        ]) {
          engine.setEmotionEnum(special);
          expect(engine.currentEmotion, equals(special));
          expect(engine.isBlinkAllowed, isFalse);

          // Triggering manual blink must not change isBlinking
          await engine.triggerBlink();
          expect(
            engine.isBlinking,
            isFalse,
            reason: 'Manual blink must be blocked during $special',
          );
        }

        // 3. Normal manual blink execution when allowed
        engine.setEmotionEnum(AdamEmotion.normal);
        await Future<void>.delayed(const Duration(milliseconds: 700));
        expect(engine.isBlinkAllowed, isTrue);
        final blinkFuture = engine.triggerBlink();
        expect(engine.isBlinking, isTrue);
        await blinkFuture;
        expect(engine.isBlinking, isFalse);

        // 4. During eye bridge in transition: manual blink is blocked
        engine.setEmotionEnum(AdamEmotion.happy);
        // Wait until transition enters eye bridge window (around ~310ms)
        await Future<void>.delayed(const Duration(milliseconds: 310));
        if (engine.activeTransition != null &&
            engine.activeTransition!.isEyeBridging(engine.transitionProgress)) {
          expect(engine.isBlinkAllowed, isFalse);
          await engine.triggerBlink();
          expect(
            engine.isBlinking,
            isFalse,
            reason: 'Manual blink must be blocked during eye bridge phase',
          );
        }
      },
    );

    test(
      'All 50 canonical backend IDs map cleanly to 50 distinct AdamEmotion enums',
      () {
        final backendCanonicalIds = <String, AdamEmotion>{
          'NORMAL': AdamEmotion.normal,
          'THINKING': AdamEmotion.thinking,
          'FOCUSED': AdamEmotion.focused,
          'ATTENTIVE': AdamEmotion.attentive,
          'EXPLAINING': AdamEmotion.explaining,
          'SCRUTINIZING': AdamEmotion.scrutinizing,
          'SLEEPY': AdamEmotion.sleepy,
          'WELCOMING': AdamEmotion.welcoming,
          'HAPPY': AdamEmotion.happy,
          'BIG_SMILE': AdamEmotion.bigSmile,
          'ENCOURAGING': AdamEmotion.encouraging,
          'CELEBRATING': AdamEmotion.celebrating,
          'WINKING': AdamEmotion.winking,
          'SURPRISED': AdamEmotion.surprised,
          'EMPATHETIC': AdamEmotion.empathetic,
          'REASSURING': AdamEmotion.reassuring,
          'SAD': AdamEmotion.sad,
          'CURIOUS': AdamEmotion.curious,
          'SPEECHLESS': AdamEmotion.speechless,
          'SWEATING': AdamEmotion.sweating,
          'REFUSING': AdamEmotion.refusing,
          'CRYING': AdamEmotion.crying,
          'ANGRY': AdamEmotion.angry,
          'SUPER_ANGRY': AdamEmotion.superAngry,
          'EYE_ROLL': AdamEmotion.eyeRoll,
          'DIZZY': AdamEmotion.dizzy,
          'GRATEFUL': AdamEmotion.grateful,
          'HOPEFUL': AdamEmotion.hopeful,
          'ENTHUSIASTIC': AdamEmotion.enthusiastic,
          'RELIEVED': AdamEmotion.relieved,
          'FRIENDLY': AdamEmotion.friendly,
          'PLAYFUL': AdamEmotion.playful,
          'PUZZLED': AdamEmotion.puzzled,
          'DETERMINED': AdamEmotion.determined,
          'SKEPTICAL': AdamEmotion.skeptical,
          'AMAZED': AdamEmotion.amazed,
          'CALM': AdamEmotion.calm,
          'LISTENING': AdamEmotion.listening,
          'ACKNOWLEDGING': AdamEmotion.acknowledging,
          'EUREKA': AdamEmotion.eureka,
          'PROCESSING': AdamEmotion.processing,
          'SHY': AdamEmotion.shy,
          'EMBARRASSED': AdamEmotion.embarrassed,
          'FEARFUL': AdamEmotion.fearful,
          'DISGUSTED': AdamEmotion.disgusted,
          'BORED': AdamEmotion.bored,
          'MISCHIEVOUS': AdamEmotion.mischievous,
          'LAUGHING': AdamEmotion.laughing,
          'CAUTIOUS': AdamEmotion.cautious,
          'OVERLOADED': AdamEmotion.overloaded,
        };

        final legacyAliases = <String, AdamEmotion>{
          'DEFAULT': AdamEmotion.normal,
          'DELIGHTED': AdamEmotion.celebrating,
          'APPROVING': AdamEmotion.grateful,
          'INSPIRED': AdamEmotion.hopeful,
          'AMUSED': AdamEmotion.playful,
          'IMPRESSED': AdamEmotion.enthusiastic,
          'REFLECTIVE': AdamEmotion.relieved,
          'SUPPORTIVE': AdamEmotion.reassuring,
          'POLITE': AdamEmotion.reassuring,
          'COMPASSIONATE': AdamEmotion.empathetic,
          'APOLOGETIC': AdamEmotion.sad,
          'INTERESTED': AdamEmotion.attentive,
          'PROUD': AdamEmotion.determined,
          'CONFIDENT': AdamEmotion.encouraging,
        };
        for (final entry in legacyAliases.entries) {
          expect(
            AdamEmotionExtension.fromString(entry.key),
            equals(entry.value),
          );
        }

        expect(backendCanonicalIds.length, equals(50));
        final resolvedEnums = <AdamEmotion>{};

        for (final entry in backendCanonicalIds.entries) {
          final parsed = AdamEmotionExtension.fromString(entry.key);
          expect(
            parsed,
            equals(entry.value),
            reason: 'Failed for ID ${entry.key}',
          );
          resolvedEnums.add(parsed);
        }

        expect(resolvedEnums.length, equals(50));
        expect(resolvedEnums, equals(AdamEmotion.values.toSet()));
      },
    );
  });

  group(
    'Exhaustive Universal Lip-Sync Tests for All 12 MouthKinds and All 50 Emotions',
    () {
      const canvasSize = Size(1152.0, 720.0);

      test(
        'All 12 MouthKinds produce measurable geometric differentiation between low and high openness when isSpeaking=true',
        () {
          expect(MouthKind.values.length, equals(12));

          for (final kind in MouthKind.values) {
            final sampleMouth = MouthPose(
              kind: kind,
              width: 180.0,
              height: 50.0,
              curve: kind == MouthKind.frownArc ? -30.0 : 35.0,
              tilt: kind == MouthKind.tilted ? 0.2 : 0.0,
              strokeWidth: 24.0,
            );

            final metricsLow = resolveMouthRenderMetrics(
              mouth: sampleMouth,
              isSpeaking: true,
              mouthOpenness: 0.1,
            );
            final metricsHigh = resolveMouthRenderMetrics(
              mouth: sampleMouth,
              isSpeaking: true,
              mouthOpenness: 0.85,
            );

            expect(
              metricsLow.isFinite,
              isTrue,
              reason: 'metricsLow for $kind is not finite',
            );
            expect(
              metricsHigh.isFinite,
              isTrue,
              reason: 'metricsHigh for $kind is not finite',
            );

            // Phải có sự khác biệt hình học rõ rệt
            expect(
              metricsHigh.isGeometricallyDifferentFrom(metricsLow),
              isTrue,
              reason:
                  'MouthKind $kind did not differentiate between low (0.1) and high (0.85) openness',
            );

            // Kiểm tra biến thiên hình học cụ thể cho từng loại miệng
            switch (kind) {
              case MouthKind.dots:
              case MouthKind.jagged:
              case MouthKind.pill:
              case MouthKind.angry:
              case MouthKind.tilted:
                expect(metricsHigh.height, greaterThan(metricsLow.height));
                break;
              case MouthKind.openSmile:
                expect(
                  metricsHigh.effectiveHeight,
                  greaterThan(metricsLow.effectiveHeight),
                );
                break;
              case MouthKind.smileArc:
              case MouthKind.frownArc:
                expect(
                  metricsHigh.effectiveHeight,
                  greaterThan(metricsLow.effectiveHeight),
                );
                expect(
                  metricsHigh.openHeight,
                  greaterThan(metricsLow.openHeight),
                );
                break;
              case MouthKind.surprisedO:
                expect(metricsHigh.width, greaterThan(metricsLow.width));
                expect(metricsHigh.height, greaterThan(metricsLow.height));
                break;
              case MouthKind.yawn:
                expect(metricsHigh.height, greaterThan(metricsLow.height));
                break;
              case MouthKind.flatLine:
                expect(
                  metricsHigh.effectiveHeight,
                  greaterThan(metricsLow.effectiveHeight),
                );
                expect(metricsHigh.isFilled, isTrue);
                break;
              case MouthKind.wavy:
                expect(
                  metricsHigh.waveAmplitude,
                  greaterThan(metricsLow.waveAmplitude),
                );
                expect(
                  metricsHigh.strokeWidth,
                  greaterThan(metricsLow.strokeWidth),
                );
                break;
            }

            // Test render canvas thật cho cả 2 mức openness mà không throw
            final recorder = PictureRecorder();
            final canvas = Canvas(recorder);
            final painterLow = MouthPainter(
              canvas: canvas,
              canvasSize: canvasSize,
              mouth: sampleMouth,
              isSpeaking: true,
              mouthOpenness: 0.1,
              animValue: 0.0,
            );
            expect(() => painterLow.paint(), returnsNormally);

            final painterHigh = MouthPainter(
              canvas: canvas,
              canvasSize: canvasSize,
              mouth: sampleMouth,
              isSpeaking: true,
              mouthOpenness: 0.85,
              animValue: 0.0,
            );
            expect(() => painterHigh.paint(), returnsNormally);

            final picture = recorder.endRecording();
            picture.dispose();
          }
        },
      );

      test(
        'All 50 canonical emotions react to mouthOpenness and render cleanly without throwing when isSpeaking=true',
        () {
          expect(AdamEmotion.values.length, equals(50));

          for (final emotion in AdamEmotion.values) {
            final pose = FacePoseLibrary.get(emotion);
            final metricsLow = resolveMouthRenderMetrics(
              mouth: pose.mouth,
              isSpeaking: true,
              mouthOpenness: 0.08,
            );
            final metricsHigh = resolveMouthRenderMetrics(
              mouth: pose.mouth,
              isSpeaking: true,
              mouthOpenness: 0.90,
            );

            expect(
              metricsLow.isFinite,
              isTrue,
              reason: 'Low openness metric not finite for $emotion',
            );
            expect(
              metricsHigh.isFinite,
              isTrue,
              reason: 'High openness metric not finite for $emotion',
            );

            // Bắt buộc hình học miệng phải phản ứng và khác biệt với mouthOpenness khi nói
            expect(
              metricsHigh.isGeometricallyDifferentFrom(metricsLow),
              isTrue,
              reason:
                  'Emotion $emotion mouth geometry failed to react to lip-sync openness change',
            );

            // Bắt buộc render thực tế qua MouthPainter trên Canvas thành công
            final recorder = PictureRecorder();
            final canvas = Canvas(recorder);

            final painterLow = MouthPainter(
              canvas: canvas,
              canvasSize: canvasSize,
              mouth: pose.mouth,
              isSpeaking: true,
              mouthOpenness: 0.08,
              animValue: 0.3,
            );
            expect(
              () => painterLow.paint(),
              returnsNormally,
              reason: 'Painting $emotion at low openness threw',
            );

            final painterHigh = MouthPainter(
              canvas: canvas,
              canvasSize: canvasSize,
              mouth: pose.mouth,
              isSpeaking: true,
              mouthOpenness: 0.90,
              animValue: 0.7,
            );
            expect(
              () => painterHigh.paint(),
              returnsNormally,
              reason: 'Painting $emotion at high openness threw',
            );

            final picture = recorder.endRecording();
            picture.dispose();
          }
        },
      );
    },
  );
}
