import 'dart:math' as math;
import 'dart:ui';
import 'adam_emotion.dart';

/// Các dạng hình học của mắt ADAM
enum EyeKind {
  capsule,
  happyArc,
  surprisedOval,
  sad,
  angry,
  sleepy,
  curious,
  sweating,
  scrutinizing,
  eyeRoll,
  spiral,
  refusingX,
  blinkLine,
  // 6 hình thái mắt mới đã duyệt (v2)
  almond, // CALM
  star, // EUREKA
  segmentedRing, // PROCESSING
  heavyLid, // BORED
  triangular, // MISCHIEVOUS
  glitch, // OVERLOADED
}

/// Các dạng hình học của khuôn miệng ADAM
enum MouthKind {
  pill,
  smileArc,
  openSmile,
  frownArc,
  angry,
  surprisedO,
  yawn,
  flatLine,
  wavy,
  tilted,
  // 2 hình thái miệng mới đã duyệt (v2)
  dots, // PROCESSING (3 loading dots)
  jagged, // OVERLOADED, EMBARRASSED, FEARFUL (miệng gãy góc/ziczac)
}

/// Mô tả tư thế hình học của một bên mắt
class EyePose {
  final EyeKind kind;
  final double width;
  final double height;
  final double offsetX;
  final double offsetY;
  final double
  openness; // 0.0 (nhắm hoàn toàn / bridge slit) -> 1.0 (mở hoàn toàn)
  final double tilt; // radians
  final double curve; // độ cong
  final Color color;
  final double pupilOffsetX;
  final double pupilOffsetY;
  final double pupilScale;
  final double strokeWidth;
  final double extra; // ví dụ góc xoay xoắn ốc

  const EyePose({
    required this.kind,
    this.width = 160.0,
    this.height = 220.0,
    this.offsetX = 0.0,
    this.offsetY = 0.0,
    this.openness = 1.0,
    this.tilt = 0.0,
    this.curve = 0.0,
    this.color = const Color(0xFF00E5FF),
    this.pupilOffsetX = 0.0,
    this.pupilOffsetY = 0.0,
    this.pupilScale = 1.0,
    this.strokeWidth = 24.0,
    this.extra = 0.0,
  });

  bool get isFinite =>
      width.isFinite &&
      height.isFinite &&
      offsetX.isFinite &&
      offsetY.isFinite &&
      openness.isFinite &&
      tilt.isFinite &&
      curve.isFinite &&
      pupilOffsetX.isFinite &&
      pupilOffsetY.isFinite &&
      pupilScale.isFinite &&
      strokeWidth.isFinite &&
      extra.isFinite;

  EyePose copyWith({
    EyeKind? kind,
    double? width,
    double? height,
    double? offsetX,
    double? offsetY,
    double? openness,
    double? tilt,
    double? curve,
    Color? color,
    double? pupilOffsetX,
    double? pupilOffsetY,
    double? pupilScale,
    double? strokeWidth,
    double? extra,
  }) {
    return EyePose(
      kind: kind ?? this.kind,
      width: width ?? this.width,
      height: height ?? this.height,
      offsetX: offsetX ?? this.offsetX,
      offsetY: offsetY ?? this.offsetY,
      openness: openness ?? this.openness,
      tilt: tilt ?? this.tilt,
      curve: curve ?? this.curve,
      color: color ?? this.color,
      pupilOffsetX: pupilOffsetX ?? this.pupilOffsetX,
      pupilOffsetY: pupilOffsetY ?? this.pupilOffsetY,
      pupilScale: pupilScale ?? this.pupilScale,
      strokeWidth: strokeWidth ?? this.strokeWidth,
      extra: extra ?? this.extra,
    );
  }

  static EyePose lerp(EyePose a, EyePose b, double t) {
    // Nếu cùng kind, nội suy trực tiếp
    if (a.kind == b.kind) {
      return EyePose(
        kind: a.kind,
        width: lerpDouble(a.width, b.width, t),
        height: lerpDouble(a.height, b.height, t),
        offsetX: lerpDouble(a.offsetX, b.offsetX, t),
        offsetY: lerpDouble(a.offsetY, b.offsetY, t),
        openness: lerpDouble(a.openness, b.openness, t),
        tilt: lerpDouble(a.tilt, b.tilt, t),
        curve: lerpDouble(a.curve, b.curve, t),
        color: Color.lerp(a.color, b.color, t) ?? a.color,
        pupilOffsetX: lerpDouble(a.pupilOffsetX, b.pupilOffsetX, t),
        pupilOffsetY: lerpDouble(a.pupilOffsetY, b.pupilOffsetY, t),
        pupilScale: lerpDouble(a.pupilScale, b.pupilScale, t),
        strokeWidth: lerpDouble(a.strokeWidth, b.strokeWidth, t),
        extra: lerpDouble(a.extra, b.extra, t),
      );
    }

    // Nếu khác kind: sử dụng bridge collapse -> switch -> expand
    // Điểm giữa t = 0.5 là slit bridge (blinkLine)
    const bridgeHeight = 12.0;
    final bridgeWidth = lerpDouble(a.width, b.width, 0.5);
    final bridgeColor = Color.lerp(a.color, b.color, t) ?? a.color;
    final bridgeTilt = lerpDouble(a.tilt, b.tilt, t);
    final bridgeOffsetX = lerpDouble(a.offsetX, b.offsetX, t);
    final bridgeOffsetY = lerpDouble(a.offsetY, b.offsetY, t);

    if (t < 0.5) {
      // Phase collapse: a thu về bridge slit
      final phaseT = t * 2.0; // 0.0 -> 1.0
      return EyePose(
        kind: a.kind,
        width: lerpDouble(a.width, bridgeWidth, phaseT),
        height: lerpDouble(a.height, bridgeHeight, phaseT),
        offsetX: lerpDouble(a.offsetX, bridgeOffsetX, phaseT),
        offsetY: lerpDouble(a.offsetY, bridgeOffsetY, phaseT),
        openness: lerpDouble(a.openness, 0.0, phaseT),
        tilt: lerpDouble(a.tilt, bridgeTilt, phaseT),
        curve: lerpDouble(a.curve, 0.0, phaseT),
        color: Color.lerp(a.color, bridgeColor, phaseT) ?? a.color,
        pupilOffsetX: lerpDouble(a.pupilOffsetX, 0.0, phaseT),
        pupilOffsetY: lerpDouble(a.pupilOffsetY, 0.0, phaseT),
        pupilScale: lerpDouble(a.pupilScale, 1.0, phaseT),
        strokeWidth: lerpDouble(a.strokeWidth, 12.0, phaseT),
        extra: lerpDouble(a.extra, 0.0, phaseT),
      );
    } else {
      // Phase expand: bridge slit mở ra b
      final phaseT = (t - 0.5) * 2.0; // 0.0 -> 1.0
      return EyePose(
        kind: b.kind,
        width: lerpDouble(bridgeWidth, b.width, phaseT),
        height: lerpDouble(bridgeHeight, b.height, phaseT),
        offsetX: lerpDouble(bridgeOffsetX, b.offsetX, phaseT),
        offsetY: lerpDouble(bridgeOffsetY, b.offsetY, phaseT),
        openness: lerpDouble(0.0, b.openness, phaseT),
        tilt: lerpDouble(bridgeTilt, b.tilt, phaseT),
        curve: lerpDouble(0.0, b.curve, phaseT),
        color: Color.lerp(bridgeColor, b.color, phaseT) ?? b.color,
        pupilOffsetX: lerpDouble(0.0, b.pupilOffsetX, phaseT),
        pupilOffsetY: lerpDouble(0.0, b.pupilOffsetY, phaseT),
        pupilScale: lerpDouble(1.0, b.pupilScale, phaseT),
        strokeWidth: lerpDouble(12.0, b.strokeWidth, phaseT),
        extra: lerpDouble(0.0, b.extra, phaseT),
      );
    }
  }

  static double lerpDouble(double a, double b, double t) => a + (b - a) * t;
}

/// Mô tả tư thế hình học của khuôn miệng
class MouthPose {
  final MouthKind kind;
  final double width;
  final double height;
  final double offsetX;
  final double offsetY;
  final double openness; // 0.0 -> 1.0
  final double curve; // độ cong (dương: cười, âm: mếu)
  final double tilt; // radians
  final Color color;
  final double strokeWidth;
  final bool hasFang;

  const MouthPose({
    required this.kind,
    this.width = 180.0,
    this.height = 50.0,
    this.offsetX = 0.0,
    this.offsetY = 0.0,
    this.openness = 0.0,
    this.curve = 0.0,
    this.tilt = 0.0,
    this.color = const Color(0xFF00E5FF),
    this.strokeWidth = 24.0,
    this.hasFang = false,
  });

  bool get isFinite =>
      width.isFinite &&
      height.isFinite &&
      offsetX.isFinite &&
      offsetY.isFinite &&
      openness.isFinite &&
      curve.isFinite &&
      tilt.isFinite &&
      strokeWidth.isFinite;

  MouthPose copyWith({
    MouthKind? kind,
    double? width,
    double? height,
    double? offsetX,
    double? offsetY,
    double? openness,
    double? curve,
    double? tilt,
    Color? color,
    double? strokeWidth,
    bool? hasFang,
  }) {
    return MouthPose(
      kind: kind ?? this.kind,
      width: width ?? this.width,
      height: height ?? this.height,
      offsetX: offsetX ?? this.offsetX,
      offsetY: offsetY ?? this.offsetY,
      openness: openness ?? this.openness,
      curve: curve ?? this.curve,
      tilt: tilt ?? this.tilt,
      color: color ?? this.color,
      strokeWidth: strokeWidth ?? this.strokeWidth,
      hasFang: hasFang ?? this.hasFang,
    );
  }

  static MouthPose lerp(MouthPose a, MouthPose b, double t) {
    if (a.kind == b.kind) {
      return MouthPose(
        kind: a.kind,
        width: EyePose.lerpDouble(a.width, b.width, t),
        height: EyePose.lerpDouble(a.height, b.height, t),
        offsetX: EyePose.lerpDouble(a.offsetX, b.offsetX, t),
        offsetY: EyePose.lerpDouble(a.offsetY, b.offsetY, t),
        openness: EyePose.lerpDouble(a.openness, b.openness, t),
        curve: EyePose.lerpDouble(a.curve, b.curve, t),
        tilt: EyePose.lerpDouble(a.tilt, b.tilt, t),
        color: Color.lerp(a.color, b.color, t) ?? a.color,
        strokeWidth: EyePose.lerpDouble(a.strokeWidth, b.strokeWidth, t),
        hasFang: t >= 0.5 ? b.hasFang : a.hasFang,
      );
    }

    // Bridge collapse to compressed slit at t = 0.5
    const bridgeHeight = 16.0;
    final bridgeWidth = EyePose.lerpDouble(a.width, b.width, 0.5);
    final bridgeColor = Color.lerp(a.color, b.color, t) ?? a.color;
    final bridgeTilt = EyePose.lerpDouble(a.tilt, b.tilt, t);

    if (t < 0.5) {
      final phaseT = t * 2.0;
      return MouthPose(
        kind: a.kind,
        width: EyePose.lerpDouble(a.width, bridgeWidth, phaseT),
        height: EyePose.lerpDouble(a.height, bridgeHeight, phaseT),
        offsetX: EyePose.lerpDouble(a.offsetX, 0.0, phaseT),
        offsetY: EyePose.lerpDouble(a.offsetY, 0.0, phaseT),
        openness: EyePose.lerpDouble(a.openness, 0.0, phaseT),
        curve: EyePose.lerpDouble(a.curve, 0.0, phaseT),
        tilt: EyePose.lerpDouble(a.tilt, bridgeTilt, phaseT),
        color: Color.lerp(a.color, bridgeColor, phaseT) ?? a.color,
        strokeWidth: EyePose.lerpDouble(a.strokeWidth, 18.0, phaseT),
        hasFang: a.hasFang,
      );
    } else {
      final phaseT = (t - 0.5) * 2.0;
      return MouthPose(
        kind: b.kind,
        width: EyePose.lerpDouble(bridgeWidth, b.width, phaseT),
        height: EyePose.lerpDouble(bridgeHeight, b.height, phaseT),
        offsetX: EyePose.lerpDouble(0.0, b.offsetX, phaseT),
        offsetY: EyePose.lerpDouble(0.0, b.offsetY, phaseT),
        openness: EyePose.lerpDouble(0.0, b.openness, phaseT),
        curve: EyePose.lerpDouble(0.0, b.curve, phaseT),
        tilt: EyePose.lerpDouble(bridgeTilt, b.tilt, phaseT),
        color: Color.lerp(bridgeColor, b.color, phaseT) ?? b.color,
        strokeWidth: EyePose.lerpDouble(18.0, b.strokeWidth, phaseT),
        hasFang: b.hasFang,
      );
    }
  }
}

/// Mô tả tư thế hình học của đôi lông mày
class BrowPose {
  final double leftOffsetY;
  final double rightOffsetY;
  final double leftAngle;
  final double rightAngle;
  final double leftCurve;
  final double rightCurve;
  final double width;
  final Color color;
  final double strokeWidth;

  const BrowPose({
    this.leftOffsetY = 0.0,
    this.rightOffsetY = 0.0,
    this.leftAngle = 0.0,
    this.rightAngle = 0.0,
    this.leftCurve = 0.0,
    this.rightCurve = 0.0,
    this.width = 70.0,
    this.color = const Color(0xFF00E5FF),
    this.strokeWidth = 9.0,
  });

  bool get isFinite =>
      leftOffsetY.isFinite &&
      rightOffsetY.isFinite &&
      leftAngle.isFinite &&
      rightAngle.isFinite &&
      leftCurve.isFinite &&
      rightCurve.isFinite &&
      width.isFinite &&
      strokeWidth.isFinite;

  BrowPose copyWith({
    double? leftOffsetY,
    double? rightOffsetY,
    double? leftAngle,
    double? rightAngle,
    double? leftCurve,
    double? rightCurve,
    double? width,
    Color? color,
    double? strokeWidth,
  }) {
    return BrowPose(
      leftOffsetY: leftOffsetY ?? this.leftOffsetY,
      rightOffsetY: rightOffsetY ?? this.rightOffsetY,
      leftAngle: leftAngle ?? this.leftAngle,
      rightAngle: rightAngle ?? this.rightAngle,
      leftCurve: leftCurve ?? this.leftCurve,
      rightCurve: rightCurve ?? this.rightCurve,
      width: width ?? this.width,
      color: color ?? this.color,
      strokeWidth: strokeWidth ?? this.strokeWidth,
    );
  }

  static BrowPose lerp(BrowPose a, BrowPose b, double t) {
    return BrowPose(
      leftOffsetY: EyePose.lerpDouble(a.leftOffsetY, b.leftOffsetY, t),
      rightOffsetY: EyePose.lerpDouble(a.rightOffsetY, b.rightOffsetY, t),
      leftAngle: EyePose.lerpDouble(a.leftAngle, b.leftAngle, t),
      rightAngle: EyePose.lerpDouble(a.rightAngle, b.rightAngle, t),
      leftCurve: EyePose.lerpDouble(a.leftCurve, b.leftCurve, t),
      rightCurve: EyePose.lerpDouble(a.rightCurve, b.rightCurve, t),
      width: EyePose.lerpDouble(a.width, b.width, t),
      color: Color.lerp(a.color, b.color, t) ?? a.color,
      strokeWidth: EyePose.lerpDouble(a.strokeWidth, b.strokeWidth, t),
    );
  }
}

/// Mô tả phụ kiện và hiệu ứng kèm theo
class AccessoryPose {
  final double sweatOpacity;
  final double sweatProgress;
  final double questionOpacity;
  final double questionScale;
  final double angerSteamOpacity;
  final double tearOpacity;
  final double tearProgress;
  final double sleepZzzOpacity;
  // Các phụ kiện v2 đã duyệt
  final double breathOpacity;
  final double soundWaveOpacity;
  final double checkMarkOpacity;
  final double lightBulbOpacity;
  final double blushOpacity;
  final double noseWrinkleOpacity;
  final double laughterRaysOpacity;
  final double glitchBlocksOpacity;

  const AccessoryPose({
    this.sweatOpacity = 0.0,
    this.sweatProgress = 0.0,
    this.questionOpacity = 0.0,
    this.questionScale = 1.0,
    this.angerSteamOpacity = 0.0,
    this.tearOpacity = 0.0,
    this.tearProgress = 0.0,
    this.sleepZzzOpacity = 0.0,
    this.breathOpacity = 0.0,
    this.soundWaveOpacity = 0.0,
    this.checkMarkOpacity = 0.0,
    this.lightBulbOpacity = 0.0,
    this.blushOpacity = 0.0,
    this.noseWrinkleOpacity = 0.0,
    this.laughterRaysOpacity = 0.0,
    this.glitchBlocksOpacity = 0.0,
  });

  bool get isFinite =>
      sweatOpacity.isFinite &&
      sweatProgress.isFinite &&
      questionOpacity.isFinite &&
      questionScale.isFinite &&
      angerSteamOpacity.isFinite &&
      tearOpacity.isFinite &&
      tearProgress.isFinite &&
      sleepZzzOpacity.isFinite &&
      breathOpacity.isFinite &&
      soundWaveOpacity.isFinite &&
      checkMarkOpacity.isFinite &&
      lightBulbOpacity.isFinite &&
      blushOpacity.isFinite &&
      noseWrinkleOpacity.isFinite &&
      laughterRaysOpacity.isFinite &&
      glitchBlocksOpacity.isFinite;

  AccessoryPose copyWith({
    double? sweatOpacity,
    double? sweatProgress,
    double? questionOpacity,
    double? questionScale,
    double? angerSteamOpacity,
    double? tearOpacity,
    double? tearProgress,
    double? sleepZzzOpacity,
    double? breathOpacity,
    double? soundWaveOpacity,
    double? checkMarkOpacity,
    double? lightBulbOpacity,
    double? blushOpacity,
    double? noseWrinkleOpacity,
    double? laughterRaysOpacity,
    double? glitchBlocksOpacity,
  }) {
    return AccessoryPose(
      sweatOpacity: sweatOpacity ?? this.sweatOpacity,
      sweatProgress: sweatProgress ?? this.sweatProgress,
      questionOpacity: questionOpacity ?? this.questionOpacity,
      questionScale: questionScale ?? this.questionScale,
      angerSteamOpacity: angerSteamOpacity ?? this.angerSteamOpacity,
      tearOpacity: tearOpacity ?? this.tearOpacity,
      tearProgress: tearProgress ?? this.tearProgress,
      sleepZzzOpacity: sleepZzzOpacity ?? this.sleepZzzOpacity,
      breathOpacity: breathOpacity ?? this.breathOpacity,
      soundWaveOpacity: soundWaveOpacity ?? this.soundWaveOpacity,
      checkMarkOpacity: checkMarkOpacity ?? this.checkMarkOpacity,
      lightBulbOpacity: lightBulbOpacity ?? this.lightBulbOpacity,
      blushOpacity: blushOpacity ?? this.blushOpacity,
      noseWrinkleOpacity: noseWrinkleOpacity ?? this.noseWrinkleOpacity,
      laughterRaysOpacity: laughterRaysOpacity ?? this.laughterRaysOpacity,
      glitchBlocksOpacity: glitchBlocksOpacity ?? this.glitchBlocksOpacity,
    );
  }

  static AccessoryPose lerp(AccessoryPose a, AccessoryPose b, double t) {
    return AccessoryPose(
      sweatOpacity: EyePose.lerpDouble(a.sweatOpacity, b.sweatOpacity, t),
      sweatProgress: EyePose.lerpDouble(a.sweatProgress, b.sweatProgress, t),
      questionOpacity: EyePose.lerpDouble(
        a.questionOpacity,
        b.questionOpacity,
        t,
      ),
      questionScale: EyePose.lerpDouble(a.questionScale, b.questionScale, t),
      angerSteamOpacity: EyePose.lerpDouble(
        a.angerSteamOpacity,
        b.angerSteamOpacity,
        t,
      ),
      tearOpacity: EyePose.lerpDouble(a.tearOpacity, b.tearOpacity, t),
      tearProgress: EyePose.lerpDouble(a.tearProgress, b.tearProgress, t),
      sleepZzzOpacity: EyePose.lerpDouble(
        a.sleepZzzOpacity,
        b.sleepZzzOpacity,
        t,
      ),
      breathOpacity: EyePose.lerpDouble(a.breathOpacity, b.breathOpacity, t),
      soundWaveOpacity: EyePose.lerpDouble(
        a.soundWaveOpacity,
        b.soundWaveOpacity,
        t,
      ),
      checkMarkOpacity: EyePose.lerpDouble(
        a.checkMarkOpacity,
        b.checkMarkOpacity,
        t,
      ),
      lightBulbOpacity: EyePose.lerpDouble(
        a.lightBulbOpacity,
        b.lightBulbOpacity,
        t,
      ),
      blushOpacity: EyePose.lerpDouble(a.blushOpacity, b.blushOpacity, t),
      noseWrinkleOpacity: EyePose.lerpDouble(
        a.noseWrinkleOpacity,
        b.noseWrinkleOpacity,
        t,
      ),
      laughterRaysOpacity: EyePose.lerpDouble(
        a.laughterRaysOpacity,
        b.laughterRaysOpacity,
        t,
      ),
      glitchBlocksOpacity: EyePose.lerpDouble(
        a.glitchBlocksOpacity,
        b.glitchBlocksOpacity,
        t,
      ),
    );
  }
}

/// Chuyển động rung lắc / head motion toàn mặt
class FaceMotionPose {
  final double translateX;
  final double translateY;
  final double scale;
  final double rotation;
  final double shakeAmplitudeX;
  final double shakeAmplitudeY;
  final double shakeFrequency;

  const FaceMotionPose({
    this.translateX = 0.0,
    this.translateY = 0.0,
    this.scale = 1.0,
    this.rotation = 0.0,
    this.shakeAmplitudeX = 0.0,
    this.shakeAmplitudeY = 0.0,
    this.shakeFrequency = 0.0,
  });

  bool get isFinite =>
      translateX.isFinite &&
      translateY.isFinite &&
      scale.isFinite &&
      rotation.isFinite &&
      shakeAmplitudeX.isFinite &&
      shakeAmplitudeY.isFinite &&
      shakeFrequency.isFinite;

  FaceMotionPose copyWith({
    double? translateX,
    double? translateY,
    double? scale,
    double? rotation,
    double? shakeAmplitudeX,
    double? shakeAmplitudeY,
    double? shakeFrequency,
  }) {
    return FaceMotionPose(
      translateX: translateX ?? this.translateX,
      translateY: translateY ?? this.translateY,
      scale: scale ?? this.scale,
      rotation: rotation ?? this.rotation,
      shakeAmplitudeX: shakeAmplitudeX ?? this.shakeAmplitudeX,
      shakeAmplitudeY: shakeAmplitudeY ?? this.shakeAmplitudeY,
      shakeFrequency: shakeFrequency ?? this.shakeFrequency,
    );
  }

  Offset proceduralOffset(double animationValue) {
    if (shakeAmplitudeX == 0.0 && shakeAmplitudeY == 0.0) {
      return Offset.zero;
    }
    final angle = animationValue * shakeFrequency * math.pi;
    final x = math.sin(angle) * shakeAmplitudeX;
    final y = shakeAmplitudeY != 0.0 ? math.cos(angle) * shakeAmplitudeY : 0.0;
    return Offset(x, y);
  }

  Offset effectiveMotion(double animationValue) {
    final proc = proceduralOffset(animationValue);
    return Offset(translateX + proc.dx, translateY + proc.dy);
  }

  static FaceMotionPose lerp(FaceMotionPose a, FaceMotionPose b, double t) {
    final freqA = a.shakeFrequency == 0.0 ? b.shakeFrequency : a.shakeFrequency;
    final freqB = b.shakeFrequency == 0.0 ? a.shakeFrequency : b.shakeFrequency;
    return FaceMotionPose(
      translateX: EyePose.lerpDouble(a.translateX, b.translateX, t),
      translateY: EyePose.lerpDouble(a.translateY, b.translateY, t),
      scale: EyePose.lerpDouble(a.scale, b.scale, t),
      rotation: EyePose.lerpDouble(a.rotation, b.rotation, t),
      shakeAmplitudeX: EyePose.lerpDouble(
        a.shakeAmplitudeX,
        b.shakeAmplitudeX,
        t,
      ),
      shakeAmplitudeY: EyePose.lerpDouble(
        a.shakeAmplitudeY,
        b.shakeAmplitudeY,
        t,
      ),
      shakeFrequency: EyePose.lerpDouble(freqA, freqB, t),
    );
  }
}

/// Toàn bộ tư thế khuôn mặt ADAM hoàn chỉnh tại một thời điểm
class FacePose {
  final AdamEmotion emotion;
  final EyePose leftEye;
  final EyePose rightEye;
  final MouthPose mouth;
  final BrowPose brow;
  final AccessoryPose accessory;
  final FaceMotionPose motion;

  const FacePose({
    required this.emotion,
    required this.leftEye,
    required this.rightEye,
    required this.mouth,
    required this.brow,
    required this.accessory,
    required this.motion,
  });

  bool get isFinite =>
      leftEye.isFinite &&
      rightEye.isFinite &&
      mouth.isFinite &&
      brow.isFinite &&
      accessory.isFinite &&
      motion.isFinite;

  /// Visual signature chuỗi đặc trưng hình học phân biệt cho FacePose
  String get visualSignature => [
    'L:${leftEye.kind.name}:${leftEye.width.toStringAsFixed(1)}:${leftEye.height.toStringAsFixed(1)}:${leftEye.offsetY.toStringAsFixed(1)}:${leftEye.tilt.toStringAsFixed(2)}:${leftEye.curve.toStringAsFixed(1)}:${leftEye.openness.toStringAsFixed(2)}:${leftEye.extra.toStringAsFixed(2)}:${leftEye.pupilOffsetX.toStringAsFixed(1)}:${leftEye.pupilOffsetY.toStringAsFixed(1)}:${leftEye.pupilScale.toStringAsFixed(2)}',
    'R:${rightEye.kind.name}:${rightEye.width.toStringAsFixed(1)}:${rightEye.height.toStringAsFixed(1)}:${rightEye.offsetY.toStringAsFixed(1)}:${rightEye.tilt.toStringAsFixed(2)}:${rightEye.curve.toStringAsFixed(1)}:${rightEye.openness.toStringAsFixed(2)}:${rightEye.extra.toStringAsFixed(2)}:${rightEye.pupilOffsetX.toStringAsFixed(1)}:${rightEye.pupilOffsetY.toStringAsFixed(1)}:${rightEye.pupilScale.toStringAsFixed(2)}',
    'M:${mouth.kind.name}:${mouth.width.toStringAsFixed(1)}:${mouth.height.toStringAsFixed(1)}:${mouth.curve.toStringAsFixed(1)}:${mouth.tilt.toStringAsFixed(2)}:${mouth.openness.toStringAsFixed(2)}:${mouth.offsetY.toStringAsFixed(1)}:${mouth.offsetX.toStringAsFixed(1)}:${mouth.hasFang ? 1 : 0}',
    'B:${brow.leftOffsetY.toStringAsFixed(1)}:${brow.leftAngle.toStringAsFixed(2)}:${brow.rightOffsetY.toStringAsFixed(1)}:${brow.rightAngle.toStringAsFixed(2)}:${brow.width.toStringAsFixed(1)}:${brow.leftCurve.toStringAsFixed(1)}:${brow.rightCurve.toStringAsFixed(1)}',
    'A:${accessory.sweatOpacity.toStringAsFixed(2)}:${accessory.questionOpacity.toStringAsFixed(2)}:${accessory.angerSteamOpacity.toStringAsFixed(2)}:${accessory.tearOpacity.toStringAsFixed(2)}:${accessory.sleepZzzOpacity.toStringAsFixed(2)}:${accessory.breathOpacity.toStringAsFixed(2)}:${accessory.soundWaveOpacity.toStringAsFixed(2)}:${accessory.checkMarkOpacity.toStringAsFixed(2)}:${accessory.lightBulbOpacity.toStringAsFixed(2)}:${accessory.blushOpacity.toStringAsFixed(2)}:${accessory.noseWrinkleOpacity.toStringAsFixed(2)}:${accessory.laughterRaysOpacity.toStringAsFixed(2)}:${accessory.glitchBlocksOpacity.toStringAsFixed(2)}',
    'Mot:${motion.translateX.toStringAsFixed(1)}:${motion.translateY.toStringAsFixed(1)}:${motion.scale.toStringAsFixed(2)}:${motion.rotation.toStringAsFixed(2)}:${motion.shakeAmplitudeX.toStringAsFixed(1)}:${motion.shakeAmplitudeY.toStringAsFixed(1)}:${motion.shakeFrequency.toStringAsFixed(1)}',
  ].join('|');

  FacePose copyWith({
    AdamEmotion? emotion,
    EyePose? leftEye,
    EyePose? rightEye,
    MouthPose? mouth,
    BrowPose? brow,
    AccessoryPose? accessory,
    FaceMotionPose? motion,
  }) {
    return FacePose(
      emotion: emotion ?? this.emotion,
      leftEye: leftEye ?? this.leftEye,
      rightEye: rightEye ?? this.rightEye,
      mouth: mouth ?? this.mouth,
      brow: brow ?? this.brow,
      accessory: accessory ?? this.accessory,
      motion: motion ?? this.motion,
    );
  }

  static FacePose lerp(FacePose a, FacePose b, double t) {
    return FacePose(
      emotion: t >= 0.5 ? b.emotion : a.emotion,
      leftEye: EyePose.lerp(a.leftEye, b.leftEye, t),
      rightEye: EyePose.lerp(a.rightEye, b.rightEye, t),
      mouth: MouthPose.lerp(a.mouth, b.mouth, t),
      brow: BrowPose.lerp(a.brow, b.brow, t),
      accessory: AccessoryPose.lerp(a.accessory, b.accessory, t),
      motion: FaceMotionPose.lerp(a.motion, b.motion, t),
    );
  }
}

/// Thư viện định nghĩa FacePose cho toàn bộ 50 Emotion Canonical của ADAM
class FacePoseLibrary {
  FacePoseLibrary._();

  static const Color cyan = Color(0xFF00E5FF);
  static const Color angryRed = Color(0xFFFF2A2A);
  static const Color superAngryRed = Color(0xFFFF0033);

  static final Map<AdamEmotion, FacePose> poses = {
    // 1. normal
    AdamEmotion.normal: const FacePose(
      emotion: AdamEmotion.normal,
      leftEye: EyePose(kind: EyeKind.capsule, width: 160.0, height: 220.0),
      rightEye: EyePose(kind: EyeKind.capsule, width: 160.0, height: 220.0),
      mouth: MouthPose(kind: MouthKind.pill, width: 150.0, height: 38.0),
      brow: BrowPose(
        leftOffsetY: -4.0,
        rightOffsetY: -4.0,
        leftCurve: 0.0,
        rightCurve: 0.0,
        width: 72.0,
      ),
      accessory: AccessoryPose(),
      motion: FaceMotionPose(),
    ),

    // 2. happy
    AdamEmotion.happy: const FacePose(
      emotion: AdamEmotion.happy,
      leftEye: EyePose(
        kind: EyeKind.happyArc,
        height: 160.0,
        curve: 20.0,
        strokeWidth: 32.0,
      ),
      rightEye: EyePose(
        kind: EyeKind.happyArc,
        height: 160.0,
        curve: 20.0,
        strokeWidth: 32.0,
      ),
      mouth: MouthPose(
        kind: MouthKind.smileArc,
        curve: 35.0,
        strokeWidth: 24.0,
      ),
      brow: BrowPose(
        leftOffsetY: 7.0,
        rightOffsetY: 7.0,
        leftCurve: 21.0,
        rightCurve: 21.0,
      ),
      accessory: AccessoryPose(),
      motion: FaceMotionPose(translateY: -3.0),
    ),

    // 3. bigSmile
    AdamEmotion.bigSmile: const FacePose(
      emotion: AdamEmotion.bigSmile,
      leftEye: EyePose(
        kind: EyeKind.happyArc,
        height: 160.0,
        curve: 20.0,
        strokeWidth: 32.0,
      ),
      rightEye: EyePose(
        kind: EyeKind.happyArc,
        height: 160.0,
        curve: 20.0,
        strokeWidth: 32.0,
      ),
      mouth: MouthPose(kind: MouthKind.openSmile, width: 225.0, height: 85.0),
      brow: BrowPose(
        leftOffsetY: 9.0,
        rightOffsetY: 9.0,
        leftCurve: 24.0,
        rightCurve: 24.0,
      ),
      accessory: AccessoryPose(),
      motion: FaceMotionPose(translateY: -5.0),
    ),

    // 4. sad
    AdamEmotion.sad: const FacePose(
      emotion: AdamEmotion.sad,
      leftEye: EyePose(
        kind: EyeKind.sad,
        width: 144.0,
        height: 187.0,
        tilt: 0.25,
      ),
      rightEye: EyePose(
        kind: EyeKind.sad,
        width: 144.0,
        height: 187.0,
        tilt: -0.25,
      ),
      mouth: MouthPose(
        kind: MouthKind.frownArc,
        curve: -32.0,
        strokeWidth: 22.0,
      ),
      brow: BrowPose(
        leftOffsetY: 0.0,
        rightOffsetY: 0.0,
        leftAngle: 0.40,
        rightAngle: -0.40,
      ),
      accessory: AccessoryPose(tearOpacity: 0.6, tearProgress: 0.2),
      motion: FaceMotionPose(translateY: 4.0),
    ),

    // 5. crying
    AdamEmotion.crying: const FacePose(
      emotion: AdamEmotion.crying,
      leftEye: EyePose(
        kind: EyeKind.sad,
        width: 144.0,
        height: 187.0,
        tilt: 0.25,
      ),
      rightEye: EyePose(
        kind: EyeKind.sad,
        width: 144.0,
        height: 187.0,
        tilt: -0.25,
      ),
      mouth: MouthPose(
        kind: MouthKind.frownArc,
        curve: -36.0,
        strokeWidth: 24.0,
      ),
      brow: BrowPose(
        leftOffsetY: 0.0,
        rightOffsetY: 0.0,
        leftAngle: 0.44,
        rightAngle: -0.44,
      ),
      accessory: AccessoryPose(tearOpacity: 1.0, tearProgress: 0.0),
      motion: FaceMotionPose(
        translateY: 5.0,
        shakeAmplitudeY: 3.0,
        shakeFrequency: 8.0,
      ),
    ),

    // 6. angry
    AdamEmotion.angry: const FacePose(
      emotion: AdamEmotion.angry,
      leftEye: EyePose(
        kind: EyeKind.angry,
        color: angryRed,
        width: 160.0,
        height: 176.0,
      ),
      rightEye: EyePose(
        kind: EyeKind.angry,
        color: angryRed,
        width: 160.0,
        height: 176.0,
      ),
      mouth: MouthPose(kind: MouthKind.angry, color: angryRed),
      brow: BrowPose(
        leftOffsetY: 12.0,
        rightOffsetY: 12.0,
        leftAngle: -0.44,
        rightAngle: 0.44,
        color: angryRed,
      ),
      accessory: AccessoryPose(angerSteamOpacity: 0.7),
      motion: FaceMotionPose(shakeAmplitudeX: 4.0, shakeFrequency: 10.0),
    ),

    // 7. superAngry
    AdamEmotion.superAngry: const FacePose(
      emotion: AdamEmotion.superAngry,
      leftEye: EyePose(
        kind: EyeKind.angry,
        color: superAngryRed,
        width: 176.0,
        height: 194.0,
      ),
      rightEye: EyePose(
        kind: EyeKind.angry,
        color: superAngryRed,
        width: 176.0,
        height: 194.0,
      ),
      mouth: MouthPose(
        kind: MouthKind.angry,
        color: superAngryRed,
        width: 220.0,
      ),
      brow: BrowPose(
        leftOffsetY: 14.0,
        rightOffsetY: 14.0,
        leftAngle: -0.48,
        rightAngle: 0.48,
        color: superAngryRed,
      ),
      accessory: AccessoryPose(angerSteamOpacity: 1.0),
      motion: FaceMotionPose(
        shakeAmplitudeX: 8.0,
        shakeAmplitudeY: 4.0,
        shakeFrequency: 14.0,
      ),
    ),

    // 8. surprised
    AdamEmotion.surprised: const FacePose(
      emotion: AdamEmotion.surprised,
      leftEye: EyePose(
        kind: EyeKind.surprisedOval,
        width: 176.0,
        height: 242.0,
      ),
      rightEye: EyePose(
        kind: EyeKind.surprisedOval,
        width: 176.0,
        height: 242.0,
      ),
      mouth: MouthPose(kind: MouthKind.surprisedO, width: 85.0, height: 95.0),
      brow: BrowPose(
        leftOffsetY: -24.0,
        rightOffsetY: -24.0,
        leftCurve: 28.0,
        rightCurve: 28.0,
      ),
      accessory: AccessoryPose(),
      motion: FaceMotionPose(translateY: -4.0, scale: 1.02),
    ),

    // 9. sleepy
    AdamEmotion.sleepy: const FacePose(
      emotion: AdamEmotion.sleepy,
      leftEye: EyePose(kind: EyeKind.sleepy, height: 12.0, openness: 0.0),
      rightEye: EyePose(kind: EyeKind.sleepy, height: 12.0, openness: 0.0),
      mouth: MouthPose(kind: MouthKind.yawn, width: 140.0, height: 40.0),
      brow: BrowPose(leftOffsetY: 5.0, rightOffsetY: 5.0),
      accessory: AccessoryPose(sleepZzzOpacity: 1.0),
      motion: FaceMotionPose(translateY: 4.0, scale: 0.98),
    ),

    // 10. speechless
    AdamEmotion.speechless: const FacePose(
      emotion: AdamEmotion.speechless,
      leftEye: EyePose(kind: EyeKind.capsule, width: 165.0, height: 215.0),
      rightEye: EyePose(kind: EyeKind.capsule, width: 165.0, height: 215.0),
      mouth: MouthPose(kind: MouthKind.flatLine, width: 160.0, height: 12.0),
      brow: BrowPose(leftOffsetY: -4.0, rightOffsetY: -4.0),
      accessory: AccessoryPose(),
      motion: FaceMotionPose(),
    ),

    // 11. curious
    AdamEmotion.curious: const FacePose(
      emotion: AdamEmotion.curious,
      leftEye: EyePose(
        kind: EyeKind.curious,
        width: 160.0,
        height: 231.0,
        tilt: -0.12,
      ),
      rightEye: EyePose(
        kind: EyeKind.curious,
        width: 160.0,
        height: 231.0,
        tilt: 0.12,
      ),
      mouth: MouthPose(
        kind: MouthKind.tilted,
        width: 150.0,
        height: 32.0,
        tilt: 0.15,
      ),
      brow: BrowPose(
        leftOffsetY: -22.0,
        rightOffsetY: 4.0,
        leftAngle: -0.22,
        rightAngle: 0.16,
        leftCurve: 24.0,
        rightCurve: 8.0,
      ),
      accessory: AccessoryPose(questionOpacity: 1.0),
      motion: FaceMotionPose(rotation: 0.04),
    ),

    // 12. sweating
    AdamEmotion.sweating: const FacePose(
      emotion: AdamEmotion.sweating,
      leftEye: EyePose(kind: EyeKind.sweating, width: 152.0, height: 209.0),
      rightEye: EyePose(kind: EyeKind.sweating, width: 152.0, height: 209.0),
      mouth: MouthPose(
        kind: MouthKind.wavy,
        width: 155.0,
        height: 32.0,
        curve: -8.0,
      ),
      brow: BrowPose(
        leftOffsetY: 2.0,
        rightOffsetY: 2.0,
        leftAngle: 0.22,
        rightAngle: -0.22,
      ),
      accessory: AccessoryPose(sweatOpacity: 1.0),
      motion: FaceMotionPose(translateY: 2.0),
    ),

    // 13. scrutinizing
    AdamEmotion.scrutinizing: const FacePose(
      emotion: AdamEmotion.scrutinizing,
      leftEye: EyePose(
        kind: EyeKind.scrutinizing,
        width: 152.0,
        height: 187.0,
        openness: 0.85,
      ),
      rightEye: EyePose(
        kind: EyeKind.scrutinizing,
        width: 152.0,
        height: 187.0,
        openness: 0.85,
      ),
      mouth: MouthPose(
        kind: MouthKind.tilted,
        width: 145.0,
        height: 28.0,
        tilt: -0.10,
      ),
      brow: BrowPose(
        leftOffsetY: 4.0,
        rightOffsetY: -12.0,
        leftAngle: 0.18,
        rightAngle: -0.18,
        leftCurve: 6.0,
        rightCurve: 16.0,
      ),
      accessory: AccessoryPose(),
      motion: FaceMotionPose(),
    ),

    // 14. eyeRoll
    AdamEmotion.eyeRoll: const FacePose(
      emotion: AdamEmotion.eyeRoll,
      leftEye: EyePose(
        kind: EyeKind.eyeRoll,
        width: 155.0,
        height: 215.0,
        offsetY: -35.0,
      ),
      rightEye: EyePose(
        kind: EyeKind.eyeRoll,
        width: 155.0,
        height: 215.0,
        offsetY: -35.0,
      ),
      mouth: MouthPose(
        kind: MouthKind.tilted,
        width: 150.0,
        height: 30.0,
        tilt: -0.14,
      ),
      brow: BrowPose(
        leftOffsetY: -18.0,
        rightOffsetY: 4.0,
        leftAngle: -0.18,
        rightAngle: 0.12,
      ),
      accessory: AccessoryPose(),
      motion: FaceMotionPose(translateY: -3.0),
    ),

    // 15. dizzy
    AdamEmotion.dizzy: const FacePose(
      emotion: AdamEmotion.dizzy,
      leftEye: EyePose(
        kind: EyeKind.spiral,
        width: 170.0,
        height: 170.0,
        strokeWidth: 20.0,
      ),
      rightEye: EyePose(
        kind: EyeKind.spiral,
        width: 170.0,
        height: 170.0,
        strokeWidth: 20.0,
      ),
      mouth: MouthPose(
        kind: MouthKind.wavy,
        width: 165.0,
        height: 38.0,
        curve: -12.0,
      ),
      brow: BrowPose(
        leftOffsetY: 3.0,
        rightOffsetY: 3.0,
        leftAngle: 0.15,
        rightAngle: -0.15,
      ),
      accessory: AccessoryPose(),
      motion: FaceMotionPose(
        rotation: 0.05,
        shakeAmplitudeX: 3.0,
        shakeFrequency: 6.0,
      ),
    ),

    // 16. refusing
    AdamEmotion.refusing: const FacePose(
      emotion: AdamEmotion.refusing,
      leftEye: EyePose(
        kind: EyeKind.refusingX,
        width: 165.0,
        height: 165.0,
        strokeWidth: 26.0,
      ),
      rightEye: EyePose(
        kind: EyeKind.refusingX,
        width: 165.0,
        height: 165.0,
        strokeWidth: 26.0,
      ),
      mouth: MouthPose(
        kind: MouthKind.frownArc,
        width: 165.0,
        curve: -30.0,
        strokeWidth: 22.0,
      ),
      brow: BrowPose(
        leftOffsetY: 5.0,
        rightOffsetY: 5.0,
        leftAngle: 0.28,
        rightAngle: -0.28,
      ),
      accessory: AccessoryPose(),
      motion: FaceMotionPose(shakeAmplitudeX: 8.0, shakeFrequency: 12.0),
    ),

    // 17. winking
    AdamEmotion.winking: const FacePose(
      emotion: AdamEmotion.winking,
      leftEye: EyePose(
        kind: EyeKind.blinkLine,
        width: 160.0,
        height: 12.0,
        strokeWidth: 28.0,
      ),
      rightEye: EyePose(
        kind: EyeKind.happyArc,
        height: 160.0,
        curve: 24.0,
        strokeWidth: 32.0,
      ),
      mouth: MouthPose(
        kind: MouthKind.smileArc,
        curve: 32.0,
        strokeWidth: 24.0,
      ),
      brow: BrowPose(
        leftOffsetY: -6.0,
        rightOffsetY: 4.0,
        leftAngle: -0.12,
        rightAngle: 0.18,
        leftCurve: 18.0,
        rightCurve: 8.0,
      ),
      accessory: AccessoryPose(),
      motion: FaceMotionPose(scale: 1.01),
    ),

    // 18. thinking
    AdamEmotion.thinking: const FacePose(
      emotion: AdamEmotion.thinking,
      leftEye: EyePose(
        kind: EyeKind.capsule,
        width: 155.0,
        height: 215.0,
        offsetY: -18.0,
      ),
      rightEye: EyePose(
        kind: EyeKind.capsule,
        width: 155.0,
        height: 215.0,
        offsetY: -18.0,
      ),
      mouth: MouthPose(
        kind: MouthKind.tilted,
        width: 140.0,
        height: 28.0,
        tilt: 0.14,
      ),
      brow: BrowPose(
        leftOffsetY: -18.0,
        rightOffsetY: 2.0,
        leftAngle: -0.20,
        rightAngle: 0.14,
        leftCurve: 20.0,
        rightCurve: 10.0,
      ),
      accessory: AccessoryPose(),
      motion: FaceMotionPose(translateY: -3.0),
    ),

    // 19. welcoming
    AdamEmotion.welcoming: const FacePose(
      emotion: AdamEmotion.welcoming,
      leftEye: EyePose(kind: EyeKind.capsule, width: 165.0, height: 230.0),
      rightEye: EyePose(kind: EyeKind.capsule, width: 165.0, height: 230.0),
      mouth: MouthPose(kind: MouthKind.openSmile, width: 220.0, height: 80.0),
      brow: BrowPose(
        leftOffsetY: -18.0,
        rightOffsetY: -18.0,
        leftCurve: 26.0,
        rightCurve: 26.0,
      ),
      accessory: AccessoryPose(),
      motion: FaceMotionPose(translateY: -4.0, scale: 1.02),
    ),

    // 20. attentive
    AdamEmotion.attentive: const FacePose(
      emotion: AdamEmotion.attentive,
      leftEye: EyePose(
        kind: EyeKind.capsule,
        width: 160.0,
        height: 225.0,
        openness: 1.0,
      ),
      rightEye: EyePose(
        kind: EyeKind.capsule,
        width: 160.0,
        height: 225.0,
        openness: 1.0,
      ),
      mouth: MouthPose(
        kind: MouthKind.smileArc,
        width: 170.0,
        curve: 20.0,
        strokeWidth: 22.0,
      ),
      brow: BrowPose(
        leftOffsetY: -12.0,
        rightOffsetY: -12.0,
        leftCurve: 16.0,
        rightCurve: 16.0,
      ),
      accessory: AccessoryPose(),
      motion: FaceMotionPose(scale: 1.015),
    ),

    // 21. focused
    AdamEmotion.focused: const FacePose(
      emotion: AdamEmotion.focused,
      leftEye: EyePose(
        kind: EyeKind.capsule,
        width: 152.0,
        height: 200.0,
        openness: 0.90,
      ),
      rightEye: EyePose(
        kind: EyeKind.capsule,
        width: 152.0,
        height: 200.0,
        openness: 0.90,
      ),
      mouth: MouthPose(
        kind: MouthKind.pill,
        width: 135.0,
        height: 30.0,
        strokeWidth: 22.0,
      ),
      brow: BrowPose(
        leftOffsetY: 8.0,
        rightOffsetY: 8.0,
        leftAngle: 0.16,
        rightAngle: -0.16,
        leftCurve: 14.0,
        rightCurve: 14.0,
        width: 74.0,
      ),
      accessory: AccessoryPose(),
      motion: FaceMotionPose(),
    ),

    // 22. explaining
    AdamEmotion.explaining: const FacePose(
      emotion: AdamEmotion.explaining,
      leftEye: EyePose(
        kind: EyeKind.capsule,
        width: 158.0,
        height: 215.0,
        openness: 0.95,
      ),
      rightEye: EyePose(
        kind: EyeKind.capsule,
        width: 158.0,
        height: 215.0,
        openness: 0.95,
      ),
      mouth: MouthPose(
        kind: MouthKind.smileArc,
        width: 180.0,
        curve: 22.0,
        strokeWidth: 22.0,
      ),
      brow: BrowPose(
        leftOffsetY: -14.0,
        rightOffsetY: -8.0,
        leftAngle: -0.12,
        rightAngle: 0.08,
        leftCurve: 18.0,
        rightCurve: 14.0,
      ),
      accessory: AccessoryPose(),
      motion: FaceMotionPose(scale: 1.01),
    ),

    // 23. encouraging
    AdamEmotion.encouraging: const FacePose(
      emotion: AdamEmotion.encouraging,
      leftEye: EyePose(
        kind: EyeKind.happyArc,
        height: 165.0,
        curve: 24.0,
        strokeWidth: 32.0,
      ),
      rightEye: EyePose(
        kind: EyeKind.happyArc,
        height: 165.0,
        curve: 24.0,
        strokeWidth: 32.0,
      ),
      mouth: MouthPose(
        kind: MouthKind.smileArc,
        width: 200.0,
        curve: 38.0,
        strokeWidth: 26.0,
      ),
      brow: BrowPose(
        leftOffsetY: -12.0,
        rightOffsetY: -12.0,
        leftAngle: -0.16,
        rightAngle: 0.16,
        leftCurve: 22.0,
        rightCurve: 22.0,
      ),
      accessory: AccessoryPose(),
      motion: FaceMotionPose(translateY: -3.0, scale: 1.02),
    ),

    // 24. empathetic
    AdamEmotion.empathetic: const FacePose(
      emotion: AdamEmotion.empathetic,
      leftEye: EyePose(
        kind: EyeKind.capsule,
        width: 150.0,
        height: 205.0,
        openness: 0.92,
      ),
      rightEye: EyePose(
        kind: EyeKind.capsule,
        width: 150.0,
        height: 205.0,
        openness: 0.92,
      ),
      mouth: MouthPose(
        kind: MouthKind.smileArc,
        width: 160.0,
        curve: 16.0,
        strokeWidth: 20.0,
      ),
      brow: BrowPose(
        leftOffsetY: 2.0,
        rightOffsetY: 2.0,
        leftAngle: 0.18,
        rightAngle: -0.18,
        leftCurve: 8.0,
        rightCurve: 8.0,
      ),
      accessory: AccessoryPose(),
      motion: FaceMotionPose(),
    ),

    // 25. reassuring
    AdamEmotion.reassuring: const FacePose(
      emotion: AdamEmotion.reassuring,
      leftEye: EyePose(
        kind: EyeKind.capsule,
        width: 155.0,
        height: 205.0,
        openness: 0.92,
      ),
      rightEye: EyePose(
        kind: EyeKind.capsule,
        width: 155.0,
        height: 205.0,
        openness: 0.92,
      ),
      mouth: MouthPose(
        kind: MouthKind.smileArc,
        width: 165.0,
        curve: 18.0,
        strokeWidth: 20.0,
      ),
      brow: BrowPose(
        leftOffsetY: -4.0,
        rightOffsetY: -4.0,
        leftCurve: 6.0,
        rightCurve: 6.0,
      ),
      accessory: AccessoryPose(),
      motion: FaceMotionPose(),
    ),

    // 26. celebrating
    AdamEmotion.celebrating: const FacePose(
      emotion: AdamEmotion.celebrating,
      leftEye: EyePose(
        kind: EyeKind.happyArc,
        height: 170.0,
        curve: 26.0,
        strokeWidth: 32.0,
      ),
      rightEye: EyePose(
        kind: EyeKind.happyArc,
        height: 170.0,
        curve: 26.0,
        strokeWidth: 32.0,
      ),
      mouth: MouthPose(
        kind: MouthKind.openSmile,
        width: 210.0,
        height: 75.0,
        strokeWidth: 24.0,
      ),
      brow: BrowPose(
        leftOffsetY: -16.0,
        rightOffsetY: -16.0,
        leftCurve: 26.0,
        rightCurve: 26.0,
      ),
      accessory: AccessoryPose(),
      motion: FaceMotionPose(translateY: -4.0, scale: 1.025),
    ),

    // 27. grateful
    AdamEmotion.grateful: const FacePose(
      emotion: AdamEmotion.grateful,
      leftEye: EyePose(
        kind: EyeKind.happyArc,
        height: 160.0,
        curve: 20.0,
        strokeWidth: 28.0,
      ),
      rightEye: EyePose(
        kind: EyeKind.happyArc,
        height: 160.0,
        curve: 20.0,
        strokeWidth: 28.0,
      ),
      mouth: MouthPose(
        kind: MouthKind.smileArc,
        width: 175.0,
        curve: 24.0,
        strokeWidth: 22.0,
      ),
      brow: BrowPose(
        leftOffsetY: -6.0,
        rightOffsetY: -6.0,
        leftCurve: 12.0,
        rightCurve: 12.0,
      ),
      accessory: AccessoryPose(),
      motion: FaceMotionPose(translateY: -1.5),
    ),

    // 28. hopeful
    AdamEmotion.hopeful: const FacePose(
      emotion: AdamEmotion.hopeful,
      leftEye: EyePose(
        kind: EyeKind.capsule,
        width: 160.0,
        height: 225.0,
        openness: 1.0,
      ),
      rightEye: EyePose(
        kind: EyeKind.capsule,
        width: 160.0,
        height: 225.0,
        openness: 1.0,
      ),
      mouth: MouthPose(
        kind: MouthKind.smileArc,
        width: 185.0,
        curve: 28.0,
        strokeWidth: 24.0,
      ),
      brow: BrowPose(
        leftOffsetY: -14.0,
        rightOffsetY: -14.0,
        leftCurve: 22.0,
        rightCurve: 22.0,
      ),
      accessory: AccessoryPose(),
      motion: FaceMotionPose(translateY: -3.0, scale: 1.015),
    ),

    // 29. enthusiastic
    AdamEmotion.enthusiastic: const FacePose(
      emotion: AdamEmotion.enthusiastic,
      leftEye: EyePose(
        kind: EyeKind.capsule,
        width: 165.0,
        height: 230.0,
        openness: 1.0,
      ),
      rightEye: EyePose(
        kind: EyeKind.capsule,
        width: 165.0,
        height: 230.0,
        openness: 1.0,
      ),
      mouth: MouthPose(
        kind: MouthKind.openSmile,
        width: 220.0,
        height: 80.0,
        strokeWidth: 26.0,
      ),
      brow: BrowPose(
        leftOffsetY: -16.0,
        rightOffsetY: -16.0,
        leftCurve: 24.0,
        rightCurve: 24.0,
      ),
      accessory: AccessoryPose(),
      motion: FaceMotionPose(translateY: -5.0, scale: 1.03),
    ),

    // 30. relieved
    AdamEmotion.relieved: const FacePose(
      emotion: AdamEmotion.relieved,
      leftEye: EyePose(
        kind: EyeKind.capsule,
        width: 150.0,
        height: 195.0,
        openness: 0.88,
      ),
      rightEye: EyePose(
        kind: EyeKind.capsule,
        width: 150.0,
        height: 195.0,
        openness: 0.88,
      ),
      mouth: MouthPose(
        kind: MouthKind.smileArc,
        width: 170.0,
        curve: 20.0,
        strokeWidth: 22.0,
      ),
      brow: BrowPose(
        leftOffsetY: -4.0,
        rightOffsetY: -4.0,
        leftCurve: 10.0,
        rightCurve: 10.0,
      ),
      accessory: AccessoryPose(),
      motion: FaceMotionPose(translateY: 2.0),
    ),

    // 31. friendly
    AdamEmotion.friendly: const FacePose(
      emotion: AdamEmotion.friendly,
      leftEye: EyePose(
        kind: EyeKind.capsule,
        width: 158.0,
        height: 215.0,
        openness: 0.95,
      ),
      rightEye: EyePose(
        kind: EyeKind.capsule,
        width: 158.0,
        height: 215.0,
        openness: 0.95,
      ),
      mouth: MouthPose(
        kind: MouthKind.smileArc,
        width: 185.0,
        curve: 26.0,
        strokeWidth: 22.0,
      ),
      brow: BrowPose(
        leftOffsetY: -10.0,
        rightOffsetY: -10.0,
        leftCurve: 16.0,
        rightCurve: 16.0,
      ),
      accessory: AccessoryPose(),
      motion: FaceMotionPose(scale: 1.01),
    ),

    // 32. playful
    AdamEmotion.playful: const FacePose(
      emotion: AdamEmotion.playful,
      leftEye: EyePose(
        kind: EyeKind.happyArc,
        height: 165.0,
        curve: 26.0,
        strokeWidth: 30.0,
      ),
      rightEye: EyePose(
        kind: EyeKind.blinkLine,
        width: 155.0,
        strokeWidth: 24.0,
      ),
      mouth: MouthPose(
        kind: MouthKind.tilted,
        width: 180.0,
        height: 35.0,
        tilt: 0.08,
      ),
      brow: BrowPose(
        leftOffsetY: -12.0,
        rightOffsetY: -2.0,
        leftAngle: -0.18,
        rightAngle: 0.12,
        leftCurve: 20.0,
        rightCurve: 12.0,
      ),
      accessory: AccessoryPose(),
      motion: FaceMotionPose(scale: 1.015),
    ),

    // 33. puzzled
    AdamEmotion.puzzled: const FacePose(
      emotion: AdamEmotion.puzzled,
      leftEye: EyePose(kind: EyeKind.curious, width: 165.0, height: 225.0),
      rightEye: EyePose(
        kind: EyeKind.scrutinizing,
        width: 150.0,
        height: 195.0,
      ),
      mouth: MouthPose(
        kind: MouthKind.tilted,
        width: 170.0,
        height: 32.0,
        tilt: -0.12,
      ),
      brow: BrowPose(
        leftOffsetY: -16.0,
        rightOffsetY: 4.0,
        leftAngle: -0.22,
        rightAngle: 0.18,
        leftCurve: 22.0,
        rightCurve: 8.0,
      ),
      accessory: AccessoryPose(),
      motion: FaceMotionPose(),
    ),

    // 34. determined
    AdamEmotion.determined: const FacePose(
      emotion: AdamEmotion.determined,
      leftEye: EyePose(
        kind: EyeKind.capsule,
        width: 160.0,
        height: 215.0,
        openness: 0.95,
      ),
      rightEye: EyePose(
        kind: EyeKind.capsule,
        width: 160.0,
        height: 215.0,
        openness: 0.95,
      ),
      mouth: MouthPose(
        kind: MouthKind.pill,
        width: 160.0,
        height: 28.0,
        strokeWidth: 24.0,
      ),
      brow: BrowPose(
        leftOffsetY: -8.0,
        rightOffsetY: -8.0,
        leftAngle: -0.22,
        rightAngle: 0.22,
        leftCurve: 16.0,
        rightCurve: 16.0,
      ),
      accessory: AccessoryPose(),
      motion: FaceMotionPose(scale: 1.015),
    ),

    // 35. skeptical
    AdamEmotion.skeptical: const FacePose(
      emotion: AdamEmotion.skeptical,
      leftEye: EyePose(kind: EyeKind.scrutinizing, width: 150.0, height: 185.0),
      rightEye: EyePose(kind: EyeKind.curious, width: 162.0, height: 220.0),
      mouth: MouthPose(
        kind: MouthKind.tilted,
        width: 165.0,
        height: 30.0,
        tilt: 0.12,
      ),
      brow: BrowPose(
        leftOffsetY: 4.0,
        rightOffsetY: -16.0,
        leftAngle: 0.18,
        rightAngle: -0.2,
        leftCurve: 8.0,
        rightCurve: 22.0,
      ),
      accessory: AccessoryPose(),
      motion: FaceMotionPose(),
    ),

    // 36. amazed
    AdamEmotion.amazed: const FacePose(
      emotion: AdamEmotion.amazed,
      leftEye: EyePose(
        kind: EyeKind.surprisedOval,
        width: 175.0,
        height: 240.0,
        strokeWidth: 28.0,
      ),
      rightEye: EyePose(
        kind: EyeKind.surprisedOval,
        width: 175.0,
        height: 240.0,
        strokeWidth: 28.0,
      ),
      mouth: MouthPose(
        kind: MouthKind.surprisedO,
        width: 100.0,
        height: 110.0,
        strokeWidth: 24.0,
      ),
      brow: BrowPose(
        leftOffsetY: -22.0,
        rightOffsetY: -22.0,
        leftCurve: 28.0,
        rightCurve: 28.0,
      ),
      accessory: AccessoryPose(),
      motion: FaceMotionPose(translateY: -4.0, scale: 1.03),
    ),

    // 37. calm (Mới v2)
    AdamEmotion.calm: const FacePose(
      emotion: AdamEmotion.calm,
      leftEye: EyePose(
        kind: EyeKind.almond,
        width: 155.0,
        height: 100.0,
        openness: 1.0,
      ),
      rightEye: EyePose(
        kind: EyeKind.almond,
        width: 155.0,
        height: 100.0,
        openness: 1.0,
      ),
      mouth: MouthPose(
        kind: MouthKind.smileArc,
        width: 150.0,
        curve: 20.0,
        strokeWidth: 20.0,
      ),
      brow: BrowPose(
        leftOffsetY: -8.0,
        rightOffsetY: -8.0,
        leftCurve: 12.0,
        rightCurve: 12.0,
      ),
      accessory: AccessoryPose(breathOpacity: 1.0),
      motion: FaceMotionPose(translateY: -2.0, scale: 1.01),
    ),

    // 38. listening (Mới v2)
    AdamEmotion.listening: const FacePose(
      emotion: AdamEmotion.listening,
      leftEye: EyePose(
        kind: EyeKind.surprisedOval,
        width: 145.0,
        height: 195.0,
        pupilOffsetX: -26.0,
      ),
      rightEye: EyePose(
        kind: EyeKind.surprisedOval,
        width: 145.0,
        height: 195.0,
        pupilOffsetX: -26.0,
      ),
      mouth: MouthPose(
        kind: MouthKind.smileArc,
        width: 135.0,
        curve: 16.0,
        strokeWidth: 20.0,
      ),
      brow: BrowPose(
        leftOffsetY: -6.0,
        rightOffsetY: -6.0,
        leftCurve: 8.0,
        rightCurve: 8.0,
      ),
      accessory: AccessoryPose(soundWaveOpacity: 1.0),
      motion: FaceMotionPose(translateX: -3.0),
    ),

    // 39. acknowledging (Mới v2)
    AdamEmotion.acknowledging: const FacePose(
      emotion: AdamEmotion.acknowledging,
      leftEye: EyePose(
        kind: EyeKind.happyArc,
        width: 150.0,
        height: 140.0,
        curve: 22.0,
        strokeWidth: 28.0,
      ),
      rightEye: EyePose(
        kind: EyeKind.surprisedOval,
        width: 155.0,
        height: 200.0,
      ),
      mouth: MouthPose(
        kind: MouthKind.smileArc,
        width: 145.0,
        curve: 22.0,
        strokeWidth: 22.0,
      ),
      brow: BrowPose(
        leftOffsetY: -8.0,
        rightOffsetY: -16.0,
        leftCurve: 16.0,
        rightCurve: 20.0,
      ),
      accessory: AccessoryPose(checkMarkOpacity: 1.0),
      motion: FaceMotionPose(translateY: 2.0),
    ),

    // 40. eureka (Mới v2)
    AdamEmotion.eureka: const FacePose(
      emotion: AdamEmotion.eureka,
      leftEye: EyePose(kind: EyeKind.star, width: 165.0, height: 165.0),
      rightEye: EyePose(kind: EyeKind.star, width: 165.0, height: 165.0),
      mouth: MouthPose(
        kind: MouthKind.surprisedO,
        width: 75.0,
        height: 100.0,
        strokeWidth: 22.0,
      ),
      brow: BrowPose(
        leftOffsetY: -22.0,
        rightOffsetY: -22.0,
        leftCurve: 26.0,
        rightCurve: 26.0,
      ),
      accessory: AccessoryPose(lightBulbOpacity: 1.0),
      motion: FaceMotionPose(translateY: -5.0, scale: 1.03),
    ),

    // 41. processing (Mới v2)
    AdamEmotion.processing: const FacePose(
      emotion: AdamEmotion.processing,
      leftEye: EyePose(
        kind: EyeKind.segmentedRing,
        width: 165.0,
        height: 165.0,
        strokeWidth: 20.0,
      ),
      rightEye: EyePose(
        kind: EyeKind.segmentedRing,
        width: 165.0,
        height: 165.0,
        strokeWidth: 20.0,
      ),
      mouth: MouthPose(kind: MouthKind.dots, width: 120.0, height: 22.0),
      brow: BrowPose(leftOffsetY: -8.0, rightOffsetY: -8.0),
      accessory: AccessoryPose(),
      motion: FaceMotionPose(scale: 1.0),
    ),

    // 42. shy (Mới v2)
    AdamEmotion.shy: const FacePose(
      emotion: AdamEmotion.shy,
      leftEye: EyePose(
        kind: EyeKind.surprisedOval,
        width: 130.0,
        height: 175.0,
        pupilOffsetX: 22.0,
        pupilOffsetY: 20.0,
      ),
      rightEye: EyePose(
        kind: EyeKind.surprisedOval,
        width: 130.0,
        height: 175.0,
        pupilOffsetX: -22.0,
        pupilOffsetY: 20.0,
      ),
      mouth: MouthPose(
        kind: MouthKind.wavy,
        width: 110.0,
        height: 25.0,
        curve: 12.0,
      ),
      brow: BrowPose(
        leftOffsetY: 2.0,
        rightOffsetY: 2.0,
        leftAngle: 0.16,
        rightAngle: -0.16,
      ),
      accessory: AccessoryPose(blushOpacity: 0.8),
      motion: FaceMotionPose(translateY: 4.0, scale: 0.98),
    ),

    // 43. embarrassed (Mới v2)
    AdamEmotion.embarrassed: const FacePose(
      emotion: AdamEmotion.embarrassed,
      leftEye: EyePose(
        kind: EyeKind.refusingX,
        width: 155.0,
        height: 155.0,
        strokeWidth: 24.0,
      ),
      rightEye: EyePose(
        kind: EyeKind.refusingX,
        width: 155.0,
        height: 155.0,
        strokeWidth: 24.0,
      ),
      mouth: MouthPose(
        kind: MouthKind.jagged,
        width: 150.0,
        height: 32.0,
        strokeWidth: 20.0,
      ),
      brow: BrowPose(
        leftOffsetY: 6.0,
        rightOffsetY: 6.0,
        leftAngle: 0.22,
        rightAngle: -0.22,
      ),
      accessory: AccessoryPose(blushOpacity: 1.0),
      motion: FaceMotionPose(
        translateY: 3.0,
        shakeAmplitudeX: 3.0,
        shakeFrequency: 6.0,
      ),
    ),

    // 44. fearful (Mới v2)
    AdamEmotion.fearful: const FacePose(
      emotion: AdamEmotion.fearful,
      leftEye: EyePose(
        kind: EyeKind.surprisedOval,
        width: 155.0,
        height: 245.0,
        pupilScale: 0.45,
      ),
      rightEye: EyePose(
        kind: EyeKind.surprisedOval,
        width: 155.0,
        height: 245.0,
        pupilScale: 0.45,
      ),
      mouth: MouthPose(
        kind: MouthKind.jagged,
        width: 140.0,
        height: 28.0,
        strokeWidth: 20.0,
      ),
      brow: BrowPose(
        leftOffsetY: -24.0,
        rightOffsetY: -24.0,
        leftAngle: 0.32,
        rightAngle: -0.32,
      ),
      accessory: AccessoryPose(),
      motion: FaceMotionPose(
        shakeAmplitudeX: 4.0,
        shakeAmplitudeY: 2.0,
        shakeFrequency: 14.0,
      ),
    ),

    // 45. disgusted (Mới v2)
    AdamEmotion.disgusted: const FacePose(
      emotion: AdamEmotion.disgusted,
      leftEye: EyePose(
        kind: EyeKind.scrutinizing,
        width: 150.0,
        height: 135.0,
        openness: 0.68,
      ),
      rightEye: EyePose(
        kind: EyeKind.capsule,
        width: 150.0,
        height: 170.0,
        openness: 0.82,
      ),
      mouth: MouthPose(
        kind: MouthKind.wavy,
        width: 165.0,
        height: 38.0,
        tilt: -0.16,
      ),
      brow: BrowPose(
        leftOffsetY: 9.0,
        rightOffsetY: -7.0,
        leftAngle: 0.26,
        rightAngle: -0.22,
      ),
      accessory: AccessoryPose(noseWrinkleOpacity: 1.0),
      motion: FaceMotionPose(translateY: 2.0, rotation: -0.02),
    ),

    // 46. bored (Mới v2)
    AdamEmotion.bored: const FacePose(
      emotion: AdamEmotion.bored,
      leftEye: EyePose(
        kind: EyeKind.heavyLid,
        width: 155.0,
        height: 160.0,
        pupilOffsetY: 22.0,
      ),
      rightEye: EyePose(
        kind: EyeKind.heavyLid,
        width: 155.0,
        height: 160.0,
        pupilOffsetY: 22.0,
      ),
      mouth: MouthPose(
        kind: MouthKind.flatLine,
        width: 145.0,
        height: 8.0,
        strokeWidth: 20.0,
      ),
      brow: BrowPose(leftOffsetY: 7.0, rightOffsetY: 7.0, width: 66.0),
      accessory: AccessoryPose(),
      motion: FaceMotionPose(translateY: 3.0),
    ),

    // 47. mischievous (Mới v2)
    AdamEmotion.mischievous: const FacePose(
      emotion: AdamEmotion.mischievous,
      leftEye: EyePose(kind: EyeKind.triangular, width: 165.0, height: 125.0),
      rightEye: EyePose(kind: EyeKind.triangular, width: 165.0, height: 125.0),
      mouth: MouthPose(
        kind: MouthKind.openSmile,
        width: 180.0,
        height: 65.0,
        hasFang: true,
        tilt: -0.08,
      ),
      brow: BrowPose(
        leftOffsetY: -14.0,
        rightOffsetY: 5.0,
        leftAngle: -0.28,
        rightAngle: 0.16,
      ),
      accessory: AccessoryPose(),
      motion: FaceMotionPose(translateY: -2.0, rotation: 0.025),
    ),

    // 48. laughing (Mới v2)
    AdamEmotion.laughing: const FacePose(
      emotion: AdamEmotion.laughing,
      leftEye: EyePose(
        kind: EyeKind.happyArc,
        width: 165.0,
        height: 170.0,
        curve: 36.0,
        strokeWidth: 32.0,
      ),
      rightEye: EyePose(
        kind: EyeKind.happyArc,
        width: 165.0,
        height: 170.0,
        curve: 36.0,
        strokeWidth: 32.0,
      ),
      mouth: MouthPose(kind: MouthKind.openSmile, width: 235.0, height: 105.0),
      brow: BrowPose(
        leftOffsetY: 10.0,
        rightOffsetY: 10.0,
        leftCurve: 26.0,
        rightCurve: 26.0,
      ),
      accessory: AccessoryPose(laughterRaysOpacity: 1.0),
      motion: FaceMotionPose(
        translateY: -6.0,
        shakeAmplitudeY: 5.0,
        shakeFrequency: 8.0,
        scale: 1.03,
      ),
    ),

    // 49. cautious (Mới v2)
    AdamEmotion.cautious: const FacePose(
      emotion: AdamEmotion.cautious,
      leftEye: EyePose(
        kind: EyeKind.surprisedOval,
        width: 160.0,
        height: 185.0,
        pupilOffsetX: 18.0,
      ),
      rightEye: EyePose(
        kind: EyeKind.happyArc,
        width: 145.0,
        height: 50.0,
        curve: 12.0,
        strokeWidth: 26.0,
      ),
      mouth: MouthPose(
        kind: MouthKind.surprisedO,
        width: 58.0,
        height: 78.0,
        offsetX: 32.0,
      ),
      brow: BrowPose(
        leftOffsetY: -15.0,
        rightOffsetY: 7.0,
        leftAngle: -0.19,
        rightAngle: 0.23,
      ),
      accessory: AccessoryPose(),
      motion: FaceMotionPose(translateX: 3.0, scale: 0.99),
    ),

    // 50. overloaded (Mới v2)
    AdamEmotion.overloaded: const FacePose(
      emotion: AdamEmotion.overloaded,
      leftEye: EyePose(
        kind: EyeKind.glitch,
        width: 165.0,
        height: 145.0,
        strokeWidth: 22.0,
      ),
      rightEye: EyePose(
        kind: EyeKind.glitch,
        width: 165.0,
        height: 145.0,
        strokeWidth: 22.0,
      ),
      mouth: MouthPose(
        kind: MouthKind.jagged,
        width: 185.0,
        height: 38.0,
        strokeWidth: 22.0,
      ),
      brow: BrowPose(
        leftOffsetY: -6.0,
        rightOffsetY: 9.0,
        leftAngle: 0.22,
        rightAngle: -0.26,
      ),
      accessory: AccessoryPose(glitchBlocksOpacity: 1.0),
      motion: FaceMotionPose(
        shakeAmplitudeX: 6.0,
        shakeAmplitudeY: 4.0,
        shakeFrequency: 16.0,
      ),
    ),
  };

  static FacePose get(AdamEmotion emotion) {
    final pose = poses[emotion];
    if (pose == null) {
      return poses[AdamEmotion.normal]!;
    }
    return pose;
  }
}
