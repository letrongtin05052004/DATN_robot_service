import 'dart:math' as math;
import 'package:flutter/material.dart';
import '../adam_emotion.dart';
import '../face_pose.dart';

/// Transform (offset và tilt) cho lông mày dựa theo gaze coordinates.
class EyebrowGazeTransform {
  final Offset offset;
  final double tilt;

  const EyebrowGazeTransform({required this.offset, required this.tilt});

  static const EyebrowGazeTransform zero = EyebrowGazeTransform(
    offset: Offset.zero,
    tilt: 0.0,
  );

  @override
  bool operator ==(Object other) =>
      identical(this, other) ||
      other is EyebrowGazeTransform &&
          runtimeType == other.runtimeType &&
          offset == other.offset &&
          tilt == other.tilt;

  @override
  int get hashCode => Object.hash(offset, tilt);

  @override
  String toString() => 'EyebrowGazeTransform(offset: $offset, tilt: $tilt)';
}

/// Tính toán transform (offset và tilt) cho lông mày dựa theo gaze coordinates.
/// Hàm pure, bounded, clamp chặt trong biên độ an toàn, dùng để cộng hưởng lên pose nền.
EyebrowGazeTransform resolveEyebrowGazeTransform({
  required double gazeX,
  required double gazeY,
  bool isTrackingFace = false,
  double maxOffsetX = 16.0,
  double maxOffsetY = 12.0,
  double maxTilt = 0.035,
}) {
  if (!isTrackingFace && gazeX == 0.0 && gazeY == 0.0) {
    return EyebrowGazeTransform.zero;
  }
  final clampedX = gazeX.clamp(-1.0, 1.0).toDouble();
  final clampedY = gazeY.clamp(-1.0, 1.0).toDouble();
  return EyebrowGazeTransform(
    offset: Offset(clampedX * maxOffsetX, clampedY * maxOffsetY),
    tilt: clampedX * maxTilt,
  );
}

/// Painter chuyên trách vẽ Vector các Họa Tiết Phụ & Lông Mày cho Robot ADAM.
/// Hỗ trợ cả FacePose trực tiếp và fallback emotion.
class AccessoryPainter {
  final Canvas canvas;
  final Size canvasSize;
  final BrowPose brow;
  final AccessoryPose accessory;
  final double animValue;
  final double gazeX;
  final double gazeY;
  final bool isTrackingFace;

  static const Color accentColor = Color(0xFFFFAD19);

  AccessoryPainter({
    required this.canvas,
    required this.canvasSize,
    BrowPose? brow,
    AccessoryPose? accessory,
    AdamEmotion? emotion,
    required this.animValue,
    this.gazeX = 0.0,
    this.gazeY = 0.0,
    this.isTrackingFace = false,
  }) : brow =
           brow ??
           (emotion != null
               ? FacePoseLibrary.get(emotion).brow
               : const BrowPose()),
       accessory =
           accessory ??
           (emotion != null
               ? FacePoseLibrary.get(emotion).accessory
               : const AccessoryPose());

  void paint() {
    final centerX = canvasSize.width / 2;

    _drawEyebrows(centerX);

    if (accessory.sweatOpacity > 0.01) {
      _drawSweatDrop(centerX, accessory.sweatOpacity, accessory.sweatProgress);
    }

    if (accessory.questionOpacity > 0.01) {
      _drawQuestionMark(
        centerX,
        accessory.questionOpacity,
        accessory.questionScale,
      );
    }

    if (accessory.angerSteamOpacity > 0.01) {
      _drawAngerSteam(centerX, accessory.angerSteamOpacity);
    }

    if (accessory.tearOpacity > 0.01) {
      _drawTeardrop(centerX, accessory.tearOpacity, accessory.tearProgress);
    }

    if (accessory.sleepZzzOpacity > 0.01) {
      _drawSleepZzz(centerX, accessory.sleepZzzOpacity);
    }

    // --- CÁC PHỤ KIỆN VECTOR MỚI CHO 14 EMOTION V2 ---
    if (accessory.breathOpacity > 0.01) {
      _drawBreathWave(centerX, accessory.breathOpacity);
    }

    if (accessory.soundWaveOpacity > 0.01) {
      _drawSoundWaves(centerX, accessory.soundWaveOpacity);
    }

    if (accessory.checkMarkOpacity > 0.01) {
      _drawCheckMark(centerX, accessory.checkMarkOpacity);
    }

    if (accessory.lightBulbOpacity > 0.01) {
      _drawLightBulb(centerX, accessory.lightBulbOpacity);
    }

    if (accessory.blushOpacity > 0.01) {
      _drawBlush(centerX, accessory.blushOpacity);
    }

    if (accessory.noseWrinkleOpacity > 0.01) {
      _drawNoseWrinkle(centerX, accessory.noseWrinkleOpacity);
    }

    if (accessory.laughterRaysOpacity > 0.01) {
      _drawLaughterRays(centerX, accessory.laughterRaysOpacity);
    }

    if (accessory.glitchBlocksOpacity > 0.01) {
      _drawGlitchBlocks(centerX, accessory.glitchBlocksOpacity);
    }
  }

  EyebrowGazeTransform get gazeTransform => resolveEyebrowGazeTransform(
    gazeX: gazeX,
    gazeY: gazeY,
    isTrackingFace: isTrackingFace,
  );

  /// Vẽ lông mày theo BrowPose tham số hóa liên tục và cộng hưởng gaze offset/tilt
  void _drawEyebrows(double centerX) {
    const eyeCenterY = 320.0;
    const eyeSpacing = 100.0;
    const eyeWidth = 160.0;
    final leftX = centerX - (eyeWidth / 2 + eyeSpacing / 2);
    final rightX = centerX + (eyeWidth / 2 + eyeSpacing / 2);

    final transform = gazeTransform;

    final paint = Paint()
      ..color = brow.color
      ..style = PaintingStyle.stroke
      ..strokeWidth = brow.strokeWidth
      ..strokeCap = StrokeCap.round;

    // Lông mày trái: cộng offset và tilt theo gaze lên pose nền (không thay thế pose)
    _drawSingleBrow(
      centerX: leftX + transform.offset.dx,
      baseY: eyeCenterY - 132.0 + brow.leftOffsetY + transform.offset.dy,
      angle: brow.leftAngle + transform.tilt,
      curve: brow.leftCurve,
      width: brow.width,
      paint: paint,
    );

    // Lông mày phải: cộng offset và tilt theo gaze lên pose nền (không thay thế pose)
    _drawSingleBrow(
      centerX: rightX + transform.offset.dx,
      baseY: eyeCenterY - 132.0 + brow.rightOffsetY + transform.offset.dy,
      angle: brow.rightAngle + transform.tilt,
      curve: brow.rightCurve,
      width: brow.width,
      paint: paint,
    );
  }

  void _drawSingleBrow({
    required double centerX,
    required double baseY,
    required double angle,
    required double curve,
    required double width,
    required Paint paint,
  }) {
    canvas.save();
    canvas.translate(centerX, baseY);
    if (angle != 0.0) {
      canvas.rotate(angle);
    }

    final halfW = width / 2;
    if (curve.abs() > 1.0) {
      // Lông mày cong dạng cung bezier
      final path = Path();
      path.moveTo(-halfW, 0);
      path.quadraticBezierTo(0, -curve, halfW, 0);
      canvas.drawPath(path, paint);
    } else {
      // Lông mày thẳng
      canvas.drawLine(Offset(-halfW, 0), Offset(halfW, 0), paint);
    }

    canvas.restore();
  }

  /// Giọt mồ hôi trượt xuống bên thái dương (Cyan)
  void _drawSweatDrop(double centerX, double opacity, double progressOffset) {
    final dropProgress = ((animValue * 1.5) + progressOffset) % 1.0;
    final dropY = 160.0 + dropProgress * 220.0;
    final dropX = centerX + 340.0;
    final alpha = ((1.0 - dropProgress).clamp(0.2, 1.0) * opacity).clamp(
      0.0,
      1.0,
    );

    final paint = Paint()
      ..color = const Color(0xFF00E5FF).withValues(alpha: alpha)
      ..style = PaintingStyle.fill;

    final path = Path();
    path.moveTo(dropX, dropY);
    path.cubicTo(dropX - 25, dropY + 45, dropX + 25, dropY + 45, dropX, dropY);
    path.addOval(
      Rect.fromCircle(center: Offset(dropX, dropY + 30), radius: 22.0),
    );

    canvas.drawPath(path, paint);
  }

  /// Dấu hỏi chấm nhấp nhô góc trên bên phải (Cyan)
  void _drawQuestionMark(double centerX, double opacity, double scale) {
    final floatY = math.sin(animValue * 2 * math.pi) * 12.0;
    final qX = centerX + 320.0;
    final qY = 150.0 + floatY;

    canvas.save();
    canvas.translate(qX, qY);
    if (scale != 1.0) {
      canvas.scale(scale);
    }

    final paint = Paint()
      ..color = const Color(0xFF00E5FF).withValues(alpha: opacity)
      ..style = PaintingStyle.stroke
      ..strokeWidth = 20.0
      ..strokeCap = StrokeCap.round;

    final path = Path();
    path.moveTo(-35, -35);
    path.cubicTo(-35, -75, 35, -75, 35, -35);
    path.cubicTo(35, -10, 0, 10, 0, 45);

    canvas.drawPath(path, paint);

    // Chấm của dấu hỏi
    final dotPaint = Paint()
      ..color = const Color(0xFF00E5FF).withValues(alpha: opacity)
      ..style = PaintingStyle.fill;
    canvas.drawCircle(const Offset(0, 80), 12.0, dotPaint);

    canvas.restore();
  }

  /// Hào quang khói đỏ cuồng nộ (GIF ADAM SIEU TUC GIAN)
  void _drawAngerSteam(double centerX, double opacity) {
    final pulse = 0.5 + 0.5 * math.sin(animValue * 6 * math.pi);
    final paint = Paint()
      ..color = const Color(
        0xFFFF0033,
      ).withValues(alpha: (0.35 * pulse * opacity).clamp(0.0, 1.0))
      ..style = PaintingStyle.stroke
      ..strokeWidth = 14.0
      ..strokeCap = StrokeCap.round;

    final path = Path();
    const topY = 140.0;
    path.moveTo(centerX - 240, topY);
    path.lineTo(centerX - 280, topY - 50);

    path.moveTo(centerX + 240, topY);
    path.lineTo(centerX + 280, topY - 50);

    canvas.drawPath(path, paint);
  }

  /// Giọt nước mắt chảy xuống (Cyan)
  void _drawTeardrop(double centerX, double opacity, double progressOffset) {
    final tearY = 380.0 + ((animValue + progressOffset) % 1.0) * 140.0;
    final tearX = centerX - 240.0;

    final paint = Paint()
      ..color = const Color(
        0xFF00E5FF,
      ).withValues(alpha: (0.75 * opacity).clamp(0.0, 1.0))
      ..style = PaintingStyle.fill;

    canvas.drawCircle(Offset(tearX, tearY), 14.0, paint);
  }

  /// Hiệu ứng Zzz tuần tự với 3 hạt particle bay chéo ra ngoài viền màn hình (Cyan)
  void _drawSleepZzz(double centerX, double opacity) {
    if (opacity <= 0.01) return;

    final particles = computeSleepZParticles(
      canvasSize: canvasSize,
      animValue: animValue,
      baseOpacity: opacity,
    );

    final paint = Paint()
      ..style = PaintingStyle.stroke
      ..strokeCap = StrokeCap.round
      ..strokeJoin = StrokeJoin.round;

    for (final p in particles) {
      if (p.opacity <= 0.005) continue;
      paint.color = const Color(0xFF00E5FF).withValues(alpha: p.opacity);
      paint.strokeWidth = p.strokeWidth;

      final path = Path();
      path.moveTo(p.position.dx, p.position.dy);
      path.lineTo(p.position.dx + p.size, p.position.dy);
      path.lineTo(p.position.dx, p.position.dy + p.size * 1.15);
      path.lineTo(p.position.dx + p.size, p.position.dy + p.size * 1.15);
      canvas.drawPath(path, paint);
    }
  }

  // --- CÁC PHỤ KIỆN VECTOR MỚI (14 EMOTION CATALOG V2) ---

  /// Làn sóng thở nhẹ phía trên trán (CALM)
  void _drawBreathWave(double centerX, double opacity) {
    final waveOffset = math.sin(animValue * 2 * math.pi) * 6.0;
    final paint = Paint()
      ..color = accentColor.withValues(alpha: (0.85 * opacity).clamp(0.0, 1.0))
      ..style = PaintingStyle.stroke
      ..strokeWidth = 5.0
      ..strokeCap = StrokeCap.round;

    final y1 = 120.0 + waveOffset;
    final path1 = Path();
    path1.moveTo(centerX - 55.0, y1);
    path1.quadraticBezierTo(centerX, y1 - 15.0, centerX + 55.0, y1);
    canvas.drawPath(path1, paint);

    final y2 = 142.0 + waveOffset * 0.7;
    final path2 = Path();
    path2.moveTo(centerX - 40.0, y2);
    path2.quadraticBezierTo(centerX, y2 - 12.0, centerX + 40.0, y2);
    canvas.drawPath(path2, paint);
  }

  /// Hai vòng cung sóng âm phát ra bên phải tai (LISTENING)
  void _drawSoundWaves(double centerX, double opacity) {
    final pulse = 0.7 + 0.3 * math.sin(animValue * 4 * math.pi);
    final paint = Paint()
      ..color = accentColor.withValues(alpha: (pulse * opacity).clamp(0.0, 1.0))
      ..style = PaintingStyle.stroke
      ..strokeWidth = 7.0
      ..strokeCap = StrokeCap.round;

    final waveCenter = Offset(centerX + 320.0, 320.0);

    // Cung trong
    final rect1 = Rect.fromCircle(center: waveCenter, radius: 35.0);
    final path1 = Path();
    path1.addArc(rect1, -math.pi * 0.35, math.pi * 0.7);
    canvas.drawPath(path1, paint);

    // Cung ngoài
    final rect2 = Rect.fromCircle(center: waveCenter, radius: 65.0);
    final path2 = Path();
    path2.addArc(rect2, -math.pi * 0.35, math.pi * 0.7);
    canvas.drawPath(path2, paint);
  }

  /// Dấu kiểm check mark ở góc trên bên phải trán (ACKNOWLEDGING)
  void _drawCheckMark(double centerX, double opacity) {
    final floatY = math.sin(animValue * 2 * math.pi) * 4.0;
    final checkX = centerX + 300.0;
    final checkY = 160.0 + floatY;

    final paint = Paint()
      ..color = accentColor.withValues(alpha: opacity.clamp(0.0, 1.0))
      ..style = PaintingStyle.stroke
      ..strokeWidth = 8.0
      ..strokeCap = StrokeCap.round
      ..strokeJoin = StrokeJoin.round;

    final path = Path();
    path.moveTo(checkX - 22.0, checkY);
    path.lineTo(checkX - 6.0, checkY + 16.0);
    path.lineTo(checkX + 26.0, checkY - 18.0);
    canvas.drawPath(path, paint);
  }

  /// Bóng đèn ý tưởng sáng lên giữa trán (EUREKA)
  void _drawLightBulb(double centerX, double opacity) {
    final floatY = math.sin(animValue * 3 * math.pi) * 5.0;
    final bulbX = centerX;
    final bulbY = 115.0 + floatY;

    final paint = Paint()
      ..color = accentColor.withValues(alpha: opacity.clamp(0.0, 1.0))
      ..style = PaintingStyle.stroke
      ..strokeWidth = 6.0
      ..strokeCap = StrokeCap.round
      ..strokeJoin = StrokeJoin.round;

    final path = Path();
    // Bầu bóng đèn tròn trên
    path.moveTo(bulbX - 22.0, bulbY + 10.0);
    path.cubicTo(
      bulbX - 35.0,
      bulbY - 25.0,
      bulbX + 35.0,
      bulbY - 25.0,
      bulbX + 22.0,
      bulbY + 10.0,
    );
    // Cổ bóng đèn
    path.lineTo(bulbX + 14.0, bulbY + 28.0);
    path.lineTo(bulbX - 14.0, bulbY + 28.0);
    path.close();
    canvas.drawPath(path, paint);

    // Đui đèn ngang
    canvas.drawLine(
      Offset(bulbX - 10.0, bulbY + 36.0),
      Offset(bulbX + 10.0, bulbY + 36.0),
      paint,
    );

    // Tia sáng phát ra xung quanh bóng đèn
    final rayPaint = Paint()
      ..color = accentColor.withValues(alpha: (0.75 * opacity).clamp(0.0, 1.0))
      ..style = PaintingStyle.stroke
      ..strokeWidth = 5.0
      ..strokeCap = StrokeCap.round;

    canvas.drawLine(
      Offset(bulbX, bulbY - 32.0),
      Offset(bulbX, bulbY - 44.0),
      rayPaint,
    );
    canvas.drawLine(
      Offset(bulbX - 32.0, bulbY - 22.0),
      Offset(bulbX - 42.0, bulbY - 30.0),
      rayPaint,
    );
    canvas.drawLine(
      Offset(bulbX + 32.0, bulbY - 22.0),
      Offset(bulbX + 42.0, bulbY - 30.0),
      rayPaint,
    );
  }

  /// Vạch gạch chéo má hồng ở hai bên gò má (SHY, EMBARRASSED)
  void _drawBlush(double centerX, double opacity) {
    final paint = Paint()
      ..color = accentColor.withValues(alpha: (0.85 * opacity).clamp(0.0, 1.0))
      ..style = PaintingStyle.stroke
      ..strokeWidth = 5.0
      ..strokeCap = StrokeCap.round;

    final leftX = centerX - 260.0;
    final rightX = centerX + 260.0;
    const blushY = 430.0;

    // Má trái: 3 vạch chéo
    for (int i = 0; i < 3; i++) {
      final ox = (i - 1) * 16.0;
      final oy = (i - 1) * 6.0;
      canvas.drawLine(
        Offset(leftX + ox - 14.0, blushY + oy + 10.0),
        Offset(leftX + ox + 14.0, blushY + oy - 10.0),
        paint,
      );
    }

    // Má phải: 3 vạch chéo
    for (int i = 0; i < 3; i++) {
      final ox = (i - 1) * 16.0;
      final oy = (i - 1) * 6.0;
      canvas.drawLine(
        Offset(rightX + ox - 14.0, blushY + oy - 10.0),
        Offset(rightX + ox + 14.0, blushY + oy + 10.0),
        paint,
      );
    }
  }

  /// Nếp nhăn sống mũi gợn sóng giữa hai mắt (DISGUSTED)
  void _drawNoseWrinkle(double centerX, double opacity) {
    final paint = Paint()
      ..color = accentColor.withValues(alpha: opacity.clamp(0.0, 1.0))
      ..style = PaintingStyle.stroke
      ..strokeWidth = 5.0
      ..strokeCap = StrokeCap.round;

    const wrinkleY = 345.0;

    final path1 = Path();
    path1.moveTo(centerX - 18.0, wrinkleY);
    path1.quadraticBezierTo(centerX, wrinkleY - 8.0, centerX + 18.0, wrinkleY);
    canvas.drawPath(path1, paint);

    final path2 = Path();
    path2.moveTo(centerX - 14.0, wrinkleY + 14.0);
    path2.quadraticBezierTo(
      centerX,
      wrinkleY + 7.0,
      centerX + 14.0,
      wrinkleY + 14.0,
    );
    canvas.drawPath(path2, paint);
  }

  /// Các tia cười phát ra từ hai bên khóe má (LAUGHING)
  void _drawLaughterRays(double centerX, double opacity) {
    final bounce = math.sin(animValue * 6 * math.pi) * 3.0;
    final paint = Paint()
      ..color = accentColor.withValues(alpha: (0.9 * opacity).clamp(0.0, 1.0))
      ..style = PaintingStyle.stroke
      ..strokeWidth = 6.0
      ..strokeCap = StrokeCap.round;

    final leftX = centerX - 320.0;
    final rightX = centerX + 320.0;
    final rayY = 360.0 + bounce;

    // Tia trái
    canvas.drawLine(
      Offset(leftX, rayY - 14.0),
      Offset(leftX - 22.0, rayY - 24.0),
      paint,
    );
    canvas.drawLine(
      Offset(leftX, rayY + 12.0),
      Offset(leftX - 24.0, rayY + 16.0),
      paint,
    );

    // Tia phải
    canvas.drawLine(
      Offset(rightX, rayY - 14.0),
      Offset(rightX + 22.0, rayY - 24.0),
      paint,
    );
    canvas.drawLine(
      Offset(rightX, rayY + 12.0),
      Offset(rightX + 24.0, rayY + 16.0),
      paint,
    );
  }

  /// Các khối vuông glitch nhỏ nhảy giật xung quanh mặt (OVERLOADED)
  void _drawGlitchBlocks(double centerX, double opacity) {
    final paint = Paint()
      ..color = accentColor.withValues(alpha: (0.95 * opacity).clamp(0.0, 1.0))
      ..style = PaintingStyle.fill;

    final j1 = ((math.sin(animValue * 14 * math.pi) * 8.0)).roundToDouble();
    final j2 = ((math.cos(animValue * 16 * math.pi) * 8.0)).roundToDouble();

    // Khối 1: góc trên bên trái
    canvas.drawRect(
      Rect.fromLTWH(centerX - 330.0 + j1, 170.0 + j2, 16.0, 16.0),
      paint,
    );

    // Khối 2: góc dưới bên phải
    canvas.drawRect(
      Rect.fromLTWH(centerX + 310.0 - j2, 420.0 + j1, 20.0, 20.0),
      paint,
    );

    // Khối 3: phía trên giữa đầu
    canvas.drawRect(
      Rect.fromLTWH(centerX - 10.0 + j2, 110.0 - j1, 14.0, 14.0),
      paint,
    );
  }
}

/// Model đại diện cho một particle Z của hiệu ứng ngủ (Sleep Zzz)
class SleepZParticle {
  final int index;
  final double progress;
  final Offset position;
  final double size;
  final double opacity;
  final double strokeWidth;

  const SleepZParticle({
    required this.index,
    required this.progress,
    required this.position,
    required this.size,
    required this.opacity,
    required this.strokeWidth,
  });

  bool get isFinite =>
      progress.isFinite &&
      position.dx.isFinite &&
      position.dy.isFinite &&
      size.isFinite &&
      opacity.isFinite &&
      strokeWidth.isFinite;
}

/// Tính toán danh sách hạt Sleep Zzz với lifecycle độc lập, lệch pha,
/// bay chéo từ gần đầu ra ngoài viền canvas rồi biến mất và sinh lại qua modulo an toàn.
List<SleepZParticle> computeSleepZParticles({
  required Size canvasSize,
  required double animValue,
  double baseOpacity = 1.0,
  int count = 3,
}) {
  if (canvasSize.width <= 0 || canvasSize.height <= 0 || count <= 0) {
    return const [];
  }

  final safeAnim = animValue.isFinite ? animValue : 0.0;
  final safeBaseOpacity = baseOpacity.isFinite
      ? baseOpacity.clamp(0.0, 1.0)
      : 0.0;
  final centerX = canvasSize.width / 2;

  // Điểm sinh (spawn): bên phải đầu/mắt, không che mắt, lông mày hay miệng
  final startX = centerX + (canvasSize.width * 0.18).clamp(160.0, 240.0);
  final startY = (canvasSize.height * 0.28).clamp(150.0, 220.0);

  // Điểm kết thúc (end): vượt mép trên với độ dịch ngang giới hạn,
  // tạo góc bay dốc ~60–65° (khoảng 62.5°) thoát qua mép trên bên trái badge kết nối
  const endY = -45.0;
  final totalDy = (startY - endY).abs();
  // Với góc dốc θ ~62.5°, tan(62.5°) ≈ 1.921 => dx = dy / 1.921
  final horizontalTravel = (totalDy / 1.921).clamp(60.0, 160.0);
  final endX = startX + horizontalTravel;

  final particles = <SleepZParticle>[];
  for (var i = 0; i < count; i++) {
    final phaseOffset = i / count;
    final rawProgress = (safeAnim + phaseOffset) % 1.0;
    final progress = rawProgress.clamp(0.0, 1.0);

    // Quỹ đạo chéo tuyến tính kết hợp độ trôi sóng nhẹ tự nhiên
    final linearX = startX + (endX - startX) * progress;
    final linearY = startY + (endY - startY) * progress;
    final wave = math.sin(progress * 2 * math.pi) * 10.0;

    final posX = linearX + wave;
    final posY = linearY - wave * 0.5;

    // Fade-in khi mới sinh (0.0..0.2), giữ rõ ở giữa (0.2..0.7), fade-out khi ra mép (0.7..1.0)
    double alphaFactor;
    if (progress < 0.2) {
      alphaFactor = progress / 0.2;
    } else if (progress > 0.7) {
      alphaFactor = (1.0 - progress) / 0.3;
    } else {
      alphaFactor = 1.0;
    }

    final pOpacity = (alphaFactor * safeBaseOpacity).clamp(0.0, 1.0);
    final pSize = 16.0 + progress * 22.0;
    final pStroke = 3.5 + progress * 3.0;

    particles.add(
      SleepZParticle(
        index: i,
        progress: progress,
        position: Offset(posX, posY),
        size: pSize,
        opacity: pOpacity,
        strokeWidth: pStroke,
      ),
    );
  }

  return particles;
}
