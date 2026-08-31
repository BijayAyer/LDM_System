import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/app/app.dart';

void main() {
  testWidgets('LDM app loads', (WidgetTester tester) async {
    await tester.pumpWidget(const LdmApp());

    expect(find.text('Good evening, Bijay 👋'), findsOneWidget);
  });
}