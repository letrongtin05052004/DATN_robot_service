import 'dart:math' as math;
import 'package:flutter/material.dart';
import '../adam_emotion.dart';
import '../face_pose.dart';
import 'eye_painter.dart';
import 'mouth_painter.dart';
import 'accessory_painter.dart';

/// Painter trung tâm chịu trách nhiệm render toàn bộ Khuôn mặt Robot ADAM.
/// Sử dụng hệ tọa độ tham chiếu CỐ ĐỊNH 1152 x 720, tự động scale đồng nhất lên mọi tablet Android.
/// Mỗi frame chỉ render ĐÚNG MỘT resolved FacePose, loại bỏ hoàn toàn dual-face blending.
class AdamFacePainter extends CustomPainter {
  final FacePose? pose;
  final AdamEmotion emotion;
  final AdamEmotion? previousEmotion;
  final double transitionProgress;
  final bool isBlinking;
  final bool isSpeaking;
  final double mouthOpenness;
  final double gazeX;
  final double gazeY;
  final bool isTrackingFace;
  final double animationValue;

  AdamFacePainter({
    this.pose,
    required this.emotion,
    this.previousEmotion,
    this.transitionProgress = 1.0,
    required this.isBlinking,
    required this.isSpeaking,
    this.mouthOpenness = 0.0,
    this.gazeX = 0.0,
    this.gazeY = 0.0,
    this.isTrackingFace = false,
    required this.animationValue,
  });

  // Tỷ lệ màn hình chuẩn 1152 x 720 của tất cả 19 GIF gốc
  static const double refWidth = 1152.0;
  static const double refHeight = 720.0;

  // Căn giữa khuôn mặt (mắt + lông mày + miệng) theo trục dọc tablet và phóng to 28%
  // đồng nhất trên toàn bộ layer để giữ nguyên tỷ lệ giữa 50 biểu cảm và gaze-follow.
  static const double facePresentationScale = 1.28;
  static const double facePresentationOffsetY = -44.0;

  @override
  void paint(Canvas canvas, Size size) {
    if (size.width <= 0 || size.height <= 0) return;

    canvas.save();

    // 1. Tính toán Scale Factor đồng nhất (Fitted uniform scaling, không làm méo tỉ lệ ADAM)
    final scaleX = size.width / refWidth;
    final scaleY = size.height / refHeight;
    final scale = math.min(scaleX, scaleY);

    // Căn giữa Canvas tham chiếu 1152 x 720 vào chính giữa màn hình Tablet
    final dx = (size.width - (refWidth * scale)) / 2.0;
    final dy = (size.height - (refHeight * scale)) / 2.0;

    canvas.translate(dx, dy);
    canvas.scale(scale);

    final refSize = const Size(refWidth, refHeight);
    final bounds = const Rect.fromLTWH(0, 0, refWidth, refHeight);

    // 2. Vẽ Nền tối đen tuyệt đối (Pure Black Background)
    final bgPaint = Paint()
      ..color = const Color(0xFF000000)
      ..style = PaintingStyle.fill;
    canvas.drawRect(bounds, bgPaint);

    // 3. Render khuôn mặt từ MỘT resolved FacePose duy nhất
    final resolvedPose = pose ?? FacePoseLibrary.get(emotion);
    _renderFaceLayers(canvas, refSize, resolvedPose);

    canvas.restore();
  }

  void _renderFaceLayers(Canvas canvas, Size refSize, FacePose facePose) {
    canvas.save();

    // Căn giữa khuôn mặt lên đúng tâm màn hình tablet và tăng nhẹ kích thước đồng nhất
    canvas.translate(refSize.width / 2, refSize.height / 2 + facePresentationOffsetY);
    canvas.scale(facePresentationScale);
    canvas.translate(-refSize.width / 2, -refSize.height / 2);

    // Chuyển động rung lắc và head motion từ pose.motion (nội suy liên tục)
    final effective = facePose.motion.effectiveMotion(animationValue);
    if (effective.dx != 0.0 || effective.dy != 0.0) {
      canvas.translate(effective.dx, effective.dy);
    }

    if (facePose.motion.rotation != 0.0) {
      canvas.translate(refSize.width / 2, refSize.height / 2);
      canvas.rotate(facePose.motion.rotation);
      canvas.translate(-refSize.width / 2, -refSize.height / 2);
    }

    if (facePose.motion.scale != 1.0) {
      canvas.translate(refSize.width / 2, refSize.height / 2);
      canvas.scale(facePose.motion.scale);
      canvas.translate(-refSize.width / 2, -refSize.height / 2);
    }

    // Render Vector Đôi mắt (EyePainter)
    final eyePainter = EyePainter(
      canvas: canvas,
      canvasSize: refSize,
      leftEye: facePose.leftEye,
      rightEye: facePose.rightEye,
      isBlinking: isBlinking,
      animValue: animationValue,
      gazeX: gazeX,
      gazeY: gazeY,
      isTrackingFace: isTrackingFace,
    );
    eyePainter.paint();

    // Render Vector Khuôn miệng (MouthPainter)
    final mouthPainter = MouthPainter(
      canvas: canvas,
      canvasSize: refSize,
      mouth: facePose.mouth,
      isSpeaking: isSpeaking,
      mouthOpenness: mouthOpenness,
      animValue: animationValue,
    );
    mouthPainter.paint();

    // Render Họa tiết phụ & Lông mày (AccessoryPainter) có eyebrow gaze-follow
    final accessoryPainter = AccessoryPainter(
      canvas: canvas,
      canvasSize: refSize,
      brow: facePose.brow,
      accessory: facePose.accessory,
      animValue: animationValue,
      gazeX: gazeX,
      gazeY: gazeY,
      isTrackingFace: isTrackingFace,
    );
    accessoryPainter.paint();

    canvas.restore();
  }

  @override
  bool shouldRepaint(covariant AdamFacePainter oldDelegate) {
    return oldDelegate.pose != pose ||
        oldDelegate.emotion != emotion ||
        oldDelegate.previousEmotion != previousEmotion ||
        oldDelegate.transitionProgress != transitionProgress ||
        oldDelegate.isBlinking != isBlinking ||
        oldDelegate.isSpeaking != isSpeaking ||
        oldDelegate.mouthOpenness != mouthOpenness ||
        oldDelegate.gazeX != gazeX ||
        oldDelegate.gazeY != gazeY ||
        oldDelegate.isTrackingFace != isTrackingFace ||
        oldDelegate.animationValue != animationValue;
  }
}
