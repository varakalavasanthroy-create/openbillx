import 'dart:async';
import 'dart:convert';
import 'build_target.dart';
import 'presentation.dart';
import 'capture.dart';
import 'merchant_devices.dart';
import 'thermal.dart';
import 'wallet_window.dart';
import 'dart:io';
import 'dart:math' show Random;
import 'package:flutter/foundation.dart' show kReleaseMode;
import 'package:material_ui/material_ui.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:http/http.dart' as http;
import 'package:path/path.dart' as paths;
import 'package:sqflite/sqflite.dart';
import 'package:uuid/uuid.dart';

typedef Json = Map<String, dynamic>;

String defaultApi() => BuildTarget.current(merchant: true).api;

String receiptToken(String input, String webOrigin) {
  final tokenPattern = RegExp(r'^[A-Za-z0-9_-]{43}$');
  if (tokenPattern.hasMatch(input)) return input;
  final link = Uri.tryParse(input);
  final trusted = Uri.tryParse(webOrigin);
  if (link != null &&
      trusted != null &&
      link.hasAuthority &&
      trusted.hasAuthority &&
      ['https', 'http'].contains(link.scheme) &&
      (!kReleaseMode || link.scheme == 'https') &&
      trusted.scheme == link.scheme &&
      trusted.host == link.host &&
      trusted.port == link.port &&
      link.userInfo.isEmpty &&
      !link.hasQuery &&
      !link.hasFragment &&
      link.pathSegments.length == 2 &&
      link.pathSegments.first == 'r' &&
      tokenPattern.hasMatch(link.pathSegments.last)) {
    return link.pathSegments.last;
  }
  throw const FormatException('Enter a valid private receipt link or token.');
}

class GroveApi {
  GroveApi(this.baseUrl, {http.Client? client})
    : client = client ?? http.Client(),
      target = null;
  GroveApi.forTarget(BuildTarget deployment, {http.Client? client})
    : client = client ?? http.Client(),
      target = deployment,
      baseUrl = deployment.api;
  final BuildTarget? target;
  final String baseUrl;
  final http.Client client;
  String? token;
  String? tenant;
  Future<dynamic> request(
    String path, {
    String method = 'GET',
    Json? body,
    String? key,
    String? actor,
  }) async {
    final uri = Uri.parse('$baseUrl/api/v1$path');
    if (!uri.hasAuthority ||
        uri.userInfo.isNotEmpty ||
        uri.host.isEmpty ||
        (!uri.isScheme('https') &&
            (kReleaseMode ||
                !uri.isScheme('http') ||
                !['localhost', '127.0.0.1', '10.0.2.2'].contains(uri.host)))) {
      throw StateError('Use HTTPS for remote APIs.');
    }
    final request = http.Request(method, uri)..followRedirects = false;
    request.headers.addAll({
      'Content-Type': 'application/json',
      if (token != null) 'Authorization': 'Bearer $token',
      'X-Tenant': ?tenant,
      'Idempotency-Key': ?key,
      'X-Checkout-Actor': ?actor,
    });
    if (body != null) request.body = jsonEncode(body);
    final response = await http.Response.fromStream(
      await client.send(request).timeout(const Duration(seconds: 15)),
    ).timeout(const Duration(seconds: 30));
    if (response.statusCode >= 300 && response.statusCode < 400) {
      throw StateError('API redirects are disabled. Check API_URL.');
    }
    if (response.statusCode >= 400) {
      String message = 'Request failed';
      try {
        final data = jsonDecode(response.body);
        if (data is Map && data['detail'] != null) {
          message = data['detail'].toString();
        }
      } on FormatException {
        // An empty or non-JSON gateway error still has a meaningful status.
      }
      throw ApiFailure(response.statusCode, message);
    }
    return jsonDecode(response.body);
  }

  void close() => client.close();
}

class ApiFailure implements Exception {
  ApiFailure(this.status, this.message);
  final int status;
  final String message;
  @override
  String toString() => message;
}

class ProvisionalOutbox {
  ProvisionalOutbox({required this.target, this.path, DateTime Function()? now})
    : _now = now ?? DateTime.now;
  final BuildTarget target;
  final String? path;
  final DateTime Function() _now;
  Database? _database;

  static Future<void> _create(Database db) => db.execute(
    'CREATE TABLE sales(id TEXT PRIMARY KEY, scope TEXT NOT NULL, '
    'user_id TEXT NOT NULL, tenant_id TEXT NOT NULL, payload TEXT NOT NULL, '
    'error TEXT, attempts INTEGER NOT NULL DEFAULT 0, '
    'retry_after INTEGER NOT NULL DEFAULT 0)',
  );

  // One acknowledgement watermark per deployment, actor and tenant. Never
  // skip an older unresolved row just because a later one was accepted.
  static Future<void> _createCursor(Database db) => db.execute(
    'CREATE TABLE acknowledgements(scope TEXT NOT NULL,user_id TEXT NOT NULL,'
    'tenant_id TEXT NOT NULL,sequence INTEGER NOT NULL,invoice_id TEXT NOT NULL,'
    'PRIMARY KEY(scope,user_id,tenant_id))',
  );

  Future<int> cursor(String user, String tenant) async {
    final rows = await (await database).query(
      'acknowledgements',
      columns: ['sequence'],
      where: 'scope=? AND user_id=? AND tenant_id=?',
      whereArgs: [target.scope, user, tenant],
    );
    return rows.isEmpty ? 0 : rows.single['sequence'] as int;
  }

  Future<Database> get database async {
    if (!target.merchant) {
      throw StateError('Only a merchant register can queue sales.');
    }
    _database ??= await openDatabase(
      path ?? paths.join(await getDatabasesPath(), 'grove_outbox.db'),
      version: 3,
      onCreate: (db, version) async {
        await _create(db);
        await _createCursor(db);
      },
      onUpgrade: (db, oldVersion, newVersion) async {
        if (oldVersion == 2) {
          await _createCursor(db);
          return;
        }
        // The v1 table contains no server identity. Never guess a destination.
        final pending = await db.query('sales', columns: ['id'], limit: 1);
        if (pending.isNotEmpty) {
          throw StateError(
            'Older sales await sync. Use the previous app on its original '
            'server to finish those sales before upgrading.',
          );
        }
        await db.execute('DROP TABLE sales');
        await _create(db);
        await _createCursor(db);
      },
    );
    return _database!;
  }

  Future<String> enqueue(String user, String tenant, Json sale) async {
    final id = const Uuid().v4();
    await (await database).insert('sales', {
      'id': id,
      'scope': target.scope,
      'user_id': user,
      'tenant_id': tenant,
      'payload': jsonEncode(sale),
    });
    return id;
  }

  Future<List<Json>> list(String user, String tenant) async =>
      (await database).query(
        'sales',
        where: 'scope=? AND user_id=? AND tenant_id=?',
        whereArgs: [target.scope, user, tenant],
        orderBy: 'rowid',
      );

  Future<void> _defer(Json row) async {
    final attempts = (row['attempts'] as int) + 1;
    final ceiling = attempts > 8 ? 300000 : 1000 << attempts;
    final half = ceiling ~/ 2;
    final delay = Duration(milliseconds: half + Random().nextInt(half + 1));
    await (await database).update(
      'sales',
      {
        'error': 'Connection interrupted. Retry in ${delay.inSeconds} seconds.',
        'attempts': attempts,
        'retry_after': _now().add(delay).millisecondsSinceEpoch,
      },
      where: 'id=? AND scope=?',
      whereArgs: [row['id'], target.scope],
    );
  }

  Future<void> sync(GroveApi api, String user, String tenant) async {
    if (api.target?.scope != target.scope || api.tenant != tenant) {
      throw StateError(
        'Select the deployment and business that own this queue.',
      );
    }
    for (final row in await list(user, tenant)) {
      if (api.tenant != tenant) {
        throw StateError('Business changed during sync.');
      }
      if ((row['retry_after'] as int) > _now().millisecondsSinceEpoch) {
        throw StateError('Please wait before retrying this sale.');
      }
      try {
        final sale = jsonDecode(row['payload'] as String) as Json;
        final acknowledgement = await api.request(
          '/pos/checkout',
          method: 'POST',
          body: sale,
          key: row['id'] as String,
          actor: user,
        );
        if (acknowledgement is! Map ||
            acknowledgement['id'] is! String ||
            (acknowledgement['id'] as String).isEmpty ||
            acknowledgement['tenant_id'] != tenant ||
            acknowledgement['actor_id'] != user ||
            acknowledgement['store_id'] != sale['store_id'] ||
            acknowledgement['idempotency_key'] != row['id']) {
          throw const FormatException('Sale acknowledgement did not match');
        }
        await (await database).transaction((tx) async {
          final deleted = await tx.delete(
            'sales',
            where: 'id=? AND scope=? AND user_id=? AND tenant_id=?',
            whereArgs: [row['id'], target.scope, user, tenant],
          );
          if (deleted == 1) {
            await tx.rawInsert(
              'INSERT INTO acknowledgements VALUES (?,?,?,1,?) '
              'ON CONFLICT(scope,user_id,tenant_id) DO UPDATE SET '
              'sequence=sequence+1, invoice_id=excluded.invoice_id',
              [target.scope, user, tenant, acknowledgement['id']],
            );
          }
        });
      } on FormatException {
        await _defer(row);
        throw StateError(
          'Unconfirmed response. The provisional sale remains queued.',
        );
      } on ApiFailure catch (error) {
        if (error.status == 401 || error.status == 403) rethrow;
        if (error.status >= 500 || error.status == 429 || error.status == 408) {
          await _defer(row);
          rethrow;
        }
        await (await database).update(
          'sales',
          {'error': error.message, 'retry_after': 0, 'attempts': 0},
          where: 'id=? AND scope=?',
          whereArgs: [row['id'], target.scope],
        );
        continue;
      } on TimeoutException {
        await _defer(row);
        rethrow;
      } on SocketException {
        await _defer(row);
        rethrow;
      } on http.ClientException {
        await _defer(row);
        rethrow;
      }
    }
  }

  Future<void> close() async {
    await _database?.close();
    _database = null;
  }

  Future<bool> hasPending(String user) async => (await (await database).query(
    'sales',
    columns: ['id'],
    where: 'scope=? AND user_id=?',
    whereArgs: [target.scope, user],
    limit: 1,
  )).isNotEmpty;

  Future<void> clear(String user) async {
    await (await database).transaction((tx) async {
      for (final table in ['sales', 'acknowledgements']) {
        await tx.delete(
          table,
          where: 'scope=? AND user_id=?',
          whereArgs: [target.scope, user],
        );
      }
    });
  }
}

Json catalogQuote(Json product) => {
  'price_minor': product['price_minor'],
  'tax_bps': product['tax_bps'],
  'tax_inclusive': product['tax_inclusive'] == true,
};

int lineTotal(Json product, int count, {int discountMinor = 0}) {
  final base = (product['price_minor'] as int) * count - discountMinor;
  if (discountMinor < 0 || base < 0) throw ArgumentError.value(discountMinor);
  if (product['tax_inclusive'] == true) return base;
  return base + (base * (product['tax_bps'] as int) + 5000) ~/ 10000;
}

String formatMinor(int amount, [String currency = 'INR']) =>
    '$currency ${(amount ~/ 100)}.${(amount % 100).toString().padLeft(2, '0')}';

class GroveApplication extends StatefulWidget {
  const GroveApplication({super.key, required this.merchant});
  final bool merchant;
  @override
  State<GroveApplication> createState() => _ApplicationState();
}

class _ApplicationState extends State<GroveApplication>
    with WidgetsBindingObserver {
  final incoming = ValueNotifier<String?>(null);
  bool get merchant => widget.merchant;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    receive(WidgetsBinding.instance.platformDispatcher.defaultRouteName);
  }

  void receive(String value) {
    if (merchant || !value.startsWith('https://')) return;
    try {
      incoming.value = receiptToken(
        value,
        BuildTarget.current(merchant: false).web,
      );
    } on FormatException {
      // Foreign origins, malformed routes and invalid builds never reach the wallet.
    }
  }

  @override
  Future<bool> didPushRouteInformation(
    RouteInformation routeInformation,
  ) async {
    receive(routeInformation.uri.toString());
    return true;
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    incoming.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    Widget home;
    try {
      final target = BuildTarget.current(merchant: merchant);
      home = GroveHome(
        key: ValueKey(target.scope),
        target: target,
        incoming: incoming,
      );
    } on FormatException {
      home = const Scaffold(
        body: SafeArea(
          child: Center(
            child: Text(
              'Invalid build configuration. Contact the app operator.',
            ),
          ),
        ),
      );
    }
    return MaterialApp(
      title: merchant ? 'OpenBillX Merchant' : 'OpenBillX Wallet',
      theme: AppTokens.theme(),
      initialRoute: '/',
      home: home,
    );
  }
}

class GroveHome extends StatefulWidget {
  const GroveHome({super.key, required this.target, required this.incoming});
  final ValueNotifier<String?> incoming;
  final BuildTarget target;
  bool get merchant => target.merchant;
  @override
  State<GroveHome> createState() => _GroveHomeState();
}

class _GroveHomeState extends State<GroveHome> with WidgetsBindingObserver {
  final searchController = TextEditingController();
  final wallet = WalletWindow();
  bool _background = false;
  bool _refreshAfterResume = false;
  AccountLabels get labels => AccountLabels.forLanguage(
    WidgetsBinding.instance.platformDispatcher.locale.languageCode,
  );

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (widget.merchant) return;
    if (state == AppLifecycleState.paused ||
        state == AppLifecycleState.hidden ||
        state == AppLifecycleState.detached) {
      _background = true;
      if (mounted) {
        setState(() {
          wallet.invalidate(forgetSearch: true);
          searchController.clear();
        });
      }
    } else if (state == AppLifecycleState.resumed && _background) {
      _background = false;
      if (userId != null) {
        if (busy) {
          _refreshAfterResume = true;
        } else {
          perform(load);
        }
      }
    }
  }

  static const storage = FlutterSecureStorage();
  late final api = GroveApi.forTarget(widget.target);
  final oneTimeCode = TextEditingController();
  List<Json> memberships = [];
  late final outbox = ProvisionalOutbox(target: widget.target);
  final email = TextEditingController();
  final password = TextEditingController();
  String? userId, storeId;
  String message = '';
  bool busy = false;
  List<Json> products = [], queued = [];
  Map<String, int> cart = {};
  List<Json> stores = [];
  String filter = '';
  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    restore();
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    wallet.invalidate(forgetSearch: true);
    searchController.dispose();
    api.close();
    email.dispose();
    oneTimeCode.dispose();
    password.dispose();
    super.dispose();
  }

  Future<void> restore() async {
    try {
      final saved = await storage.read(key: widget.target.sessionKey);
      if (!mounted || busy || api.token != null) return;
      api.token = saved;
      if (mounted && api.token != null) await perform(load);
    } catch (_) {
      if (mounted) {
        setState(() => message = 'Secure session storage unavailable.');
      }
    }
  }

  Future<void> perform(Future<void> Function() action) async {
    if (busy) return;
    setState(() {
      busy = true;
      message = '';
    });
    try {
      await action();
    } on ApiFailure catch (error) {
      if (error.status == 401) {
        clearAccount();
        try {
          await storage.delete(key: widget.target.sessionKey);
        } catch (_) {
          message = 'Session expired. Secure storage is unavailable.';
          return;
        }
      } else if (error.status == 403 && widget.merchant) {
        clearMerchantScope();
      }
      message = error.message;
    } catch (error) {
      if (mounted) setState(() => message = error.toString());
    } finally {
      if (mounted) {
        setState(() => busy = false);
        if (_refreshAfterResume && !_background && userId != null) {
          _refreshAfterResume = false;
          await perform(load);
        }
      }
    }
  }

  Future<void> login() async {
    final response =
        await api.request(
              '/auth/login',
              method: 'POST',
              body: {
                'email': email.text.trim(),
                'password': password.text,
                if (oneTimeCode.text.trim().isNotEmpty)
                  'code': oneTimeCode.text.trim(),
              },
            )
            as Json;
    api.token = response['access_token'] as String;
    await storage.write(key: widget.target.sessionKey, value: api.token);
    password.clear();
    oneTimeCode.clear();
    await load();
  }

  Future<void> load() async {
    if (!widget.merchant) wallet.invalidate();
    final profile = await api.request('/me') as Json;
    if (widget.merchant) await outbox.database;
    userId = (profile['user'] as Json)['id'] as String;
    if (widget.merchant) {
      memberships = (profile['memberships'] as List).cast<Json>();
      if (memberships.isEmpty) {
        clearMerchantScope();
        throw StateError('Create a merchant workspace on the web first.');
      }
      if (!memberships.any((m) => m['tenant_id'] == api.tenant)) {
        selectTenant(memberships.first['tenant_id'] as String);
      }
      stores = (await api.request('/stores') as List).cast<Json>();
      if (stores.isEmpty) {
        clearMerchantScope();
        throw StateError('No stores assigned. Contact a business owner.');
      }
      if (!stores.any((store) => store['id'] == storeId)) {
        storeId = stores.first['id'] as String;
        products = [];
        cart = {};
      }
      products = (await api.request('/products?store_id=$storeId') as List)
          .cast<Json>();
      queued = await outbox.list(userId!, api.tenant!);
    } else {
      if (!_background) await wallet.refresh((path) => api.request(path));
    }
  }

  Future<void> checkout() async {
    if (cart.isEmpty) return;
    final sale = <String, dynamic>{
      'store_id': storeId,
      'lines': cart.entries
          .map(
            (entry) => {
              'product_id': entry.key,
              'quote': catalogQuote(
                products.firstWhere((p) => p['id'] == entry.key),
              ),
              'quantity': entry.value.toString(),
            },
          )
          .toList(),
      'tender': 'cash',
      'place_of_supply': '36',
    };
    await outbox.enqueue(userId!, api.tenant!, sale);
    cart = {};
    queued = await outbox.list(userId!, api.tenant!);
    try {
      await outbox.sync(api, userId!, api.tenant!);
      await load();
      message = queued.isEmpty
          ? 'Sale accepted. Your invoice is available in the web register.'
          : 'Review the saved sales below. Only accepted sales have invoices.';
    } on TimeoutException {
      message =
          'Sale response delayed. Sync the saved sale before trying again.';
    } on SocketException {
      message =
          'Provisional sale saved. Reconnect and sync to issue the invoice.';
    } on http.ClientException {
      message =
          'Provisional sale saved. Reconnect and sync to issue the invoice.';
    }
  }

  void selectTenant(String tenantId) {
    clearMerchantScope();
    api.tenant = tenantId;
  }

  void clearMerchantScope() {
    api.tenant = null;
    storeId = null;
    stores = [];
    products = [];
    cart = {};
    queued = [];
    filter = '';
  }

  Future<void> logout() async {
    if (widget.merchant && userId != null && await outbox.hasPending(userId!)) {
      if (!mounted) return;
      final discard = await showDialog<bool>(
        context: context,
        builder: (context) => AlertDialog(
          title: const Text('Clear provisional sales?'),
          content: const Text(
            'Signing out clears this account’s local sale queues across every business. Sync before signing out to keep these sales.',
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(context, false),
              child: const Text('Keep working'),
            ),
            FilledButton(
              onPressed: () => Navigator.pop(context, true),
              child: const Text('Clear and sign out'),
            ),
          ],
        ),
      );
      if (discard != true) return;
    }
    await api.request('/auth/logout', method: 'POST');
    final signedOut = userId;
    clearAccount();
    try {
      await storage.delete(key: widget.target.sessionKey);
    } finally {
      if (signedOut != null && widget.merchant) await outbox.clear(signedOut);
    }
  }

  void clearAccount() {
    widget.incoming.value = null;
    storeId = null;
    stores = [];
    filter = '';
    _refreshAfterResume = false;
    if (mounted) searchController.clear();
    api.token = null;
    api.tenant = null;
    memberships = [];
    userId = null;
    products = [];
    wallet.invalidate(forgetSearch: true);
    queued = [];
    cart = {};
  }

  Future<void> printCashCopy() async {
    final store = storeId;
    final tenant = api.tenant;
    final user = userId;
    bool current() =>
        mounted &&
        !_background &&
        user == userId &&
        store == storeId &&
        tenant == api.tenant;
    if (!widget.merchant || store == null || tenant == null || user == null) {
      return;
    }
    final rows = (await api.request('/invoices') as List).cast<Json>();
    final matches = rows.where(
      (r) =>
          r['store_id'] == store &&
          r['payment_status'] == 'cash_recorded' &&
          r['refunded_minor'] == 0,
    );
    if (!mounted || !current()) return;
    if (matches.isEmpty) {
      message = 'No recent cash invoices for this store.';
      return;
    }
    final sale = await showDialog<Json>(
      context: context,
      builder: (ctx) => SimpleDialog(
        title: const Text('Choose a cash invoice'),
        children: [
          for (final item in matches)
            SimpleDialogOption(
              onPressed: () => Navigator.pop(ctx, item),
              child: Text(
                "${item['number']} · ${formatMinor(item['total_minor'] as int)}",
              ),
            ),
        ],
      ),
    );
    if (!mounted || !current() || sale == null) return;
    final printer = MerchantDevices();
    Map<String, String> devices;
    try {
      devices = await printer.paired();
    } catch (_) {
      message = 'Bluetooth unavailable. Check permissions or use the web PDF.';
      return;
    }
    if (!mounted || !current()) return;
    if (devices.isEmpty) {
      message = 'Pair a Bluetooth serial printer in Android settings first.';
      return;
    }
    final selection = await showDialog<(String, PaperWidth)>(
      context: context,
      builder: (ctx) => SimpleDialog(
        title: Text("Print a copy of ${sale['number']}?"),
        children: [
          for (final entry in devices.entries)
            for (final width in PaperWidth.values)
              SimpleDialogOption(
                onPressed: () => Navigator.pop(ctx, (entry.key, width)),
                child: Text(
                  "Print ${width == PaperWidth.mm58 ? '58' : '80'} mm · ${entry.value} · ${entry.key}",
                ),
              ),
          TextButton(
            onPressed: () => Navigator.pop(ctx),
            child: const Text('Cancel'),
          ),
        ],
      ),
    );
    if (!current() || selection == null) return;
    final latest = await api.request("/invoices/${sale['id']}") as Json;
    if (!current() ||
        latest['number'] != sale['number'] ||
        latest['id'] != sale['id'] ||
        latest['total_minor'] != sale['total_minor']) {
      return;
    }
    try {
      await printer.copy(store, latest, selection.$1, selection.$2);
      message = 'Copy sent. Check the printer before printing again.';
    } on FormatException catch (error) {
      message = error.message;
    } catch (_) {
      message = 'Print uncertain. Check paper and printer before retrying.';
    }
  }

  Future<void> scan({bool voice = false}) async {
    final user = userId;
    final selected = storeId;
    final tenant = api.tenant;
    String? code;
    if (voice) {
      if (!widget.merchant || selected == null) return;
      setState(
        () =>
            message = 'Listening on this device. Say one product name or SKU.',
      );
      try {
        code = await MerchantDevices().speech();
      } catch (_) {
        code = null;
      }
      if (!mounted ||
          user != userId ||
          tenant != api.tenant ||
          storeId != selected) {
        return;
      }
      message = code == null
          ? 'On-device speech unavailable. Type a name or scan a barcode.'
          : '';
    } else {
      code = await Navigator.of(context).push<String>(
        MaterialPageRoute(builder: (_) => ScanView(receipt: !widget.merchant)),
      );
    }
    if (!mounted ||
        _background ||
        code == null ||
        user != userId ||
        tenant != api.tenant ||
        storeId != selected) {
      return;
    }
    if (!widget.merchant) {
      final value = receiptToken(code, widget.target.web);
      await claim(value);
      return;
    }
    final product = voice
        ? spokenProduct(products, code)
        : exactProduct(products, code);
    if (product == null) {
      message = 'No unique product match. Choose the item manually.';
      return;
    }
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Add one to cart?'),
        content: Text(
          [
            product['name'],
            product['sku'],
            formatMinor(product['price_minor'] as int),
          ].join(' · '),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: const Text('Cancel'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(context, true),
            child: const Text('Add one'),
          ),
        ],
      ),
    );
    if (!mounted ||
        confirmed != true ||
        user != userId ||
        tenant != api.tenant ||
        storeId != selected) {
      return;
    }
    final id = product['id'] as String;
    cart[id] = (cart[id] ?? 0) + 1;
  }

  Future<void> claim([String? seed]) async {
    final controller = TextEditingController(text: seed);
    final token = await showDialog<String>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Claim a receipt'),
        content: TextField(
          controller: controller,
          decoration: const InputDecoration(
            labelText: 'Private receipt link or token',
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context),
            child: const Text('Cancel'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(context, controller.text.trim()),
            child: const Text('Save'),
          ),
        ],
      ),
    );
    controller.dispose();
    if (token == null || token.isEmpty) return;
    final value = receiptToken(token, widget.target.web);
    await api.request('/wallet/claim', method: 'POST', body: {'token': value});
    wallet.invalidate(forgetSearch: true);
    if (mounted) searchController.clear();
    await load();
  }

  Future<void> privacy() async {
    await api.request('/privacy-requests?kind=delete', method: 'POST');
    message =
        'Deletion request recorded for operator identity and retention review.';
  }

  List<Widget> get _status => [
    if (busy) const LinearProgressIndicator(),
    if (message.isNotEmpty)
      Padding(
        padding: const EdgeInsets.symmetric(vertical: 12),
        child: Text(message, semanticsLabel: 'Status $message'),
      ),
  ];

  Widget _signInPanel(BuildContext context) => SingleChildScrollView(
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        ..._status,
        if (widget.target.environment == 'staging')
          const Text('Staging environment • Test data only'),
        const SizedBox(height: 30),
        Text(
          'Your daily workspace',
          style: Theme.of(context).textTheme.headlineMedium,
        ),
        const SizedBox(height: 20),
        TextField(
          controller: email,
          textInputAction: TextInputAction.next,
          keyboardType: TextInputType.emailAddress,
          autofillHints: const [AutofillHints.email],
          decoration: const InputDecoration(labelText: 'Email address'),
        ),
        TextField(
          controller: password,
          textInputAction: TextInputAction.next,
          obscureText: true,
          autofillHints: const [AutofillHints.password],
          decoration: const InputDecoration(labelText: 'Password'),
        ),
        const SizedBox(height: 20),
        TextField(
          controller: oneTimeCode,
          autofillHints: const [AutofillHints.oneTimeCode],
          obscureText: true,
          decoration: const InputDecoration(
            labelText: 'Authenticator or backup code (if enabled)',
          ),
        ),
        FilledButton(
          onPressed: busy ? null : () => perform(login),
          child: Text(labels.signIn),
        ),
        const Text(
          'Create your account through the web workspace. Use API_URL to configure your server.',
        ),
      ],
    ),
  );

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(
      title: Text(widget.merchant ? 'OpenBillX Merchant' : 'OpenBillX Wallet'),
      actions: [
        if (userId != null)
          IconButton(
            onPressed: busy ? null : () => perform(scan),
            tooltip: widget.merchant
                ? 'Scan product barcode'
                : 'Scan receipt QR',
            icon: const Icon(Icons.qr_code_scanner),
          ),
        if (userId != null)
          IconButton(
            onPressed: busy ? null : () => perform(logout),
            tooltip: labels.signOut,
            icon: const Icon(Icons.logout),
          ),
      ],
    ),
    body: SafeArea(
      child: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: AppTokens.contentWidth),
          child: Padding(
            padding: const EdgeInsets.all(AppTokens.gutter),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                if (userId != null) ..._status,
                if (userId == null)
                  Expanded(child: _signInPanel(context))
                else if (widget.merchant) ...[
                  if (memberships.length > 1)
                    DropdownButton<String>(
                      value: api.tenant,
                      isExpanded: true,
                      items: [
                        for (final m in memberships)
                          DropdownMenuItem(
                            value: m['tenant_id'] as String,
                            child: Text(m['business'] as String),
                          ),
                      ],
                      onChanged: busy || cart.isNotEmpty
                          ? null
                          : (id) => perform(() async {
                              selectTenant(id!);
                              await load();
                            }),
                    ),
                  if (stores.length > 1)
                    DropdownButton<String>(
                      value: storeId,
                      isExpanded: true,
                      items: [
                        for (final store in stores)
                          DropdownMenuItem(
                            value: store['id'] as String,
                            child: Text(store['name'] as String),
                          ),
                      ],
                      onChanged: busy || cart.isNotEmpty
                          ? null
                          : (id) => perform(() async {
                              storeId = id;
                              products = [];
                              await load();
                            }),
                    ),
                  TextField(
                    decoration: InputDecoration(
                      suffixIcon: Row(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          IconButton(
                            tooltip: 'Voice search on device',
                            icon: const Icon(Icons.mic),
                            onPressed: busy
                                ? null
                                : () => perform(() => scan(voice: true)),
                          ),
                          if (Platform.isAndroid)
                            IconButton(
                              tooltip: 'Print cash receipt copy',
                              icon: const Icon(Icons.print),
                              onPressed: busy
                                  ? null
                                  : () => perform(printCashCopy),
                            ),
                        ],
                      ),
                      labelText: 'Find by name or SKU',
                    ),
                    onChanged: (value) =>
                        setState(() => filter = value.trim().toLowerCase()),
                  ),
                  if (queued.isNotEmpty)
                    Card(
                      child: Padding(
                        padding: const EdgeInsets.all(12),
                        child: Column(
                          children: [
                            Text(
                              '${queued.length} provisional sales await acceptance',
                            ),
                            for (final row in queued)
                              if (row['error'] != null)
                                Text(row['error'] as String),
                            TextButton(
                              onPressed: busy
                                  ? null
                                  : () => perform(() async {
                                      await outbox.sync(
                                        api,
                                        userId!,
                                        api.tenant!,
                                      );
                                      await load();
                                    }),
                              child: const Text('Sync now'),
                            ),
                          ],
                        ),
                      ),
                    ),
                  Expanded(
                    child: ListView(
                      children: [
                        for (final product in products)
                          if ("${product['name']} ${product['sku']}"
                              .toLowerCase()
                              .contains(filter))
                            Card(
                              child: ListTile(
                                title: Text(product['name'] as String),
                                subtitle: Text(
                                  '${formatMinor(product['price_minor'] as int)} ${product['tax_inclusive'] == true ? 'includes' : '+'} ${(product['tax_bps'] as int) / 100}% tax · stock ${product['stock']}',
                                ),
                                trailing: Row(
                                  mainAxisSize: MainAxisSize.min,
                                  children: [
                                    if (cart.containsKey(product['id']))
                                      IconButton(
                                        tooltip: 'Remove one',
                                        onPressed: () {
                                          setState(() {
                                            final id = product['id'] as String;
                                            final count = (cart[id] ?? 0) - 1;
                                            if (count <= 0) {
                                              cart.remove(id);
                                            } else {
                                              cart[id] = count;
                                            }
                                          });
                                        },
                                        icon: const Icon(Icons.remove),
                                      ),
                                    Text('${cart[product['id']] ?? 0}'),
                                    IconButton(
                                      tooltip: 'Add one',
                                      onPressed: busy
                                          ? null
                                          : () => setState(
                                              () =>
                                                  cart[product['id']
                                                          as String] =
                                                      (cart[product['id']] ??
                                                          0) +
                                                      1,
                                            ),
                                      icon: const Icon(Icons.add),
                                    ),
                                  ],
                                ),
                              ),
                            ),
                      ],
                    ),
                  ),
                  if (cart.isNotEmpty)
                    Text(
                      'Estimated total ${formatMinor(products.fold<int>(0, (sum, p) => sum + lineTotal(p, cart[p['id']] ?? 0)))}',
                    ),
                  FilledButton(
                    onPressed: busy || cart.isEmpty
                        ? null
                        : () => perform(checkout),
                    child: const Text(
                      'Record cash sale / save provisional sale',
                    ),
                  ),
                  const Text(
                    'Server confirms totals and stock on sync. Place of supply is Telangana (36).',
                  ),
                ] else ...[
                  TextField(
                    controller: searchController,
                    maxLength: 200,
                    decoration: const InputDecoration(
                      labelText: 'Search merchants, items or dates',
                    ),
                    textInputAction: TextInputAction.search,
                    enabled: !busy,
                    onSubmitted: (value) => perform(() async {
                      wallet.query = value.trim();
                      wallet.page = 0;
                      await load();
                    }),
                  ),
                  Expanded(
                    child: wallet.rows.isEmpty
                        ? const Center(
                            child: Text(
                              'Your saved receipts will appear here.',
                            ),
                          )
                        : ListView(
                            children: [
                              for (final receipt in wallet.rows)
                                Card(
                                  child: ListTile(
                                    title: Text(receipt['merchant'] as String),
                                    subtitle: Text(
                                      '${receipt['purchased_on']} · ${receipt['category']}'
                                      "${receipt['warranty_until'] == null ? '' : "\nWarranty to ${receipt['warranty_until']}"}"
                                      "${receipt['return_until'] == null ? '' : "\nReturn by ${receipt['return_until']}"}",
                                    ),
                                    trailing: Text(
                                      formatMinor(
                                        receipt['amount_minor'] as int,
                                        receipt['currency'] as String,
                                      ),
                                    ),
                                  ),
                                ),
                            ],
                          ),
                  ),
                  if (wallet.page > 0 || wallet.more)
                    Row(
                      mainAxisAlignment: MainAxisAlignment.center,
                      children: [
                        IconButton(
                          tooltip: 'Previous receipts',
                          icon: const Icon(Icons.chevron_left),
                          onPressed: busy || wallet.page == 0
                              ? null
                              : () => perform(() async {
                                  wallet.page--;
                                  await load();
                                }),
                        ),
                        Text('Page ${wallet.page + 1}'),
                        IconButton(
                          tooltip: 'Next receipts',
                          icon: const Icon(Icons.chevron_right),
                          onPressed: busy || !wallet.more
                              ? null
                              : () => perform(() async {
                                  wallet.page++;
                                  await load();
                                }),
                        ),
                      ],
                    ),
                  ValueListenableBuilder<String?>(
                    valueListenable: widget.incoming,
                    builder: (context, value, child) => value == null
                        ? const SizedBox.shrink()
                        : TextButton(
                            onPressed: busy
                                ? null
                                : () => perform(() async {
                                    widget.incoming.value = null;
                                    await claim(value);
                                  }),
                            child: const Text('Review incoming receipt link'),
                          ),
                  ),
                  FilledButton(
                    onPressed: busy ? null : () => perform(claim),
                    child: Text(labels.claim),
                  ),
                  TextButton(
                    onPressed: busy ? null : () => perform(privacy),
                    child: const Text('Request account deletion'),
                  ),
                ],
                if (userId != null)
                  TextButton(
                    onPressed: busy ? null : () => perform(load),
                    child: Text(labels.refresh),
                  ),
              ],
            ),
          ),
        ),
      ),
    ),
  );
}
