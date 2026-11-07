import 'dart:math' as math;
import 'package:flutter/material.dart';
import '../adam_emotion.dart';
import '../face_pose.dart';

/// Painter chuyên trách vẽ Vector Khuôn Miệng cho Robot ADAM.
/// Hỗ trợ cả FacePose trực tiếp và fallback emotion.
/// Khi nói (Speech Lip-sync), khẩu hình biến thiên được chồng lên hình dáng cảm xúc hiện tại,
/// bảo toàn trọn vẹn độ cong, độ rộng và góc nghiêng của cảm xúc.
class MouthPainter {
  final Canvas canvas;
  final Size canvasSize;
  final MouthPose mouth;
  final bool isSpeaking;
  final double mouthOpenness;
  final double animValue;

  MouthPainter({
    required this.canvas,
    required this.canvasSize,
    MouthPose? mouth,
    AdamEmotion? emotion,
    required this.isSpeaking,
    this.mouthOpenness = 0.0,
    required this.animValue,
  }) : mouth =
           mouth ??
           (emotion != null
               ? FacePoseLibrary.get(emotion).mouth
               : const MouthPose(kind: MouthKind.pill));

  static const double baseMouthWidth = 180.0;
  static const double baseMouthHeight = 50.0;
  static const double mouthCenterY = 520.0;

  void paint() {
    final center =
        Offset(canvasSize.width / 2, mouthCenterY) +
        Offset(mouth.offsetX, mouth.offsetY);

    final speechOpen =
        (isSpeaking ? mouthOpenness : math.max(mouthOpenness, mouth.openness))
            .clamp(0.0, 1.0);

    switch (mouth.kind) {
      case MouthKind.smileArc:
        _drawSmileArc(center, speechOpen);
        break;

      case MouthKind.openSmile:
        _drawOpenSmileMouth(center, speechOpen);
        break;

      case MouthKind.frownArc:
        _drawFrownArc(center, speechOpen);
        break;

      case MouthKind.angry:
        _drawAngryMouth(center, speechOpen);
        break;

      case MouthKind.surprisedO:
        _drawOMouth(center, speechOpen);
        break;

      case MouthKind.yawn:
        _drawYawnMouth(center, speechOpen);
        break;

      case MouthKind.flatLine:
        _drawFlatLineMouth(center, speechOpen);
        break;

      case MouthKind.wavy:
        _drawWavyMouth(center, speechOpen);
        break;

      case MouthKind.tilted:
        _drawTiltedMouth(center, speechOpen);
        break;

      case MouthKind.pill:
        _drawPillMouth(center, speechOpen);
        break;

      case MouthKind.dots:
        _drawDotsMouth(center, speechOpen);
        break;

      case MouthKind.jagged:
        _drawJaggedMouth(center, speechOpen);
        break;
    }
  }

  /// Miệng viên thuốc cyan mặc định / có thể mở khi nói
  void _drawPillMouth(Offset center, double speechOpen) {
    final h = mouth.height + speechOpen * 45.0;
    final w = mouth.width * (0.85 + 0.15 * (1.0 - speechOpen));

    final paint = Paint()
      ..color = mouth.color
      ..style = PaintingStyle.fill;

    final rect = Rect.fromCenter(center: center, width: w, height: h);
    canvas.drawRRect(
      RRect.fromRectAndRadius(rect, Radius.circular(h / 2)),
      paint,
    );
  }

  /// Đường miệng nụ cười cong vuốt (Smile Arc) - khi nói mở vòm cười
  void _drawSmileArc(Offset center, double speechOpen) {
    final floatY = math.sin(animValue * 2 * math.pi) * 4.0;
    final c = center + Offset(0, floatY);
    final w = mouth.width;
    final depth = mouth.curve;

    if (speechOpen > 0.05) {
      // Khi nói: mở vòm cười rộng giữ nguyên độ cong
      final openH = speechOpen * 40.0;
      final paint = Paint()
        ..color = mouth.color
        ..style = PaintingStyle.fill;

      final path = Path();
      path.moveTo(c.dx - w / 2, c.dy - 10);
      path.quadraticBezierTo(
        c.dx,
        c.dy + depth + openH,
        c.dx + w / 2,
        c.dy - 10,
      );
      path.quadraticBezierTo(c.dx, c.dy + depth * 0.3, c.dx - w / 2, c.dy - 10);
      path.close();
      canvas.drawPath(path, paint);
    } else {
      final strokeW = math.max(6.0, mouth.strokeWidth);
      final paint = Paint()
        ..color = mouth.color
        ..style = PaintingStyle.stroke
        ..strokeWidth = strokeW
        ..strokeCap = StrokeCap.round;

      final path = Path();
      path.moveTo(c.dx - w / 2, c.dy - 5);
      path.quadraticBezierTo(c.dx, c.dy + depth, c.dx + w / 2, c.dy - 5);
      canvas.drawPath(path, paint);
    }
  }

  /// Miệng nụ cười mở rộng hào hứng (Big Smile)
  void _drawOpenSmileMouth(Offset center, double speechOpen) {
    final paint = Paint()
      ..color = mouth.color
      ..style = PaintingStyle.fill;

    final path = Path();
    final w = mouth.width;
    final extraH = speechOpen * 30.0;

    path.moveTo(center.dx - w / 2, center.dy - 15);
    path.lineTo(center.dx + w / 2, center.dy - 15);
    path.quadraticBezierTo(
      center.dx,
      center.dy + mouth.height + extraH,
      center.dx - w / 2,
      center.dy - 15,
    );
    path.close();

    canvas.drawPath(path, paint);

    if (mouth.hasFang) {
      // Chiếc răng nanh nhỏ nhọn nghịch ngợm bên mép miệng (MISCHIEVOUS)
      final fangPaint = Paint()
        ..color = const Color(0xFF050505)
        ..style = PaintingStyle.fill;
      final fangPath = Path();
      final fx = center.dx + w * 0.22;
      final fy = center.dy - 15;
      fangPath.moveTo(fx - 10, fy);
      fangPath.lineTo(fx + 10, fy);
      fangPath.lineTo(fx, fy + 18);
      fangPath.close();
      canvas.drawPath(fangPath, fangPaint);
    }
  }

  /// Miệng mếu cong ngược (Frown Arc) - khi nói mở vòm mếu
  void _drawFrownArc(Offset center, double speechOpen) {
    final w = mouth.width;
    final depth = mouth.curve.abs();

    if (speechOpen > 0.05) {
      final openH = speechOpen * 35.0;
      final paint = Paint()
        ..color = mouth.color
        ..style = PaintingStyle.fill;

      final path = Path();
      path.moveTo(center.dx - w / 2, center.dy + 15);
      path.quadraticBezierTo(
        center.dx,
        center.dy - depth - openH,
        center.dx + w / 2,
        center.dy + 15,
      );
      path.quadraticBezierTo(
        center.dx,
        center.dy - depth * 0.2,
        center.dx - w / 2,
        center.dy + 15,
      );
      path.close();
      canvas.drawPath(path, paint);
    } else {
      final paint = Paint()
        ..color = mouth.color
        ..style = PaintingStyle.stroke
        ..strokeWidth = mouth.strokeWidth
        ..strokeCap = StrokeCap.round;

      final path = Path();
      path.moveTo(center.dx - w / 2, center.dy + 15);
      path.quadraticBezierTo(
        center.dx,
        center.dy - depth,
        center.dx + w / 2,
        center.dy + 15,
      );
      canvas.drawPath(path, paint);
    }
  }

  /// Miệng tức giận (Khung vuông đỏ) - khi nói mở khẩu hình giận dữ
  void _drawAngryMouth(Offset center, double speechOpen) {
    final paint = Paint()
      ..color = mouth.color
      ..style = PaintingStyle.fill;

    final h = mouth.height + speechOpen * 35.0;
    final rect = Rect.fromCenter(center: center, width: mouth.width, height: h);
    canvas.drawRRect(
      RRect.fromRectAndRadius(rect, Radius.circular(math.min(12.0, h / 2))),
      paint,
    );
  }

  /// Miệng chữ O ngạc nhiên (Surprised O)
  void _drawOMouth(Offset center, double speechOpen) {
    final paint = Paint()
      ..color = mouth.color
      ..style = PaintingStyle.fill;

    final w = mouth.width + speechOpen * 15.0;
    final h = mouth.height + speechOpen * 25.0;
    final rect = Rect.fromCenter(center: center, width: w, height: h);
    canvas.drawOval(rect, paint);
  }

  /// Miệng ngáp buồn ngủ (co giãn to-nhỏ nhẹ theo nhịp thở khi không nói)
  void _drawYawnMouth(Offset center, double speechOpen) {
    final dims = resolveYawnMouthDimensions(
      baseWidth: mouth.width,
      baseHeight: mouth.height,
      animValue: animValue,
      isSpeaking: isSpeaking,
      speechOpen: speechOpen,
    );

    final paint = Paint()
      ..color = mouth.color
      ..style = PaintingStyle.fill;

    final rect = Rect.fromCenter(
      center: center,
      width: dims.width,
      height: dims.height,
    );
    canvas.drawOval(rect, paint);
  }

  /// Miệng đường thẳng nín lặng (Speechless / Flat Line)
  void _drawFlatLineMouth(Offset center, double speechOpen) {
    if (speechOpen > 0.05) {
      final h = 12.0 + speechOpen * 30.0;
      final paint = Paint()
        ..color = mouth.color
        ..style = PaintingStyle.fill;
      final rect = Rect.fromCenter(
        center: center,
        width: mouth.width,
        height: h,
      );
      canvas.drawRRect(
        RRect.fromRectAndRadius(rect, Radius.circular(h / 2)),
        paint,
      );
    } else {
      final paint = Paint()
        ..color = mouth.color
        ..style = PaintingStyle.stroke
        ..strokeWidth = mouth.strokeWidth
        ..strokeCap = StrokeCap.round;

      canvas.drawLine(
        center - Offset(mouth.width / 2, 0),
        center + Offset(mouth.width / 2, 0),
        paint,
      );
    }
  }

  /// Miệng ngó ngoáy dích dắc (Refusing Wavy Line)
  void _drawWavyMouth(Offset center, double speechOpen) {
    final waveAmplitude = 18.0 + speechOpen * 22.0;
    final paint = Paint()
      ..color = mouth.color
      ..style = PaintingStyle.stroke
      ..strokeWidth = mouth.strokeWidth + speechOpen * 6.0
      ..strokeCap = StrokeCap.round;

    final path = Path();
    final w = mouth.width;
    path.moveTo(center.dx - w / 2, center.dy);
    path.quadraticBezierTo(
      center.dx - w / 4,
      center.dy - waveAmplitude,
      center.dx,
      center.dy,
    );
    path.quadraticBezierTo(
      center.dx + w / 4,
      center.dy + waveAmplitude,
      center.dx + w / 2,
      center.dy,
    );

    canvas.drawPath(path, paint);
  }

  /// Miệng nhếch méo góc nghiêng (Thinking / Curious)
  void _drawTiltedMouth(Offset center, double speechOpen) {
    canvas.save();
    canvas.translate(center.dx, center.dy);
    canvas.rotate(mouth.tilt);

    final h = mouth.height + speechOpen * 35.0;
    final paint = Paint()
      ..color = mouth.color
      ..style = PaintingStyle.fill;

    final rect = Rect.fromCenter(
      center: Offset.zero,
      width: mouth.width,
      height: h,
    );
    canvas.drawRRect(
      RRect.fromRectAndRadius(rect, Radius.circular(math.min(20.0, h / 2))),
      paint,
    );

    canvas.restore();
  }

  /// Miệng 3 chấm tròn loading (PROCESSING) - khi nói mở miệng nhép theo speechOpen
  void _drawDotsMouth(Offset center, double speechOpen) {
    if (speechOpen > 0.05) {
      _drawPillMouth(center, speechOpen);
      return;
    }

    final spacing = mouth.width / 4;
    const r = 7.0;

    for (int i = -1; i <= 1; i++) {
      final dotCenter = center + Offset(i * spacing, 0);
      final phase = (animValue * 3 + i * 0.3) % 1.0;
      final scale = 0.8 + 0.4 * math.sin(phase * 2 * math.pi).abs();

      final paint = Paint()
        ..color = mouth.color
        ..style = PaintingStyle.fill;
      canvas.drawCircle(dotCenter, r * scale, paint);
    }
  }

  /// Miệng gãy góc/răng cưa/ziczac (OVERLOADED, EMBARRASSED, FEARFUL)
  void _drawJaggedMouth(Offset center, double speechOpen) {
    final w = mouth.width;
    final baseH = mouth.height;
    final extraOpen = speechOpen * 30.0;
    final h = baseH + extraOpen;

    final strokeW = mouth.strokeWidth;
    final paint = Paint()
      ..color = mouth.color
      ..style = PaintingStyle.stroke
      ..strokeWidth = strokeW
      ..strokeCap = StrokeCap.round
      ..strokeJoin = StrokeJoin.round;

    final path = Path();
    const segs = 5;
    final dx = w / segs;
    final startX = center.dx - w / 2;

    path.moveTo(startX, center.dy);
    for (int i = 1; i <= segs; i++) {
      final x = startX + i * dx;
      final y = center.dy + ((i % 2 == 1) ? -h / 2 : h / 2);
      path.lineTo(x, y);
    }

    canvas.drawPath(path, paint);

    if (speechOpen > 0.05) {
      final pathBottom = Path();
      pathBottom.moveTo(startX, center.dy + extraOpen * 0.4);
      for (int i = 1; i <= segs; i++) {
        final x = startX + i * dx;
        final y = center.dy + extraOpen * 0.4 + ((i % 2 == 1) ? h / 2 : -h / 2);
        pathBottom.lineTo(x, y);
      }
      canvas.drawPath(pathBottom, paint);
    }
  }
}

/// Kích thước miệng ngáp (Yawn Mouth) bao gồm hiệu ứng co giãn nhịp thở
class YawnMouthDimensions {
  final double width;
  final double height;
  final double scale;

  const YawnMouthDimensions({
    required this.width,
    required this.height,
    required this.scale,
  });

  bool get isFinite => width.isFinite && height.isFinite && scale.isFinite;
}

/// Tính toán kích thước miệng ngáp có tính đến breathing nhịp thở khi ngủ và lip-sync khi nói
YawnMouthDimensions resolveYawnMouthDimensions({
  required double baseWidth,
  required double baseHeight,
  required double animValue,
  required bool isSpeaking,
  required double speechOpen,
}) {
  final safeAnim = animValue.isFinite ? animValue : 0.0;
  final safeSpeechOpen = speechOpen.isFinite ? speechOpen.clamp(0.0, 1.0) : 0.0;

  if (isSpeaking) {
    final w = baseWidth + safeSpeechOpen * 15.0;
    final h = baseHeight + safeSpeechOpen * 20.0;
    return YawnMouthDimensions(width: w, height: h, scale: 1.0);
  } else {
    final rawScale = 1.0 + 0.15 * math.sin(safeAnim * 2 * math.pi);
    final scale = rawScale.clamp(0.85, 1.15);
    final w = (baseWidth + safeSpeechOpen * 15.0) * scale;
    final h = (baseHeight + safeSpeechOpen * 20.0) * scale;
    return YawnMouthDimensions(width: w, height: h, scale: scale);
  }
}

/// Kích thước và thông số hình học được tính toán khi vẽ miệng
class MouthRenderMetrics {
  final MouthKind kind;
  final double width;
  final double height;
  final double effectiveHeight;
  final double openHeight;
  final double waveAmplitude;
  final double strokeWidth;
  final double tilt;
  final bool isFilled;

  const MouthRenderMetrics({
    required this.kind,
    required this.width,
    required this.height,
    required this.effectiveHeight,
    required this.openHeight,
    required this.waveAmplitude,
    required this.strokeWidth,
    required this.tilt,
    required this.isFilled,
  });

  bool get isFinite =>
      width.isFinite &&
      height.isFinite &&
      effectiveHeight.isFinite &&
      openHeight.isFinite &&
      waveAmplitude.isFinite &&
      strokeWidth.isFinite &&
      tilt.isFinite;

  bool isGeometricallyDifferentFrom(MouthRenderMetrics other) {
    if (kind != other.kind) return true;
    return (width - other.width).abs() > 0.01 ||
        (height - other.height).abs() > 0.01 ||
        (effectiveHeight - other.effectiveHeight).abs() > 0.01 ||
        (openHeight - other.openHeight).abs() > 0.01 ||
        (waveAmplitude - other.waveAmplitude).abs() > 0.01 ||
        (strokeWidth - other.strokeWidth).abs() > 0.01;
  }
}

/// Tính toán các thông số hình học của khuôn miệng cho mọi MouthKind và FacePose
MouthRenderMetrics resolveMouthRenderMetrics({
  required MouthPose mouth,
  required bool isSpeaking,
  required double mouthOpenness,
  double animValue = 0.0,
}) {
  final speechOpen =
      (isSpeaking ? mouthOpenness : math.max(mouthOpenness, mouth.openness))
          .clamp(0.0, 1.0);

  switch (mouth.kind) {
    case MouthKind.pill:
      final h = mouth.height + speechOpen * 45.0;
      final w = mouth.width * (0.85 + 0.15 * (1.0 - speechOpen));
      return MouthRenderMetrics(
        kind: mouth.kind,
        width: w,
        height: h,
        effectiveHeight: h,
        openHeight: speechOpen * 45.0,
        waveAmplitude: 0.0,
        strokeWidth: mouth.strokeWidth,
        tilt: mouth.tilt,
        isFilled: true,
      );

    case MouthKind.smileArc:
      final openH = speechOpen > 0.05 ? speechOpen * 40.0 : 0.0;
      return MouthRenderMetrics(
        kind: mouth.kind,
        width: mouth.width,
        height: mouth.height,
        effectiveHeight: mouth.curve.abs() + openH,
        openHeight: openH,
        waveAmplitude: 0.0,
        strokeWidth: mouth.strokeWidth,
        tilt: mouth.tilt,
        isFilled: speechOpen > 0.05,
      );

    case MouthKind.openSmile:
      final extraH = speechOpen * 30.0;
      final effH = mouth.height + extraH;
      return MouthRenderMetrics(
        kind: mouth.kind,
        width: mouth.width,
        height: effH,
        effectiveHeight: effH,
        openHeight: extraH,
        waveAmplitude: 0.0,
        strokeWidth: mouth.strokeWidth,
        tilt: mouth.tilt,
        isFilled: true,
      );

    case MouthKind.frownArc:
      final openH = speechOpen > 0.05 ? speechOpen * 35.0 : 0.0;
      return MouthRenderMetrics(
        kind: mouth.kind,
        width: mouth.width,
        height: mouth.height,
        effectiveHeight: mouth.curve.abs() + openH,
        openHeight: openH,
        waveAmplitude: 0.0,
        strokeWidth: mouth.strokeWidth,
        tilt: mouth.tilt,
        isFilled: speechOpen > 0.05,
      );

    case MouthKind.angry:
      final h = mouth.height + speechOpen * 35.0;
      return MouthRenderMetrics(
        kind: mouth.kind,
        width: mouth.width,
        height: h,
        effectiveHeight: h,
        openHeight: speechOpen * 35.0,
        waveAmplitude: 0.0,
        strokeWidth: mouth.strokeWidth,
        tilt: mouth.tilt,
        isFilled: true,
      );

    case MouthKind.surprisedO:
      final w = mouth.width + speechOpen * 15.0;
      final h = mouth.height + speechOpen * 25.0;
      return MouthRenderMetrics(
        kind: mouth.kind,
        width: w,
        height: h,
        effectiveHeight: h,
        openHeight: speechOpen * 25.0,
        waveAmplitude: 0.0,
        strokeWidth: mouth.strokeWidth,
        tilt: mouth.tilt,
        isFilled: true,
      );

    case MouthKind.yawn:
      final dims = resolveYawnMouthDimensions(
        baseWidth: mouth.width,
        baseHeight: mouth.height,
        animValue: animValue,
        isSpeaking: isSpeaking,
        speechOpen: speechOpen,
      );
      return MouthRenderMetrics(
        kind: mouth.kind,
        width: dims.width,
        height: dims.height,
        effectiveHeight: dims.height,
        openHeight: dims.height - mouth.height,
        waveAmplitude: 0.0,
        strokeWidth: mouth.strokeWidth,
        tilt: mouth.tilt,
        isFilled: true,
      );

    case MouthKind.flatLine:
      final isFilled = speechOpen > 0.05;
      final h = isFilled ? (12.0 + speechOpen * 30.0) : mouth.strokeWidth;
      return MouthRenderMetrics(
        kind: mouth.kind,
        width: mouth.width,
        height: h,
        effectiveHeight: h,
        openHeight: isFilled ? (speechOpen * 30.0) : 0.0,
        waveAmplitude: 0.0,
        strokeWidth: mouth.strokeWidth,
        tilt: mouth.tilt,
        isFilled: isFilled,
      );

    case MouthKind.wavy:
      final waveAmp = 18.0 + speechOpen * 22.0;
      final strokeW = mouth.strokeWidth + speechOpen * 6.0;
      return MouthRenderMetrics(
        kind: mouth.kind,
        width: mouth.width,
        height: mouth.height + waveAmp * 2,
        effectiveHeight: waveAmp * 2,
        openHeight: speechOpen * 22.0,
        waveAmplitude: waveAmp,
        strokeWidth: strokeW,
        tilt: mouth.tilt,
        isFilled: false,
      );

    case MouthKind.tilted:
      final h = mouth.height + speechOpen * 35.0;
      return MouthRenderMetrics(
        kind: mouth.kind,
        width: mouth.width,
        height: h,
        effectiveHeight: h,
        openHeight: speechOpen * 35.0,
        waveAmplitude: 0.0,
        strokeWidth: mouth.strokeWidth,
        tilt: mouth.tilt,
        isFilled: true,
      );

    case MouthKind.dots:
      final isSpeakingMouth = speechOpen > 0.05;
      final h = isSpeakingMouth ? (mouth.height + speechOpen * 45.0) : 16.0;
      final w = isSpeakingMouth
          ? (mouth.width * (0.85 + 0.15 * (1.0 - speechOpen)))
          : mouth.width;
      return MouthRenderMetrics(
        kind: mouth.kind,
        width: w,
        height: h,
        effectiveHeight: h,
        openHeight: isSpeakingMouth ? speechOpen * 45.0 : 0.0,
        waveAmplitude: 0.0,
        strokeWidth: mouth.strokeWidth,
        tilt: mouth.tilt,
        isFilled: isSpeakingMouth,
      );

    case MouthKind.jagged:
      final h = mouth.height + speechOpen * 30.0;
      return MouthRenderMetrics(
        kind: mouth.kind,
        width: mouth.width,
        height: h,
        effectiveHeight: h,
        openHeight: speechOpen * 30.0,
        waveAmplitude: h / 2,
        strokeWidth: mouth.strokeWidth,
        tilt: mouth.tilt,
        isFilled: false,
      );
  }
}
