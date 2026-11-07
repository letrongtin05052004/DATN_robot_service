import 'dart:convert';
import 'package:flutter_test/flutter_test.dart';
import 'package:apptest/adam/adam_face_engine.dart';
import 'package:apptest/services/robot_socket_service.dart';

void main() {
  group('SpeechTimeline tryParse validation tests', () {
    const validHash = '0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef';

    test('accepts Edge native words without inventing visemes', () {
      final json = {
        'version': 1,
        'source': 'edge',
        'duration_ms': 700,
        'audio_sha256': validHash,
        'words': [
          {'offset_ms': 100, 'end': 3},
          {'offset_ms': 400, 'end': 8},
        ],
        'visemes': [],
      };
      final timeline = SpeechTimeline.tryParse(json, 'Xin chào');
      expect(timeline, isNotNull);
      expect(timeline!.visemes, isEmpty);
      expect(timeline.words.last.end, 8);
      expect(SpeechTimeline.tryParse({...json, 'source': 'azure'}, 'Xin chào'), isNull);
      expect(SpeechTimeline.tryParse({...json, 'duration_ms': 300}, 'Xin chào'), isNull);
    });

    test('parses valid timeline JSON correctly', () {
      final json = {
        'version': 1,
        'source': 'azure',
        'duration_ms': 1000,
        'audio_sha256': validHash,
        'words': [
          {'offset_ms': 100, 'end': 3},
          {'offset_ms': 400, 'end': 7},
        ],
        'visemes': [
          {'offset_ms': 0, 'id': 0},
          {'offset_ms': 150, 'id': 5},
          {'offset_ms': 500, 'id': 0},
        ],
      };

      final timeline = SpeechTimeline.tryParse(json, 'Xin chào');
      expect(timeline, isNotNull);
      expect(timeline!.version, 1);
      expect(timeline.source, 'azure');
      expect(timeline.durationMs, 1000);
      expect(timeline.audioSha256, validHash);
      expect(timeline.words.length, 2);
      expect(timeline.visemes.length, 3);
      expect(timeline.words[0].offsetMs, 100);
      expect(timeline.words[0].end, 3);
      expect(timeline.words[1].offsetMs, 400);
      expect(timeline.words[1].end, 7);
      expect(timeline.visemes[1].id, 5);
    });

    test('returns null when required fields are missing or wrong type', () {
      expect(SpeechTimeline.tryParse(null, 'test'), isNull);
      expect(SpeechTimeline.tryParse('invalid', 'test'), isNull);
      expect(SpeechTimeline.tryParse({'version': 2}, 'test'), isNull); // wrong version
      expect(SpeechTimeline.tryParse({'version': 1, 'duration_ms': -10}, 'test'), isNull); // negative duration
      expect(SpeechTimeline.tryParse({'version': 1, 'duration_ms': 1000, 'audio_sha256': 'short'}, 'test'), isNull); // invalid sha256
      expect(SpeechTimeline.tryParse({
        'version': 1,
        'duration_ms': 1000,
        'audio_sha256': validHash,
        'words': 'not a list'
      }, 'test'), isNull);
    });

    test('returns null when duration exceeds cap (300000ms)', () {
      final json = {
        'version': 1,
        'duration_ms': 300001,
        'audio_sha256': validHash,
        'words': [],
        'visemes': [],
      };
      expect(SpeechTimeline.tryParse(json, 'test'), isNull);
    });

    test('returns null when words exceed cap (4096) or visemes exceed cap (20000)', () {
      final manyWords = List.generate(4097, (i) => {'offset_ms': i * 10, 'end': 1});
      final jsonWords = {
        'version': 1,
        'duration_ms': 100000,
        'audio_sha256': validHash,
        'words': manyWords,
        'visemes': [],
      };
      expect(SpeechTimeline.tryParse(jsonWords, 'a'), isNull);

      final manyVisemes = List.generate(20001, (i) => {'offset_ms': i * 10, 'id': 1});
      final jsonVisemes = {
        'version': 1,
        'duration_ms': 100000,
        'audio_sha256': validHash,
        'words': [],
        'visemes': manyVisemes,
      };
      expect(SpeechTimeline.tryParse(jsonVisemes, 'a'), isNull);
    });

    test('returns null when words offsets are non-monotonic or ends are not strictly increasing', () {
      // Non-monotonic offset_ms
      final json1 = {
        'version': 1,
        'duration_ms': 1000,
        'audio_sha256': validHash,
        'words': [
          {'offset_ms': 200, 'end': 3},
          {'offset_ms': 100, 'end': 6},
        ],
        'visemes': [],
      };
      expect(SpeechTimeline.tryParse(json1, 'Xin chào'), isNull);

      // Non-increasing end
      final json2 = {
        'version': 1,
        'duration_ms': 1000,
        'audio_sha256': validHash,
        'words': [
          {'offset_ms': 100, 'end': 4},
          {'offset_ms': 200, 'end': 3},
        ],
        'visemes': [],
      };
      expect(SpeechTimeline.tryParse(json2, 'Xin chào'), isNull);
    });

    test('returns null when visemes offsets are non-monotonic', () {
      final json = {
        'version': 1,
        'duration_ms': 1000,
        'audio_sha256': validHash,
        'words': [],
        'visemes': [
          {'offset_ms': 200, 'id': 1},
          {'offset_ms': 100, 'id': 2},
        ],
      };
      expect(SpeechTimeline.tryParse(json, 'Xin chào'), isNull);
    });

    test('returns null when word end exceeds text length', () {
      final json = {
        'version': 1,
        'duration_ms': 1000,
        'audio_sha256': validHash,
        'words': [
          {'offset_ms': 100, 'end': 10},
        ],
        'visemes': [],
      };
      expect(SpeechTimeline.tryParse(json, 'Xin chào'), isNull); // 'Xin chào' length is 8
    });

    test('returns null when word end splits a UTF-16 surrogate pair', () {
      // Emoji: '🤖' is \uD83E\uDD16 (2 UTF-16 code units: 0xD83E, 0xDD16)
      const text = 'Chào 🤖 bạn';
      final surrogatePos = text.indexOf('🤖'); // index 5, surrogate ends at 7

      final json = {
        'version': 1,
        'duration_ms': 1000,
        'audio_sha256': validHash,
        'words': [
          {'offset_ms': 100, 'end': surrogatePos + 1}, // splits surrogate pair!
        ],
        'visemes': [],
      };
      expect(SpeechTimeline.tryParse(json, text), isNull);

      // Valid end (inclusive of full surrogate pair)
      final validJson = {
        'version': 1,
        'source': 'azure',
        'duration_ms': 1000,
        'audio_sha256': validHash,
        'words': [
          {'offset_ms': 100, 'end': surrogatePos + 2},
        ],
        'visemes': [
          {'offset_ms': 100, 'id': 1},
        ],
      };
      expect(SpeechTimeline.tryParse(validJson, text), isNotNull);
    });
  });

  group('SpeechTimeline progression with controllable clock', () {
    const validHash = '0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef';
    late AdamFaceEngine engine;
    late Duration currentClock;
    late RobotSocketService service;

    setUp(() {
      engine = AdamFaceEngine();
      currentClock = Duration.zero;
      service = RobotSocketService(
        engine: engine,
        clock: () => currentClock,
      );
    });

    tearDown(() {
      service.dispose();
      engine.dispose();
    });

    test('Edge words advance while mouth waits for terminal playback ACK', () {
      final timeline = {
        'version': 1, 'source': 'edge', 'duration_ms': 700,
        'audio_sha256': validHash,
        'words': [
          {'offset_ms': 100, 'end': 3},
          {'offset_ms': 400, 'end': 8},
        ],
        'visemes': [],
      };
      service.handleIncomingMessage(jsonEncode({
        'type': 'subtitle', 'message_id': 'edge_seg',
        'text': 'Xin chào', 'timeline': timeline,
      }));
      service.handleIncomingMessage(jsonEncode({
        'type': 'mouth', 'active': true, 'message_id': 'edge_seg',
        'duration_ms': 1000,
      }));
      currentClock = const Duration(milliseconds: 200);
      service.updatePlaybackProgressForTesting(200);
      expect(service.subtitleNotifier.value!.text, 'Xin');
      currentClock = const Duration(milliseconds: 800);
      service.updatePlaybackProgressForTesting(800);
      expect(service.subtitleNotifier.value!.text, 'Xin chào');
      expect(service.isMouthActive, isTrue);
      expect(engine.isSpeaking, isTrue);
      service.handleIncomingMessage(jsonEncode({
        'type': 'mouth', 'active': false, 'message_id': 'edge_seg',
      }));
      expect(service.isMouthActive, isFalse);
    });

    test('Progression before first word boundary: caption is empty with typing=true, viseme 0 closes mouth', () async {
      const segId = 'seg_prog_1';
      const text = 'Xin chào bạn';
      final timeline = {
        'version': 1,
        'source': 'azure',
        'duration_ms': 1000,
        'audio_sha256': validHash,
        'words': [
          {'offset_ms': 200, 'end': 3}, // "Xin"
          {'offset_ms': 500, 'end': 8}, // "Xin chào"
          {'offset_ms': 800, 'end': 12}, // "Xin chào bạn"
        ],
        'visemes': [
          {'offset_ms': 0, 'id': 0},
          {'offset_ms': 200, 'id': 10},
        ],
      };

      service.handleIncomingMessage('{"type":"subtitle","message_id":"$segId","text":"$text","timeline":${_jsonString(timeline)}}');
      expect(service.readySubtitles[segId], text, reason: 'Buffered in readySubtitles');
      expect(service.activePlaybackMessageId, isNull, reason: 'Playback has not started');
      expect(service.subtitleNotifier.value?.text, isNot(text), reason: 'Screen subtitle does not show pre-published text');

      // Start playing at t = 0ms
      currentClock = const Duration(milliseconds: 0);
      service.handleIncomingMessage('{"type":"mouth","active":true,"message_id":"$segId","duration_ms":1000}');

      // Immediately: caption should have typing=true and empty text before first word boundary (200ms)
      expect(service.subtitleNotifier.value, isNotNull);
      expect(service.subtitleNotifier.value!.typing, isTrue);
      expect(service.subtitleNotifier.value!.text, '');
      expect(engine.mouthOpenness, 0.0, reason: 'Viseme 0 at 0ms closes mouth');
    });

    test('Word prefix reveals at word boundaries, mouth openness tracks visemes, viseme 0 closes mouth', () async {
      const segId = 'seg_prog_2';
      const text = 'Xin chào bạn';
      final timeline = {
        'version': 1,
        'source': 'azure',
        'duration_ms': 1000,
        'audio_sha256': validHash,
        'words': [
          {'offset_ms': 200, 'end': 3}, // "Xin"
          {'offset_ms': 500, 'end': 8}, // "Xin chào"
          {'offset_ms': 800, 'end': 12}, // "Xin chào bạn"
        ],
        'visemes': [
          {'offset_ms': 0, 'id': 0},
          {'offset_ms': 200, 'id': 10},
          {'offset_ms': 700, 'id': 0},
        ],
      };

      service.handleIncomingMessage('{"type":"subtitle","message_id":"$segId","text":"$text","timeline":${_jsonString(timeline)}}');
      currentClock = const Duration(milliseconds: 0);
      service.handleIncomingMessage('{"type":"mouth","active":true,"message_id":"$segId","duration_ms":1000}');

      // Advance clock to 250ms (past first word 200ms, past viseme 10)
      currentClock = const Duration(milliseconds: 250);
      await Future<void>.delayed(const Duration(milliseconds: 40));

      expect(service.subtitleNotifier.value!.text, 'Xin');
      expect(service.subtitleNotifier.value!.typing, isTrue);
      expect(engine.mouthOpenness, greaterThan(0.0), reason: 'Viseme 10 opens mouth');

      // Advance clock to 550ms (past second word 500ms)
      currentClock = const Duration(milliseconds: 550);
      await Future<void>.delayed(const Duration(milliseconds: 40));

      expect(service.subtitleNotifier.value!.text, 'Xin chào');
      expect(service.subtitleNotifier.value!.typing, isTrue);

      // Advance clock to 750ms (past viseme 0 at 700ms)
      currentClock = const Duration(milliseconds: 750);
      await Future<void>.delayed(const Duration(milliseconds: 40));

      expect(engine.mouthOpenness, 0.0, reason: 'Viseme 0 at 700ms closes mouth');
    });

    test('At and beyond timeline duration, mouth closes, full text remains with typing=true, no completion until ACK played', () async {
      const segId = 'seg_prog_3';
      const text = 'Xin chào bạn';
      final timeline = {
        'version': 1,
        'source': 'azure',
        'duration_ms': 1000,
        'audio_sha256': validHash,
        'words': [
          {'offset_ms': 200, 'end': 3},
          {'offset_ms': 800, 'end': 12},
        ],
        'visemes': [
          {'offset_ms': 200, 'id': 10},
        ],
      };

      service.handleIncomingMessage('{"type":"subtitle","message_id":"$segId","text":"$text","timeline":${_jsonString(timeline)}}');
      currentClock = const Duration(milliseconds: 0);
      service.handleIncomingMessage('{"type":"mouth","active":true,"message_id":"$segId","duration_ms":1000}');

      // Advance clock beyond duration (1200ms)
      currentClock = const Duration(milliseconds: 1200);
      await Future<void>.delayed(const Duration(milliseconds: 40));

      expect(service.subtitleNotifier.value!.text, text);
      expect(service.subtitleNotifier.value!.typing, isTrue, reason: 'Must NOT complete before ACK played');
      expect(engine.mouthOpenness, 0.0, reason: 'Mouth closed at end of duration');

      // Now send ACK played
      service.handleIncomingMessage('{"type":"mouth","active":false,"message_id":"$segId"}');
      expect(service.subtitleNotifier.value!.text, text);
      expect(service.subtitleNotifier.value!.typing, isFalse, reason: 'Single completion on ACK played');
    });

    test('Late caption: ACK playing arrives first at t=0, subtitle arrives at t=200ms -> clock does not restart, catches up', () async {
      const segId = 'seg_late_1';
      const text = 'Xin chào bạn';
      final timeline = {
        'version': 1,
        'source': 'azure',
        'duration_ms': 1000,
        'audio_sha256': validHash,
        'words': [
          {'offset_ms': 150, 'end': 3},
          {'offset_ms': 500, 'end': 12},
        ],
        'visemes': [
          {'offset_ms': 150, 'id': 12},
        ],
      };

      // ACK playing arrives at t = 0
      currentClock = const Duration(milliseconds: 0);
      service.handleIncomingMessage('{"type":"mouth","active":true,"message_id":"$segId","duration_ms":1000}');

      // Subtitle arrives late at t = 200ms
      currentClock = const Duration(milliseconds: 200);
      service.handleIncomingMessage('{"type":"subtitle","message_id":"$segId","text":"$text","timeline":${_jsonString(timeline)}}');

      // Immediately catches up: at 200ms, past word 1 (150ms -> "Xin") and viseme 12
      expect(service.subtitleNotifier.value!.text, 'Xin');
      expect(service.subtitleNotifier.value!.typing, isTrue);
      expect(engine.mouthOpenness, greaterThan(0.0));
    });

    test('Duplicate ACK playing does not restart clock or clobber playback', () async {
      const segId = 'seg_dup_1';
      const text = 'Xin chào bạn';
      final timeline = {
        'version': 1,
        'source': 'azure',
        'duration_ms': 1000,
        'audio_sha256': validHash,
        'words': [
          {'offset_ms': 200, 'end': 3},
          {'offset_ms': 500, 'end': 12},
        ],
        'visemes': [
          {'offset_ms': 200, 'id': 5},
        ],
      };

      service.handleIncomingMessage('{"type":"subtitle","message_id":"$segId","text":"$text","timeline":${_jsonString(timeline)}}');
      currentClock = const Duration(milliseconds: 0);
      service.handleIncomingMessage('{"type":"mouth","active":true,"message_id":"$segId","duration_ms":1000}');

      // Advance to 300ms -> "Xin"
      currentClock = const Duration(milliseconds: 300);
      await Future<void>.delayed(const Duration(milliseconds: 40));
      expect(service.subtitleNotifier.value!.text, 'Xin');

      // Duplicate playing message arrives
      service.handleIncomingMessage('{"type":"mouth","active":true,"message_id":"$segId","duration_ms":1000}');
      expect(service.subtitleNotifier.value!.text, 'Xin', reason: 'Duplicate playing ignored, progress preserved');
    });

    test('Multi-segment sequence: Segment B pre-published during Segment A playback does not clobber Segment A; stale A ACK does not clobber B', () async {
      const segA = 'seg_multi_A';
      const segB = 'seg_multi_B';
      const textA = 'Đoạn A';
      const textB = 'Đoạn B';

      // Pre-publish A & B
      service.handleIncomingMessage('{"type":"subtitle","message_id":"$segA","text":"$textA"}');
      service.handleIncomingMessage('{"type":"subtitle","message_id":"$segB","text":"$textB"}');

      // Start A
      currentClock = const Duration(milliseconds: 0);
      service.handleIncomingMessage('{"type":"mouth","active":true,"message_id":"$segA","duration_ms":1000}');
      expect(service.activePlaybackMessageId, segA);

      // Finish A
      service.handleIncomingMessage('{"type":"mouth","active":false,"message_id":"$segA"}');
      expect(service.subtitleNotifier.value!.text, textA);
      expect(service.subtitleNotifier.value!.typing, isFalse);

      // Start B
      currentClock = const Duration(milliseconds: 1100);
      service.handleIncomingMessage('{"type":"mouth","active":true,"message_id":"$segB","duration_ms":1000}');
      expect(service.activePlaybackMessageId, segB);

      // Stale ACK for A arrives -> ignored!
      service.handleIncomingMessage('{"type":"mouth","active":false,"message_id":"$segA"}');
      expect(service.activePlaybackMessageId, segB, reason: 'Stale A did not clear B');
      expect(service.subtitleNotifier.value!.typing, isTrue, reason: 'B is still active');
    });

    test('Interruption (clear/stop/dispose) halts progression and closes mouth', () async {
      const segId = 'seg_abort_1';
      const text = 'Đoạn này bị ngắt giữa chừng';

      service.handleIncomingMessage('{"type":"subtitle","message_id":"$segId","text":"$text"}');
      currentClock = const Duration(milliseconds: 0);
      service.handleIncomingMessage('{"type":"mouth","active":true,"message_id":"$segId","duration_ms":2000}');

      expect(service.activePlaybackMessageId, segId);

      // Clear subtitle with empty text and message_id
      service.handleIncomingMessage('{"type":"subtitle","message_id":"$segId","text":""}');
      expect(service.activePlaybackMessageId, isNull);
      expect(service.subtitleNotifier.value?.text, '');
      expect(engine.mouthOpenness, 0.0);
    });

    test('Malformed timeline gracefully falls back to duration-based estimate with log', () async {
      const segId = 'seg_malformed_1';
      const text = 'Đoạn này có timing bị lỗi cấu trúc';
      // Negative offset in viseme is malformed
      final badTimeline = {
        'version': 1,
        'duration_ms': 1000,
        'audio_sha256': validHash,
        'words': [{'offset_ms': 100, 'end': 4}],
        'visemes': [{'offset_ms': -50, 'id': 5}],
      };

      service.handleIncomingMessage('{"type":"subtitle","message_id":"$segId","text":"$text","timeline":${_jsonString(badTimeline)}}');
      currentClock = const Duration(milliseconds: 0);
      service.handleIncomingMessage('{"type":"mouth","active":true,"message_id":"$segId","duration_ms":1000}');

      // Falls back safely without crash
      expect(service.activePlaybackMessageId, segId);
      expect(service.subtitleNotifier.value!.typing, isTrue);

      // Played finalizes text
      service.handleIncomingMessage('{"type":"mouth","active":false,"message_id":"$segId"}');
      expect(service.subtitleNotifier.value!.text, text);
      expect(service.subtitleNotifier.value!.typing, isFalse);
    });
  });

  group('SpeechTimeline repair edge cases and regressions', () {
    const validHash = '0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef';
    late AdamFaceEngine engine;
    late RobotSocketService service;
    late Duration clock;
    const text = 'Xin chào bạn';
    final timing = <String, dynamic>{
      'version': 1,
      'source': 'azure',
      'duration_ms': 1000,
      'audio_sha256': validHash,
      'words': [
        {'offset_ms': 200, 'end': 3},
        {'offset_ms': 800, 'end': 12},
      ],
      'visemes': [
        {'offset_ms': 0, 'id': 0},
        {'offset_ms': 200, 'id': 5},
      ],
    };

    void send(Map<String, dynamic> data) =>
        service.handleIncomingMessage(jsonEncode(data));

    void caption(String id, {bool native = true, String value = text}) => send({
          'type': 'subtitle',
          'message_id': id,
          'text': value,
          if (native) 'timing': timing,
        });

    void mouth(String id, bool active) => send({
          'type': 'mouth',
          'message_id': id,
          'active': active,
          'duration_ms': 1000,
        });

    setUp(() {
      clock = Duration.zero;
      engine = AdamFaceEngine();
      service = RobotSocketService(engine: engine, clock: () => clock);
    });

    tearDown(() {
      service.dispose();
      engine.dispose();
    });

    test('same-ID caption update without timing does not flash full text', () {
      caption('A');
      mouth('A', true);
      clock = const Duration(milliseconds: 300);
      service.updatePlaybackProgressForTesting(300);
      expect(service.subtitleNotifier.value!.text, 'Xin');
      caption('A', native: false);
      expect(service.subtitleNotifier.value!.text, 'Xin');
      expect(service.subtitleNotifier.value!.typing, isTrue);
    });

    test('stale playing and caption cannot replace current segment B', () {
      caption('A');
      mouth('A', true);
      mouth('A', false);
      caption('B');
      mouth('B', true);
      mouth('A', true);
      caption('A');
      expect(service.activePlaybackMessageId, 'B');
      expect(service.pendingMouthActiveIds, isNot(contains('A')));
    });

    test('canonical UTF16 offsets remain valid with leading whitespace', () {
      final paddedTiming = {
        ...timing,
        'words': [
          {'offset_ms': 200, 'end': 5},
          {'offset_ms': 800, 'end': 14},
        ]
      };
      send({
        'type': 'subtitle',
        'message_id': 'A',
        'text': '  $text',
        'timing': paddedTiming,
      });
      mouth('A', true);
      clock = const Duration(milliseconds: 300);
      service.updatePlaybackProgressForTesting(300);
      expect(service.subtitleNotifier.value!.text, '  Xin');
    });

    test('update with legacy or invalid timing does not flash full text and continues progression safely', () {
      caption('C', value: 'Robot ADAM chào bạn');
      mouth('C', true);
      clock = const Duration(milliseconds: 250);
      service.updatePlaybackProgressForTesting(250);
      expect(service.subtitleNotifier.value!.typing, isTrue);

      // Nhận update subtitle cùng ID nhưng timing invalid (malformed)
      send({
        'type': 'subtitle',
        'message_id': 'C',
        'text': 'Robot ADAM chào bạn',
        'timing': {
          'version': 1,
          'duration_ms': -500, // invalid
          'audio_sha256': validHash,
          'words': [],
          'visemes': [],
        },
      });
      // Vẫn giữ tiến độ hiện tại, không flash full text
      expect(service.subtitleNotifier.value!.typing, isTrue);

      // Cập nhật text mới không có timing: chuyển fallback ước lượng an toàn không flash
      send({
        'type': 'subtitle',
        'message_id': 'C',
        'text': 'Robot ADAM chào các bạn sinh viên',
      });
      expect(service.subtitleNotifier.value!.typing, isTrue);

      // Kết thúc bằng played (mouth: false)
      mouth('C', false);
      expect(service.subtitleNotifier.value!.text, 'Robot ADAM chào các bạn sinh viên');
      expect(service.subtitleNotifier.value!.typing, isFalse);
    });

    test('surrogate pair with leading whitespace preserves exact canonical UTF-16 boundaries', () {
      const surrogateText = '   Chào 🤖 bạn';
      // '   Chào' -> end: 7
      // '   Chào 🤖' -> end: 10
      // '   Chào 🤖 bạn' -> end: 14
      final surrogateTiming = {
        'version': 1,
        'source': 'azure',
        'duration_ms': 1000,
        'audio_sha256': validHash,
        'words': [
          {'offset_ms': 200, 'end': 7},
          {'offset_ms': 500, 'end': 10},
          {'offset_ms': 800, 'end': 14},
        ],
        'visemes': [
          {'offset_ms': 0, 'id': 0},
          {'offset_ms': 200, 'id': 5},
          {'offset_ms': 500, 'id': 10},
        ],
      };

      send({
        'type': 'subtitle',
        'message_id': 'surr_1',
        'text': surrogateText,
        'timing': surrogateTiming,
      });
      mouth('surr_1', true);

      // Before first word (0ms): empty with typing=true
      clock = const Duration(milliseconds: 0);
      service.updatePlaybackProgressForTesting(0);
      expect(service.subtitleNotifier.value!.text, '');
      expect(service.subtitleNotifier.value!.typing, isTrue);

      // After first word (300ms): '   Chào'
      clock = const Duration(milliseconds: 300);
      service.updatePlaybackProgressForTesting(300);
      expect(service.subtitleNotifier.value!.text, '   Chào');
      expect(service.subtitleNotifier.value!.typing, isTrue);

      // After surrogate pair word (600ms): '   Chào 🤖'
      clock = const Duration(milliseconds: 600);
      service.updatePlaybackProgressForTesting(600);
      expect(service.subtitleNotifier.value!.text, '   Chào 🤖');
      expect(service.subtitleNotifier.value!.typing, isTrue);

      // Final word (900ms): '   Chào 🤖 bạn'
      clock = const Duration(milliseconds: 900);
      service.updatePlaybackProgressForTesting(900);
      expect(service.subtitleNotifier.value!.text, '   Chào 🤖 bạn');
      expect(service.subtitleNotifier.value!.typing, isTrue);

      // Played completion
      mouth('surr_1', false);
      expect(service.subtitleNotifier.value!.text, surrogateText);
      expect(service.subtitleNotifier.value!.typing, isFalse);
    });

    test('duplicate caption marked typing cannot flash an active native segment', () {
      caption('A');
      mouth('A', true);
      clock = const Duration(milliseconds: 300);
      service.updatePlaybackProgressForTesting(300);
      send({'type': 'subtitle', 'message_id': 'A', 'text': text, 'typing': true});
      expect(service.subtitleNotifier.value!.text, 'Xin');
      expect(service.subtitleNotifier.value!.typing, isTrue);
    });

    test('late previous segment packets cannot replace B before A played arrives', () {
      caption('A');
      mouth('A', true);
      caption('B');
      mouth('B', true);
      mouth('A', true);
      caption('A');
      expect(service.activePlaybackMessageId, 'B');
      expect(service.subtitleNotifier.value!.messageId, 'B');
    });

    test('native typing prefix update does not clobber clock-derived caption and preserves full text on played', () {
      caption('A');
      mouth('A', true);
      clock = const Duration(milliseconds: 300);
      service.updatePlaybackProgressForTesting(300);
      expect(service.subtitleNotifier.value!.text, 'Xin');

      // Gửi typing prefix ngắn không có timing khi segment native đang active
      send({'type': 'subtitle', 'message_id': 'A', 'text': 'Xin', 'typing': true});
      expect(service.subtitleNotifier.value!.text, 'Xin');
      expect(service.subtitleNotifier.value!.typing, isTrue);

      // Played arrives: phải khôi phục đầy đủ canonical full text và typing=false
      mouth('A', false);
      expect(service.subtitleNotifier.value!.text, text);
      expect(service.subtitleNotifier.value!.typing, isFalse);
    });
  });
}

String _jsonString(Map<String, dynamic> map) {
  // Simple JSON string builder for test convenience
  final words = (map['words'] as List).map((w) => '{"offset_ms":${w['offset_ms']},"end":${w['end']}}').join(',');
  final visemes = (map['visemes'] as List).map((v) => '{"offset_ms":${v['offset_ms']},"id":${v['id']}}').join(',');
  return '{"version":${map['version']},"source":"${map['source'] ?? 'azure'}","duration_ms":${map['duration_ms']},"audio_sha256":"${map['audio_sha256']}","words":[$words],"visemes":[$visemes]}';
}
