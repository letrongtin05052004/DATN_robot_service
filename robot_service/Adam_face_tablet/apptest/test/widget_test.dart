import 'package:flutter_test/flutter_test.dart';
import 'package:apptest/main.dart';
import 'package:apptest/screens/adam_screen.dart';

void main() {
  testWidgets('ADAM Robot App smoke test', (WidgetTester tester) async {
    await tester.pumpWidget(const AdamRobotApp());
    expect(find.byType(AdamScreen), findsOneWidget);
  });
}
