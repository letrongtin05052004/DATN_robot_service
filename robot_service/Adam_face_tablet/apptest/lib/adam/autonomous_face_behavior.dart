import 'dart:math' as math;
import 'adam_emotion.dart';

/// Ngữ cảnh hoạt động của Robot ADAM (lấy cảm hứng từ Xiaozhi)
enum FaceActivityContext { idle, listening, thinking, speaking }

/// Ngữ cảnh hiện diện xã hội của người dùng qua camera
enum FacePresenceContext { absent, present }

/// Ngữ cảnh cảm xúc người dùng nhận từ camera (đã chuẩn hóa qua backend)
enum UserAffectContext {
  neutral,
  happy,
  sad,
  angry,
  surprise,
  fear,
  disgust;

  static UserAffectContext fromString(String? raw) {
    if (raw == null) return UserAffectContext.neutral;
    final normalized = raw.trim().toLowerCase();
    switch (normalized) {
      case 'happy':
      case 'joy':
      case 'joyful':
      case 'pleased':
      case 'smiling':
        return UserAffectContext.happy;
      case 'sad':
      case 'sorrow':
      case 'unhappy':
      case 'crying':
      case 'depressed':
        return UserAffectContext.sad;
      case 'angry':
      case 'anger':
      case 'mad':
      case 'furious':
      case 'annoyed':
        return UserAffectContext.angry;
      case 'surprise':
      case 'surprised':
      case 'astonished':
        return UserAffectContext.surprise;
      case 'fear':
      case 'scared':
      case 'fearful':
      case 'frightened':
        return UserAffectContext.fear;
      case 'disgust':
      case 'disgusted':
        return UserAffectContext.disgust;
      case 'neutral':
      case 'calm':
      case 'normal':
      default:
        return UserAffectContext.neutral;
    }
  }
}

/// Quyết định hành vi tự chủ cho khuôn mặt
class FaceBehaviorDecision {
  final AdamEmotion emotion;
  final Duration holdDuration;

  const FaceBehaviorDecision({
    required this.emotion,
    required this.holdDuration,
  });

  @override
  String toString() =>
      'FaceBehaviorDecision(emotion: $emotion, holdDuration: ${holdDuration.inMilliseconds}ms)';
}

/// Cấu hình mục emotion và trọng số
class EmotionWeight {
  final AdamEmotion emotion;
  final int weight;

  const EmotionWeight(this.emotion, this.weight);
}

/// Bộ điều phối chính sách hành vi tự chủ cho khuôn mặt ADAM
class AutonomousFaceBehavior {
  final math.Random _random;

  /// Các cảm xúc tiêu cực / mạnh bị cấm tự phát ngẫu nhiên trên toàn bộ palette (6 restricted emotions)
  static const Set<AdamEmotion> excludedNegativeEmotions = {
    AdamEmotion.angry,
    AdamEmotion.superAngry,
    AdamEmotion.crying,
    AdamEmotion.eyeRoll,
    AdamEmotion.dizzy,
    AdamEmotion.sweating,
  };

  /// Biểu cảm phản hồi xã hội nhẹ một lần khi vừa nhận diện người dùng, phụ thuộc vào affect người dùng.
  /// Thân thiện chào đón với neutral/happy/surprise; đồng cảm với sad; trấn an với angry/fear/disgust.
  AdamEmotion acknowledgementEmotionFor(UserAffectContext userAffect) {
    switch (userAffect) {
      case UserAffectContext.happy:
      case UserAffectContext.neutral:
      case UserAffectContext.surprise:
        return AdamEmotion.welcoming;
      case UserAffectContext.sad:
        return AdamEmotion.empathetic;
      case UserAffectContext.angry:
      case UserAffectContext.fear:
      case UserAffectContext.disgust:
        return AdamEmotion.reassuring;
    }
  }

  /// Biểu cảm phản hồi xã hội nhẹ một lần khi vừa nhận diện người dùng (tương thích ngược)
  AdamEmotion get faceAcknowledgementEmotion => AdamEmotion.welcoming;

  /// Biểu cảm nhập cảnh (entry expression) theo activity, presence và affect người dùng.
  /// Xuất hiện ngay lập tức khi activity hoặc affect đổi, tạo tương tác xã hội tức thì.
  AdamEmotion? entryEmotionFor(
    FaceActivityContext activity, {
    FacePresenceContext presence = FacePresenceContext.present,
    UserAffectContext userAffect = UserAffectContext.neutral,
  }) {
    if (presence == FacePresenceContext.absent ||
        activity == FaceActivityContext.idle) {
      return null;
    }

    switch (activity) {
      case FaceActivityContext.listening:
        switch (userAffect) {
          case UserAffectContext.sad:
            return AdamEmotion.empathetic;
          case UserAffectContext.angry:
          case UserAffectContext.fear:
          case UserAffectContext.disgust:
            return AdamEmotion.reassuring;
          case UserAffectContext.neutral:
          case UserAffectContext.happy:
          case UserAffectContext.surprise:
            return AdamEmotion.attentive;
        }

      case FaceActivityContext.thinking:
        return AdamEmotion.focused;

      case FaceActivityContext.speaking:
        switch (userAffect) {
          case UserAffectContext.neutral:
            return AdamEmotion.explaining;
          case UserAffectContext.happy:
            return AdamEmotion.encouraging;
          case UserAffectContext.surprise:
            return AdamEmotion.celebrating;
          case UserAffectContext.sad:
            return AdamEmotion.empathetic;
          case UserAffectContext.angry:
          case UserAffectContext.fear:
          case UserAffectContext.disgust:
            return AdamEmotion.reassuring;
        }

      case FaceActivityContext.idle:
        return null;
    }
  }

  AutonomousFaceBehavior({math.Random? random})
    : _random = random ?? math.Random();

  /// Trọng số bảng biểu cảm thân thiện theo từng trạng thái hội thoại, sự hiện diện và affect người dùng
  static Map<
    (FaceActivityContext, FacePresenceContext, UserAffectContext),
    List<EmotionWeight>
  >
  get paletteMap => _paletteMap;

  static const Map<
    (FaceActivityContext, FacePresenceContext, UserAffectContext),
    List<EmotionWeight>
  >
  _paletteMap = {
    // -------------------------------------------------------------
    // ABSENT PRESENCE (Nghỉ ngơi độc lập, không phụ thuộc affect stale)
    // -------------------------------------------------------------
    (
      FaceActivityContext.speaking,
      FacePresenceContext.absent,
      UserAffectContext.neutral,
    ): [
      EmotionWeight(AdamEmotion.explaining, 25),
      EmotionWeight(AdamEmotion.normal, 20),
      EmotionWeight(AdamEmotion.happy, 20),
      EmotionWeight(AdamEmotion.encouraging, 15),
      EmotionWeight(AdamEmotion.calm, 10),
      EmotionWeight(AdamEmotion.relieved, 10),
    ],
    (
      FaceActivityContext.listening,
      FacePresenceContext.absent,
      UserAffectContext.neutral,
    ): [
      EmotionWeight(AdamEmotion.attentive, 30),
      EmotionWeight(AdamEmotion.normal, 25),
      EmotionWeight(AdamEmotion.listening, 20),
      EmotionWeight(AdamEmotion.scrutinizing, 15),
      EmotionWeight(AdamEmotion.calm, 10),
    ],
    (
      FaceActivityContext.thinking,
      FacePresenceContext.absent,
      UserAffectContext.neutral,
    ): [
      EmotionWeight(AdamEmotion.focused, 30),
      EmotionWeight(AdamEmotion.thinking, 25),
      EmotionWeight(AdamEmotion.processing, 20),
      EmotionWeight(AdamEmotion.puzzled, 15),
      EmotionWeight(AdamEmotion.scrutinizing, 10),
    ],
    (
      FaceActivityContext.idle,
      FacePresenceContext.absent,
      UserAffectContext.neutral,
    ): [
      EmotionWeight(AdamEmotion.sleepy, 50),
      EmotionWeight(AdamEmotion.normal, 20),
      EmotionWeight(AdamEmotion.calm, 15),
      EmotionWeight(AdamEmotion.bored, 15),
    ],

    // -------------------------------------------------------------
    // PRESENT: NEUTRAL
    // -------------------------------------------------------------
    (
      FaceActivityContext.speaking,
      FacePresenceContext.present,
      UserAffectContext.neutral,
    ): [
      EmotionWeight(AdamEmotion.explaining, 25),
      EmotionWeight(AdamEmotion.friendly, 20),
      EmotionWeight(AdamEmotion.encouraging, 15),
      EmotionWeight(AdamEmotion.normal, 15),
      EmotionWeight(AdamEmotion.calm, 15),
      EmotionWeight(AdamEmotion.happy, 10),
    ],
    (
      FaceActivityContext.listening,
      FacePresenceContext.present,
      UserAffectContext.neutral,
    ): [
      EmotionWeight(AdamEmotion.listening, 25),
      EmotionWeight(AdamEmotion.attentive, 25),
      EmotionWeight(AdamEmotion.acknowledging, 20),
      EmotionWeight(AdamEmotion.focused, 15),
      EmotionWeight(AdamEmotion.normal, 15),
    ],
    (
      FaceActivityContext.thinking,
      FacePresenceContext.present,
      UserAffectContext.neutral,
    ): [
      EmotionWeight(AdamEmotion.focused, 20),
      EmotionWeight(AdamEmotion.thinking, 20),
      EmotionWeight(AdamEmotion.processing, 15),
      EmotionWeight(AdamEmotion.puzzled, 15),
      EmotionWeight(AdamEmotion.determined, 10),
      EmotionWeight(AdamEmotion.scrutinizing, 10),
      EmotionWeight(AdamEmotion.overloaded, 10),
    ],
    (
      FaceActivityContext.idle,
      FacePresenceContext.present,
      UserAffectContext.neutral,
    ): [
      EmotionWeight(AdamEmotion.welcoming, 25),
      EmotionWeight(AdamEmotion.friendly, 20),
      EmotionWeight(AdamEmotion.normal, 20),
      EmotionWeight(AdamEmotion.calm, 15),
      EmotionWeight(AdamEmotion.happy, 10),
      EmotionWeight(AdamEmotion.attentive, 10),
    ],

    // -------------------------------------------------------------
    // PRESENT: HAPPY (Tăng nụ cười, khích lệ, chúc mừng, đón chào)
    // -------------------------------------------------------------
    (
      FaceActivityContext.speaking,
      FacePresenceContext.present,
      UserAffectContext.happy,
    ): [
      EmotionWeight(AdamEmotion.celebrating, 25),
      EmotionWeight(AdamEmotion.laughing, 20),
      EmotionWeight(AdamEmotion.enthusiastic, 20),
      EmotionWeight(AdamEmotion.encouraging, 15),
      EmotionWeight(AdamEmotion.mischievous, 10),
      EmotionWeight(AdamEmotion.playful, 10),
    ],
    (
      FaceActivityContext.listening,
      FacePresenceContext.present,
      UserAffectContext.happy,
    ): [
      EmotionWeight(AdamEmotion.happy, 20),
      EmotionWeight(AdamEmotion.acknowledging, 20),
      EmotionWeight(AdamEmotion.listening, 20),
      EmotionWeight(AdamEmotion.grateful, 15),
      EmotionWeight(AdamEmotion.shy, 10),
      EmotionWeight(AdamEmotion.attentive, 10),
      EmotionWeight(AdamEmotion.playful, 5),
    ],
    (
      FaceActivityContext.thinking,
      FacePresenceContext.present,
      UserAffectContext.happy,
    ): [
      EmotionWeight(AdamEmotion.eureka, 25),
      EmotionWeight(AdamEmotion.encouraging, 25),
      EmotionWeight(AdamEmotion.focused, 20),
      EmotionWeight(AdamEmotion.determined, 15),
      EmotionWeight(AdamEmotion.amazed, 15),
    ],
    (
      FaceActivityContext.idle,
      FacePresenceContext.present,
      UserAffectContext.happy,
    ): [
      EmotionWeight(AdamEmotion.happy, 25),
      EmotionWeight(AdamEmotion.celebrating, 20),
      EmotionWeight(AdamEmotion.bigSmile, 20),
      EmotionWeight(AdamEmotion.welcoming, 15),
      EmotionWeight(AdamEmotion.winking, 10),
      EmotionWeight(AdamEmotion.laughing, 10),
    ],

    // -------------------------------------------------------------
    // PRESENT: SAD (Đồng cảm, ân cần: empathetic, reassuring, listening)
    // -------------------------------------------------------------
    (
      FaceActivityContext.speaking,
      FacePresenceContext.present,
      UserAffectContext.sad,
    ): [
      EmotionWeight(AdamEmotion.empathetic, 30),
      EmotionWeight(AdamEmotion.reassuring, 25),
      EmotionWeight(AdamEmotion.calm, 20),
      EmotionWeight(AdamEmotion.hopeful, 15),
      EmotionWeight(AdamEmotion.relieved, 10),
    ],
    (
      FaceActivityContext.listening,
      FacePresenceContext.present,
      UserAffectContext.sad,
    ): [
      EmotionWeight(AdamEmotion.empathetic, 30),
      EmotionWeight(AdamEmotion.listening, 25),
      EmotionWeight(AdamEmotion.attentive, 20),
      EmotionWeight(AdamEmotion.reassuring, 15),
      EmotionWeight(AdamEmotion.sad, 10),
    ],
    (
      FaceActivityContext.thinking,
      FacePresenceContext.present,
      UserAffectContext.sad,
    ): [
      EmotionWeight(AdamEmotion.calm, 30),
      EmotionWeight(AdamEmotion.focused, 25),
      EmotionWeight(AdamEmotion.empathetic, 20),
      EmotionWeight(AdamEmotion.reassuring, 15),
      EmotionWeight(AdamEmotion.processing, 10),
    ],
    (
      FaceActivityContext.idle,
      FacePresenceContext.present,
      UserAffectContext.sad,
    ): [
      EmotionWeight(AdamEmotion.reassuring, 30),
      EmotionWeight(AdamEmotion.empathetic, 25),
      EmotionWeight(AdamEmotion.calm, 20),
      EmotionWeight(AdamEmotion.relieved, 15),
      EmotionWeight(AdamEmotion.scrutinizing, 10),
    ],

    // -------------------------------------------------------------
    // PRESENT: ANGRY (Trấn an, nhã nhặn, tôn trọng, giải tỏa)
    // -------------------------------------------------------------
    (
      FaceActivityContext.speaking,
      FacePresenceContext.present,
      UserAffectContext.angry,
    ): [
      EmotionWeight(AdamEmotion.reassuring, 35),
      EmotionWeight(AdamEmotion.calm, 25),
      EmotionWeight(AdamEmotion.explaining, 20),
      EmotionWeight(AdamEmotion.cautious, 10),
      EmotionWeight(AdamEmotion.embarrassed, 10),
    ],
    (
      FaceActivityContext.listening,
      FacePresenceContext.present,
      UserAffectContext.angry,
    ): [
      EmotionWeight(AdamEmotion.reassuring, 35),
      EmotionWeight(AdamEmotion.listening, 25),
      EmotionWeight(AdamEmotion.attentive, 20),
      EmotionWeight(AdamEmotion.cautious, 10),
      EmotionWeight(AdamEmotion.scrutinizing, 10),
    ],
    (
      FaceActivityContext.thinking,
      FacePresenceContext.present,
      UserAffectContext.angry,
    ): [
      EmotionWeight(AdamEmotion.calm, 30),
      EmotionWeight(AdamEmotion.focused, 25),
      EmotionWeight(AdamEmotion.reassuring, 20),
      EmotionWeight(AdamEmotion.processing, 15),
      EmotionWeight(AdamEmotion.speechless, 10),
    ],
    (
      FaceActivityContext.idle,
      FacePresenceContext.present,
      UserAffectContext.angry,
    ): [
      EmotionWeight(AdamEmotion.reassuring, 25),
      EmotionWeight(AdamEmotion.calm, 20),
      EmotionWeight(AdamEmotion.normal, 15),
      EmotionWeight(AdamEmotion.scrutinizing, 15),
      EmotionWeight(AdamEmotion.thinking, 15),
      EmotionWeight(AdamEmotion.cautious, 10),
    ],

    // -------------------------------------------------------------
    // PRESENT: DISGUST (Nhã nhặn, thấu cảm, giải tỏa khó chịu)
    // -------------------------------------------------------------
    (
      FaceActivityContext.speaking,
      FacePresenceContext.present,
      UserAffectContext.disgust,
    ): [
      EmotionWeight(AdamEmotion.reassuring, 30),
      EmotionWeight(AdamEmotion.calm, 25),
      EmotionWeight(AdamEmotion.empathetic, 20),
      EmotionWeight(AdamEmotion.explaining, 15),
      EmotionWeight(AdamEmotion.cautious, 10),
    ],
    (
      FaceActivityContext.listening,
      FacePresenceContext.present,
      UserAffectContext.disgust,
    ): [
      EmotionWeight(AdamEmotion.reassuring, 35),
      EmotionWeight(AdamEmotion.listening, 25),
      EmotionWeight(AdamEmotion.attentive, 20),
      EmotionWeight(AdamEmotion.refusing, 10),
      EmotionWeight(AdamEmotion.cautious, 10),
    ],
    (
      FaceActivityContext.thinking,
      FacePresenceContext.present,
      UserAffectContext.disgust,
    ): [
      EmotionWeight(AdamEmotion.focused, 25),
      EmotionWeight(AdamEmotion.calm, 20),
      EmotionWeight(AdamEmotion.reassuring, 20),
      EmotionWeight(AdamEmotion.processing, 15),
      EmotionWeight(AdamEmotion.disgusted, 10),
      EmotionWeight(AdamEmotion.speechless, 10),
    ],
    (
      FaceActivityContext.idle,
      FacePresenceContext.present,
      UserAffectContext.disgust,
    ): [
      EmotionWeight(AdamEmotion.reassuring, 35),
      EmotionWeight(AdamEmotion.calm, 25),
      EmotionWeight(AdamEmotion.normal, 20),
      EmotionWeight(AdamEmotion.attentive, 20),
    ],

    // -------------------------------------------------------------
    // PRESENT: SURPRISE (Tương tác tích cực: celebrating, amazed, curious, eureka)
    // -------------------------------------------------------------
    (
      FaceActivityContext.speaking,
      FacePresenceContext.present,
      UserAffectContext.surprise,
    ): [
      EmotionWeight(AdamEmotion.amazed, 25),
      EmotionWeight(AdamEmotion.eureka, 25),
      EmotionWeight(AdamEmotion.celebrating, 20),
      EmotionWeight(AdamEmotion.explaining, 15),
      EmotionWeight(AdamEmotion.enthusiastic, 15),
    ],
    (
      FaceActivityContext.listening,
      FacePresenceContext.present,
      UserAffectContext.surprise,
    ): [
      EmotionWeight(AdamEmotion.surprised, 25),
      EmotionWeight(AdamEmotion.eureka, 20),
      EmotionWeight(AdamEmotion.listening, 20),
      EmotionWeight(AdamEmotion.attentive, 20),
      EmotionWeight(AdamEmotion.curious, 15),
    ],
    (
      FaceActivityContext.thinking,
      FacePresenceContext.present,
      UserAffectContext.surprise,
    ): [
      EmotionWeight(AdamEmotion.puzzled, 25),
      EmotionWeight(AdamEmotion.skeptical, 25),
      EmotionWeight(AdamEmotion.eureka, 20),
      EmotionWeight(AdamEmotion.focused, 15),
      EmotionWeight(AdamEmotion.curious, 15),
    ],
    (
      FaceActivityContext.idle,
      FacePresenceContext.present,
      UserAffectContext.surprise,
    ): [
      EmotionWeight(AdamEmotion.surprised, 25),
      EmotionWeight(AdamEmotion.happy, 20),
      EmotionWeight(AdamEmotion.eureka, 20),
      EmotionWeight(AdamEmotion.welcoming, 20),
      EmotionWeight(AdamEmotion.celebrating, 15),
    ],

    // -------------------------------------------------------------
    // PRESENT: FEAR (Trấn an, ấm áp: reassuring, hopeful, calm)
    // -------------------------------------------------------------
    (
      FaceActivityContext.speaking,
      FacePresenceContext.present,
      UserAffectContext.fear,
    ): [
      EmotionWeight(AdamEmotion.reassuring, 30),
      EmotionWeight(AdamEmotion.calm, 25),
      EmotionWeight(AdamEmotion.hopeful, 20),
      EmotionWeight(AdamEmotion.empathetic, 15),
      EmotionWeight(AdamEmotion.cautious, 10),
    ],
    (
      FaceActivityContext.listening,
      FacePresenceContext.present,
      UserAffectContext.fear,
    ): [
      EmotionWeight(AdamEmotion.reassuring, 30),
      EmotionWeight(AdamEmotion.listening, 25),
      EmotionWeight(AdamEmotion.attentive, 20),
      EmotionWeight(AdamEmotion.empathetic, 15),
      EmotionWeight(AdamEmotion.cautious, 10),
    ],
    (
      FaceActivityContext.thinking,
      FacePresenceContext.present,
      UserAffectContext.fear,
    ): [
      EmotionWeight(AdamEmotion.reassuring, 30),
      EmotionWeight(AdamEmotion.calm, 25),
      EmotionWeight(AdamEmotion.focused, 20),
      EmotionWeight(AdamEmotion.hopeful, 15),
      EmotionWeight(AdamEmotion.processing, 10),
    ],
    (
      FaceActivityContext.idle,
      FacePresenceContext.present,
      UserAffectContext.fear,
    ): [
      EmotionWeight(AdamEmotion.reassuring, 25),
      EmotionWeight(AdamEmotion.calm, 20),
      EmotionWeight(AdamEmotion.empathetic, 20),
      EmotionWeight(AdamEmotion.normal, 15),
      EmotionWeight(AdamEmotion.hopeful, 10),
      EmotionWeight(AdamEmotion.fearful, 10),
    ],
  };

  /// Dải thời gian giữ biểu cảm (min, max) theo từng activity và presence (mili-giây)
  static const Map<(FaceActivityContext, FacePresenceContext), (int, int)>
  _durationRanges = {
    (FaceActivityContext.speaking, FacePresenceContext.present): (2000, 4000),
    (FaceActivityContext.speaking, FacePresenceContext.absent): (2000, 4000),
    (FaceActivityContext.listening, FacePresenceContext.present): (4000, 7000),
    (FaceActivityContext.listening, FacePresenceContext.absent): (4000, 6500),
    (FaceActivityContext.thinking, FacePresenceContext.present): (3000, 5000),
    (FaceActivityContext.thinking, FacePresenceContext.absent): (3000, 5000),
    (FaceActivityContext.idle, FacePresenceContext.present): (4000, 7500),
    (FaceActivityContext.idle, FacePresenceContext.absent): (5000, 9000),
  };

  /// Lấy danh sách emotion hợp lệ cho một ngữ cảnh hoạt động, hiện diện và affect
  List<AdamEmotion> getPaletteFor(
    FaceActivityContext activity, {
    FacePresenceContext presence = FacePresenceContext.present,
    UserAffectContext userAffect = UserAffectContext.neutral,
  }) {
    final effectiveAffect = presence == FacePresenceContext.absent
        ? UserAffectContext.neutral
        : userAffect;

    final list =
        _paletteMap[(activity, presence, effectiveAffect)] ??
        _paletteMap[(activity, presence, UserAffectContext.neutral)] ??
        _paletteMap[(
          FaceActivityContext.idle,
          FacePresenceContext.present,
          UserAffectContext.neutral,
        )]!;
    return list.map((e) => e.emotion).toList();
  }

  /// Kiểm tra một emotion có hợp lệ trong ngữ cảnh hoạt động, hiện diện và affect hiện tại không
  bool isEmotionValid({
    required FaceActivityContext activity,
    FacePresenceContext presence = FacePresenceContext.present,
    UserAffectContext userAffect = UserAffectContext.neutral,
    required AdamEmotion emotion,
  }) {
    return getPaletteFor(
      activity,
      presence: presence,
      userAffect: userAffect,
    ).contains(emotion);
  }

  /// Lấy dải thời gian giữ (minMs, maxMs) cho một ngữ cảnh
  (int, int) getDurationRangeFor(
    FaceActivityContext activity, {
    FacePresenceContext presence = FacePresenceContext.present,
    UserAffectContext userAffect = UserAffectContext.neutral,
  }) {
    // Ngữ cảnh ngạc nhiên cho dải thời gian ngắn hơn để phản hồi biểu cảm tự nhiên
    if (presence == FacePresenceContext.present &&
        userAffect == UserAffectContext.surprise) {
      if (activity == FaceActivityContext.idle ||
          activity == FaceActivityContext.listening) {
        return (2500, 4500);
      }
    }

    return _durationRanges[(activity, presence)] ??
        _durationRanges[(
          FaceActivityContext.idle,
          FacePresenceContext.present,
        )]!;
  }

  /// Ra quyết định biểu cảm tiếp theo kèm thời gian giữ
  /// Áp dụng:
  /// 1. Lọc bảng màu thân thiện theo ngữ cảnh hoạt động, hiện diện camera & affect người dùng
  /// 2. Loại trừ biểu cảm hiện tại (anti-repeat) nếu còn lựa chọn khác
  /// 3. Chọn theo trọng số ngẫu nhiên
  /// 4. Sinh thời gian giữ biến thiên trong dải cho phép
  FaceBehaviorDecision nextDecision({
    required FaceActivityContext activity,
    FacePresenceContext presence = FacePresenceContext.present,
    UserAffectContext userAffect = UserAffectContext.neutral,
    required AdamEmotion currentEmotion,
  }) {
    final effectiveAffect = presence == FacePresenceContext.absent
        ? UserAffectContext.neutral
        : userAffect;

    final palette =
        _paletteMap[(activity, presence, effectiveAffect)] ??
        _paletteMap[(activity, presence, UserAffectContext.neutral)] ??
        _paletteMap[(
          FaceActivityContext.idle,
          FacePresenceContext.present,
          UserAffectContext.neutral,
        )]!;

    // Anti-repeat: loại bỏ emotion hiện tại nếu có nhiều hơn 1 lựa chọn
    var candidates = palette.where((e) => e.emotion != currentEmotion).toList();
    if (candidates.isEmpty) {
      candidates = palette;
    }

    final totalWeight = candidates.fold<int>(0, (sum, e) => sum + e.weight);
    final chosenWeight = _random.nextInt(totalWeight);

    var accumulated = 0;
    AdamEmotion chosenEmotion = candidates.first.emotion;
    for (final candidate in candidates) {
      accumulated += candidate.weight;
      if (chosenWeight < accumulated) {
        chosenEmotion = candidate.emotion;
        break;
      }
    }

    final (minMs, maxMs) = getDurationRangeFor(
      activity,
      presence: presence,
      userAffect: userAffect,
    );
    final durationSpread = maxMs - minMs;
    final holdMs =
        minMs + (durationSpread > 0 ? _random.nextInt(durationSpread) : 0);

    return FaceBehaviorDecision(
      emotion: chosenEmotion,
      holdDuration: Duration(milliseconds: holdMs),
    );
  }

  /// Tính toán micro-saccade offset ngẫu nhiên cho ánh mắt
  (double, double) nextMicroSaccade() {
    // Micro-saccade là rung động mắt rất nhỏ tự nhiên [-0.04, 0.04]
    final dx = (_random.nextDouble() * 0.08) - 0.04;
    final dy = (_random.nextDouble() * 0.06) - 0.03;
    return (dx, dy);
  }

  /// Tính toán mục tiêu gaze tự chủ khi không có mặt người
  (double, double) nextAutonomousGazeTarget() {
    // Gaze liếc nhẹ quanh trung tâm [-0.25, 0.25] theo trục X, [-0.15, 0.15] theo trục Y
    final tx = (_random.nextDouble() * 0.5) - 0.25;
    final ty = (_random.nextDouble() * 0.3) - 0.15;
    return (tx, ty);
  }

  /// Khoảng thời gian cho lần đổi gaze tự chủ tiếp theo (2.0s -> 4.5s)
  Duration nextAutonomousGazeDuration() {
    final ms = 2000 + _random.nextInt(2500);
    return Duration(milliseconds: ms);
  }

  /// Khoảng thời gian giữa các lần chớp mắt (2.5s -> 5.5s) kèm cờ chớp kép
  (Duration, bool) nextBlinkSchedule() {
    final ms = 2500 + _random.nextInt(3000);
    // 15% khả năng chớp kép (double blink)
    final isDouble = _random.nextDouble() < 0.15;
    return (Duration(milliseconds: ms), isDouble);
  }
}
