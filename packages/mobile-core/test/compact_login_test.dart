import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:mobile_core/mobile_core.dart';

void main() {
  for (final merchant in [true, false]) {
    final role = merchant ? 'merchant' : 'wallet';
    testWidgets('$role can reach sign in with the keyboard open', (
      tester,
    ) async {
      tester.view.devicePixelRatio = 1;
      tester.view.physicalSize = const Size(320, 568);
      addTearDown(tester.view.reset);
      await tester.pumpWidget(GroveApplication(merchant: merchant));
      await tester.pumpAndSettle();
      expect(tester.takeException(), isNull);
      final fields = find.byType(TextField);
      expect(fields, findsNWidgets(3));
      await tester.ensureVisible(fields.first);
      await tester.enterText(fields.first, 'fixture@example.invalid');
      tester.view.viewInsets = const FakeViewPadding(bottom: 255);
      await tester.pumpAndSettle();
      expect(tester.takeException(), isNull);
      for (final field in [fields.at(1), fields.last]) {
        await tester.ensureVisible(field);
        await tester.pumpAndSettle();
        expect(field.hitTestable(), findsOneWidget);
        expect(tester.widget<TextField>(field).obscureText, isTrue);
        await tester.enterText(field, '000000');
      }
      final submit = find.byType(FilledButton);
      await tester.ensureVisible(submit);
      await tester.pumpAndSettle();
      expect(submit.hitTestable(), findsOneWidget);
      expect(
        tester.widget<TextField>(fields.first).controller!.text,
        'fixture@example.invalid',
      );
      expect(tester.takeException(), isNull);
    });
  }
}
