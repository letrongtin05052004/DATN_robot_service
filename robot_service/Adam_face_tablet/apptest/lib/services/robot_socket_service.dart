import 'dart:async';
import 'dart:convert';
import 'package:flutter/material.dart';
import 'package:web_socket_channel/web_socket_channel.dart';
import '../adam/adam_emotion.dart';
import '../adam/adam_face_engine.dart';
import '../adam/autonomous_face_behavior.dart';
import '../models/battery_status.dart';
import 'ip_history_store.dart';

/// Đại diện cho một sự kiện phụ đề nhận từ AI ADAM Backend
class SubtitleEvent {
  final String text;
  final bool append;
  final Color? color;
  final bool typing;
  final DateTime timestamp;
  final String? messageId;

  SubtitleEvent({
    required this.text,
    this.append = false,
    this.color,
    this.typing = false,
    this.messageId,
    DateTime? timestamp,
  }) : timestamp = timestamp ?? DateTime.now();
}

/// Đại diện cho một mốc từ trong timeline phát âm
class TimelineWord {
  final double offsetMs;
  final int end;

  const TimelineWord({required this.offsetMs, required this.end});
}

/// Đại diện cho một mốc khẩu hình (viseme) trong timeline phát âm
class TimelineViseme {
  final double offsetMs;
  final int id;

  const TimelineViseme({required this.offsetMs, required this.id});
}

/// Dữ liệu timeline đồng bộ phụ đề và khẩu hình native Azure
class SpeechTimeline {
  final int version;
  final String source;
  final List<TimelineWord> words;
  final List<TimelineViseme> visemes;
  final double durationMs;
  final String audioSha256;

  const SpeechTimeline({
    required this.version,
    required this.source,
    required this.words,
    required this.visemes,
    required this.durationMs,
    required this.audioSha256,
  });

  static const int maxWords = 4096;
  static const int maxVisemes = 20000;
  static const double maxDurationMs = 300000.0;

  static bool isValidUtf16Boundary(String text, int index) {
    if (index <= 0 || index >= text.length) return true;
    final prev = text.codeUnitAt(index - 1);
    final curr = text.codeUnitAt(index);
    if (prev >= 0xD800 && prev <= 0xDBFF && curr >= 0xDC00 && curr <= 0xDFFF) {
      return false;
    }
    return true;
  }

  static SpeechTimeline? tryParse(dynamic data, String text) {
    if (data == null || data is! Map) return null;
    try {
      final version = data['version'];
      if (version is! int || version != 1) return null;

      final source = data['source'];
      if (source != 'azure' && source != 'edge') return null;

      final rawWords = data['words'];
      final rawVisemes = data['visemes'];
      if (rawWords is! List || rawVisemes is! List) return null;
      if (rawWords.isEmpty || (source == 'azure' && rawVisemes.isEmpty)) return null;
      if (rawWords.length > maxWords || rawVisemes.length > maxVisemes) return null;

      final rawDuration = data['duration_ms'];
      if (rawDuration is! num ||
          !rawDuration.toDouble().isFinite ||
          rawDuration <= 0 ||
          rawDuration > maxDurationMs) {
        return null;
      }
      final durationMs = rawDuration.toDouble();

      final sha256 = data['audio_sha256'];
      if (sha256 is! String || sha256.length != 64) return null;
      if (!RegExp(r'^[0-9a-fA-F]{64}$').hasMatch(sha256)) return null;

      final textLen = text.length;
      final words = <TimelineWord>[];
      double prevWordOffset = -1.0;
      int prevEnd = 0;

      for (final w in rawWords) {
        if (w is! Map) return null;
        final rawOffset = w['offset_ms'];
        final end = w['end'];
        if (rawOffset is! num || end is! int) return null;
        final offset = rawOffset.toDouble();
        if (!offset.isFinite || offset < 0) return null;
        if (offset < prevWordOffset) return null;
        if (end <= prevEnd || end > textLen) return null;
        if (!isValidUtf16Boundary(text, end)) return null;

        prevWordOffset = offset;
        prevEnd = end;
        words.add(TimelineWord(offsetMs: offset, end: end));
      }

      final visemes = <TimelineViseme>[];
      double prevVisOffset = -1.0;

      for (final v in rawVisemes) {
        if (v is! Map) return null;
        final rawOffset = v['offset_ms'];
        final id = v['id'];
        if (rawOffset is! num || id is! int) return null;
        final offset = rawOffset.toDouble();
        if (!offset.isFinite || offset < 0) return null;
        if (id < 0 || id > 21) return null;
        if (offset < prevVisOffset) return null;

        prevVisOffset = offset;
        visemes.add(TimelineViseme(offsetMs: offset, id: id));
      }

      if (words.last.offsetMs > durationMs || (visemes.isNotEmpty && visemes.last.offsetMs > durationMs)) {
        return null;
      }

      return SpeechTimeline(
        version: version,
        source: source,
        words: List.unmodifiable(words),
        visemes: List.unmodifiable(visemes),
        durationMs: durationMs,
        audioSha256: sha256.toLowerCase(),
      );
    } catch (_) {
      return null;
    }
  }
}

/// Dịch vụ quản lý kết nối WebSocket Client thời gian thực với Robot Backend.
/// Hỗ trợ tự động kết nối lại (Auto Reconnect) khi cắm/rút cáp USB Tethering.
class RobotSocketService {
  final AdamFaceEngine engine;

  // Hằng số quản lý trạng thái chờ (Idle / Waiting Mode)
  static const Duration idleTimeoutDuration = Duration(seconds: 15);
  static const Duration batteryStaleTimeout = Duration(seconds: 5);
  static const String defaultWaitingText =
      'Xin chào! Em là Adam — Robot dịch vụ Khoa Công nghệ Cơ khí IUH. Chạm màn hình hoặc nói "Xin chào" để bắt đầu trò chuyện nhé!';
  static const Color defaultWaitingColor = Color(0xFFFFA500);

  // Hằng số nhắc nhở lắng nghe trong phiên (In-session Listening Reminder)
  static const Duration inSessionReminderDuration = Duration(seconds: 5);
  static const Color inSessionReminderColor = Color(0xFFFF007F);
  static const String defaultInSessionReminderText =
      "Adam vẫn đang lắng nghe bạn...";

  String _host;
  int _port;
  WebSocketChannel? _channel;
  StreamSubscription? _subscription;
  Timer? _reconnectTimer;
  Timer? _idleReturnTimer;
  Timer? _inSessionReminderTimer;
  Timer? _batteryStaleTimer;
  bool _isManuallyClosed = false;
  bool _isConnecting = false;
  bool _isDisposed = false;

  bool _isConversationActive = false;
  bool _isFaceDetected = false; // raw face_detected (giữ cho gaze chuyển động)
  bool _isOwnerFacePresent = false; // owner presence từ session_face_present (identity/session, không gate reminder)
  String? _currentSessionId; // session hội thoại hiện tại (non-biometric)
  bool _isInSessionReminderActive = false;
  // Deadline 5s đã hết (tính từ lúc audio cuối kết thúc); chặn re-arm deadline mới và chỉ bị xóa
  // bởi cancellation thật.
  bool _inSessionReminderElapsed = false;
  bool _hasSpokenInTurn = false;
  SubtitleEvent? _lastAnswerSubtitle;

  int _lastGestureSeq = -1;
  String? _lastGestureSessionId;
  final Map<String, DateTime> _lastGestureTimes = <String, DateTime>{};

  final ValueNotifier<bool> isConnected = ValueNotifier<bool>(false);
  final ValueNotifier<String> serverUrlNotifier = ValueNotifier<String>('');
  final IpHistoryStore ipHistoryStore = IpHistoryStore();
  final ValueNotifier<BatteryStatus> batteryNotifier =
      ValueNotifier<BatteryStatus>(BatteryStatus.unknown);
  final ValueNotifier<SubtitleEvent?> subtitleNotifier =
      ValueNotifier<SubtitleEvent?>(
        SubtitleEvent(
          text: defaultWaitingText,
          color: defaultWaitingColor,
          typing: false,
        ),
      );

  bool _isSpeakingAnswer = false;
  bool _isMouthActive = false;

  bool get isSpeakingAnswer => _isSpeakingAnswer;
  bool get isMouthActive => _isMouthActive;
  bool get isConversationActive => _isConversationActive;
  bool get isFaceDetected => _isFaceDetected;
  bool get isSessionFacePresent => _isOwnerFacePresent;
  bool get isInSessionReminderActive => _isInSessionReminderActive;
  bool get isInSessionReminderElapsed => _inSessionReminderElapsed;
  bool get isInSessionReminderTimerActive =>
      _inSessionReminderTimer?.isActive ?? false;
  SubtitleEvent? get lastAnswerSubtitle => _lastAnswerSubtitle;

  // Bounded tracking cho message_id theo repair contract
  static const int _maxTrackedMessageIds = 100;

  // Bounded tracking cho các message_id đã hoàn tất hoặc bị hủy (chặn stale playing/caption)
  final Set<String> _completedMessageIds = <String>{};
  final List<String> _completedMessageOrder = <String>[];
  static const int _maxCompletedMessageIds = 100;

  void _recordCompletedMessage(String id) {
    if (id.isEmpty) return;
    if (_completedMessageIds.contains(id)) return;
    if (_completedMessageOrder.length >= _maxCompletedMessageIds) {
      final oldest = _completedMessageOrder.removeAt(0);
      _completedMessageIds.remove(oldest);
    }
    _completedMessageOrder.add(id);
    _completedMessageIds.add(id);
  }

  bool _isMessageCompleted(String? id) {
    if (id == null || id.isEmpty) return false;
    return _completedMessageIds.contains(id);
  }

  final Duration Function()? _clock;

  final Map<String, String> _readySubtitles = <String, String>{};
  final List<String> _readySubtitleOrder = <String>[];
  final Map<String, Color?> _readySubtitleColors = <String, Color?>{};
  final Map<String, SpeechTimeline?> _readyTimelines = <String, SpeechTimeline?>{};

  final Set<String> _pendingMouthActive = <String>{};
  final List<String> _pendingMouthOrder = <String>[];
  final Map<String, int?> _pendingMouthDurations = <String, int?>{};
  final Map<String, Stopwatch> _pendingMouthStopwatches = <String, Stopwatch>{};
  final Map<String, Duration> _pendingMouthStartClocks = <String, Duration>{};

  final Set<String> _activeSpeakingIds = <String>{};
  final List<String> _activeSpeakingOrder = <String>[];

  // Quản lý phân đoạn phụ đề đang phát thực tế
  Timer? _progressionTimer;
  Stopwatch? _playbackStopwatch;
  Duration _playbackStartClock = Duration.zero;
  String? _activePlaybackMessageId;
  String? _activePlaybackFullText;
  Color? _activePlaybackColor;
  SpeechTimeline? _activePlaybackTimeline;
  int? _activePlaybackDurationMs;

  Set<String> get activeSpeakingIds => Set.unmodifiable(_activeSpeakingIds);
  Set<String> get pendingMouthActiveIds => Set.unmodifiable(_pendingMouthActive);
  Map<String, String> get readySubtitles => Map.unmodifiable(_readySubtitles);
  Map<String, SpeechTimeline?> get readyTimelines => Map.unmodifiable(_readyTimelines);
  String? get activePlaybackMessageId => _activePlaybackMessageId;
  SpeechTimeline? get activePlaybackTimeline => _activePlaybackTimeline;
  bool get isProgressionTimerActive => _progressionTimer?.isActive ?? false;

  static double visemeToOpenness(int id) {
    switch (id) {
      case 0:
        return 0.0;
      case 1:
        return 0.70;
      case 2:
        return 0.85;
      case 3:
        return 0.75;
      case 4:
        return 0.60;
      case 5:
        return 0.50;
      case 6:
        return 0.40;
      case 7:
        return 0.50;
      case 8:
        return 0.80;
      case 9:
        return 0.70;
      case 10:
        return 0.80;
      case 11:
        return 0.40;
      case 12:
        return 0.35;
      case 13:
        return 0.35;
      case 14:
        return 0.25;
      case 15:
        return 0.35;
      case 16:
        return 0.30;
      case 17:
        return 0.20;
      case 18:
        return 0.30;
      case 19:
        return 0.35;
      case 20:
        return 0.10;
      case 21:
        return 0.30;
      default:
        return 0.30;
    }
  }

  void _recordReadySubtitle(
    String id,
    String text, {
    Color? color,
    SpeechTimeline? timeline,
  }) {
    if (id.isEmpty) return;
    if (!_readySubtitles.containsKey(id)) {
      if (_readySubtitleOrder.length >= _maxTrackedMessageIds) {
        final oldest = _readySubtitleOrder.removeAt(0);
        _readySubtitles.remove(oldest);
        _readySubtitleColors.remove(oldest);
        _readyTimelines.remove(oldest);
      }
      _readySubtitleOrder.add(id);
      _readySubtitles[id] = text;
      _readySubtitleColors[id] = color;
      _readyTimelines[id] = timeline;
    } else {
      // Chỉ cập nhật nếu text mới dài hơn hoặc bằng (tránh typing prefix ngắn đè mất full text ban đầu)
      final existing = _readySubtitles[id] ?? '';
      if (text.length >= existing.length) {
        _readySubtitles[id] = text;
        _readySubtitleColors[id] = color;
        _readyTimelines[id] = timeline ?? _readyTimelines[id];
      }
    }
  }

  void _removeReadySubtitle(String id) {
    _readySubtitles.remove(id);
    _readySubtitleOrder.remove(id);
    _readySubtitleColors.remove(id);
    _readyTimelines.remove(id);
  }

  void _addPendingMouth(String id, {int? durationMs}) {
    if (id.isEmpty) return;
    if (_pendingMouthActive.contains(id)) {
      if (durationMs != null && durationMs > 0) {
        _pendingMouthDurations[id] = durationMs;
      }
      return;
    }
    if (_pendingMouthOrder.length >= _maxTrackedMessageIds) {
      final oldest = _pendingMouthOrder.removeAt(0);
      _pendingMouthActive.remove(oldest);
      _pendingMouthDurations.remove(oldest);
      _pendingMouthStopwatches.remove(oldest)?.stop();
      _pendingMouthStartClocks.remove(oldest);
    }
    _pendingMouthOrder.add(id);
    _pendingMouthActive.add(id);
    if (durationMs != null && durationMs > 0) {
      _pendingMouthDurations[id] = durationMs;
    }
    final clock = _clock;
    if (clock != null) {
      _pendingMouthStartClocks[id] = clock();
    } else {
      _pendingMouthStopwatches[id] = Stopwatch()..start();
    }
  }

  void _removePendingMouth(String id) {
    _pendingMouthActive.remove(id);
    _pendingMouthOrder.remove(id);
    _pendingMouthDurations.remove(id);
    _pendingMouthStopwatches.remove(id)?.stop();
    _pendingMouthStartClocks.remove(id);
  }

  void _addActiveSpeaking(String id) {
    if (id.isEmpty) return;
    if (_activeSpeakingIds.contains(id)) return;
    if (_activeSpeakingOrder.length >= _maxTrackedMessageIds) {
      final oldest = _activeSpeakingOrder.removeAt(0);
      _activeSpeakingIds.remove(oldest);
    }
    _activeSpeakingOrder.add(id);
    _activeSpeakingIds.add(id);
  }

  void _removeActiveSpeaking(String id) {
    _activeSpeakingIds.remove(id);
    _activeSpeakingOrder.remove(id);
  }

  void _cancelProgressionTimer() {
    _progressionTimer?.cancel();
    _progressionTimer = null;
    _playbackStopwatch?.stop();
    _playbackStopwatch = null;
    _playbackStartClock = Duration.zero;
    _activePlaybackMessageId = null;
    _activePlaybackFullText = null;
    _activePlaybackColor = null;
    _activePlaybackTimeline = null;
    _activePlaybackDurationMs = null;
  }

  void _clearAllSegmentTracking() {
    _cancelProgressionTimer();
    engine.setTimedMouthOpenness(null);
    _readySubtitles.clear();
    _readySubtitleOrder.clear();
    _readySubtitleColors.clear();
    _readyTimelines.clear();
    _pendingMouthActive.clear();
    _pendingMouthOrder.clear();
    _pendingMouthDurations.clear();
    for (final s in _pendingMouthStopwatches.values) {
      s.stop();
    }
    _pendingMouthStopwatches.clear();
    _pendingMouthStartClocks.clear();
    _activeSpeakingIds.clear();
    _activeSpeakingOrder.clear();
    _completedMessageIds.clear();
    _completedMessageOrder.clear();
  }

  /// Dọn dẹp miệng đang nói và timer phát hiện tại (fail-safe khi nhận speaking=false hoặc state speaking=false),
  /// nhưng bảo toàn các caption chuẩn bị (_readySubtitles) và mouth ACK đến trước (_pendingMouthActive)
  /// của các segment tiếp theo (như segment B trong lượt multi-segment).
  void _clearActiveSpeakingFailSafe() {
    _cancelProgressionTimer();
    engine.setTimedMouthOpenness(null);
    _finalizeSubtitleTyping();
    _activeSpeakingIds.clear();
    _activeSpeakingOrder.clear();
  }

  Duration _getPlaybackElapsed() {
    final clock = _clock;
    if (clock != null) {
      final elapsed = clock() - _playbackStartClock;
      return elapsed.isNegative ? Duration.zero : elapsed;
    }
    return _playbackStopwatch?.elapsed ?? Duration.zero;
  }

  void _startSegmentPlayback(
    String messageId,
    String fullText, {
    Color? color,
    int? durationMs,
    SpeechTimeline? timeline,
    Stopwatch? existingStopwatch,
    Duration? existingStartClock,
  }) {
    _cancelProgressionTimer();

    if (fullText.trim().isEmpty) return;

    _activePlaybackMessageId = messageId;
    _activePlaybackFullText = fullText;
    _activePlaybackColor = color;
    _activePlaybackTimeline = timeline;
    _activePlaybackDurationMs = durationMs;

    final clock = _clock;
    if (clock != null) {
      _playbackStartClock = existingStartClock ?? clock();
    } else {
      _playbackStopwatch = existingStopwatch ?? (Stopwatch()..start());
    }

    if (timeline != null) {
      debugPrint(
        '[RobotSocket] Subtitle timed playback started: msg_id=$messageId words=${timeline.words.length} visemes=${timeline.visemes.length} duration=${timeline.durationMs}ms',
      );
    } else {
      final effectiveDuration = (durationMs != null && durationMs > 0)
          ? durationMs
          : (fullText.trim().split(RegExp(r'\s+')).length * 300).clamp(1000, 10000);
      debugPrint(
        '[RobotSocket] [Fallback] Ước lượng tiến độ phụ đề (không có native timing): msg_id=$messageId duration=${effectiveDuration}ms',
      );
    }

    _tickPlaybackProgress();

    _progressionTimer = Timer.periodic(const Duration(milliseconds: 20), (timer) {
      if (_isDisposed || _activePlaybackMessageId != messageId) {
        timer.cancel();
        return;
      }
      _tickPlaybackProgress();
    });
  }

  void _tickPlaybackProgress() {
    final messageId = _activePlaybackMessageId;
    final fullText = _activePlaybackFullText;
    final timeline = _activePlaybackTimeline;
    final color = _activePlaybackColor;
    if (messageId == null || fullText == null) return;

    final elapsed = _getPlaybackElapsed();
    final elapsedMs = elapsed.inMicroseconds / 1000.0;

    if (timeline != null) {
      // 1. Native provider word timing; Edge has no viseme stream.
      String currentText = '';
      for (final w in timeline.words) {
        if (w.offsetMs <= elapsedMs) {
          if (w.end <= fullText.length) {
            currentText = fullText.substring(0, w.end);
          } else {
            currentText = fullText;
          }
        } else {
          break;
        }
      }

      int activeVisemeId = 0;
      for (final v in timeline.visemes) {
        if (v.offsetMs <= elapsedMs) {
          activeVisemeId = v.id;
        } else {
          break;
        }
      }

      if (timeline.visemes.isEmpty) {
        engine.setTimedMouthOpenness(null);
      } else if (elapsedMs >= timeline.durationMs) {
        // Hết thời lượng âm thanh: đóng miệng (silence), giữ nguyên chữ, typing=true
        engine.setTimedMouthOpenness(0.0);
      } else {
        final openness = visemeToOpenness(activeVisemeId);
        engine.setTimedMouthOpenness(openness);
      }

      if (subtitleNotifier.value?.text != currentText ||
          subtitleNotifier.value?.messageId != messageId ||
          subtitleNotifier.value?.typing != true) {
        subtitleNotifier.value = SubtitleEvent(
          text: currentText,
          color: color,
          typing: true,
          messageId: messageId,
        );
      }
    } else {
      // 2. Legacy fallback mode (audio-word heuristic estimation)
      final effectiveDurationMs = (_activePlaybackDurationMs != null && _activePlaybackDurationMs! > 0)
          ? _activePlaybackDurationMs!.toDouble()
          : (fullText.split(RegExp(r'\s+')).length * 300.0).clamp(1000.0, 10000.0);

      final progress = (elapsedMs / effectiveDurationMs).clamp(0.0, 1.0);
      final words = fullText.split(' ');
      String currentText;
      if (progress >= 1.0) {
        currentText = fullText;
      } else {
        final wordsToShow = (progress * words.length).floor();
        currentText = words.take(wordsToShow).join(' ');
      }

      if (subtitleNotifier.value?.text != currentText ||
          subtitleNotifier.value?.messageId != messageId ||
          subtitleNotifier.value?.typing != true) {
        subtitleNotifier.value = SubtitleEvent(
          text: currentText,
          color: color,
          typing: true,
          messageId: messageId,
        );
      }
    }
  }

  @visibleForTesting
  void updatePlaybackProgressForTesting(int elapsedMs) {
    if (_activePlaybackMessageId == null) return;
    _tickPlaybackProgress();
  }

  void _syncSpeakingState({bool immediate = false}) {
    final bool shouldSpeak = _activeSpeakingIds.isNotEmpty;
    _isMouthActive = shouldSpeak;
    _isSpeakingAnswer = shouldSpeak;
    if (shouldSpeak) {
      engine.setActivityContext(FaceActivityContext.speaking);
      _cancelIdleTimer();
      engine.setSpeaking(true);
    } else {
      engine.setSpeaking(false, immediate: immediate);
      if (engine.activityContext == FaceActivityContext.speaking) {
        engine.setActivityContext(FaceActivityContext.listening);
      }
      _startIdleTimer();
    }
  }

  String get host => _host;
  int get port => _port;
  String get serverUrl => 'ws://$_host:$_port';
  bool get isIdleTimerActive => _idleReturnTimer?.isActive ?? false;

  /// Bộ đệm bounded lưu các decision_id đã được đánh dấu hoặc thực thi qua choreography
  final Set<String> _choreographyDecisions = <String>{};
  final List<String> _decisionOrder = <String>[];
  final Set<String> _executedChoreographies = <String>{};
  final List<String> _executedOrder = <String>[];
  static const int _maxTrackedDecisions = 100;

  void _recordChoreographyDecision(String decisionId) {
    if (decisionId.isEmpty) return;
    if (_choreographyDecisions.contains(decisionId)) return;
    if (_decisionOrder.length >= _maxTrackedDecisions) {
      final oldest = _decisionOrder.removeAt(0);
      _choreographyDecisions.remove(oldest);
    }
    _decisionOrder.add(decisionId);
    _choreographyDecisions.add(decisionId);
  }

  void _recordChoreographyExecuted(String decisionId) {
    if (decisionId.isEmpty) return;
    _recordChoreographyDecision(decisionId);
    if (_executedChoreographies.contains(decisionId)) return;
    if (_executedOrder.length >= _maxTrackedDecisions) {
      final oldest = _executedOrder.removeAt(0);
      _executedChoreographies.remove(oldest);
    }
    _executedOrder.add(decisionId);
    _executedChoreographies.add(decisionId);
  }

  bool _isChoreographyHandled(String? decisionId) {
    if (decisionId == null || decisionId.isEmpty) return false;
    return _choreographyDecisions.contains(decisionId);
  }

  bool _isChoreographyExecuted(String? decisionId) {
    if (decisionId == null || decisionId.isEmpty) return false;
    return _executedChoreographies.contains(decisionId);
  }

  RobotSocketService({
    required this.engine,
    String initialHost = '192.168.42.238',
    int initialPort = 8765,
    Duration Function()? clock,
  }) : _host = initialHost,
       _port = initialPort,
       _clock = clock {
    serverUrlNotifier.value = serverUrl;
    ipHistoryStore.load();
  }

  /// Chuẩn hóa trạng thái phụ đề khi bị ngắt, lỗi hoặc kết thúc bất thường
  void _finalizeSubtitleTyping([String? newText]) {
    _cancelProgressionTimer();
    engine.setTimedMouthOpenness(null);
    if (newText != null && newText.isNotEmpty) {
      subtitleNotifier.value = SubtitleEvent(
        text: newText,
        append: false,
        color: subtitleNotifier.value?.color,
        typing: false,
      );
    } else if (subtitleNotifier.value != null && subtitleNotifier.value!.typing) {
      subtitleNotifier.value = SubtitleEvent(
        text: subtitleNotifier.value!.text,
        append: false,
        color: subtitleNotifier.value!.color,
        typing: false,
      );
    }
  }

  /// Hủy bộ đếm nhắc nhở lắng nghe trong phiên
  void _cancelInSessionReminderTimer() {
    _inSessionReminderTimer?.cancel();
    _inSessionReminderTimer = null;
    // Cancellation thật (audio mới / session end / disconnect) xóa luôn trạng thái đã hết deadline.
    _inSessionReminderElapsed = false;
  }

  /// Hủy nhắc nhở và tùy chọn khôi phục phụ đề câu trả lời trước
  void _cancelInSessionReminder({bool revertSubtitle = false}) {
    _cancelInSessionReminderTimer();
    if (_isInSessionReminderActive) {
      _isInSessionReminderActive = false;
      if (revertSubtitle && _lastAnswerSubtitle != null) {
        subtitleNotifier.value = _lastAnswerSubtitle;
      }
    }
  }

  /// Bắt đầu one-shot timer 5s đếm từ lúc audio cuối kết thúc để hiển thị nhắc nhở lắng nghe (#FF007F).
  ///
  /// Deadline độc lập với mặt/owner: vắng mặt, chưa từng có gaze hay người khác đều vẫn tính đủ 5s.
  /// Idempotent: gaze ~12Hz, ACK terminal lặp, state lặp hay duplicate ACK không reset deadline gốc.
  void _startInSessionReminderTimer() {
    if (isInSessionReminderTimerActive || _inSessionReminderElapsed) return;
    _cancelInSessionReminderTimer();
    if (_isDisposed || _isManuallyClosed) return;
    if (!_isConversationActive) return;
    if (engine.isSpeaking || _isSpeakingAnswer || _isMouthActive) return;
    if (_activeSpeakingIds.isNotEmpty ||
        _readySubtitles.isNotEmpty ||
        _pendingMouthActive.isNotEmpty) {
      return;
    }

    _inSessionReminderTimer = Timer(inSessionReminderDuration, () {
      _inSessionReminderTimer = null;
      if (_isDisposed || _isManuallyClosed) return;
      if (!_isConversationActive) return;
      // Deadline đã hết: ghi nhận thời gian đã chờ rồi hiển thị theo guard.
      _inSessionReminderElapsed = true;
      _maybeShowInSessionReminder();
    });
  }

  /// Hiển thị nhắc nhở hồng khi deadline 5s đã hết và mọi guard hợp lệ.
  ///
  /// KHÔNG gate theo owner/mặt: pink hiện dù owner vắng, raw face false, chưa từng có gaze hay stranger,
  /// miễn phiên còn active và không còn audio/subtitle/pending segment.
  void _maybeShowInSessionReminder() {
    if (!_inSessionReminderElapsed) return;
    if (_isInSessionReminderActive) return;
    if (_isDisposed || _isManuallyClosed) return;
    if (!_isConversationActive) return;
    if (engine.isSpeaking || _isSpeakingAnswer || _isMouthActive) return;
    if (_activeSpeakingIds.isNotEmpty ||
        _readySubtitles.isNotEmpty ||
        _pendingMouthActive.isNotEmpty) {
      return;
    }

    _isInSessionReminderActive = true;
    subtitleNotifier.value = SubtitleEvent(
      text: defaultInSessionReminderText,
      color: inSessionReminderColor,
      typing: false,
    );
    debugPrint(
      '[RobotSocket] In-session listening reminder activated (#FF007F).',
    );
  }

  /// Arm nhắc nhở 5s nếu thỏa mãn mọi guard sau câu trả lời.
  void _maybeStartInSessionReminder() {
    if (!_isConversationActive) return;
    if (engine.isSpeaking || _isSpeakingAnswer || _isMouthActive) return;
    if (_activeSpeakingIds.isNotEmpty ||
        _readySubtitles.isNotEmpty ||
        _pendingMouthActive.isNotEmpty) {
      return;
    }
    if (_isInSessionReminderActive) return;

    _maybeShowInSessionReminder();
    if (_hasSpokenInTurn) {
      _startInSessionReminderTimer();
    }
  }

  /// Đưa toàn bộ giao diện về trạng thái đợi (Idle / Waiting Mode):
  /// 1. Phụ đề: Đổi về câu chào mặc định phát quang màu cam (#FFA500, typing = false).
  /// 2. Biểu cảm: Trở về biểu cảm chuẩn NORMAL (mắt chớp tự nhiên).
  /// 3. Khẩu hình: Dừng hoàn toàn cử động miệng (setSpeaking(false)).
  void resetToWaitingMode() {
    _cancelIdleTimer();
    _cancelInSessionReminder();
    _isConversationActive = false;
    _currentSessionId = null;
    _isOwnerFacePresent = false;
    _hasSpokenInTurn = false;
    _lastAnswerSubtitle = null;
    _clearAllSegmentTracking();
    _syncSpeakingState(immediate: true);
    engine.setActivityContext(FaceActivityContext.idle);
    engine.setSpeaking(false, immediate: true);
    engine.setEmotion('NORMAL');
    subtitleNotifier.value = SubtitleEvent(
      text: defaultWaitingText,
      color: defaultWaitingColor,
      typing: false,
      append: false,
    );
    debugPrint(
      '[RobotSocket] Subtitle reset: text="$defaultWaitingText"',
    );
    debugPrint(
      '[RobotSocket] -> Đã tự động quay về trạng thái đợi (Waiting Mode).',
    );
  }

  /// Khởi động bộ đếm 15 giây không tương tác để tự động về trạng thái đợi
  void _startIdleTimer() {
    _cancelIdleTimer();
    if (_isDisposed || _isManuallyClosed) return;
    if (engine.isSpeaking) return;
    if (_isConversationActive) return; // Bảo vệ: Tuyệt đối không reset idle 15s khi phiên đang active!

    _idleReturnTimer = Timer(idleTimeoutDuration, () {
      debugPrint(
        '[RobotSocket] Đã hết 15 giây không tương tác -> Kích hoạt trạng thái đợi.',
      );
      resetToWaitingMode();
    });
  }

  /// Hủy bộ đếm thời gian rảnh
  void _cancelIdleTimer() {
    _idleReturnTimer?.cancel();
    _idleReturnTimer = null;
  }

  /// Khởi động kết nối WebSocket
  void connect() {
    _isManuallyClosed = false;
    _reconnectTimer?.cancel();

    if (_isConnecting || isConnected.value) return;

    _isConnecting = true;
    final uri = Uri.parse('ws://$_host:$_port');
    serverUrlNotifier.value = uri.toString();

    debugPrint('[RobotSocket] Đang kết nối tới $uri ...');

    try {
      _channel = WebSocketChannel.connect(uri);

      _subscription = _channel!.stream.listen(
        (message) {
          if (!isConnected.value) {
            isConnected.value = true;
            _isConnecting = false;
            debugPrint('[RobotSocket] -> Đã kết nối thành công tới AI ADAM!');
          }
          handleIncomingMessage(message);
        },
        onError: (error) {
          debugPrint('[RobotSocket] Lỗi kết nối: $error');
          _handleDisconnect();
        },
        onDone: () {
          debugPrint('[RobotSocket] Kết nối đóng (onDone).');
          _handleDisconnect();
        },
        cancelOnError: true,
      );
    } catch (e) {
      debugPrint('[RobotSocket] Ngoại lệ kết nối: $e');
      _handleDisconnect();
    }
  }

  /// Xử lý phân tích gói tin JSON từ Server
  @visibleForTesting
  void handleIncomingMessage(dynamic raw) {
    try {
      final Map<String, dynamic> data = jsonDecode(raw as String);
      final String type = (data['type'] ?? '').toString().toLowerCase();

      switch (type) {
        case 'emotion':
          final emotionVal = data['value']?.toString() ?? 'NORMAL';
          final String? decisionId = data['decision_id']?.toString();
          final bool hasChoreography = data['has_choreography'] == true;

          if (hasChoreography || _isChoreographyHandled(decisionId)) {
            if (decisionId != null && decisionId.isNotEmpty) {
              _recordChoreographyDecision(decisionId);
            }
            debugPrint(
              '[RobotSocket] Bỏ qua legacy emotion ($emotionVal) vì quyết định $decisionId có choreography.',
            );
            break;
          }

          engine.setEmotion(emotionVal);
          debugPrint('[RobotSocket] Nhận biểu cảm legacy: $emotionVal');
          if (emotionVal.toUpperCase() != 'NORMAL') {
            if (!engine.isSpeaking) {
              _startIdleTimer();
            }
          }
          break;

        case 'emotion_cue':
          final cueVal = data['value']?.toString() ?? 'NORMAL';
          final int durationMs = (data['duration_ms'] is num)
              ? (data['duration_ms'] as num).toInt()
              : 3000;
          final String? decisionId = data['decision_id']?.toString();
          final bool hasChoreography = data['has_choreography'] == true;

          if (hasChoreography || _isChoreographyHandled(decisionId)) {
            if (decisionId != null && decisionId.isNotEmpty) {
              _recordChoreographyDecision(decisionId);
            }
            debugPrint(
              '[RobotSocket] Bỏ qua legacy emotion_cue ($cueVal) vì quyết định $decisionId có choreography.',
            );
            break;
          }

          engine.applyEmotionCue(cueVal, durationMs: durationMs);
          debugPrint(
            '[RobotSocket] Nhận transient emotion cue legacy: $cueVal (${durationMs}ms)',
          );
          break;

        case 'emotion_choreography':
          final String? decisionId = data['decision_id']?.toString();
          if (decisionId != null && decisionId.isNotEmpty) {
            if (_isChoreographyExecuted(decisionId)) {
              debugPrint(
                '[RobotSocket] Bỏ qua trùng lặp choreography cho decision $decisionId',
              );
              break;
            }
            _recordChoreographyExecuted(decisionId);
          }

          engine.applyChoreography(data);
          debugPrint(
            '[RobotSocket] Nhận emotion choreography: turn=${data['turn_id']}, gen=${data['generation']}, dec=$decisionId',
          );
          if (!engine.isSpeaking) {
            _startIdleTimer();
          }
          break;

        case 'cancel_choreography':
          final int? generation = (data['generation'] is num)
              ? (data['generation'] as num).toInt()
              : null;
          final String? turnId = data['turn_id']?.toString();
          engine.cancelChoreography(generation: generation, turnId: turnId);
          debugPrint(
            '[RobotSocket] Nhận cancel choreography: turn=$turnId, gen=$generation',
          );
          break;

        case 'speaking':
          final bool speaking = data['value'] == true;
          if (speaking) {
            _cancelInSessionReminder();
            engine.setActivityContext(FaceActivityContext.speaking);
            _cancelIdleTimer();
            // Note: speaking=true đơn lẻ không mở miệng (chỉ nhép khi có cả subtitle nonempty cùng ID và mouth active cùng ID)
          } else {
            _clearActiveSpeakingFailSafe();
            _syncSpeakingState(immediate: true);
          }
          break;

        case 'mouth':
          final active = data['active'] == true;
          final String? messageId = data['message_id']?.toString().trim();
          final int? durationMs = (data['duration_ms'] is num)
              ? (data['duration_ms'] as num).toInt()
              : null;

          if (messageId != null && messageId.isNotEmpty && _isMessageCompleted(messageId)) {
            debugPrint('[RobotSocket] Bỏ qua stale mouth cho msg_id đã hoàn tất: $messageId (active=$active)');
            break;
          }

          if (active) {
            _cancelInSessionReminder();
            _hasSpokenInTurn = true;
            if (messageId != null && messageId.isNotEmpty) {
              // Duplicate playing check: chặn duplicate playing cho ID đã active dù current ID khác
              if (_activeSpeakingIds.contains(messageId)) {
                debugPrint(
                  '[RobotSocket] Bỏ qua duplicate mouth active cho msg_id đã active: $messageId (current activePlaybackMessageId=$_activePlaybackMessageId)',
                );
                break;
              }

              final readyText = _readySubtitles[messageId];
              if (readyText != null && readyText.trim().isNotEmpty) {
                // Đã có subtitle nonempty cùng ID -> mở miệng nhép & bắt đầu hiển thị tiến độ
                final existingStopwatch = _pendingMouthStopwatches.remove(messageId);
                final existingStartClock = _pendingMouthStartClocks.remove(messageId);
                _removePendingMouth(messageId);
                _addActiveSpeaking(messageId);
                _syncSpeakingState();
                final color = _readySubtitleColors[messageId];
                final timeline = _readyTimelines[messageId];
                _startSegmentPlayback(
                  messageId,
                  readyText,
                  color: color,
                  durationMs: durationMs,
                  timeline: timeline,
                  existingStopwatch: existingStopwatch,
                  existingStartClock: existingStartClock,
                );
              } else {
                // ACK tới trước subtitle -> lưu vào pending kèm duration
                _addPendingMouth(messageId, durationMs: durationMs);
              }
            }
          } else {
            // mouth đóng / played: hoàn tất toàn bộ câu và đóng miệng
            if (messageId != null && messageId.isNotEmpty) {
              final bool isActiveSegment = messageId == _activePlaybackMessageId;
              final bool wasSpeaking = _activeSpeakingIds.contains(messageId);
              if (isActiveSegment || wasSpeaking) {
                _recordCompletedMessage(messageId);
              }
              if (isActiveSegment) {
                _cancelProgressionTimer();
                engine.setTimedMouthOpenness(null);
                final readyText = _readySubtitles[messageId];
                if (readyText != null && readyText.trim().isNotEmpty) {
                  final color = _readySubtitleColors[messageId];
                  subtitleNotifier.value = SubtitleEvent(
                    text: readyText,
                    color: color,
                    typing: false,
                    messageId: messageId,
                  );
                  debugPrint(
                    '[RobotSocket] Subtitle completed: msg_id=$messageId text="$readyText"',
                  );
                } else if (subtitleNotifier.value?.messageId == messageId &&
                    (subtitleNotifier.value?.typing ?? false)) {
                  subtitleNotifier.value = SubtitleEvent(
                    text: subtitleNotifier.value!.text,
                    color: subtitleNotifier.value!.color,
                    typing: false,
                    messageId: messageId,
                  );
                  debugPrint(
                    '[RobotSocket] Subtitle completed: msg_id=$messageId text="${subtitleNotifier.value!.text}"',
                  );
                }
              }
              _removeActiveSpeaking(messageId);
              _removePendingMouth(messageId);
              _removeReadySubtitle(messageId);
            } else {
              _cancelProgressionTimer();
              engine.setTimedMouthOpenness(null);
              _clearAllSegmentTracking();
            }
            _syncSpeakingState(immediate: true);

            // Kiểm tra xem đã kết thúc toàn bộ câu trả lời cuối chưa
            if (_activeSpeakingIds.isEmpty &&
                _readySubtitles.isEmpty &&
                _pendingMouthActive.isEmpty &&
                !engine.isSpeaking &&
                !_isSpeakingAnswer &&
                !_isMouthActive) {
              if (subtitleNotifier.value != null &&
                  subtitleNotifier.value!.text.trim().isNotEmpty &&
                  subtitleNotifier.value!.text != defaultWaitingText &&
                  subtitleNotifier.value!.text != defaultInSessionReminderText) {
                _lastAnswerSubtitle = subtitleNotifier.value;
              }
              _hasSpokenInTurn = true;
              _maybeStartInSessionReminder();
            }
          }
          break;

        case 'subtitle':
          final String text = data['text']?.toString() ?? '';
          final bool append = data['append'] == true;
          final bool typing = data['typing'] == true;
          final String? hexColor = data['color']?.toString();
          final Color? color = hexColor != null
              ? _parseHexColor(hexColor)
              : null;
          final String? messageId = data['message_id']?.toString().trim();

          if (messageId != null && messageId.isNotEmpty && _isMessageCompleted(messageId)) {
            debugPrint('[RobotSocket] Bỏ qua stale subtitle cho msg_id đã hoàn tất: $messageId');
            break;
          }

          final rawTiming = data['timing'] ?? data['timeline'];
          SpeechTimeline? timeline;
          if (rawTiming != null) {
            timeline = SpeechTimeline.tryParse(rawTiming, text);
            if (timeline == null) {
              debugPrint(
                '[RobotSocket] Speech timeline invalid, fallback to estimation: msg_id=$messageId',
              );
            }
          }

          if (messageId != null && messageId.isNotEmpty) {
            if (text.trim().isEmpty) {
              // Clear subtitle cùng ID (do publish thất bại hoặc interrupt) -> hủy timer nếu khớp active, xóa pending/ready
              final bool isActiveSegment = messageId == _activePlaybackMessageId;
              if (isActiveSegment) {
                _cancelProgressionTimer();
                engine.setTimedMouthOpenness(null);
              }
              _removeReadySubtitle(messageId);
              _removePendingMouth(messageId);
              _removeActiveSpeaking(messageId);
              if (subtitleNotifier.value?.messageId == messageId) {
                subtitleNotifier.value = SubtitleEvent(
                  text: '',
                  color: color,
                  typing: false,
                  messageId: messageId,
                );
              }
              debugPrint('[RobotSocket] Subtitle cleared: msg_id=$messageId');
              _syncSpeakingState(immediate: true);
              break;
            }

            // Ghi nhận subtitle vào buffer ready
            _cancelInSessionReminder();
            _cancelInSessionReminderTimer();
            _recordReadySubtitle(messageId, text, color: color, timeline: timeline);
            debugPrint(
              '[RobotSocket] Subtitle buffered: msg_id=$messageId text="$text" hasTimeline=${timeline != null}',
            );

            if (_activeSpeakingIds.contains(messageId)) {
              // Segment này đang phát thực sự: nếu có cập nhật phụ đề cùng ID thì áp dụng
              if (_activePlaybackMessageId == messageId) {
                _activePlaybackColor = color ?? _activePlaybackColor;
                if (timeline != null) {
                  _activePlaybackFullText = text;
                  _activePlaybackTimeline = timeline;
                  _tickPlaybackProgress();
                } else if (_activePlaybackTimeline != null) {
                  // Phân đoạn đang phát theo Native Azure Timeline:
                  // Prefix / update typing không timing không được đè clock-derived caption hoặc thay canonical fulltext trong readybuffer.
                  // Giữ native clock / fulltext / timeline, tick tiến độ theo clock hiện tại.
                  _tickPlaybackProgress();
                } else if (typing) {
                  subtitleNotifier.value = SubtitleEvent(
                    text: text,
                    append: append,
                    color: color,
                    typing: true,
                    messageId: messageId,
                  );
                } else if (text == _activePlaybackFullText) {
                  // Cùng text nhưng thiếu hoặc invalid timing mới: giữ nguyên timeline hợp lệ hiện tại (không bỏ timing, không đổi elapsed)
                  _tickPlaybackProgress();
                } else {
                  // Text thay đổi mà không có timing mới: không dùng offset cũ cho text mới, fallback ước lượng và giữ tiến độ
                  _activePlaybackFullText = text;
                  _activePlaybackTimeline = null;
                  debugPrint(
                    '[RobotSocket] [Fallback] Subtitle update thay đổi text không có timeline mới: msg_id=$messageId',
                  );
                  _tickPlaybackProgress();
                }
              } else {
                // Caption của ID cũ còn trong active set không được render đè segment đang active playback
                debugPrint(
                  '[RobotSocket] Bỏ qua render subtitle cho segment cũ $messageId vì đang phát $_activePlaybackMessageId',
                );
              }
              debugPrint(
                '[RobotSocket] Subtitle updated: msg_id=$messageId typing=${subtitleNotifier.value?.typing} text="${subtitleNotifier.value?.text}"',
              );
            } else if (_pendingMouthActive.contains(messageId)) {
              // ACK playing đã tới trước và đang chờ subtitle này -> mở miệng & bắt đầu playback
              final durationMs = _pendingMouthDurations[messageId];
              final existingStopwatch = _pendingMouthStopwatches.remove(messageId);
              final existingStartClock = _pendingMouthStartClocks.remove(messageId);
              _removePendingMouth(messageId);
              _addActiveSpeaking(messageId);
              _syncSpeakingState();
              _startSegmentPlayback(
                messageId,
                text,
                color: color,
                durationMs: durationMs,
                timeline: timeline,
                existingStopwatch: existingStopwatch,
                existingStartClock: existingStartClock,
              );
            } else {
              // Caption chuẩn bị được gửi trước publish -> BUFFER LẠI, CHƯA HIỂN THỊ
              // Chỉ hiển thị khi ACK mouth active cùng ID tới từ Pi!
            }

            // Đặt thinking nếu robot chưa nói (để báo nhận tín hiệu)
            if (typing && !engine.isSpeaking && !_isSpeakingAnswer && !_isMouthActive) {
              engine.setActivityContext(FaceActivityContext.thinking);
            }
          } else {
            // Subtitle không có message_id
            final bool isInAudioTurn = _activeSpeakingIds.isNotEmpty || _isSpeakingAnswer || _isMouthActive;
            if (isInAudioTurn && typing) {
              // Bỏ qua typing không ID trong turn audio để không đè lên caption đang phát thực
              debugPrint('[RobotSocket] Bỏ qua subtitle typing không ID trong turn audio: $text');
              break;
            }

            _cancelInSessionReminder();
            if (typing || text.trim().isNotEmpty) {
              _hasSpokenInTurn = false;
            }

            subtitleNotifier.value = SubtitleEvent(
              text: text,
              append: append,
              color: color,
              typing: typing,
              messageId: null,
            );

            if (typing) {
              if (!engine.isSpeaking && !_isSpeakingAnswer && !_isMouthActive) {
                engine.setActivityContext(FaceActivityContext.thinking);
              }
              _cancelIdleTimer();
            } else if (text == defaultWaitingText) {
              engine.setActivityContext(FaceActivityContext.idle);
              _cancelIdleTimer();
            } else {
              if (!engine.isSpeaking && !_isSpeakingAnswer && !_isMouthActive) {
                engine.setActivityContext(FaceActivityContext.listening);
                _startIdleTimer();
              }
            }
          }
          break;

        case 'pause':
        case 'abort':
        case 'stop':
        case 'interrupted':
        case 'failed':
        case 'error':
          _cancelInSessionReminder();
          _hasSpokenInTurn = false;
          _cancelProgressionTimer();
          _clearAllSegmentTracking();
          _syncSpeakingState(immediate: true);
          engine.setSpeaking(false, immediate: true);
          engine.setActivityContext(FaceActivityContext.listening);
          _finalizeSubtitleTyping(data['text']?.toString());
          _startIdleTimer();
          break;

        case 'state':
          debugPrint('[RobotSocket] Robot State: $data');
          final bool? convActive = data['conversation_active'] as bool?;
          final bool? spkActive = data['speaking'] as bool?;
          final String? stateSessionId =
              data['session_id']?.toString().trim();
          // Terminal state thuộc phiên cũ (có ID khác phiên hiện tại) -> bỏ qua TRƯỚC fail-safe
          // để không đóng phiên mới / không tắt mouth/pink của phiên hiện tại.
          if (convActive == false &&
              stateSessionId != null &&
              stateSessionId.isNotEmpty &&
              _currentSessionId != null &&
              stateSessionId != _currentSessionId) {
            debugPrint(
              '[RobotSocket] Bỏ qua terminal state phiên cũ: $stateSessionId (hiện tại $_currentSessionId)',
            );
            break;
          }
          if (spkActive == false) {
            _clearActiveSpeakingFailSafe();
            _syncSpeakingState(immediate: true);
          }
          if (convActive == false) {
            // Backend phát tín hiệu kết thúc hội thoại -> đưa về chế độ đợi
            _currentSessionId = null;
            _isConversationActive = false;
            _cancelInSessionReminder();
            resetToWaitingMode();
          } else if (convActive == true) {
            // State activation có thể kèm session_id (optional); legacy không ID thì giữ nguyên.
            if (stateSessionId != null && stateSessionId.isNotEmpty) {
              if (stateSessionId != _currentSessionId) _isOwnerFacePresent = false;
              if (_currentSessionId != null && stateSessionId != _currentSessionId) {
                // Phiên mới thay phiên cũ: dọn caption/segment/reminder/owner cũ trước khi activate.
                debugPrint(
                  '[RobotSocket] Phiên mới $stateSessionId thay phiên cũ $_currentSessionId -> reset state tablet.',
                );
                resetToWaitingMode();
              }
              _currentSessionId = stateSessionId;
            }
            _isConversationActive = true;
            _cancelIdleTimer();
            if (!engine.isSpeaking) {
              engine.setActivityContext(FaceActivityContext.listening);
            }
            _maybeStartInSessionReminder();
          }
          break;

        case 'gaze':
          final String? gazeSessionId = data['session_id']?.toString().trim();
          // Event khác phiên: bỏ qua gaze thuộc session ID khác (chỉ kiểm khi cả 2 phía có ID).
          if (gazeSessionId != null &&
              gazeSessionId.isNotEmpty &&
              _currentSessionId != null &&
              gazeSessionId != _currentSessionId) {
            debugPrint(
              '[RobotSocket] Bỏ qua gaze thuộc phiên cũ: $gazeSessionId (hiện tại $_currentSessionId)',
            );
            break;
          }
          final num x = data['x'] is num ? data['x'] as num : 0.0;
          final num y = data['y'] is num ? data['y'] as num : 0.0;
          final bool faceDetected = data['face_detected'] == true;
          _isFaceDetected = faceDetected; // raw, giữ chuyển động gaze
          // Owner presence: protocol mới gửi session_face_present (non-bool => false).
          // Thiếu field chỉ fallback raw khi cả state/gaze không có session ID (legacy).
          final bool ownerPresent = data.containsKey('session_face_present')
              ? data['session_face_present'] == true
              : _currentSessionId == null && gazeSessionId == null && faceDetected;
          _isOwnerFacePresent = ownerPresent;
          final int? sourceTimestampMs = data['source_timestamp_ms'] is num
              ? (data['source_timestamp_ms'] as num).toInt()
              : null;
          final String? userEmotionRaw = data['user_emotion']?.toString();
          final userEmotion = userEmotionRaw != null
              ? UserAffectContext.fromString(userEmotionRaw)
              : null;
          engine.setGaze(
            x: x.toDouble(),
            y: y.toDouble(),
            faceDetected: faceDetected,
            sourceTimestampMs: sourceTimestampMs,
            userEmotion: userEmotion,
          );

          if (ownerPresent) {
            // Hiện pink (nếu deadline đã hết) và giữ nguyên deadline đang đếm; identity không đổi.
            _maybeStartInSessionReminder();
          }
          // Owner vắng/stranger: KHÔNG hủy, KHÔNG dời deadline 5s và không chặn hiển thị pink.

          // Handle gesture from gaze payload
          final gesture = data['gesture'] as String?;
          final gestureSeq = data['gesture_seq'] as int?;
          final gestureSessionId = data['gesture_session_id'] as String?;
          if (gesture != null && gestureSeq != null) {
            _handleGesture(gesture, gestureSeq, sessionId: gestureSessionId);
          }
          break;

        case 'battery':
          final bat = BatteryStatus.fromJson(data);
          _batteryStaleTimer?.cancel();
          batteryNotifier.value = bat;
          if (bat.isOk && !_isDisposed) {
            _batteryStaleTimer = Timer(batteryStaleTimeout, () {
              if (!_isDisposed) {
                batteryNotifier.value = BatteryStatus.stale;
              }
            });
          }
          break;

        case 'idle':
        case 'waiting':
        case 'reset':
          // Nhận tín hiệu kết thúc trực tiếp từ Backend
          _isConversationActive = false;
          _cancelInSessionReminder();
          resetToWaitingMode();
          break;

        default:
          debugPrint('[RobotSocket] Tin nhắn không xác định: $data');
      }
    } catch (e) {
      debugPrint('[RobotSocket] Lỗi parse JSON: $e');
    }
  }

  void _handleGesture(String gesture, int seq, {String? sessionId}) {
    // 1. Session tracking and sequence deduplication
    if (sessionId != null && sessionId.trim().isNotEmpty) {
      final normSession = sessionId.trim();
      if (normSession != _lastGestureSessionId) {
        _lastGestureSessionId = normSession;
        _lastGestureSeq = -1;
      }
      if (seq <= _lastGestureSeq) return;
    } else {
      // Legacy payload without session:
      // Controlled sequence regression fallback (e.g. restart resets sequence to 1)
      if (_lastGestureSeq != -1 && seq < _lastGestureSeq) {
        _lastGestureSeq = -1;
      }
      if (seq <= _lastGestureSeq) return;
    }
    _lastGestureSeq = seq;

    // 2. Semantic restricted lease có ưu tiên cao hơn gesture
    if (engine.hasRestrictedLease) {
      return;
    }

    // 3. Tablet-side per-gesture cooldown
    final now = DateTime.now();
    final lastTime = _lastGestureTimes[gesture];
    final cooldown = _cooldownForGesture(gesture);
    if (lastTime != null && now.difference(lastTime) < cooldown) {
      return;
    }

    switch (gesture) {
      case 'smile':
        _lastGestureTimes[gesture] = now;
        // Mirror smile with transient BIG_SMILE or ENCOURAGING according to activity
        final target = engine.activityContext == FaceActivityContext.speaking
            ? AdamEmotion.encouraging
            : AdamEmotion.bigSmile;
        engine.applyEmotionCueEnum(
          target,
          duration: const Duration(milliseconds: 2500),
        );
        break;
      case 'blink':
        // Special-eye guard: if blink is not allowed, do not trigger or alter cooldown
        if (!engine.isBlinkAllowed) {
          return;
        }
        _lastGestureTimes[gesture] = now;
        // Mirror blink - respects eye bridge/special-eye guard
        engine.triggerBlink();
        break;
      case 'wink':
        _lastGestureTimes[gesture] = now;
        // Mirror wink with transient WINKING then return to context
        engine.applyEmotionCueEnum(
          AdamEmotion.winking,
          duration: const Duration(milliseconds: 2000),
        );
        break;
    }
  }

  Duration _cooldownForGesture(String gesture) {
    switch (gesture) {
      case 'blink':
        return const Duration(milliseconds: 500);
      case 'wink':
        return const Duration(milliseconds: 2000);
      case 'smile':
      default:
        return const Duration(milliseconds: 2000);
    }
  }

  /// Xử lý mất kết nối và tự động thử lại sau 2 giây
  void _handleDisconnect() {
    _cancelIdleTimer();
    _cancelInSessionReminder();
    _batteryStaleTimer?.cancel();
    _batteryStaleTimer = null;
    batteryNotifier.value = BatteryStatus.stale;
    _isConversationActive = false;
    _isFaceDetected = false;
    _isOwnerFacePresent = false;
    _currentSessionId = null;
    _hasSpokenInTurn = false;
    _clearAllSegmentTracking();
    _syncSpeakingState(immediate: true);
    isConnected.value = false;
    _isConnecting = false;
    _subscription?.cancel();
    _subscription = null;
    _channel = null;
    engine.setActivityContext(FaceActivityContext.idle);
    engine.setSpeaking(false, immediate: true); // Reset mouth on disconnect
    engine.setGaze(x: 0.0, y: 0.0, faceDetected: false);
    _finalizeSubtitleTyping();
    _cancelIdleTimer();

    if (!_isManuallyClosed && !_isDisposed) {
      _reconnectTimer?.cancel();
      _reconnectTimer = Timer(const Duration(seconds: 2), () {
        debugPrint(
          '[RobotSocket] Đang tự động kết nối lại (Auto Reconnect)...',
        );
        connect();
      });
    }
  }

  /// Gửi lệnh chạm đánh thức Robot ("wake_up")
  void sendWakeUp() {
    _cancelIdleTimer();
    _cancelInSessionReminder();
    _isConversationActive = true;
    _hasSpokenInTurn = false;
    engine.setActivityContext(FaceActivityContext.listening);
    sendAction('wake_up');
    _startIdleTimer();
  }

  /// Gửi lệnh ngắt lời / dừng đọc ("stop_speaking")
  void sendStopSpeaking() {
    sendAction('stop_speaking');
    _cancelInSessionReminder();
    _hasSpokenInTurn = false;
    _clearAllSegmentTracking();
    _syncSpeakingState(immediate: true);
    engine.setSpeaking(false, immediate: true);
    engine.setActivityContext(FaceActivityContext.listening);
    _finalizeSubtitleTyping();
    _startIdleTimer();
  }

  /// Gửi action tùy biến lên Server
  void sendAction(String action, [Map<String, dynamic>? extra]) {
    if (!isConnected.value || _channel == null) {
      debugPrint('[RobotSocket] Không thể gửi action $action: Chưa kết nối.');
      return;
    }
    final payload = {'action': action, ...?extra};
    try {
      _channel!.sink.add(jsonEncode(payload));
      debugPrint('[RobotSocket] Đã gửi action: $payload');
    } catch (e) {
      debugPrint('[RobotSocket] Lỗi gửi action: $e');
    }
  }

  /// Cập nhật IP / Host và kết nối lại ngay lập tức
  void updateServerAddress(String newHost, [int? newPort]) {
    final cleanHost = newHost
        .trim()
        .replaceAll('ws://', '')
        .replaceAll('http://', '');
    if (cleanHost.isEmpty) return;

    if (cleanHost.contains(':')) {
      final parts = cleanHost.split(':');
      _host = parts[0];
      _port = int.tryParse(parts[1]) ?? _port;
    } else {
      _host = cleanHost;
      if (newPort != null) _port = newPort;
    }

    serverUrlNotifier.value = serverUrl;
    ipHistoryStore.record('$_host:$_port', defaultPort: _port);
    disconnect();
    connect();
  }

  /// Ngắt kết nối thủ công
  void disconnect() {
    _isManuallyClosed = true;
    _cancelIdleTimer();
    _cancelInSessionReminder();
    _batteryStaleTimer?.cancel();
    _batteryStaleTimer = null;
    batteryNotifier.value = BatteryStatus.stale;
    _isConversationActive = false;
    _isFaceDetected = false;
    _isOwnerFacePresent = false;
    _currentSessionId = null;
    _hasSpokenInTurn = false;
    _clearAllSegmentTracking();
    _isSpeakingAnswer = false;
    _isMouthActive = false;
    _reconnectTimer?.cancel();
    _subscription?.cancel();
    _channel?.sink.close();
    isConnected.value = false;
    _isConnecting = false;
    engine.setSpeaking(false, immediate: true);
    _finalizeSubtitleTyping();
    _cancelIdleTimer();
  }

  void dispose() {
    _isDisposed = true;
    _cancelIdleTimer();
    _cancelInSessionReminder();
    _isConversationActive = false;
    _isFaceDetected = false;
    _isOwnerFacePresent = false;
    _currentSessionId = null;
    _hasSpokenInTurn = false;
    disconnect();
    _cancelIdleTimer();
    _cancelInSessionReminder();
    isConnected.dispose();
    serverUrlNotifier.dispose();
    ipHistoryStore.dispose();
    batteryNotifier.dispose();
    subtitleNotifier.dispose();
  }

  /// Helper chuyển mã HEX sang Flutter Color
  static Color _parseHexColor(String hexString) {
    String clean = hexString.replaceAll('#', '').trim();
    if (clean.length == 6) {
      clean = 'FF$clean';
    }
    final int? val = int.tryParse(clean, radix: 16);
    return val != null ? Color(val) : const Color(0xFF00F3FF);
  }
}
