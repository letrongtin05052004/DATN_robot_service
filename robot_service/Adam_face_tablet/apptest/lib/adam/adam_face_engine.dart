import 'dart:async';
import 'dart:math' as math;
import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'adam_emotion.dart';
import 'autonomous_face_behavior.dart';
import 'emotion_transition.dart';
import 'face_pose.dart';

/// ADAM Face Engine trung tâm điều khiển toàn bộ biểu cảm & animation của Robot ADAM.
/// Hỗ trợ điều phối hành vi tự chủ theo ngữ cảnh (idle, listening, thinking, speaking),
/// semantic emotion lease từ backend, chuyển đổi hình học mượt mà (parametric facial rig)
/// và cử động mắt/miệng/lông mày độc lập.
class AdamFaceEngine extends ChangeNotifier {
  /// Hạn định lease tối đa cho SWEATING (explicit/demo)
  static const Duration maxSweatingLeaseDuration = Duration(seconds: 2);

  final AutonomousFaceBehavior _behavior;
  final Duration _backendLeaseDuration;
  final Duration _sweatingLeaseDuration;
  final Duration? _defaultTransitionDuration;
  final Duration _faceGraceDuration;
  final Duration _acknowledgementCooldown;
  final Duration? _idleSleepDuration;
  final Duration? _idlePeekDuration;

  Duration get sweatingLeaseDuration => _sweatingLeaseDuration;

  FaceActivityContext _activityContext = FaceActivityContext.idle;
  FacePresenceContext _presenceContext = FacePresenceContext.absent;
  UserAffectContext _userAffect = UserAffectContext.neutral;
  AdamEmotion _currentEmotion = AdamEmotion.normal;
  AdamEmotion? _previousEmotion;
  double _transitionProgress = 1.0;
  String _currentAnimationId = 'NORMAL';

  FacePose _currentPose = FacePoseLibrary.get(AdamEmotion.normal);
  EmotionTransition? _activeTransition;

  AdamEmotion? _backendEmotion;
  Timer? _backendLeaseTimer;
  Timer? _transientCueTimer;
  Timer? _autonomousEmotionTimer;
  Timer? _transitionTimer;
  Timer? _presenceGraceTimer;
  Timer? _idleSleepCycleTimer;
  Timer? _idlePeekMotionTimer;
  int _idleSleepGeneration = 0;
  bool _isPeeking = false;
  List<Offset> _peekGlances = [];
  DateTime? _lastAcknowledgementTime;
  int _currentChoreographyGeneration = 0;
  String? _currentChoreographyTurnId;
  Timer? _choreographyStepTimer;
  bool _isExecutingChoreography = false;

  bool _isBlinking = false;
  Timer? _blinkTimer;

  bool _isSpeaking = false;
  double _mouthOpenness = 0.0;
  Timer? _mouthTimer;
  int _mouthEnvelopePhase = 0; // 0: attack, 1: hold, 2: release, 3: pause
  int _mouthPhaseRemainingMs = 0;
  double _mouthTargetPeak = 0.75;
  final math.Random _random;

  double _gazeX = 0.0;
  double _gazeY = 0.0;
  double _gazeTargetX = 0.0;
  double _gazeTargetY = 0.0;
  double _lastRawGazeX = 0.0;
  double _lastRawGazeY = 0.0;
  double _microSaccadeX = 0.0;
  double _microSaccadeY = 0.0;
  bool _isTrackingFace = false;
  int? _lastGazeLatencyMs;
  Timer? _gazeAnimationTimer;
  Timer? _gazeHoldTimer;
  Timer? _autonomousGazeTimer;
  Timer? _microSaccadeTimer;

  bool _debugMode = kDebugMode;
  bool _isDisposed = false;

  // Metrics hiệu năng cho Debug Mode
  double _fps = 60.0;
  double _animationProgress = 0.0;
  Size _canvasSize = const Size(1152, 720);

  // FPS calculation helper
  int _frameCount = 0;
  DateTime _lastFpsCheck = DateTime.now();

  // Public Getters
  FaceActivityContext get activityContext => _activityContext;
  FacePresenceContext get presenceContext => _presenceContext;
  UserAffectContext get userAffect => _userAffect;
  bool get isFacePresent => _presenceContext == FacePresenceContext.present;
  bool get isPresenceGraceTimerActive => _presenceGraceTimer?.isActive ?? false;
  DateTime? get lastAcknowledgementTime => _lastAcknowledgementTime;
  Duration get faceGraceDuration => _faceGraceDuration;
  Duration get acknowledgementCooldown => _acknowledgementCooldown;
  AdamEmotion get currentEmotion => _currentEmotion;
  AdamEmotion? get previousEmotion => _previousEmotion;
  double get transitionProgress => _transitionProgress;
  AdamEmotion? get backendEmotion => _backendEmotion;
  String get currentAnimationId => _currentAnimationId;
  FacePose get currentFacePose => _currentPose;
  EmotionTransition? get activeTransition => _activeTransition;
  bool get isBlinking => _isBlinking;
  bool get isSpeaking => _isSpeaking;
  double get mouthOpenness => _mouthOpenness;
  double get gazeX => _gazeX;
  double get gazeY => _gazeY;
  bool get isTrackingFace => _isTrackingFace;
  int? get lastGazeLatencyMs => _lastGazeLatencyMs;
  bool get debugMode => _debugMode;
  double get fps => _fps;
  double get animationProgress => _animationProgress;
  Size get canvasSize => _canvasSize;
  bool get isDisposed => _isDisposed;
  int get currentChoreographyGeneration => _currentChoreographyGeneration;
  String? get currentChoreographyTurnId => _currentChoreographyTurnId;
  bool get isExecutingChoreography => _isExecutingChoreography;
  bool get isPeeking => _isPeeking;
  List<Offset> get peekGlances => List.unmodifiable(_peekGlances);

  /// Kiểm tra điều kiện thỏa mãn để đi vào chế độ ngủ Zzz (idle sleep)
  bool get isIdleSleepEligible =>
      !_isDisposed &&
      _activityContext == FaceActivityContext.idle &&
      _presenceContext == FacePresenceContext.absent &&
      !_isTrackingFace &&
      !_isSpeaking &&
      _backendEmotion == null &&
      !_isExecutingChoreography;

  /// Danh sách tất cả 27 Biểu cảm / Animation
  List<AdamEmotion> get availableEmotions => AdamEmotion.values;

  /// Các cảm xúc giới hạn (chỉ explicit/demo hoặc system-safe)
  static const Set<AdamEmotion> restrictedEmotions = {
    AdamEmotion.crying,
    AdamEmotion.angry,
    AdamEmotion.superAngry,
    AdamEmotion.eyeRoll,
    AdamEmotion.dizzy,
    AdamEmotion.sweating,
  };

  /// Kiểm tra có đang giữ semantic lease restricted từ backend hay không
  bool get hasRestrictedLease =>
      _backendEmotion != null && restrictedEmotions.contains(_backendEmotion);

  AdamFaceEngine({
    AutonomousFaceBehavior? behavior,
    math.Random? random,
    Duration backendLeaseDuration = const Duration(seconds: 5),
    Duration? sweatingLeaseDuration,
    Duration? transitionDuration,
    Duration faceGraceDuration = const Duration(milliseconds: 1500),
    Duration acknowledgementCooldown = const Duration(seconds: 10),
    FacePresenceContext initialPresence = FacePresenceContext.absent,
    Duration? idleSleepDuration,
    Duration? idlePeekDuration,
  }) : _random = random ?? math.Random(),
       _behavior = behavior ?? AutonomousFaceBehavior(random: random),
       _backendLeaseDuration = backendLeaseDuration,
       _sweatingLeaseDuration =
           sweatingLeaseDuration ??
           (backendLeaseDuration < maxSweatingLeaseDuration
               ? backendLeaseDuration
               : maxSweatingLeaseDuration),
       _defaultTransitionDuration = transitionDuration,
       _faceGraceDuration = faceGraceDuration,
       _acknowledgementCooldown = acknowledgementCooldown,
       _presenceContext = initialPresence,
       _idleSleepDuration = idleSleepDuration,
       _idlePeekDuration = idlePeekDuration {
    _scheduleNextBlink();
    _startMicroSaccadeTimer();
    if (isIdleSleepEligible) {
      _currentEmotion = AdamEmotion.sleepy;
      _currentPose = FacePoseLibrary.get(AdamEmotion.sleepy);
      _currentAnimationId = AdamEmotion.sleepy.id;
      _startIdleSleepCycle();
    } else {
      _currentPose = FacePoseLibrary.get(_currentEmotion);
      _scheduleAutonomousEmotion();
    }
  }

  @override
  void dispose() {
    _isDisposed = true;
    _cancelIdleSleepCycle();
    _presenceGraceTimer?.cancel();
    _backendLeaseTimer?.cancel();
    _transientCueTimer?.cancel();
    _choreographyStepTimer?.cancel();
    _autonomousEmotionTimer?.cancel();
    _transitionTimer?.cancel();
    _blinkTimer?.cancel();
    _mouthTimer?.cancel();
    _gazeAnimationTimer?.cancel();
    _gazeHoldTimer?.cancel();
    _autonomousGazeTimer?.cancel();
    _microSaccadeTimer?.cancel();
    super.dispose();
  }

  /// Cập nhật ngữ cảnh hoạt động (idle, listening, thinking, speaking)
  void setActivityContext(FaceActivityContext context) {
    if (_isDisposed || _activityContext == context) return;
    _activityContext = context;

    if (isIdleSleepEligible) {
      _startIdleSleepCycle();
      notifyListeners();
      return;
    }

    _cancelIdleSleepCycle();

    // Nếu không có semantic emotion lease từ backend, kiểm tra entry emotion hoặc tính hợp lệ và lên lịch cập nhật biểu cảm tự chủ
    if (_backendEmotion == null) {
      final entry = _behavior.entryEmotionFor(
        _activityContext,
        presence: _presenceContext,
        userAffect: _userAffect,
      );
      if (entry != null) {
        if (_currentEmotion != entry) {
          _transitionToEmotion(entry);
        }
      } else if (!_behavior.isEmotionValid(
        activity: _activityContext,
        presence: _presenceContext,
        userAffect: _userAffect,
        emotion: _currentEmotion,
      )) {
        // Loại bỏ sớm biểu cảm không còn hợp lệ trong activity mới
        final decision = _behavior.nextDecision(
          activity: _activityContext,
          presence: _presenceContext,
          userAffect: _userAffect,
          currentEmotion: _currentEmotion,
        );
        _transitionToEmotion(decision.emotion);
      }
      _scheduleAutonomousEmotion();
    }
    notifyListeners();
  }

  /// Lên lịch bước đổi biểu cảm tự chủ tiếp theo
  void _scheduleAutonomousEmotion() {
    _autonomousEmotionTimer?.cancel();
    if (_isDisposed || _backendEmotion != null || isIdleSleepEligible) return;

    final decision = _behavior.nextDecision(
      activity: _activityContext,
      presence: _presenceContext,
      userAffect: _userAffect,
      currentEmotion: _currentEmotion,
    );

    _autonomousEmotionTimer = Timer(decision.holdDuration, () {
      if (_isDisposed || _backendEmotion != null) return;
      // Kiểm tra decision còn hợp lệ theo context hiện tại tại thời điểm nổ để phòng context stale
      final targetEmotion =
          _behavior.isEmotionValid(
            activity: _activityContext,
            presence: _presenceContext,
            userAffect: _userAffect,
            emotion: decision.emotion,
          )
          ? decision.emotion
          : _behavior
                .nextDecision(
                  activity: _activityContext,
                  presence: _presenceContext,
                  userAffect: _userAffect,
                  currentEmotion: _currentEmotion,
                )
                .emotion;

      _transitionToEmotion(targetEmotion);
      _scheduleAutonomousEmotion();
    });
  }

  /// Thực hiện chuyển đổi hình học mượt mà (geometric morph transition) sang emotion mới
  void _transitionToEmotion(
    AdamEmotion targetEmotion, {
    FacePose? targetPoseOverride,
    Duration? customDuration,
    VoidCallback? onComplete,
  }) {
    if (_isDisposed) return;
    if (_currentEmotion == targetEmotion &&
        _transitionProgress >= 1.0 &&
        targetPoseOverride == null) {
      onComplete?.call();
      return;
    }

    FacePose fromPose;
    if (_activeTransition != null && _transitionProgress < 1.0) {
      // Rebase từ pose hiện tại đang hiển thị nếu bị interrupt giữa chừng
      fromPose = _activeTransition!.sample(_transitionProgress);
    } else {
      fromPose = _currentPose;
    }

    _previousEmotion = _currentEmotion;
    _currentEmotion = targetEmotion;
    _currentAnimationId = targetEmotion.id;
    _transitionProgress = 0.0;
    _transitionTimer?.cancel();

    _activeTransition = EmotionTransition(
      fromPose: fromPose,
      toEmotion: targetEmotion,
      targetPoseOverride: targetPoseOverride,
      duration: customDuration ?? _defaultTransitionDuration,
    );

    final startTime = DateTime.now();
    final transitionDurationMs = _activeTransition!.duration.inMilliseconds;

    _transitionTimer = Timer.periodic(const Duration(milliseconds: 16), (
      timer,
    ) {
      if (_isDisposed) {
        timer.cancel();
        return;
      }

      final elapsed = DateTime.now().difference(startTime).inMilliseconds;
      if (elapsed >= transitionDurationMs) {
        _transitionProgress = 1.0;
        _currentPose =
            _activeTransition?.toPose ??
            targetPoseOverride ??
            FacePoseLibrary.get(targetEmotion);
        _previousEmotion = null;
        _activeTransition = null;
        timer.cancel();
        _transitionTimer = null;
        onComplete?.call();
      } else {
        _transitionProgress = (elapsed / transitionDurationMs).clamp(0.0, 1.0);
        _currentPose = _activeTransition!.sample(_transitionProgress);
      }
      notifyListeners();
    });

    notifyListeners();
  }

  /// Tự động lập lịch chớp mắt với khoảng biến thiên và chớp kép ngẫu nhiên
  void _scheduleNextBlink() {
    _blinkTimer?.cancel();
    if (_isDisposed) return;

    final (duration, isDouble) = _behavior.nextBlinkSchedule();
    _blinkTimer = Timer(duration, () => _executeBlink(isDouble));
  }

  /// Kiểm tra có timer chớp mắt tự chủ đang hoạt động hay không
  bool get hasActiveBlinkTimer => _blinkTimer != null && _blinkTimer!.isActive;

  /// Kiểm tra điều kiện cho phép chớp mắt (dùng chung cho cả tự chủ và thủ công)
  bool get isBlinkAllowed {
    if (_isDisposed || _isBlinking) return false;

    // Không chớp đè lên biểu cảm mắt vốn đóng/xoắn đặc biệt
    if (_currentEmotion == AdamEmotion.winking ||
        _currentEmotion == AdamEmotion.dizzy ||
        _currentEmotion == AdamEmotion.refusing ||
        _currentEmotion == AdamEmotion.sleepy) {
      return false;
    }

    // Không chớp đè lên hình thái mắt spiral hoặc refusingX
    if (_currentPose.leftEye.kind == EyeKind.spiral ||
        _currentPose.leftEye.kind == EyeKind.refusingX ||
        _currentPose.rightEye.kind == EyeKind.spiral ||
        _currentPose.rightEye.kind == EyeKind.refusingX) {
      return false;
    }

    // Tạm nhường khi transition đang trong phase bridge mắt
    if (_activeTransition != null &&
        (_activeTransition!.isEyeBridging(_transitionProgress) ||
            _activeTransition!.toEmotion == AdamEmotion.winking ||
            _activeTransition!.toEmotion == AdamEmotion.dizzy ||
            _activeTransition!.toEmotion == AdamEmotion.refusing ||
            _activeTransition!.toEmotion == AdamEmotion.sleepy)) {
      return false;
    }

    return true;
  }

  /// Thực hiện chuỗi chớp mắt (đơn hoặc kép) có guard chống re-entry / dispose
  Future<void> _executeBlink(bool isDouble) async {
    if (!isBlinkAllowed) {
      if (!_isDisposed) {
        _scheduleNextBlink();
      }
      return;
    }

    _isBlinking = true;
    notifyListeners();

    try {
      await Future<void>.delayed(const Duration(milliseconds: 160));
      if (_isDisposed) return;

      if (isDouble) {
        _isBlinking = false;
        notifyListeners();
        await Future<void>.delayed(const Duration(milliseconds: 100));
        if (_isDisposed) return;
        _isBlinking = true;
        notifyListeners();

        await Future<void>.delayed(const Duration(milliseconds: 160));
      }
    } finally {
      if (!_isDisposed) {
        _isBlinking = false;
        notifyListeners();
        _scheduleNextBlink();
      }
    }
  }

  /// Kích hoạt chớp mắt 1 lần thủ công (chia sẻ chung guard với chớp tự chủ)
  Future<void> triggerBlink() async {
    if (!isBlinkAllowed) return;
    _blinkTimer?.cancel();
    _isBlinking = true;
    notifyListeners();

    try {
      await Future<void>.delayed(const Duration(milliseconds: 160));
    } finally {
      if (!_isDisposed) {
        _isBlinking = false;
        notifyListeners();
        _scheduleNextBlink();
      }
    }
  }

  /// API AI Server: Đặt biểu cảm qua ID chuỗi hoặc tên file GIF
  void setEmotion(String emotionKey) {
    final emotion = AdamEmotionExtension.fromString(emotionKey);
    setEmotionEnum(emotion);
  }

  /// API AI Server: Phát Animation theo ID
  void playAnimation(String animationId) {
    _currentAnimationId = animationId;
    setEmotion(animationId);
  }

  /// Đặt cảm xúc theo enum AdamEmotion (tôn trọng lease từ backend)
  void setEmotionEnum(AdamEmotion emotion) {
    if (_isDisposed) return;

    _cancelIdleSleepCycle();

    // Nếu backend phát NORMAL (hoặc DEFAULT alias), coi như giải phóng lease và trở lại tự chủ
    if (emotion == AdamEmotion.normal) {
      _backendLeaseTimer?.cancel();
      _backendEmotion = null;
      if (isIdleSleepEligible) {
        _startIdleSleepCycle();
        return;
      }
      _transitionToEmotion(emotion);
      _scheduleAutonomousEmotion();
      return;
    }

    _transientCueTimer?.cancel();
    _transientCueTimer = null;
    _choreographyStepTimer?.cancel();
    _choreographyStepTimer = null;
    _isExecutingChoreography = false;

    // Emotion đặc biệt có thời hạn lease xác định (SWEATING tối đa 2s)
    _backendEmotion = emotion;
    _autonomousEmotionTimer?.cancel();
    _transitionToEmotion(emotion);

    final Duration effectiveLeaseDuration = (emotion == AdamEmotion.sweating)
        ? _sweatingLeaseDuration
        : _backendLeaseDuration;

    _backendLeaseTimer?.cancel();
    _backendLeaseTimer = Timer(effectiveLeaseDuration, () {
      if (_isDisposed) return;
      _backendEmotion = null;
      if (isIdleSleepEligible) {
        _startIdleSleepCycle();
        return;
      }
      if (emotion == AdamEmotion.sweating) {
        _transitionToEmotion(AdamEmotion.normal);
      } else if (!_behavior.isEmotionValid(
        activity: _activityContext,
        presence: _presenceContext,
        userAffect: _userAffect,
        emotion: _currentEmotion,
      )) {
        final decision = _behavior.nextDecision(
          activity: _activityContext,
          presence: _presenceContext,
          userAffect: _userAffect,
          currentEmotion: _currentEmotion,
        );
        _transitionToEmotion(decision.emotion);
      }
      _scheduleAutonomousEmotion();
    });
  }

  /// Áp dụng transient cue cảm xúc rồi tự trở về policy context sau duration,
  /// không khóa phản ứng camera quá lâu và không tạo 5s semantic lease nặng nề.
  void applyEmotionCue(String emotionKey, {int durationMs = 3000}) {
    final emotion = AdamEmotionExtension.fromString(emotionKey);
    applyEmotionCueEnum(emotion, duration: Duration(milliseconds: durationMs));
  }

  void applyEmotionCueEnum(
    AdamEmotion emotion, {
    Duration duration = const Duration(milliseconds: 3000),
  }) {
    if (_isDisposed) return;

    // Nếu đang có restricted lease, không để transient cue ghi đè
    if (hasRestrictedLease) return;

    _cancelIdleSleepCycle();
    _transientCueTimer?.cancel();
    _transitionToEmotion(emotion);

    _transientCueTimer = Timer(duration, () {
      if (_isDisposed) return;
      _transientCueTimer = null;
      // Trở về policy context nếu không có backend lease đang hoạt động
      if (_backendEmotion == null) {
        if (isIdleSleepEligible) {
          _startIdleSleepCycle();
          return;
        }
        if (_currentEmotion == AdamEmotion.sweating) {
          _transitionToEmotion(AdamEmotion.normal);
        } else if (!_behavior.isEmotionValid(
          activity: _activityContext,
          presence: _presenceContext,
          userAffect: _userAffect,
          emotion: _currentEmotion,
        )) {
          final decision = _behavior.nextDecision(
            activity: _activityContext,
            presence: _presenceContext,
            userAffect: _userAffect,
            currentEmotion: _currentEmotion,
          );
          _transitionToEmotion(decision.emotion);
        }
        _scheduleAutonomousEmotion();
      }
    });
  }

  /// Hủy sequence choreography hiện tại nếu trùng khớp generation/turn
  void cancelChoreography({int? generation, String? turnId}) {
    if (_isDisposed) return;
    if (generation != null && generation < _currentChoreographyGeneration) {
      return; // Stale cancel
    }

    _cancelIdleSleepCycle();
    _choreographyStepTimer?.cancel();
    _choreographyStepTimer = null;

    if (_isExecutingChoreography) {
      _isExecutingChoreography = false;
      if (_backendEmotion == null) {
        if (isIdleSleepEligible) {
          _startIdleSleepCycle();
          notifyListeners();
          return;
        }
        final entry = _behavior.entryEmotionFor(
          _activityContext,
          presence: _presenceContext,
          userAffect: _userAffect,
        );
        final targetEmotion = entry ?? AdamEmotion.normal;
        _transitionToEmotion(targetEmotion);
        _scheduleAutonomousEmotion();
      }
      notifyListeners();
    }
  }

  /// Áp dụng composite choreography (lead -> primary -> settle)
  void applyChoreography(Map<String, dynamic> data) {
    if (_isDisposed) return;

    _cancelIdleSleepCycle();

    final int generation = (data['generation'] is num)
        ? (data['generation'] as num).toInt()
        : _currentChoreographyGeneration + 1;
    final String? turnId = data['turn_id']?.toString();

    // Stale generation check
    if (generation < _currentChoreographyGeneration) {
      return;
    }

    // Tôn trọng semantic restricted lease từ backend
    if (hasRestrictedLease) {
      final primaryData = data['primary'];
      final primaryEmotionStr = primaryData is Map
          ? primaryData['emotion']?.toString()
          : null;
      final primaryEmotion = primaryEmotionStr != null
          ? AdamEmotionExtension.fromString(primaryEmotionStr)
          : null;
      if (primaryEmotion == null ||
          !restrictedEmotions.contains(primaryEmotion)) {
        return; // Đang giữ restricted lease, từ chối choreography thông thường
      }
    }

    _currentChoreographyGeneration = generation;
    _currentChoreographyTurnId = turnId;
    _choreographyStepTimer?.cancel();
    _choreographyStepTimer = null;
    _transientCueTimer?.cancel();
    _transientCueTimer = null;
    _autonomousEmotionTimer?.cancel();

    // Parse steps: lead -> primary -> settle
    final steps = <Map<String, dynamic>>[];
    if (data['lead'] is Map) {
      steps.add(Map<String, dynamic>.from(data['lead'] as Map));
    }
    if (data['primary'] is Map) {
      steps.add(Map<String, dynamic>.from(data['primary'] as Map));
    }
    if (data['settle'] is Map) {
      steps.add(Map<String, dynamic>.from(data['settle'] as Map));
    }

    if (steps.isEmpty) return;

    _isExecutingChoreography = true;
    _executeChoreographyStep(steps, 0, generation);
  }

  void _executeChoreographyStep(
    List<Map<String, dynamic>> steps,
    int stepIndex,
    int generation,
  ) {
    if (_isDisposed || generation != _currentChoreographyGeneration) return;

    if (stepIndex >= steps.length) {
      _isExecutingChoreography = false;
      // Khi hoàn tất toàn bộ choreography, nếu không có backend lease thì trở về context
      if (_backendEmotion == null) {
        if (isIdleSleepEligible) {
          _startIdleSleepCycle();
          notifyListeners();
          return;
        }
        if (_currentEmotion == AdamEmotion.sweating) {
          _transitionToEmotion(AdamEmotion.normal);
        } else if (!_behavior.isEmotionValid(
          activity: _activityContext,
          presence: _presenceContext,
          userAffect: _userAffect,
          emotion: _currentEmotion,
        )) {
          final decision = _behavior.nextDecision(
            activity: _activityContext,
            presence: _presenceContext,
            userAffect: _userAffect,
            currentEmotion: _currentEmotion,
          );
          _transitionToEmotion(decision.emotion);
        }
        _scheduleAutonomousEmotion();
      }
      notifyListeners();
      return;
    }

    final step = steps[stepIndex];
    final emotionKey = step['emotion']?.toString() ?? 'NORMAL';
    final emotion = AdamEmotionExtension.fromString(emotionKey);
    final intensity = (step['intensity'] as num?)?.toDouble() ?? 1.0;
    final durationMs = (step['duration_ms'] as num?)?.toInt() ?? 600;

    // Pose blending theo intensity
    final fullPose = FacePoseLibrary.get(emotion);
    final neutralPose = FacePoseLibrary.get(AdamEmotion.normal);
    final clampedIntensity = intensity.clamp(0.1, 1.0);
    final targetPose = clampedIntensity >= 0.99
        ? fullPose
        : FacePose.lerp(neutralPose, fullPose, clampedIntensity);

    // Chuyển đổi mượt mà với thời lượng chuyển đổi phù hợp với độ dài bước
    final transMs = math.min(durationMs, 400);
    _transitionToEmotion(
      emotion,
      targetPoseOverride: targetPose,
      customDuration: Duration(milliseconds: transMs),
    );

    // Lập lịch cho bước tiếp theo
    _choreographyStepTimer = Timer(Duration(milliseconds: durationMs), () {
      if (_isDisposed || generation != _currentChoreographyGeneration) return;
      _executeChoreographyStep(steps, stepIndex + 1, generation);
    });
  }

  bool _isTimedMouth = false;
  bool get isTimedMouth => _isTimedMouth;

  /// Bật/Tắt hiệu ứng nói chuyện (khẩu hình miệng biến thiên)
  void setSpeaking(bool speaking, {bool immediate = false}) {
    if (_isDisposed) return;
    if (_isSpeaking == speaking && !immediate) return;
    _isSpeaking = speaking;

    if (_isSpeaking) {
      _cancelIdleSleepCycle();
      if (!_isTimedMouth) {
        _startMouthEnvelope();
      }
    } else {
      _isTimedMouth = false;
      if (immediate) {
        _mouthTimer?.cancel();
        _mouthTimer = null;
        _mouthOpenness = 0.0;
      } else {
        _stopMouthEnvelope();
      }
      if (isIdleSleepEligible) {
        _startIdleSleepCycle();
      }
    }
    notifyListeners();
  }

  void toggleSpeaking() {
    setSpeaking(!_isSpeaking);
  }

  /// Đặt độ mở miệng trực tiếp theo timeline viseme native (0.0 đến 1.0).
  /// Khi openness != null: hủy random mouth timer, không can thiệp blink/emotion/gaze.
  /// Khi openness == null: đưa miệng về trạng thái nghỉ (0.0).
  void setTimedMouthOpenness(double? openness) {
    if (_isDisposed) return;
    _mouthTimer?.cancel();
    _mouthTimer = null;
    if (openness != null) {
      _isTimedMouth = true;
      _cancelIdleSleepCycle();
      _mouthOpenness = openness.clamp(0.0, 1.0);
    } else {
      _isTimedMouth = false;
      _mouthOpenness = 0.0;
      if (isIdleSleepEligible) {
        _startIdleSleepCycle();
      }
    }
    notifyListeners();
  }

  /// Khởi động envelope chuyển động miệng tự nhiên khi robot nói
  void _startMouthEnvelope() {
    _mouthTimer?.cancel();
    _mouthEnvelopePhase = 0; // attack
    _mouthPhaseRemainingMs = 80;
    _mouthTargetPeak = 0.5 + (_random.nextDouble() * 0.45);

    _mouthTimer = Timer.periodic(const Duration(milliseconds: 20), (timer) {
      if (_isDisposed || !_isSpeaking) {
        timer.cancel();
        return;
      }

      _mouthPhaseRemainingMs -= 20;
      if (_mouthPhaseRemainingMs <= 0) {
        // Chuyển phase của âm tiết: attack -> hold -> release -> (pause hoặc attack tiếp)
        switch (_mouthEnvelopePhase) {
          case 0: // Attack -> Hold
            _mouthEnvelopePhase = 1;
            _mouthPhaseRemainingMs = 40 + _random.nextInt(50);
            break;
          case 1: // Hold -> Release
            _mouthEnvelopePhase = 2;
            _mouthPhaseRemainingMs = 60 + _random.nextInt(60);
            break;
          case 2: // Release -> Pause (30%) hoặc Attack mới (70%)
            final isPause = _random.nextDouble() < 0.30;
            if (isPause) {
              _mouthEnvelopePhase = 3;
              _mouthPhaseRemainingMs = 120 + _random.nextInt(120);
            } else {
              _mouthEnvelopePhase = 0;
              _mouthPhaseRemainingMs = 70 + _random.nextInt(50);
              _mouthTargetPeak = 0.45 + (_random.nextDouble() * 0.50);
            }
            break;
          case 3: // Pause -> Attack
            _mouthEnvelopePhase = 0;
            _mouthPhaseRemainingMs = 70 + _random.nextInt(50);
            _mouthTargetPeak = 0.45 + (_random.nextDouble() * 0.50);
            break;
        }
      }

      // Nội suy độ mở miệng theo phase
      switch (_mouthEnvelopePhase) {
        case 0: // Attack: mở nhanh lên target
          _mouthOpenness += (_mouthTargetPeak - _mouthOpenness) * 0.45;
          break;
        case 1: // Hold: giữ gần đỉnh
          _mouthOpenness += (_mouthTargetPeak - _mouthOpenness) * 0.15;
          break;
        case 2: // Release: khép xuống
          _mouthOpenness += (0.05 - _mouthOpenness) * 0.35;
          break;
        case 3: // Pause: nghỉ ngắn
          _mouthOpenness += (0.0 - _mouthOpenness) * 0.40;
          break;
      }

      _mouthOpenness = _mouthOpenness.clamp(0.0, 1.0);
      notifyListeners();
    });
  }

  /// Khi ngừng nói, đưa khẩu hình miệng mượt mà về trạng thái nghỉ (rest)
  void _stopMouthEnvelope() {
    _mouthTimer?.cancel();
    _mouthTimer = Timer.periodic(const Duration(milliseconds: 20), (timer) {
      if (_isDisposed) {
        timer.cancel();
        return;
      }

      _mouthOpenness += (0.0 - _mouthOpenness) * 0.40;
      if (_mouthOpenness < 0.01) {
        _mouthOpenness = 0.0;
        timer.cancel();
        _mouthTimer = null;
      }
      notifyListeners();
    });
  }

  /// Khởi động timer tạo micro-saccade ngẫu nhiên cho ánh mắt
  void _startMicroSaccadeTimer() {
    _microSaccadeTimer?.cancel();
    if (_isDisposed) return;

    _microSaccadeTimer = Timer.periodic(const Duration(milliseconds: 1800), (
      _,
    ) {
      if (_isDisposed) return;
      final (dx, dy) = _behavior.nextMicroSaccade();
      _microSaccadeX = dx;
      _microSaccadeY = dy;

      if (_isTrackingFace) {
        _gazeTargetX = (_lastRawGazeX + _microSaccadeX).clamp(-1.0, 1.0);
        _gazeTargetY = (_lastRawGazeY + _microSaccadeY).clamp(-1.0, 1.0);
        _startGazeAnimation();
      }
    });
  }

  /// Cập nhật ngữ cảnh hiện diện người dùng qua camera có debounce/cooldown xã hội.
  /// Trả về true nếu acknowledgement vừa được áp dụng trong lần cập nhật này.
  bool _updatePresence(FacePresenceContext newPresence) {
    if (_isDisposed || _presenceContext == newPresence) return false;

    final oldPresence = _presenceContext;
    _presenceContext = newPresence;

    if (newPresence == FacePresenceContext.present) {
      _cancelIdleSleepCycle();
    } else if (isIdleSleepEligible) {
      _cancelIdleSleepCycle();
      _startIdleSleepCycle();
      notifyListeners();
      return false;
    }

    if (_backendEmotion == null) {
      // Cạnh chuyển absent -> present: kiểm tra acknowledgement
      if (oldPresence == FacePresenceContext.absent &&
          newPresence == FacePresenceContext.present) {
        final now = DateTime.now();
        final canAcknowledge =
            (_lastAcknowledgementTime == null ||
                now.difference(_lastAcknowledgementTime!) >=
                    _acknowledgementCooldown) &&
            _activityContext != FaceActivityContext.speaking &&
            _activityContext != FaceActivityContext.thinking;

        if (canAcknowledge) {
          _lastAcknowledgementTime = now;
          _transitionToEmotion(
            _behavior.acknowledgementEmotionFor(_userAffect),
          );
          _scheduleAutonomousEmotion();
          notifyListeners();
          return true;
        }
      }

      // Nếu không tạo acknowledgement, kiểm tra entry emotion hoặc tính hợp lệ của emotion hiện tại
      final entry = _behavior.entryEmotionFor(
        _activityContext,
        presence: _presenceContext,
        userAffect: _userAffect,
      );
      if (entry != null) {
        if (_currentEmotion != entry) {
          _transitionToEmotion(entry);
        }
      } else if (!_behavior.isEmotionValid(
        activity: _activityContext,
        presence: _presenceContext,
        userAffect: _userAffect,
        emotion: _currentEmotion,
      )) {
        final decision = _behavior.nextDecision(
          activity: _activityContext,
          presence: _presenceContext,
          userAffect: _userAffect,
          currentEmotion: _currentEmotion,
        );
        _transitionToEmotion(decision.emotion);
      }
      _scheduleAutonomousEmotion();
    }

    notifyListeners();
    return false;
  }

  /// Cập nhật trạng thái Gaze. Khi mất mặt, giữ vị trí 450ms rồi hồi phục về giữa,
  /// sau đó cho phép gaze tự chủ liếc nhẹ tự nhiên.
  void setGaze({
    required double x,
    required double y,
    required bool faceDetected,
    int? sourceTimestampMs,
    UserAffectContext? userEmotion,
  }) {
    if (_isDisposed) return;

    _gazeHoldTimer?.cancel();
    _isTrackingFace = faceDetected;
    if (sourceTimestampMs != null) {
      final latency = DateTime.now().millisecondsSinceEpoch - sourceTimestampMs;
      _lastGazeLatencyMs = latency < 0 ? 0 : latency;
    }

    if (faceDetected) {
      _cancelIdleSleepCycle();
      _presenceGraceTimer?.cancel();
      _presenceGraceTimer = null;
      final bool affectChanged =
          userEmotion != null && userEmotion != _userAffect;
      if (userEmotion != null) {
        _userAffect = userEmotion;
      }
      final bool acknowledged = _updatePresence(FacePresenceContext.present);

      if (affectChanged && _backendEmotion == null && !acknowledged) {
        final entry = _behavior.entryEmotionFor(
          _activityContext,
          presence: _presenceContext,
          userAffect: _userAffect,
        );
        if (entry != null) {
          if (_currentEmotion != entry) {
            _transitionToEmotion(entry);
          }
        } else if (!_behavior.isEmotionValid(
          activity: _activityContext,
          presence: _presenceContext,
          userAffect: _userAffect,
          emotion: _currentEmotion,
        )) {
          final decision = _behavior.nextDecision(
            activity: _activityContext,
            presence: _presenceContext,
            userAffect: _userAffect,
            currentEmotion: _currentEmotion,
          );
          _transitionToEmotion(decision.emotion);
        }
        _scheduleAutonomousEmotion();
      }

      _autonomousGazeTimer?.cancel();
      _lastRawGazeX = x.clamp(-1.0, 1.0).toDouble();
      _lastRawGazeY = y.clamp(-1.0, 1.0).toDouble();
      _gazeTargetX = (_lastRawGazeX + _microSaccadeX)
          .clamp(-1.0, 1.0)
          .toDouble();
      _gazeTargetY = (_lastRawGazeY + _microSaccadeY)
          .clamp(-1.0, 1.0)
          .toDouble();
      _startGazeAnimation();
    } else {
      _gazeAnimationTimer?.cancel();
      _gazeAnimationTimer = null;
      _gazeTargetX = _gazeX;
      _gazeTargetY = _gazeY;
      notifyListeners();

      // Grace period trước khi chuyển presence sang absent để lọc detector flicker
      if (_presenceContext == FacePresenceContext.present &&
          _presenceGraceTimer == null) {
        _presenceGraceTimer = Timer(_faceGraceDuration, () {
          if (_isDisposed) return;
          _presenceGraceTimer = null;
          _userAffect = UserAffectContext.neutral;
          _updatePresence(FacePresenceContext.absent);
        });
      }

      _gazeHoldTimer = Timer(const Duration(milliseconds: 450), () {
        if (_isDisposed) return;
        _gazeTargetX = 0.0;
        _gazeTargetY = 0.0;
        _startGazeAnimation(
          onSettled: () {
            if (isIdleSleepEligible) return;
            _scheduleAutonomousGaze();
          },
        );
      });
    }
  }

  void _startGazeAnimation({VoidCallback? onSettled}) {
    if (_isDisposed) return;
    _gazeAnimationTimer?.cancel();

    _gazeAnimationTimer = Timer.periodic(const Duration(milliseconds: 16), (
      timer,
    ) {
      if (_isDisposed) {
        timer.cancel();
        return;
      }

      _gazeX += (_gazeTargetX - _gazeX) * 0.28;
      _gazeY += (_gazeTargetY - _gazeY) * 0.28;
      final settled =
          (_gazeTargetX - _gazeX).abs() < 0.001 &&
          (_gazeTargetY - _gazeY).abs() < 0.001;

      if (settled) {
        _gazeX = _gazeTargetX;
        _gazeY = _gazeTargetY;
        timer.cancel();
        _gazeAnimationTimer = null;
        onSettled?.call();
      }
      notifyListeners();
    });
  }

  /// Lên lịch liếc nhẹ tự chủ khi không có mặt người
  void _scheduleAutonomousGaze() {
    _autonomousGazeTimer?.cancel();
    if (_isDisposed || _isTrackingFace || isIdleSleepEligible) return;

    final duration = _behavior.nextAutonomousGazeDuration();
    _autonomousGazeTimer = Timer(duration, () {
      if (_isDisposed || _isTrackingFace || isIdleSleepEligible) return;
      final (tx, ty) = _behavior.nextAutonomousGazeTarget();
      _gazeTargetX = tx;
      _gazeTargetY = ty;
      _startGazeAnimation(
        onSettled: () {
          if (_isDisposed || _isTrackingFace || isIdleSleepEligible) return;
          _autonomousGazeTimer = Timer(const Duration(milliseconds: 1200), () {
            if (_isDisposed || _isTrackingFace || isIdleSleepEligible) return;
            _gazeTargetX = 0.0;
            _gazeTargetY = 0.0;
            _startGazeAnimation(
              onSettled: () {
                _scheduleAutonomousGaze();
              },
            );
          });
        },
      );
    });
  }

  /// Bắt đầu chu kỳ Idle Sleep (ngủ nhắm mắt có Zzz, sau sleep duration sẽ peek mở mắt dòm ngó)
  void _startIdleSleepCycle() {
    _idleSleepCycleTimer?.cancel();
    _idleSleepCycleTimer = null;
    _idlePeekMotionTimer?.cancel();
    _idlePeekMotionTimer = null;
    _autonomousEmotionTimer?.cancel();
    _autonomousGazeTimer?.cancel();
    _isPeeking = false;
    _peekGlances = [];

    if (!isIdleSleepEligible) return;

    final gen = ++_idleSleepGeneration;

    if (_currentEmotion != AdamEmotion.sleepy) {
      _transitionToEmotion(AdamEmotion.sleepy);
    }
    if (_gazeX != 0.0 || _gazeY != 0.0) {
      _gazeTargetX = 0.0;
      _gazeTargetY = 0.0;
      _startGazeAnimation();
    }

    final sleepDuration =
        _idleSleepDuration ??
        Duration(milliseconds: 8000 + _random.nextInt(8001));

    _idleSleepCycleTimer = Timer(sleepDuration, () {
      if (_isDisposed || gen != _idleSleepGeneration || !isIdleSleepEligible) {
        return;
      }
      _executeIdlePeek(gen);
    });
  }

  /// Thực hiện dòm ngó (peek) mở mắt và gaze liếc qua lại ít nhất hai hướng đối nghịch trước khi ngủ lại
  void _executeIdlePeek(int gen) {
    if (_isDisposed || gen != _idleSleepGeneration || !isIdleSleepEligible) {
      return;
    }

    _isPeeking = true;
    _transitionToEmotion(AdamEmotion.normal);

    // Glance 1: Hướng ngẫu nhiên trái hoặc phải với y < 0
    final isFirstLeft = _random.nextBool();
    final firstX = isFirstLeft
        ? -0.25 - (_random.nextDouble() * 0.25)
        : 0.25 + (_random.nextDouble() * 0.25);
    final firstY = -0.25 - (_random.nextDouble() * 0.25);

    _peekGlances = [Offset(firstX, firstY)];
    _gazeTargetX = firstX;
    _gazeTargetY = firstY;
    _startGazeAnimation();

    final totalPeekDuration =
        _idlePeekDuration ??
        Duration(milliseconds: 1200 + _random.nextInt(801));

    // Glance 2: Đổi hướng đối nghịch ở khoảng giữa chu kỳ peek (khoảng 45% thời gian)
    final secondGlanceDelay = Duration(
      milliseconds: math.max(
        25,
        (totalPeekDuration.inMilliseconds * 0.45).round(),
      ),
    );

    _idlePeekMotionTimer?.cancel();
    _idlePeekMotionTimer = Timer(secondGlanceDelay, () {
      if (_isDisposed || gen != _idleSleepGeneration || !isIdleSleepEligible) {
        return;
      }

      // Glance 2: Đổi sang hướng đối nghịch (trái -> phải hoặc phải -> trái) với y < 0
      final secondX = (firstX < 0)
          ? 0.25 + (_random.nextDouble() * 0.25)
          : -0.25 - (_random.nextDouble() * 0.25);
      final secondY = -0.25 - (_random.nextDouble() * 0.25);

      _peekGlances = [..._peekGlances, Offset(secondX, secondY)];
      _gazeTargetX = secondX;
      _gazeTargetY = secondY;
      _startGazeAnimation();
    });

    _idleSleepCycleTimer = Timer(totalPeekDuration, () {
      if (_isDisposed || gen != _idleSleepGeneration || !isIdleSleepEligible) {
        return;
      }

      _idlePeekMotionTimer?.cancel();
      _idlePeekMotionTimer = null;
      _isPeeking = false;
      _transitionToEmotion(AdamEmotion.sleepy);
      _gazeTargetX = 0.0;
      _gazeTargetY = 0.0;
      _startGazeAnimation(
        onSettled: () {
          if (_isDisposed ||
              gen != _idleSleepGeneration ||
              !isIdleSleepEligible) {
            return;
          }
          _startIdleSleepCycle();
        },
      );
    });
  }

  /// Hủy chu kỳ Idle Sleep
  void _cancelIdleSleepCycle() {
    _idleSleepGeneration++;
    _idleSleepCycleTimer?.cancel();
    _idleSleepCycleTimer = null;
    _idlePeekMotionTimer?.cancel();
    _idlePeekMotionTimer = null;
    _isPeeking = false;
    _peekGlances = [];
  }

  /// Bật/Tắt chế độ Debug UI
  void setDebugMode(bool enabled) {
    if (_isDisposed || _debugMode == enabled) return;
    _debugMode = enabled;
    notifyListeners();
  }

  void toggleDebugMode() {
    setDebugMode(!_debugMode);
  }

  /// Cập nhật tiến độ animation và tính toán FPS mỗi frame render
  void updateFrameMetrics(double progress, Size screenSize) {
    if (_isDisposed) return;
    _animationProgress = progress;
    final sizeChanged = _canvasSize != screenSize;
    _canvasSize = screenSize;

    _frameCount++;
    final now = DateTime.now();
    final elapsed = now.difference(_lastFpsCheck).inMilliseconds;

    if (elapsed >= 1000 || sizeChanged) {
      if (elapsed >= 1000) {
        _fps = (_frameCount * 1000.0) / elapsed;
        _frameCount = 0;
        _lastFpsCheck = now;
      }
      notifyListeners();
    }
  }
}
