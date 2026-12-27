import 'dart:async';
import 'package:flutter_test/flutter_test.dart';
import 'package:mobile_core/wallet_window.dart';
import 'package:mobile_core/presentation.dart';

void main() {
  test('late responses cannot repopulate a revoked wallet', () async {
    final window = WalletWindow()
      ..query = 'tea & food'
      ..page = 2;
    final response = Completer<List<Map<String, dynamic>>>();
    final load = window.refresh((path) {
      final uri = Uri.parse(path);
      expect(uri.path, '/wallet');
      expect(uri.queryParameters, {
        'offset': '40',
        'limit': '21',
        'q': 'tea & food',
      });
      return response.future;
    });
    window.invalidate(forgetSearch: true);
    response.complete([
      {'merchant': 'private'},
    ]);
    await load;
    expect(window.rows, isEmpty);
    expect(window.page, 0);
    expect(window.query, isEmpty);
  });
  test(
    'a failed refresh clears the old page and overlapping responses keep the newest page',
    () async {
      final window = WalletWindow();
      final pending = Completer<List<Map<String, dynamic>>>();
      final old = window.refresh((_) => pending.future);
      await window.refresh(
        (_) async => List.generate(21, (i) => <String, dynamic>{'id': i}),
      );
      pending.complete([
        {'id': 'old'},
      ]);
      await old;
      expect(window.more, isTrue);
      expect(window.rows.length, 20);
      expect(window.rows.last['id'], 19);
      await expectLater(
        window.refresh((_) async => throw StateError('offline')),
        throwsStateError,
      );
      expect(window.rows, isEmpty);
      expect(window.more, isFalse);
    },
  );
  test('account controls support four locales and fall back to English', () {
    expect(
      [
        'te',
        'hi',
        'ta',
        'en',
      ].map((s) => AccountLabels.forLanguage(s).signIn).toSet().length,
      4,
    );
    expect(AccountLabels.forLanguage('und').refresh, 'Refresh records');
  });
}
