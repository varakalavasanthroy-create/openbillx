import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:mobile_core/mobile_core.dart';

void main() {
  test('shared checkout examples use the same paise as the API', () {
    final vectors =
        jsonDecode(
              File(
                '../../tests/fixtures/tender-vectors.json',
              ).readAsStringSync(),
            )
            as List;
    for (final row in vectors.cast<Json>()) {
      expect(
        lineTotal(
          row,
          row['quantity'] as int,
          discountMinor: row['discount_minor'] as int,
        ),
        row['total_minor'],
      );
    }
  });
  test(
    'only private tokens and links for the configured site are accepted',
    () {
      final token = 'a' * 43;
      const web = 'https://receipts.example.test';
      expect(receiptToken(token, web), token);
      expect(receiptToken('$web/r/$token', web), token);
      for (final invalid in [
        '$web/r/',
        '$web/other/$token',
        'https://evil.test/r/$token',
        '$web/r/$token?foo=bar',
        'short',
      ]) {
        expect(() => receiptToken(invalid, web), throwsFormatException);
      }
    },
  );
  test('credentials never follow API redirects', () async {
    final api = GroveApi(
      'https://api.example.test',
      client: MockClient((request) async {
        expect(request.followRedirects, isFalse);
        return http.Response('', 307);
      }),
    );
    await expectLater(api.request('/me'), throwsStateError);
    api.close();
  });
  test('catalog quotes preserve exact inclusive and exclusive totals', () {
    final product = {
      'price_minor': 10001,
      'tax_bps': 1800,
      'tax_inclusive': false,
      'sku': 'TEA',
    };
    expect(lineTotal(product, 1), 11801);
    expect(lineTotal({...product, 'tax_inclusive': true}, 1), 10001);
    expect(lineTotal({'price_minor': 1, 'tax_bps': 5000}, 1), 2);
    expect(catalogQuote(product), {
      'price_minor': 10001,
      'tax_bps': 1800,
      'tax_inclusive': false,
    });
    expect(formatMinor(101, 'USD'), 'USD 1.01');
  });
  test('money formatting preserves paise', () {
    expect(formatMinor(10001), 'INR 100.01');
  });
  test('client sends tenant and idempotency identity', () async {
    final api = GroveApi(
      'https://api.example.test',
      client: MockClient((request) async {
        expect(request.headers['Authorization'], 'Bearer example-token');
        expect(request.headers['X-Tenant'], 'tenant-a');
        expect(request.headers['Idempotency-Key'], 'sale-key');
        return http.Response('{"status":"accepted"}', 201);
      }),
    );
    api.token = 'example-token';
    api.tenant = 'tenant-a';
    final result = await api.request(
      '/pos/checkout',
      method: 'POST',
      body: {},
      key: 'sale-key',
    );
    expect(result['status'], 'accepted');
    api.close();
  });
  test('remote plaintext transport rejected', () async {
    final api = GroveApi('http://remote.example.test');
    await expectLater(api.request('/me'), throwsStateError);
    api.close();
  });
}
