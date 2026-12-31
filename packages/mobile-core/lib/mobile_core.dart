import 'dart:convert';
import 'presentation.dart';
import 'wallet_window.dart';
import 'dart:io';
import 'package:flutter/foundation.dart' show kReleaseMode;
import 'package:material_ui/material_ui.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:http/http.dart' as http;
import 'package:path/path.dart' as paths;
import 'package:sqflite/sqflite.dart';
import 'package:uuid/uuid.dart';

typedef Json = Map<String, dynamic>;

String defaultApi() {
  const url = String.fromEnvironment('API_URL');
  if (url.isNotEmpty || kReleaseMode) return url;
  return Platform.isAndroid ? 'http://10.0.2.2:8004' : 'http://127.0.0.1:8004';
}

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
    : client = client ?? http.Client();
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
    final data = jsonDecode(response.body);
    if (response.statusCode >= 400) {
      throw ApiFailure(
        response.statusCode,
        data is Map ? data['detail'].toString() : 'Request failed',
      );
    }
    return data;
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
  ProvisionalOutbox({this.path});
  final String? path;
  Database? _database;
  Future<Database> get database async {
    _database ??= await openDatabase(
      path ?? paths.join(await getDatabasesPath(), 'grove_outbox.db'),
      version: 1,
      onCreate: (db, version) async {
        await db.execute(
          'CREATE TABLE sales(id TEXT PRIMARY KEY, user_id TEXT NOT NULL, tenant_id TEXT NOT NULL, payload TEXT NOT NULL, error TEXT)',
        );
      },
    );
    return _database!;
  }

  Future<String> enqueue(String user, String tenant, Json sale) async {
    final id = const Uuid().v4();
    await (await database).insert('sales', {
      'id': id,
      'user_id': user,
      'tenant_id': tenant,
      'payload': jsonEncode(sale),
    });
    return id;
  }

  Future<List<Json>> list(String user, String tenant) async =>
      (await database).query(
        'sales',
        where: 'user_id=? AND tenant_id=?',
        whereArgs: [user, tenant],
      );
  Future<void> sync(GroveApi api, String user, String tenant) async {
    if (api.tenant != tenant) {
      throw StateError('Select the business that owns this queue.');
    }
    for (final row in await list(user, tenant)) {
      try {
        await api.request(
          '/pos/checkout',
          method: 'POST',
          body: jsonDecode(row['payload'] as String) as Json,
          key: row['id'] as String,
          actor: user,
        );
        await (await database).delete(
          'sales',
          where: 'id=?',
          whereArgs: [row['id']],
        );
      } on ApiFailure catch (error) {
        if (error.status >= 500) rethrow;
        await (await database).update(
          'sales',
          {'error': error.message},
          where: 'id=?',
          whereArgs: [row['id']],
        );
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
    where: 'user_id=?',
    whereArgs: [user],
    limit: 1,
  )).isNotEmpty;

  Future<void> clear(String user) async {
    await (await database).delete(
      'sales',
      where: 'user_id=?',
      whereArgs: [user],
    );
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

class GroveApplication extends StatelessWidget {
  const GroveApplication({super.key, required this.merchant});
  final bool merchant;
  @override
  Widget build(BuildContext context) => MaterialApp(
    title: merchant ? 'OpenBillX Merchant' : 'OpenBillX Wallet',
    theme: AppTokens.theme(),
    home: GroveHome(merchant: merchant),
  );
}

class GroveHome extends StatefulWidget {
  const GroveHome({super.key, required this.merchant});
  final bool merchant;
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
  final api = GroveApi(defaultApi());
  final oneTimeCode = TextEditingController();
  List<Json> memberships = [];
  final outbox = ProvisionalOutbox();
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
      api.token = await storage.read(key: 'session');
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
          await storage.delete(key: 'session');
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
    await storage.write(key: 'session', value: api.token);
    password.clear();
    oneTimeCode.clear();
    await load();
  }

  Future<void> load() async {
    if (!widget.merchant) wallet.invalidate();
    final profile = await api.request('/me') as Json;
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
      await storage.delete(key: 'session');
    } finally {
      if (signedOut != null && widget.merchant) await outbox.clear(signedOut);
    }
  }

  void clearAccount() {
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

  Future<void> claim() async {
    final controller = TextEditingController();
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
    const webOrigin = String.fromEnvironment('WEB_URL');
    final value = receiptToken(
      token,
      webOrigin.isNotEmpty
          ? webOrigin
          : kReleaseMode
          ? api.baseUrl
          : 'http://localhost:3000',
    );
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
                    decoration: const InputDecoration(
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
