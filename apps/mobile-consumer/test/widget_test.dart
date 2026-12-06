import 'package:flutter_test/flutter_test.dart';
import 'package:mobile_core/mobile_core.dart';

void main() {
  testWidgets('signed-out app displays login', (tester) async {
    await tester.pumpWidget(const GroveApplication(merchant: false));
    expect(find.text('Email address'), findsOneWidget);
    expect(find.text('Password'), findsOneWidget);
  });
}
