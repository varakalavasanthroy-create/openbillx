import 'dart:convert';
import 'dart:io';

import 'package:flutter/foundation.dart' show kDebugMode, kReleaseMode;

/// The app role and both origins form a single, immutable deployment identity.
class BuildTarget {
  const BuildTarget._(this.environment, this.api, this.web, this.merchant);

  final String environment;
  final String api;
  final String web;
  final bool merchant;

  String get scope => base64Url.encode(
    utf8.encode(jsonEncode([environment, api, web, merchant])),
  );

  String get sessionKey => 'session.v2.$scope';

  factory BuildTarget.current({required bool merchant}) => BuildTarget.resolve(
    merchant: merchant,
    debug: kDebugMode,
    release: kReleaseMode,
    android: Platform.isAndroid,
    environment: const String.fromEnvironment('APP_ENV'),
    api: const String.fromEnvironment('API_URL'),
    web: const String.fromEnvironment('WEB_URL'),
  );

  factory BuildTarget.resolve({
    required bool merchant,
    required bool debug,
    required bool release,
    required bool android,
    required String environment,
    required String api,
    required String web,
  }) {
    final name = environment.isEmpty && debug ? 'dev' : environment;
    if (debug && release ||
        !const {'dev', 'staging', 'prod'}.contains(name) ||
        (name == 'prod' && !release) ||
        (name == 'dev' && !debug)) {
      throw const FormatException('Invalid APP_ENV for this build mode.');
    }
    final dev = name == 'dev';
    final host = android ? '10.0.2.2' : '127.0.0.1';
    return BuildTarget._(
      name,
      _origin(api.isEmpty && dev ? 'http://$host:8004' : api, dev),
      _origin(web.isEmpty && dev ? 'http://localhost:3000' : web, dev),
      merchant,
    );
  }

  static String _origin(String value, bool dev) {
    // Match the original text before URI parsing can collapse dots or slashes.
    final match = RegExp(
      r'^https?://([A-Za-z0-9.-]+)(?::([0-9]{1,5}))?/?$',
    ).firstMatch(value);
    const invalid = FormatException('Configure a trusted API and web origin.');
    if (match == null || match.end != value.length) throw invalid;
    final host = match[1]!.toLowerCase();
    final labels = host.split('.');
    if (host.length > 253 ||
        labels.any((part) => part.isEmpty || part.length > 63 ||
            part.startsWith('-') || part.endsWith('-'))) {
      throw invalid;
    }
    final port = int.tryParse(match[2] ?? '443')!;
    if (port < 1 || port > 65535) throw invalid;
    final local = const {'localhost', '127.0.0.1', '10.0.2.2'}.contains(host);
    if (local ? !dev : (labels.length < 2 ||
        host.endsWith('.localhost') ||
        !RegExp(r'^[a-z][a-z0-9-]*$').hasMatch(labels.last) ||
        !value.startsWith('https://'))) {
      throw invalid;
    }
    return Uri.parse(value).origin;
  }
}
