import 'dart:math' as math;
import 'adam_emotion.dart';
import 'face_pose.dart';

/// Easing functions và choreography cho chuyển động biểu cảm khuôn mặt
class EmotionTransition {
  final FacePose fromPose;
  final AdamEmotion toEmotion;
  final FacePose toPose;
  final Duration duration;

  EmotionTransition({
    required this.fromPose,
    required this.toEmotion,
    FacePose? targetPoseOverride,
    Duration? duration,
  }) : toPose = targetPoseOverride ?? FacePoseLibrary.get(toEmotion),
       duration = duration ?? _calculateDuration(fromPose.emotion, toEmotion);

  /// Tính toán duration tự nhiên trong dải 550ms - 850ms tùy vào độ khác biệt hình học
  static Duration _calculateDuration(AdamEmotion from, AdamEmotion to) {
    if (from == to) return const Duration(milliseconds: 550);

    // Chuyển động cảm xúc mạnh / tương phản cao cần thời gian đủ để người dùng thấy rõ
    final isHighContrast =
        (from == AdamEmotion.angry || from == AdamEmotion.superAngry) ||
        (to == AdamEmotion.angry || to == AdamEmotion.superAngry) ||
        (from == AdamEmotion.dizzy || to == AdamEmotion.dizzy) ||
        (from == AdamEmotion.refusing || to == AdamEmotion.refusing) ||
        (from == AdamEmotion.crying || to == AdamEmotion.crying);

    if (isHighContrast) {
      return const Duration(milliseconds: 750);
    }
    return const Duration(milliseconds: 620);
  }

  /// C1-continuous smoothstep easing (3t^2 - 2t^3)
  static double smoothStep(double t) {
    final c = t.clamp(0.0, 1.0);
    return c * c * (3.0 - 2.0 * c);
  }

  /// Quintic smootherstep easing (6t^5 - 15t^4 + 10t^3)
  static double smootherStep(double t) {
    final c = t.clamp(0.0, 1.0);
    return c * c * c * (c * (c * 6.0 - 15.0) + 10.0);
  }

  /// Tiến độ cục bộ trong khoảng thời gian [start, end] được chuẩn hóa và smooth
  static double subProgress(double t, double start, double end) {
    if (t <= start) return 0.0;
    if (t >= end) return 1.0;
    final normalized = (t - start) / (end - start);
    return smoothStep(normalized);
  }

  /// Kiểm tra xem mắt có đang trong phase bridge (khép mở hình) không
  bool isEyeBridging(double t) {
    final leftDifferent = fromPose.leftEye.kind != toPose.leftEye.kind;
    final rightDifferent = fromPose.rightEye.kind != toPose.rightEye.kind;
    if (!leftDifferent && !rightDifferent) return false;

    final eyeT = subProgress(t, 0.08, 0.88);
    // Vùng giữa khi mắt khép gần slit
    return eyeT > 0.35 && eyeT < 0.65;
  }

  /// Lấy pose hoàn chỉnh tại thời điểm t in [0.0, 1.0]
  FacePose sample(double t) {
    final clampedT = t.clamp(0.0, 1.0);
    if (clampedT <= 0.0) return fromPose;
    if (clampedT >= 1.0) return toPose;

    // 1. Brows chuyển động sớm nhất (lead-in) để thể hiện ý định cảm xúc (anticipation)
    final browT = subProgress(clampedT, 0.0, 0.70);
    final resolvedBrow = BrowPose.lerp(fromPose.brow, toPose.brow, browT);

    // 2. Eyes chuyển động trong khoảng 0.08 -> 0.88
    final eyeT = subProgress(clampedT, 0.08, 0.88);
    final resolvedLeftEye = EyePose.lerp(
      fromPose.leftEye,
      toPose.leftEye,
      eyeT,
    );
    final resolvedRightEye = EyePose.lerp(
      fromPose.rightEye,
      toPose.rightEye,
      eyeT,
    );

    // 3. Mouth chuyển động trong khoảng 0.12 -> 0.92
    final mouthT = subProgress(clampedT, 0.12, 0.92);
    final resolvedMouth = MouthPose.lerp(fromPose.mouth, toPose.mouth, mouthT);

    // 4. Phụ kiện: fade out phụ kiện cũ trước, fade in phụ kiện mới sau
    final resolvedAccessory = _interpolateAccessories(clampedT);

    // 5. Motion: kết hợp anticipation (nhẹ đầu) và settle bounce (cuối)
    final resolvedMotion = _calculateMotion(clampedT);

    return FacePose(
      emotion: clampedT >= 0.5 ? toEmotion : fromPose.emotion,
      leftEye: resolvedLeftEye,
      rightEye: resolvedRightEye,
      mouth: resolvedMouth,
      brow: resolvedBrow,
      accessory: resolvedAccessory,
      motion: resolvedMotion,
    );
  }

  /// Nội suy phụ kiện mượt mà
  AccessoryPose _interpolateAccessories(double t) {
    // Fade out phụ kiện cũ trong khoảng 0.0 -> 0.4
    final fadeOutT = 1.0 - (t / 0.4).clamp(0.0, 1.0);
    // Fade in phụ kiện mới trong khoảng 0.45 -> 1.0
    final fadeInT = ((t - 0.45) / 0.55).clamp(0.0, 1.0);

    return AccessoryPose(
      sweatOpacity:
          (fromPose.accessory.sweatOpacity * fadeOutT) +
          (toPose.accessory.sweatOpacity * fadeInT),
      sweatProgress: EyePose.lerpDouble(
        fromPose.accessory.sweatProgress,
        toPose.accessory.sweatProgress,
        t,
      ),
      questionOpacity:
          (fromPose.accessory.questionOpacity * fadeOutT) +
          (toPose.accessory.questionOpacity * fadeInT),
      questionScale: EyePose.lerpDouble(
        fromPose.accessory.questionScale,
        toPose.accessory.questionScale,
        t,
      ),
      angerSteamOpacity:
          (fromPose.accessory.angerSteamOpacity * fadeOutT) +
          (toPose.accessory.angerSteamOpacity * fadeInT),
      tearOpacity:
          (fromPose.accessory.tearOpacity * fadeOutT) +
          (toPose.accessory.tearOpacity * fadeInT),
      tearProgress: EyePose.lerpDouble(
        fromPose.accessory.tearProgress,
        toPose.accessory.tearProgress,
        t,
      ),
    );
  }

  /// Tính toán motion đặc trưng kèm anticipation và settle bounce
  FaceMotionPose _calculateMotion(double t) {
    final baseMotion = FaceMotionPose.lerp(
      fromPose.motion,
      toPose.motion,
      smoothStep(t),
    );

    // Hiệu ứng Settle bounce ở cuối transition (0.75 -> 1.0)
    double bounceY = 0.0;
    if (t > 0.75) {
      final bounceProgress = (t - 0.75) / 0.25; // 0.0 -> 1.0
      // Damped sine wave
      bounceY =
          math.sin(bounceProgress * math.pi) * (1.0 - bounceProgress) * 2.5;
      if (toEmotion == AdamEmotion.happy ||
          toEmotion == AdamEmotion.bigSmile ||
          toEmotion == AdamEmotion.celebrating ||
          toEmotion == AdamEmotion.encouraging ||
          toEmotion == AdamEmotion.welcoming) {
        bounceY = -bounceY; // Nảy nhẹ lên trên cho biểu cảm vui vẻ
      }
    }

    // Hiệu ứng Anticipation ở đầu transition (0.0 -> 0.25)
    double anticipationY = 0.0;
    if (t < 0.25) {
      final antProgress = t / 0.25;
      anticipationY = math.sin(antProgress * math.pi) * 1.5;
    }

    return FaceMotionPose(
      translateX: baseMotion.translateX,
      translateY: baseMotion.translateY + bounceY + anticipationY,
      scale: baseMotion.scale,
      rotation: baseMotion.rotation,
    );
  }
}
