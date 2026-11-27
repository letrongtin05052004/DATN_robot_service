import 'dart:convert';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:apptest/adam/adam_face_engine.dart';
import 'package:apptest/models/battery_status.dart';
import 'package:apptest/screens/adam_screen.dart';
import 'package:apptest/services/robot_socket_service.dart';

void main() {
  Widget buildTestApp(AdamFaceEngine engine, RobotSocketService socket) {
    return MaterialApp(
      home: AdamScreen(engine: engine, socketService: socket),
    );
  }

  testWidgets('Initial unknown state renders -- and never fakes 0%', (tester) async {
    final engine = AdamFaceEngine();
    final socket = RobotSocketService(engine: engine);

    await tester.pumpWidget(buildTestApp(engine, socket));
    await tester.pump();

    expect(find.text('--'), findsOneWidget);
    expect(find.text('0%'), findsNothing);
    expect(find.byKey(const Key('batteryWarningPill')), findsNothing);

    socket.dispose();
    engine.dispose();
  });

  testWidgets('Normal, Warning 1, Warning 2, Charging, Settling, and Stale transitions', (tester) async {
    final engine = AdamFaceEngine();
    final socket = RobotSocketService(engine: engine);

    await tester.pumpWidget(buildTestApp(engine, socket));
    await tester.pump();

    // 1. Normal 72%
    socket.handleIncomingMessage(jsonEncode({
      'type': 'battery',
      'v': 1,
      'status': 'ok',
      'percent': 72,
      'percent_state': 'live',
      'voltage_v': 23.28,
      'warning': 0,
      'charging': false,
      'charging_source': 'heuristic',
      'age_ms': 300,
    }));
    await tester.pump();
    expect(find.text('72%'), findsOneWidget);
    expect(find.byKey(const Key('batteryWarningPill')), findsNothing);
    expect(find.byKey(const Key('batteryChargingBolt')), findsNothing);

    // 2. Warning 1 (<=20%): shows "Pin yếu"
    socket.handleIncomingMessage(jsonEncode({
      'type': 'battery',
      'v': 1,
      'status': 'ok',
      'percent': 18,
      'percent_state': 'live',
      'voltage_v': 21.48,
      'warning': 1,
      'charging': false,
      'charging_source': 'heuristic',
    }));
    await tester.pump(const Duration(milliseconds: 350));
    expect(find.text('18%'), findsOneWidget);
    expect(find.text('Pin yếu'), findsOneWidget);

    // 3. Warning 2 (<=10%): shows "Pin rất yếu · cần sạc"
    socket.handleIncomingMessage(jsonEncode({
      'type': 'battery',
      'v': 1,
      'status': 'ok',
      'percent': 8,
      'percent_state': 'live',
      'voltage_v': 20.95,
      'warning': 2,
      'charging': false,
      'charging_source': 'heuristic',
    }));
    await tester.pump(const Duration(milliseconds: 350));
    expect(find.text('8%'), findsOneWidget);
    expect(find.text('Pin rất yếu · cần sạc'), findsOneWidget);

    // 4. Charging (even when warning==1): shows bolt and hides pill
    socket.handleIncomingMessage(jsonEncode({
      'type': 'battery',
      'v': 1,
      'status': 'ok',
      'percent': 19,
      'percent_state': 'charging',
      'voltage_v': 21.80,
      'warning': 1,
      'charging': true,
      'charging_source': 'heuristic',
      'charging_basis': 'step',
    }));
    await tester.pump(const Duration(milliseconds: 350));
    expect(find.text('19%'), findsOneWidget);
    expect(find.byKey(const Key('batteryChargingBolt')), findsOneWidget);
    expect(find.byKey(const Key('batteryWarningPill')), findsNothing);

    // 5. Settling (null percent, ok status): shows ellipsis "…"
    socket.handleIncomingMessage(jsonEncode({
      'type': 'battery',
      'v': 1,
      'status': 'ok',
      'percent': null,
      'percent_state': 'settling',
      'voltage_v': 22.90,
      'warning': 0,
      'charging': null,
      'charging_source': 'heuristic',
    }));
    await tester.pump();
    expect(find.text('…'), findsOneWidget);
    expect(find.text('0%'), findsNothing);

    // 6. Watchdog timeout after 5s -> stale "--"
    await tester.pump(const Duration(seconds: 6));
    expect(socket.batteryNotifier.value.status, 'stale');
    expect(find.text('--'), findsOneWidget);
    expect(find.text('0%'), findsNothing);

    socket.dispose();
    engine.dispose();
  });

  testWidgets('Tap battery opens diagnostic popover and auto-hides after 4s', (tester) async {
    final engine = AdamFaceEngine();
    final socket = RobotSocketService(engine: engine);

    await tester.pumpWidget(buildTestApp(engine, socket));
    socket.handleIncomingMessage(jsonEncode({
      'type': 'battery',
      'v': 1,
      'status': 'ok',
      'percent': 84,
      'percent_state': 'charging',
      'voltage_v': 23.82,
      'warning': 0,
      'charging': true,
      'charging_source': 'heuristic',
      'charging_basis': 'step',
      'age_ms': 400,
    }));
    await tester.pump();

    expect(find.byKey(const Key('batteryPopover')), findsNothing);
    await tester.tap(find.byKey(const Key('batteryPercentText')));
    await tester.pump();
    expect(find.byKey(const Key('batteryPopover')), findsOneWidget);
    expect(find.textContaining('23,82 V'), findsOneWidget);

    await tester.pump(const Duration(seconds: 4, milliseconds: 100));
    expect(find.byKey(const Key('batteryPopover')), findsNothing);

    socket.dispose();
    engine.dispose();
  });

  test('BatteryStatus.fromJson tolerates unknown/missing fields without faking 0', () {
    final s = BatteryStatus.fromJson({'type': 'battery', 'v': 1, 'status': 'ok'});
    expect(s.percent, isNull);
    expect(s.voltageV, isNull);
    expect(s.charging, isNull);
    expect(s.warning, 0);
  });
}
