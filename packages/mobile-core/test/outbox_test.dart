import 'dart:io';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:mobile_core/build_target.dart';
import 'package:mobile_core/mobile_core.dart';
import 'package:sqflite_common_ffi/sqflite_ffi.dart';

BuildTarget deployment([String env = 'staging']) => BuildTarget.resolve(
  merchant: true,
  debug: false,
  release: true,
  android: true,
  environment: env,
  api: 'https://example.test',
  web: 'https://wallet.example.test',
);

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
      var outbox = ProvisionalOutbox(path: path, target: deployment());
      final key = await outbox.enqueue('user-a', 'tenant-a', {
        'store_id': 'store-a',
        'lines': [],
      });
      await outbox.close();
      outbox = ProvisionalOutbox(path: path, target: deployment());
      expect((await outbox.list('user-a', 'tenant-a')).single['id'], key);
      expect(await outbox.list('user-b', 'tenant-a'), isEmpty);
      expect(await outbox.hasPending('user-b'), isFalse);
      await outbox.enqueue('user-a', 'tenant-b', {'store_id': 'store-b'});
      var attempts = 0;
      final api = GroveApi.forTarget(
        deployment(),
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

  test('switching deployments cannot replay, clear or view other queues', () async {
    final dir = await Directory.systemTemp.createTemp('queue-scope');
    final path = '${dir.path}/sales.db';
    final staging = ProvisionalOutbox(path: path, target: deployment());
    await staging.enqueue('user', 'shop', {'sku': 'test'});
    final prod = ProvisionalOutbox(path: path, target: deployment('prod'));
    expect(await prod.list('user', 'shop'), isEmpty);
    expect(await prod.hasPending('user'), isFalse);
    await prod.enqueue('user', 'shop', {'sku': 'real'});
    final api = GroveApi.forTarget(
      deployment('prod'),
      client: MockClient((_) => fail('Unexpected request')),
    )..tenant = 'shop';
    await expectLater(staging.sync(api, 'user', 'shop'), throwsStateError);
    await prod.clear('user');
    expect(await staging.hasPending('user'), isTrue);
    expect(await prod.hasPending('user'), isFalse);
    api.close();
    await staging.close();
    await prod.close();
    await dir.delete(recursive: true);
  });

  test('a delayed retry survives restart and revoked access stops replay', () async {
    final dir = await Directory.systemTemp.createTemp('queue-retry');
    var time = DateTime.utc(2026);
    ProvisionalOutbox open() => ProvisionalOutbox(
      path: '${dir.path}/sales.db',
      target: deployment(),
      now: () => time,
    );
    var queue = open();
    final first = await queue.enqueue('user', 'shop', {'sku': 'one'});
    final second = await queue.enqueue('user', 'shop', {'sku': 'two'});
    final requests = <String>[];
    final api = GroveApi.forTarget(
      deployment(),
      client: MockClient((request) async {
        requests.add(request.headers['Idempotency-Key']!);
        switch (requests.length) {
          case 1:
            throw http.ClientException('lost response');
          case 2:
            return http.Response('Try later', 503);
          case 3:
            return http.Response('', 401);
          case 4:
            return http.Response('{}', 403);
          default:
            return http.Response('{}', 201);
        }
      }),
    )..tenant = 'shop';
    Future<void> sync() => queue.sync(api, 'user', 'shop');
    await expectLater(sync(), throwsA(isA<http.ClientException>()));
    await queue.close();
    queue = open();
    await expectLater(sync(), throwsStateError);
    expect(requests, [first]);
    for (final status in [503, 401, 403]) {
      time = time.add(const Duration(seconds: 10));
      await expectLater(sync(), throwsA(
        isA<ApiFailure>().having((e) => e.status, 'status', status),
      ));
      expect(await queue.list('user', 'shop'), hasLength(2));
    }
    await sync();
    expect(requests, [first, first, first, first, first, second]);
    expect(await queue.hasPending('user'), isFalse);
    api.close();
    await queue.close();
    await dir.delete(recursive: true);
  });

  test('a v1 queue must be drained by its original build before migration', () async {
    final dir = await Directory.systemTemp.createTemp('queue-upgrade');
    final path = '${dir.path}/sales.db';
    final old = await openDatabase(
      path,
      version: 1,
      onCreate: (db, version) => db.execute('CREATE TABLE sales(id TEXT PRIMARY KEY)'),
    );
    await old.insert('sales', {'id': 'old-sale'});
    await old.close();
    final queue = ProvisionalOutbox(path: path, target: deployment());
    await expectLater(queue.database, throwsA(anything));
    final recovered = await openDatabase(path, version: 1);
    expect(await recovered.getVersion(), 1);
    expect((await recovered.query('sales')).single['id'], 'old-sale');
    await recovered.delete('sales');
    await recovered.close();
    expect(await (await queue.database).getVersion(), 2);
    await queue.enqueue('user', 'shop', {'sku': 'test'});
    expect(await queue.list('user', 'shop'), hasLength(1));
    await queue.close();
    await dir.delete(recursive: true);
  });
}
