import 'dart:ui';
import 'package:flutter_test/flutter_test.dart';

import 'package:apptest/adam/adam_emotion.dart';
import 'package:apptest/adam/face_pose.dart';
import 'package:apptest/adam/painters/accessory_painter.dart';

void main() {
  group('Eyebrow Gaze-Follow Tests', () {
    const canvasSize = Size(1152.0, 720.0);

    test(
      'resolveEyebrowGazeTransform: center (0, 0) yields zero offset and zero tilt',
      () {
        final transform = resolveEyebrowGazeTransform(gazeX: 0.0, gazeY: 0.0);
        expect(transform.offset, equals(Offset.zero));
        expect(transform.tilt, equals(0.0));
        expect(transform, equals(EyebrowGazeTransform.zero));
      },
    );

    test(
      'resolveEyebrowGazeTransform: left vs right alternates sign on X and tilt with equal magnitude',
      () {
        final left = resolveEyebrowGazeTransform(gazeX: -1.0, gazeY: 0.0);
        final right = resolveEyebrowGazeTransform(gazeX: 1.0, gazeY: 0.0);

        // Trái: X âm, tilt âm
        expect(left.offset.dx, lessThan(0.0));
        expect(left.tilt, lessThan(0.0));

        // Phải: X dương, tilt dương
        expect(right.offset.dx, greaterThan(0.0));
        expect(right.tilt, greaterThan(0.0));

        // Đối xứng tuyệt đối
        expect(left.offset.dx, equals(-right.offset.dx));
        expect(left.tilt, equals(-right.tilt));
        expect(left.offset.dy, equals(0.0));
        expect(right.offset.dy, equals(0.0));
      },
    );

    test(
      'resolveEyebrowGazeTransform: up vs down alternates sign on Y with equal magnitude',
      () {
        final up = resolveEyebrowGazeTransform(gazeX: 0.0, gazeY: -1.0);
        final down = resolveEyebrowGazeTransform(gazeX: 0.0, gazeY: 1.0);

        // Lên: Y âm
        expect(up.offset.dy, lessThan(0.0));

        // Xuống: Y dương
        expect(down.offset.dy, greaterThan(0.0));

        // Đối xứng tuyệt đối
        expect(up.offset.dy, equals(-down.offset.dy));
        expect(up.offset.dx, equals(0.0));
        expect(down.offset.dx, equals(0.0));
        expect(up.tilt, equals(0.0));
        expect(down.tilt, equals(0.0));
      },
    );

    test(
      'resolveEyebrowGazeTransform: extreme input is clamped tightly at configured limits',
      () {
        final extreme = resolveEyebrowGazeTransform(gazeX: 10.0, gazeY: -8.0);
        expect(extreme.offset.dx, equals(16.0));
        expect(extreme.offset.dy, equals(-12.0));
        expect(extreme.tilt, equals(0.035));

        final extremeNeg = resolveEyebrowGazeTransform(
          gazeX: -15.0,
          gazeY: 20.0,
        );
        expect(extremeNeg.offset.dx, equals(-16.0));
        expect(extremeNeg.offset.dy, equals(12.0));
        expect(extremeNeg.tilt, equals(-0.035));
      },
    );

    test('Transform adds onto underlying BrowPose without replacing it', () {
      final focusedBrow = FacePoseLibrary.get(AdamEmotion.focused).brow;
      expect(focusedBrow.leftOffsetY, equals(8.0));
      expect(focusedBrow.leftAngle, closeTo(0.16, 0.001));

      final transform = resolveEyebrowGazeTransform(gazeX: 0.5, gazeY: -0.5);
      final effectiveOffsetY = focusedBrow.leftOffsetY + transform.offset.dy;
      final effectiveAngle = focusedBrow.leftAngle + transform.tilt;

      // Transform không thay thế pose nền
      expect(effectiveOffsetY, isNot(equals(focusedBrow.leftOffsetY)));
      expect(effectiveOffsetY, isNot(equals(transform.offset.dy)));
      expect(effectiveOffsetY, equals(8.0 + (-0.5 * 12.0)));
      expect(effectiveOffsetY, equals(2.0));

      // Tilt cộng dồn lên góc nền
      expect(effectiveAngle, equals(focusedBrow.leftAngle + (0.5 * 0.035)));
    });

    test('AccessoryPainter renders correctly and exposes gazeTransform', () {
      final recorder = PictureRecorder();
      final canvas = Canvas(recorder);
      final painter = AccessoryPainter(
        canvas: canvas,
        canvasSize: canvasSize,
        brow: FacePoseLibrary.get(AdamEmotion.focused).brow,
        accessory: FacePoseLibrary.get(AdamEmotion.focused).accessory,
        animValue: 0.5,
        gazeX: 0.8,
        gazeY: -0.4,
        isTrackingFace: true,
      );

      expect(() => painter.paint(), returnsNormally);
      expect(painter.gazeTransform.offset.dx, closeTo(0.8 * 16.0, 0.001));
      expect(painter.gazeTransform.offset.dy, closeTo(-0.4 * 12.0, 0.001));
      expect(painter.gazeTransform.tilt, closeTo(0.8 * 0.035, 0.001));

      final picture = recorder.endRecording();
      picture.dispose();
    });
  });

  group('50 Distinct Emotion Visual Signatures', () {
    test('All 50 canonical emotions have valid, finite FacePoses', () {
      expect(AdamEmotion.values.length, equals(50));
      for (final emotion in AdamEmotion.values) {
        final pose = FacePoseLibrary.get(emotion);
        expect(
          pose.isFinite,
          isTrue,
          reason: 'Pose for $emotion is not finite',
        );
        expect(pose.emotion, equals(emotion));
      }
    });

    test(
      'Group NORMAL vs CALM vs FOCUSED vs SPEECHLESS vs EYE_ROLL are visually distinct',
      () {
        final calmPose = FacePoseLibrary.get(AdamEmotion.calm);
        final normPose = FacePoseLibrary.get(AdamEmotion.normal);
        final focPose = FacePoseLibrary.get(AdamEmotion.focused);
        final spcPose = FacePoseLibrary.get(AdamEmotion.speechless);
        final rollPose = FacePoseLibrary.get(AdamEmotion.eyeRoll);

        // calm vs normal: calm has almond eyes and breath accessory
        expect(calmPose.leftEye.kind, isNot(equals(normPose.leftEye.kind)));
        expect(calmPose.accessory.breathOpacity, greaterThan(0.5));

        // focused has reduced eye height, lower brow with angular tilt, and compact mouth
        expect(focPose.leftEye.height, lessThan(normPose.leftEye.height));
        expect(focPose.leftEye.openness, lessThan(1.0));
        expect(focPose.brow.leftAngle, greaterThan(0.10));
        expect(focPose.mouth.width, lessThan(normPose.mouth.width));

        // speechless has flatLine mouth geometry and wider stillness
        expect(spcPose.mouth.kind, equals(MouthKind.flatLine));
        expect(spcPose.mouth.height, lessThan(15.0));
        expect(spcPose.leftEye.width, greaterThan(normPose.leftEye.width));

        // eyeRoll has offset eyes, asymmetric brows, and tilted mouth
        expect(rollPose.leftEye.kind, equals(EyeKind.eyeRoll));
        expect(rollPose.leftEye.offsetY, lessThan(-20.0));
        expect(
          rollPose.brow.leftOffsetY,
          isNot(equals(rollPose.brow.rightOffsetY)),
        );
        expect(rollPose.mouth.kind, equals(MouthKind.tilted));
      },
    );

    test('Group HAPPY vs WELCOMING vs ENCOURAGING are visually distinct', () {
      final hapPose = FacePoseLibrary.get(AdamEmotion.happy);
      final welPose = FacePoseLibrary.get(AdamEmotion.welcoming);
      final encPose = FacePoseLibrary.get(AdamEmotion.encouraging);

      // welcoming uses open welcoming capsule eyes and openSmile mouth
      expect(welPose.leftEye.kind, equals(EyeKind.capsule));
      expect(welPose.leftEye.kind, isNot(equals(hapPose.leftEye.kind)));
      expect(welPose.mouth.kind, equals(MouthKind.openSmile));
      expect(welPose.brow.leftOffsetY, lessThan(-15.0));

      // encouraging uses determined diagonal brows and wider smile arc
      expect(encPose.leftEye.kind, equals(EyeKind.happyArc));
      expect(encPose.brow.leftAngle, lessThan(-0.10));
      expect(encPose.brow.rightAngle, greaterThan(0.10));
      expect(encPose.mouth.width, greaterThan(hapPose.mouth.width));
      expect(encPose.mouth.curve, greaterThan(hapPose.mouth.curve));
    });

    test(
      'All 50 canonical emotions produce 50 unique distinct visual signatures',
      () {
        final signatures = <String, AdamEmotion>{};
        final duplicates = <String>[];

        for (final emotion in AdamEmotion.values) {
          final pose = FacePoseLibrary.get(emotion);
          final sig = pose.visualSignature;
          if (signatures.containsKey(sig)) {
            duplicates.add(
              'Emotion $emotion duplicates signature of ${signatures[sig]}',
            );
          } else {
            signatures[sig] = emotion;
          }
        }

        expect(
          duplicates,
          isEmpty,
          reason: 'Duplicate signatures found: ${duplicates.join(", ")}',
        );
        expect(signatures.length, equals(50));
      },
    );
  });
}
