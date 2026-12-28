import 'dart:io';

import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:mobile_core/mobile_core.dart';
import 'package:sqflite_common_ffi/sqflite_ffi.dart';

import 'merchant.dart' as merchant;
import 'consumer.dart' as consumer;

void main() {
  for (final shop in [true, false]) {
    final role = shop ? 'merchant' : 'consumer';
    testWidgets('$role displays server errors and loads its own data', (
      tester,
    ) async {
      expect(defaultApi(), matches(RegExp(r'^http://127\.0\.0\.1:\d+$')));
      // The host runner has no phone keychain or native SQLite plug-in.
      FlutterSecureStorage.setMockInitialValues({});
      sqfliteFfiInit();
      databaseFactory = databaseFactoryFfiNoIsolate;
      final password = File(Platform.environment['FIXTURE']!)
          .readAsStringSync();
      final overrides = HttpOverrides.current;
      HttpOverrides.global = null;
      addTearDown(() => HttpOverrides.global = overrides);
      tester.view.physicalSize = const Size(900, 1350);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      if (shop) {
        merchant.main();
      } else {
        consumer.main();
      }
      await tester.pumpAndSettle();
      expect(
        find.text(shop ? 'OpenBillX Merchant' : 'OpenBillX Wallet'),
        findsOneWidget,
      );
      Future<void> press(Finder button, String outcome) async {
        // Dispatch the actual widget handler outside the fake clock so the
        // HTTP client and SQLite can finish before the next rendered frame.
        final action = tester.widget<ButtonStyleButton>(button).onPressed!;
        await tester.runAsync(() async {
          action();
        });
        for (var attempt = 0; attempt < 300; attempt++) {
          await tester.pump(const Duration(milliseconds: 40));
          final state = tester
              .widgetList<Text>(find.byType(Text))
              .where((t) => t.semanticsLabel?.startsWith('Status ') ?? false)
              .map((t) => t.data ?? '')
              .join(' ');
          if (find.text(outcome).evaluate().isNotEmpty) return;
          if (state.isNotEmpty &&
              find.byType(LinearProgressIndicator).evaluate().isEmpty) {
            fail(
              'Unexpected application status: ${state.replaceAll(password, "[redacted]")}',
            );
          }
          await tester.runAsync(
            () => Future<void>.delayed(const Duration(milliseconds: 100)),
          );
        }
        expect(find.text(outcome), findsOneWidget);
      }

      final fields = find.byType(TextField);
      await tester.enterText(fields.at(0), '$role@example.test');
      await tester.enterText(fields.at(1), 'wrong-$password');
      final login = find.widgetWithText(FilledButton, 'Sign in');
      await press(login, 'Email or password is incorrect');
      await tester.enterText(fields.at(1), password);
      await press(login, shop ? 'Local notebook' : 'Local bookseller');
      expect(find.text('Email or password is incorrect'), findsNothing);
      if (shop) {
        await tester.tap(find.byTooltip('Add one'));
        await tester.pump();
        expect(find.text('Estimated total INR 12.50'), findsOneWidget);
        await press(
          find.widgetWithText(
            FilledButton,
            'Record cash sale / save provisional sale',
          ),
          'Sale accepted. Your invoice is available in the web register.',
        );
      } else {
        expect(find.text('Local notebook'), findsNothing);
        expect(find.text('Claim receipt link'), findsOneWidget);
      }
      await tester.pumpWidget(const SizedBox.shrink());
    }, timeout: const Timeout(Duration(minutes: 4)));
  }
}
