import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:mobile_core/mobile_core.dart';

void main() {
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
