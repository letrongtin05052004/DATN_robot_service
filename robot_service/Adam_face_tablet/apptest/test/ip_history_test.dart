import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:apptest/adam/adam_face_engine.dart';
import 'package:apptest/services/ip_history_store.dart';
import 'package:apptest/services/robot_socket_service.dart';
import 'package:apptest/widgets/connection_badge.dart';

void main() {
  test('IpHistoryStore normalizes, deduplicates, caps at 6, and removes', () {
    final store = IpHistoryStore();
    store.record('ws://192.168.1.50:8765');
    store.record('192.168.1.60');
    store.record('192.168.1.50:8765'); // duplicate moves to top

    expect(store.recentAddresses.value, ['192.168.1.50:8765', '192.168.1.60:8765']);

    for (int i = 1; i <= 8; i++) {
      store.record('10.0.0.$i:8765');
    }
    expect(store.recentAddresses.value.length, IpHistoryStore.maxItems);
    expect(store.recentAddresses.value.first, '10.0.0.8:8765');

    store.remove('10.0.0.8:8765');
    expect(store.recentAddresses.value.first, '10.0.0.7:8765');
    store.dispose();
  });

  testWidgets('ConnectionBadge dialog shows recent IPs and supports quick fill', (tester) async {
    final engine = AdamFaceEngine();
    final socket = RobotSocketService(engine: engine);
    socket.ipHistoryStore.record('192.168.50.10:8765');

    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: ConnectionBadge(socketService: socket),
        ),
      ),
    );

    await tester.tap(find.byType(ConnectionBadge));
    await tester.pump(const Duration(milliseconds: 300));

    expect(find.text('Kết nối gần đây:'), findsOneWidget);
    expect(find.text('192.168.50.10:8765'), findsOneWidget);

    // Tap history chip -> populates TextField
    await tester.tap(find.text('192.168.50.10:8765'));
    await tester.pump();
    final tf = tester.widget<TextField>(find.byType(TextField));
    expect(tf.controller?.text, 'ws://192.168.50.10:8765');

    socket.dispose();
    engine.dispose();
  });
}
