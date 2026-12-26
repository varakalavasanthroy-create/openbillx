import 'dart:io';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:mobile_core/mobile_core.dart';
import 'package:sqflite_common_ffi/sqflite_ffi.dart';

void main() {
  setUpAll(() {
    sqfliteFfiInit();
    databaseFactory = databaseFactoryFfi;
  });
  test(
    'outbox survives reopening and preserves stable retry identity',
    () async {
      final directory = await Directory.systemTemp.createTemp(
        'grove-outbox-test',
      );
      final path = '${directory.path}/outbox.db';
      var outbox = ProvisionalOutbox(path: path);
      final key = await outbox.enqueue('user-a', 'tenant-a', {
        'store_id': 'store-a',
        'lines': [],
      });
      await outbox.close();
      outbox = ProvisionalOutbox(path: path);
      expect((await outbox.list('user-a', 'tenant-a')).single['id'], key);
      expect(await outbox.list('user-b', 'tenant-a'), isEmpty);
      expect(await outbox.hasPending('user-b'), isFalse);
      await outbox.enqueue('user-a', 'tenant-b', {'store_id': 'store-b'});
      var attempts = 0;
      final api = GroveApi(
        'https://example.test',
        client: MockClient((request) async {
          attempts++;
          expect(request.headers['X-Checkout-Actor'], 'user-a');
          expect(request.headers['Idempotency-Key'], key);
          return attempts == 1
              ? http.Response('{"detail":"Insufficient stock"}', 409)
              : http.Response('{}', 201);
        }),
      );
      api.tenant = 'tenant-b';
      await expectLater(
        outbox.sync(api, 'user-a', 'tenant-a'),
        throwsStateError,
      );
      expect(attempts, 0);
      api.tenant = 'tenant-a';
      await outbox.sync(api, 'user-a', 'tenant-a');
      expect(
        (await outbox.list('user-a', 'tenant-a')).single['error'],
        'Insufficient stock',
      );
      await outbox.sync(api, 'user-a', 'tenant-a');
      expect(await outbox.list('user-a', 'tenant-a'), isEmpty);
      expect(await outbox.hasPending('user-a'), isTrue);
      await outbox.clear('user-a');
      expect(await outbox.hasPending('user-a'), isFalse);
      api.close();
      await outbox.close();
      await directory.delete(recursive: true);
    },
  );
}
