import 'dart:math' as math;
import 'package:flutter/material.dart';
import '../adam_emotion.dart';
import '../face_pose.dart';

/// Painter chuyên trách vẽ Vector Đôi Mắt cho Robot ADAM.
/// Hỗ trợ cả FacePose trực tiếp và fallback emotion.
class EyePainter {
  final Canvas canvas;
  final Size canvasSize;
  final EyePose leftEye;
  final EyePose rightEye;
  final bool isBlinking;
  final double animValue; // 0.0 -> 1.0 (AnimationController)
  final double gazeX;
  final double gazeY;
  final bool isTrackingFace;

  EyePainter({
    required this.canvas,
    required this.canvasSize,
    EyePose? leftEye,
    EyePose? rightEye,
    AdamEmotion? emotion,
    required this.isBlinking,
    required this.animValue,
    this.gazeX = 0.0,
    this.gazeY = 0.0,
    this.isTrackingFace = false,
  }) : leftEye =
           leftEye ??
           (emotion != null
               ? FacePoseLibrary.get(emotion).leftEye
               : const EyePose(kind: EyeKind.capsule)),
       rightEye =
           rightEye ??
           (emotion != null
               ? FacePoseLibrary.get(emotion).rightEye
               : const EyePose(kind: EyeKind.capsule));

  static const double baseEyeWidth = 160.0;
  static const double baseEyeHeight = 220.0;
  static const double eyeSpacing = 100.0;
  static const double eyeCenterY = 320.0;

  void paint() {
    final centerX = canvasSize.width / 2;
    final gazeOffset = _gazeOffset();
    final leftCenter =
        Offset(centerX - (baseEyeWidth / 2 + eyeSpacing / 2), eyeCenterY) +
        gazeOffset +
        Offset(leftEye.offsetX, leftEye.offsetY);
    final rightCenter =
        Offset(centerX + (baseEyeWidth / 2 + eyeSpacing / 2), eyeCenterY) +
        gazeOffset +
        Offset(rightEye.offsetX, rightEye.offsetY);

    final isSpecialNoBlink =
        leftEye.kind == EyeKind.spiral ||
        leftEye.kind == EyeKind.refusingX ||
        rightEye.kind == EyeKind.spiral ||
        rightEye.kind == EyeKind.refusingX;

    if (isBlinking && !isSpecialNoBlink) {
      _drawBlinkEye(leftCenter, leftEye, true);
      _drawBlinkEye(rightCenter, rightEye, true);
      return;
    }

    _drawEye(leftCenter, leftEye, isLeft: true);
    _drawEye(rightCenter, rightEye, isLeft: false);
  }

  Offset _gazeOffset() {
    if (isTrackingFace || gazeX != 0.0 || gazeY != 0.0) {
      return Offset(
        gazeX.clamp(-1.0, 1.0).toDouble() * 36.0,
        gazeY.clamp(-1.0, 1.0).toDouble() * 25.0,
      );
    }
    return Offset.zero;
  }

  /// Tính toán chiều cao mắt khi chớp: forced blink cố định 12px, blinkLine giữ geometry pose
  static double resolveBlinkHeight(EyePose? pose, {bool forcedBlink = false}) {
    if (forcedBlink) {
      return 12.0;
    }
    return pose != null ? math.max(8.0, pose.height) : 12.0;
  }

  void _drawBlinkEye(Offset center, [EyePose? pose, bool forcedBlink = false]) {
    final color = pose?.color ?? const Color(0xFF00E5FF);
    final width = pose != null ? pose.width : baseEyeWidth;
    final height = resolveBlinkHeight(pose, forcedBlink: forcedBlink);

    final paint = Paint()
      ..color = color
      ..style = PaintingStyle.fill;

    final rect = Rect.fromCenter(center: center, width: width, height: height);
    canvas.drawRRect(
      RRect.fromRectAndRadius(rect, Radius.circular(height / 2)),
      paint,
    );
  }

  void _drawEye(Offset center, EyePose pose, {required bool isLeft}) {
    switch (pose.kind) {
      case EyeKind.happyArc:
        _drawHappyArc(center, pose);
        break;

      case EyeKind.surprisedOval:
        _drawSurprisedOval(center, pose);
        break;

      case EyeKind.sad:
        _drawSadEye(center, pose);
        break;

      case EyeKind.angry:
        _drawAngryEye(center, pose, isLeft: isLeft);
        break;

      case EyeKind.sleepy:
        _drawSleepyEye(center, pose);
        break;

      case EyeKind.curious:
        _drawCuriousEye(center, pose);
        break;

      case EyeKind.sweating:
      case EyeKind.eyeRoll:
      case EyeKind.capsule:
        _drawCapsuleEye(center, pose);
        break;

      case EyeKind.scrutinizing:
        _drawScrutinizingEye(center, pose);
        break;

      case EyeKind.spiral:
        _drawDizzySpiral(center, pose);
        break;

      case EyeKind.refusingX:
        _drawXEye(center, pose, isLeft: isLeft);
        break;

      case EyeKind.blinkLine:
        _drawBlinkEye(center, pose);
        break;

      // 6 hình thái mắt mới đã duyệt
      case EyeKind.almond:
        _drawAlmondEye(center, pose);
        break;

      case EyeKind.star:
        _drawStarEye(center, pose);
        break;

      case EyeKind.segmentedRing:
        _drawSegmentedRingEye(center, pose);
        break;

      case EyeKind.heavyLid:
        _drawHeavyLidEye(center, pose);
        break;

      case EyeKind.triangular:
        _drawTriangularEye(center, pose, isLeft: isLeft);
        break;

      case EyeKind.glitch:
        _drawGlitchEye(center, pose, isLeft: isLeft);
        break;
    }
  }

  void _drawCapsuleEye(Offset center, EyePose pose) {
    final breath = math.sin(animValue * 2 * math.pi) * 4.0;
    final w = math.max(8.0, pose.width);
    final h = math.max(10.0, (pose.height + breath) * pose.openness);

    final hasCustomPupil =
        pose.pupilOffsetX != 0.0 ||
        pose.pupilOffsetY != 0.0 ||
        pose.pupilScale != 1.0;

    if (hasCustomPupil) {
      final strokePaint = Paint()
        ..color = pose.color
        ..style = PaintingStyle.stroke
        ..strokeWidth = math.max(6.0, pose.strokeWidth * pose.openness);
      final rect = Rect.fromCenter(center: center, width: w, height: h);
      canvas.drawRRect(
        RRect.fromRectAndRadius(rect, Radius.circular(math.min(w / 2, h / 2))),
        strokePaint,
      );

      final pupilRadius = math.max(
        4.0,
        math.min(w, h) * 0.16 * pose.pupilScale * pose.openness,
      );
      final pupilCenter = center + Offset(pose.pupilOffsetX, pose.pupilOffsetY);
      final pupilPaint = Paint()
        ..color = pose.color
        ..style = PaintingStyle.fill;
      canvas.drawCircle(pupilCenter, pupilRadius, pupilPaint);
    } else {
      final paint = Paint()
        ..color = pose.color
        ..style = PaintingStyle.fill;

      final rect = Rect.fromCenter(center: center, width: w, height: h);
      canvas.drawRRect(
        RRect.fromRectAndRadius(rect, Radius.circular(math.min(w / 2, h / 2))),
        paint,
      );
    }
  }

  void _drawHappyArc(Offset center, EyePose pose) {
    final floatY = math.sin(animValue * 2 * math.pi) * 6.0;
    final c = center + Offset(0, floatY);
    final w = math.max(8.0, pose.width);
    final h = math.max(10.0, pose.height * pose.openness);
    final strokeW = math.max(
      6.0,
      pose.strokeWidth * math.min(1.0, pose.openness * 1.5),
    );

    final paint = Paint()
      ..color = pose.color
      ..style = PaintingStyle.stroke
      ..strokeWidth = strokeW
      ..strokeCap = StrokeCap.round;

    final path = Path();
    path.addArc(
      Rect.fromCenter(
        center: c + Offset(0, 20 * pose.openness),
        width: w,
        height: h,
      ),
      math.pi * 1.15,
      math.pi * 0.7,
    );

    canvas.drawPath(path, paint);
  }

  void _drawSurprisedOval(Offset center, EyePose pose) {
    final pulse = math.sin(animValue * 4 * math.pi) * 4.0;
    final w = math.max(8.0, pose.width + pulse);
    final h = math.max(10.0, (pose.height + pulse) * pose.openness);

    final hasCustomPupil =
        pose.pupilOffsetX != 0.0 ||
        pose.pupilOffsetY != 0.0 ||
        pose.pupilScale != 1.0;

    if (hasCustomPupil) {
      final strokePaint = Paint()
        ..color = pose.color
        ..style = PaintingStyle.stroke
        ..strokeWidth = math.max(6.0, pose.strokeWidth * pose.openness);
      final rect = Rect.fromCenter(center: center, width: w, height: h);
      canvas.drawOval(rect, strokePaint);

      final pupilRadius = math.max(
        4.0,
        math.min(w, h) * 0.16 * pose.pupilScale * pose.openness,
      );
      final pupilCenter = center + Offset(pose.pupilOffsetX, pose.pupilOffsetY);
      final pupilPaint = Paint()
        ..color = pose.color
        ..style = PaintingStyle.fill;
      canvas.drawCircle(pupilCenter, pupilRadius, pupilPaint);
    } else {
      final paint = Paint()
        ..color = pose.color
        ..style = PaintingStyle.fill;

      final rect = Rect.fromCenter(center: center, width: w, height: h);
      canvas.drawOval(rect, paint);
    }
  }

  void _drawSadEye(Offset center, EyePose pose) {
    canvas.save();
    canvas.translate(center.dx, center.dy);
    canvas.rotate(pose.tilt);

    final w = math.max(8.0, pose.width);
    final h = math.max(10.0, pose.height * pose.openness);

    final paint = Paint()
      ..color = pose.color
      ..style = PaintingStyle.fill;

    final rect = Rect.fromCenter(center: Offset.zero, width: w, height: h);
    canvas.drawRRect(
      RRect.fromRectAndRadius(rect, Radius.circular(math.min(55.0, h / 2))),
      paint,
    );

    canvas.restore();
  }

  void _drawAngryEye(Offset center, EyePose pose, {required bool isLeft}) {
    canvas.save();
    canvas.translate(center.dx, center.dy);

    final isSuper = pose.color == FacePoseLibrary.superAngryRed;
    final shakeX = isSuper ? math.sin(animValue * 12 * math.pi) * 6.0 : 0.0;
    final shakeY = isSuper ? math.cos(animValue * 12 * math.pi) * 6.0 : 0.0;
    canvas.translate(shakeX, shakeY);

    final w = math.max(8.0, pose.width);
    final h = math.max(10.0, pose.height * pose.openness);
    final paint = Paint()
      ..color = pose.color
      ..style = PaintingStyle.fill;

    final path = Path();
    final yDrop = 50.0 * (h / 176.0);
    if (isLeft) {
      path.moveTo(-w / 2, -h / 2 + yDrop);
      path.lineTo(w / 2, -h / 2);
      path.lineTo(w / 2 - 20, h / 2);
      path.lineTo(-w / 2 + 10, h / 2 - 20 * (h / 176.0));
    } else {
      path.moveTo(-w / 2, -h / 2);
      path.lineTo(w / 2, -h / 2 + yDrop);
      path.lineTo(w / 2 - 10, h / 2 - 20 * (h / 176.0));
      path.lineTo(-w / 2 + 20, h / 2);
    }
    path.close();

    canvas.drawPath(path, paint);
    canvas.restore();
  }

  void _drawSleepyEye(Offset center, EyePose pose) {
    if (pose.openness <= 0.01) {
      _drawBlinkEye(center, pose);
      return;
    }
    final lidDrop = 0.3 + 0.5 * (0.5 + 0.5 * math.sin(animValue * 2 * math.pi));
    final w = math.max(8.0, pose.width);
    final h = math.max(
      10.0,
      pose.height * (1.0 - lidDrop * 0.5) * pose.openness,
    );

    final paint = Paint()
      ..color = pose.color
      ..style = PaintingStyle.fill;

    final rect = Rect.fromCenter(
      center: center + Offset(0, (pose.height - h) / 2),
      width: w,
      height: h,
    );
    canvas.drawRRect(
      RRect.fromRectAndRadius(rect, Radius.circular(math.min(10.0, h / 2))),
      paint,
    );
  }

  void _drawCuriousEye(Offset center, EyePose pose) {
    canvas.save();
    canvas.translate(center.dx, center.dy);
    canvas.rotate(pose.tilt);

    final w = math.max(8.0, pose.width);
    final h = math.max(10.0, pose.height * pose.openness);

    final paint = Paint()
      ..color = pose.color
      ..style = PaintingStyle.fill;

    final rect = Rect.fromCenter(center: Offset.zero, width: w, height: h);
    canvas.drawRRect(
      RRect.fromRectAndRadius(rect, Radius.circular(math.min(w / 2, h / 2))),
      paint,
    );

    canvas.restore();
  }

  void _drawScrutinizingEye(Offset center, EyePose pose) {
    final scanX = math.sin(animValue * 2 * math.pi) * 35.0;
    final w = math.max(8.0, pose.width);
    final h = math.max(10.0, pose.height * pose.openness);

    final paintBg = Paint()
      ..color = const Color(0xFF003344)
      ..style = PaintingStyle.fill;
    final rectBg = Rect.fromCenter(center: center, width: w, height: h);
    canvas.drawRRect(
      RRect.fromRectAndRadius(rectBg, Radius.circular(math.min(24.0, h / 2))),
      paintBg,
    );

    final paintPupil = Paint()
      ..color = pose.color
      ..style = PaintingStyle.fill;
    final rectPupil = Rect.fromCenter(
      center: center + Offset(pose.pupilOffsetX + scanX, 0),
      width: math.min(75.0, w * 0.5),
      height: math.max(8.0, (h - 4.0).clamp(6.0, 44.0)),
    );
    canvas.drawRRect(
      RRect.fromRectAndRadius(
        rectPupil,
        Radius.circular(math.min(22.0, rectPupil.height / 2)),
      ),
      paintPupil,
    );
  }

  void _drawDizzySpiral(Offset center, EyePose pose) {
    canvas.save();
    canvas.translate(center.dx, center.dy);

    final rotationAngle = animValue * 4 * math.pi + pose.extra;
    canvas.rotate(rotationAngle);

    final maxRadius = (pose.width / 2) * pose.openness;
    if (maxRadius > 5.0) {
      final strokeW = math.max(4.0, pose.strokeWidth * pose.openness);
      final paint = Paint()
        ..color = pose.color
        ..style = PaintingStyle.stroke
        ..strokeWidth = strokeW
        ..strokeCap = StrokeCap.round;

      final path = Path();
      const turns = 2.5;
      const points = 120;

      for (int i = 0; i <= points; i++) {
        final t = i / points;
        final angle = t * turns * 2 * math.pi;
        final r = t * maxRadius;
        final x = r * math.cos(angle);
        final y = r * math.sin(angle);

        if (i == 0) {
          path.moveTo(x, y);
        } else {
          path.lineTo(x, y);
        }
      }

      canvas.drawPath(path, paint);
    }
    canvas.restore();
  }

  void _drawXEye(Offset center, EyePose pose, {required bool isLeft}) {
    canvas.save();
    canvas.translate(center.dx, center.dy);

    final size = (pose.width / 2) * pose.openness;
    if (size > 3.0) {
      final strokeW = math.max(4.0, pose.strokeWidth * pose.openness);
      final paint = Paint()
        ..color = pose.color
        ..style = PaintingStyle.stroke
        ..strokeWidth = strokeW
        ..strokeCap = StrokeCap.round;

      final path = Path();
      if (isLeft) {
        path.moveTo(size, -size);
        path.lineTo(-size * 0.4, 0);
        path.lineTo(size, size);
      } else {
        path.moveTo(-size, -size);
        path.lineTo(size * 0.4, 0);
        path.lineTo(-size, size);
      }

      canvas.drawPath(path, paint);
    }
    canvas.restore();
  }

  // --- 6 HÌNH THÁI MẮT MỚI ĐÃ DUYỆT (v2) ---

  /// Mắt hình hạt hạnh nhân (CALM)
  void _drawAlmondEye(Offset center, EyePose pose) {
    canvas.save();
    canvas.translate(center.dx, center.dy);
    canvas.rotate(pose.tilt);

    final breath = math.sin(animValue * 2 * math.pi) * 3.0;
    final halfW = math.max(8.0, pose.width / 2);
    final halfH = math.max(6.0, ((pose.height + breath) / 2) * pose.openness);

    final paint = Paint()
      ..color = pose.color
      ..style = PaintingStyle.stroke
      ..strokeWidth = math.max(6.0, pose.strokeWidth * pose.openness)
      ..strokeCap = StrokeCap.round
      ..strokeJoin = StrokeJoin.round;

    final path = Path();
    path.moveTo(-halfW, 0);
    path.quadraticBezierTo(0, -halfH, halfW, 0);
    path.quadraticBezierTo(0, halfH, -halfW, 0);
    path.close();

    canvas.drawPath(path, paint);
    canvas.restore();
  }

  /// Mắt ngôi sao 5 cánh (EUREKA)
  void _drawStarEye(Offset center, EyePose pose) {
    canvas.save();
    canvas.translate(center.dx, center.dy);

    final pulse = math.sin(animValue * 3 * math.pi) * 4.0;
    final rOuter = math.max(8.0, (pose.width / 2 + pulse) * pose.openness);
    final rInner = rOuter * 0.42;

    final paint = Paint()
      ..color = pose.color
      ..style = PaintingStyle.fill;

    final path = Path();
    const points = 5;
    final angleStep = math.pi / points;
    var angle = -math.pi / 2;

    for (int i = 0; i < points * 2; i++) {
      final r = (i % 2 == 0) ? rOuter : rInner;
      final x = math.cos(angle) * r;
      final y = math.sin(angle) * r;
      if (i == 0) {
        path.moveTo(x, y);
      } else {
        path.lineTo(x, y);
      }
      angle += angleStep;
    }
    path.close();

    canvas.drawPath(path, paint);
    canvas.restore();
  }

  /// Vòng tròn ngắt đoạn xoay tròn spinner (PROCESSING)
  void _drawSegmentedRingEye(Offset center, EyePose pose) {
    canvas.save();
    canvas.translate(center.dx, center.dy);

    final rot = animValue * 2 * math.pi;
    canvas.rotate(rot);

    final r = math.max(10.0, (pose.width / 2) * pose.openness);
    final strokeW = math.max(4.0, pose.strokeWidth * pose.openness);

    final paint = Paint()
      ..color = pose.color
      ..style = PaintingStyle.stroke
      ..strokeWidth = strokeW
      ..strokeCap = StrokeCap.round;

    final rect = Rect.fromCircle(center: Offset.zero, radius: r);
    const arcLen = (75 / 180) * math.pi;
    const gapLen = (45 / 180) * math.pi;
    for (int i = 0; i < 3; i++) {
      final startAngle = i * (arcLen + gapLen);
      final path = Path();
      path.addArc(rect, startAngle, arcLen);
      canvas.drawPath(path, paint);
    }

    final centerPaint = Paint()
      ..color = pose.color
      ..style = PaintingStyle.fill;
    canvas.drawCircle(Offset.zero, 8.0 * pose.openness, centerPaint);

    canvas.restore();
  }

  /// Mắt mí sụp ngang, đồng tử rủ thấp (BORED)
  void _drawHeavyLidEye(Offset center, EyePose pose) {
    canvas.save();
    canvas.translate(center.dx, center.dy);

    final halfW = math.max(8.0, pose.width / 2);
    final halfH = math.max(10.0, (pose.height / 2) * pose.openness);

    final strokeW = math.max(6.0, pose.strokeWidth * pose.openness);
    final paintStroke = Paint()
      ..color = pose.color
      ..style = PaintingStyle.stroke
      ..strokeWidth = strokeW
      ..strokeCap = StrokeCap.round;

    final path = Path();
    path.addArc(
      Rect.fromCenter(center: Offset.zero, width: halfW * 2, height: halfH * 2),
      0,
      math.pi,
    );
    canvas.drawPath(path, paintStroke);

    canvas.drawLine(
      Offset(-halfW - 5.0, 0),
      Offset(halfW + 5.0, 0),
      paintStroke,
    );

    final pupilPaint = Paint()
      ..color = pose.color
      ..style = PaintingStyle.fill;
    final pupilY = pose.pupilOffsetY.clamp(4.0, halfH - 12.0);
    canvas.drawCircle(Offset(0, pupilY), 10.0 * pose.openness, pupilPaint);

    canvas.restore();
  }

  /// Mắt hình tam giác xếch (MISCHIEVOUS)
  void _drawTriangularEye(Offset center, EyePose pose, {required bool isLeft}) {
    canvas.save();
    canvas.translate(center.dx, center.dy);

    final halfW = math.max(8.0, pose.width / 2);
    final halfH = math.max(8.0, (pose.height / 2) * pose.openness);

    final paint = Paint()
      ..color = pose.color
      ..style = PaintingStyle.fill;

    final path = Path();
    if (isLeft) {
      path.moveTo(-halfW, -halfH * 0.4);
      path.lineTo(halfW, -halfH);
      path.lineTo(halfW * 0.2, halfH);
    } else {
      path.moveTo(halfW, -halfH * 0.4);
      path.lineTo(-halfW, -halfH);
      path.lineTo(-halfW * 0.2, halfH);
    }
    path.close();

    canvas.drawPath(path, paint);
    canvas.restore();
  }

  /// Mắt giật glitch bậc thang số (OVERLOADED)
  void _drawGlitchEye(Offset center, EyePose pose, {required bool isLeft}) {
    canvas.save();
    canvas.translate(center.dx, center.dy);

    final jitterX = ((math.sin(animValue * 18 * math.pi) * 3.0))
        .roundToDouble();
    final jitterY = ((math.cos(animValue * 15 * math.pi) * 2.0))
        .roundToDouble();
    canvas.translate(jitterX, jitterY);

    final halfW = math.max(8.0, pose.width / 2);
    final halfH = math.max(8.0, (pose.height / 2) * pose.openness);

    final strokeW = math.max(4.0, pose.strokeWidth * pose.openness);
    final paint = Paint()
      ..color = pose.color
      ..style = PaintingStyle.stroke
      ..strokeWidth = strokeW
      ..strokeCap = StrokeCap.square
      ..strokeJoin = StrokeJoin.miter;

    final path = Path();
    final stepW = (halfW * 2) / 3;
    final stepH = (halfH * 2) / 3;

    if (isLeft) {
      path.moveTo(-halfW, -halfH);
      path.lineTo(-halfW + stepW, -halfH);
      path.lineTo(-halfW + stepW, -halfH + stepH);
      path.lineTo(-halfW + stepW * 2, -halfH + stepH);
      path.lineTo(-halfW + stepW * 2, halfH);
      path.lineTo(halfW, halfH);
    } else {
      path.moveTo(halfW, -halfH);
      path.lineTo(halfW - stepW, -halfH);
      path.lineTo(halfW - stepW, -halfH + stepH);
      path.lineTo(halfW - stepW * 2, -halfH + stepH);
      path.lineTo(halfW - stepW * 2, halfH);
      path.lineTo(-halfW, halfH);
    }

    canvas.drawPath(path, paint);
    canvas.restore();
  }
}
