import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:mobile_core/mobile_core.dart';

void main() {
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
