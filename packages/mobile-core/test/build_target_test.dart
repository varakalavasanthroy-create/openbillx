import 'package:flutter_test/flutter_test.dart';
import 'package:mobile_core/build_target.dart';

BuildTarget resolve({
  String environment = 'staging',
  String api = 'https://api.example.test',
  String web = 'https://web.example.test',
  bool debug = false,
  bool release = true,
  bool android = true,
  bool merchant = true,
}) => BuildTarget.resolve(
  merchant: merchant,
  debug: debug,
  release: release,
  android: android,
  environment: environment,
  api: api,
  web: web,
);

void main() {
  test('only dev defaults to the emulator or loopback', () {
    for (final android in [true, false]) {
      final target = resolve(
        environment: '',
        debug: true,
        release: false,
        api: '',
        web: '',
        android: android,
      );
      expect(target.environment, 'dev');
      expect(target.api, android ? 'http://10.0.2.2:8004' : 'http://127.0.0.1:8004');
      expect(target.web, 'http://localhost:3000');
    }
    for (final name in ['', 'dev', 'production', ' stage']) {
      expect(() => resolve(environment: name), throwsFormatException);
    }
    expect(() => resolve(environment: 'prod', release: false, debug: true),
        throwsFormatException);
    expect(() => resolve(environment: 'dev', release: false),
        throwsFormatException);
    expect(resolve(release: false).environment, 'staging');
  });

  test('invalid or ambiguous deployment origins fail before sign-in', () {
    for (final url in [
      '', 'http://remote.example.test', 'https://127.0.0.1',
      'https://sub.localhost', 'https://localhost', 'https://api.example.test:0',
      'https://host.example:65536', 'https://user@api.example.test',
      'https://api.example.test#', 'https://api.example.test?q=x',
      'https://api.example.test/path', 'https://api.example.test/..',
      'https://bad..example', 'https://a-.test', 'https://api.test%40site.test',
    ]) {
      expect(() => resolve(api: url), throwsFormatException, reason: url);
      expect(() => resolve(web: url), throwsFormatException, reason: url);
    }
    expect(() => resolve(
      environment: 'dev', debug: true, release: false, api: 'http://remote.test',
    ), throwsFormatException);
  });

  test('session identity follows role, environment and both origins', () {
    final key = resolve().sessionKey;
    expect(key, isNot('session'));
    expect(resolve(api: 'https://API.example.test:443/').sessionKey, key);
    for (final other in [
      resolve(environment: 'prod'),
      resolve(merchant: false),
      resolve(api: 'https://other.example.test'),
      resolve(web: 'https://other.example.test'),
      resolve(api: 'https://api.example.test:8443'),
    ]) {
      expect(other.sessionKey, isNot(key));
    }
  });
}
