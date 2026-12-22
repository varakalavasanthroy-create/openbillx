import 'dart:convert';
import 'dart:io';
import 'package:material_ui/material_ui.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:http/http.dart' as http;
import 'package:path/path.dart' as paths;
import 'package:sqflite/sqflite.dart';
import 'package:uuid/uuid.dart';

typedef Json = Map<String, dynamic>;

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
  }) async {
    final uri = Uri.parse('$baseUrl/api/v1$path');
    if (!uri.hasScheme ||
        (!uri.isScheme('https') &&
            !['localhost', '127.0.0.1', '10.0.2.2'].contains(uri.host))) {
      throw StateError('Use HTTPS for remote APIs.');
    }
    final request = http.Request(method, uri);
    request.headers.addAll({
      'Content-Type': 'application/json',
      if (token != null) 'Authorization': 'Bearer $token',
      'X-Tenant': ?tenant,
      'Idempotency-Key': ?key,
    });
    if (body != null) request.body = jsonEncode(body);
    final response = await http.Response.fromStream(
      await client.send(request).timeout(const Duration(seconds: 15)),
    );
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
    for (final row in await list(user, tenant)) {
      try {
        await api.request(
          '/pos/checkout',
          method: 'POST',
          body: jsonDecode(row['payload'] as String) as Json,
          key: row['id'] as String,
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

  Future<void> clear(String user) async {
    await (await database).delete(
      'sales',
      where: 'user_id=?',
      whereArgs: [user],
    );
  }
}

String formatMinor(int amount) =>
    'INR ${(amount ~/ 100)}.${(amount % 100).toString().padLeft(2, '0')}';

class GroveApplication extends StatelessWidget {
  const GroveApplication({super.key, required this.merchant});
  final bool merchant;
  @override
  Widget build(BuildContext context) => MaterialApp(
    title: merchant ? 'OpenBillX Merchant' : 'OpenBillX Wallet',
    theme: ThemeData(
      colorScheme: ColorScheme.fromSeed(seedColor: const Color(0xff275440)),
      scaffoldBackgroundColor: const Color(0xfff6f5f0),
      useMaterial3: true,
    ),
    home: GroveHome(merchant: merchant),
  );
}

class GroveHome extends StatefulWidget {
  const GroveHome({super.key, required this.merchant});
  final bool merchant;
  @override
  State<GroveHome> createState() => _GroveHomeState();
}

class _GroveHomeState extends State<GroveHome> {
  static const storage = FlutterSecureStorage();
  final api = GroveApi(
    const String.fromEnvironment(
      'API_URL',
      defaultValue: 'http://10.0.2.2:8004',
    ),
  );
  final outbox = ProvisionalOutbox();
  final email = TextEditingController();
  final password = TextEditingController();
  String? userId, storeId;
  String message = '';
  bool busy = false;
  List<Json> products = [], receipts = [], queued = [];
  Map<String, int> cart = {};
  int page = 0;
  @override
  void initState() {
    super.initState();
    restore();
  }

  @override
  void dispose() {
    api.close();
    email.dispose();
    password.dispose();
    super.dispose();
  }

  Future<void> restore() async {
    try {
      api.token = await storage.read(key: 'session');
      if (api.token != null) await perform(load);
    } catch (error) {
      if (mounted) {
        setState(() => message = 'Secure session storage unavailable. $error');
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
    } catch (error) {
      if (mounted) setState(() => message = error.toString());
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Future<void> login() async {
    final response =
        await api.request(
              '/auth/login',
              method: 'POST',
              body: {'email': email.text.trim(), 'password': password.text},
            )
            as Json;
    api.token = response['access_token'] as String;
    await storage.write(key: 'session', value: api.token);
    password.clear();
    await load();
  }

  Future<void> load() async {
    final profile = await api.request('/me') as Json;
    userId = (profile['user'] as Json)['id'] as String;
    if (widget.merchant) {
      final memberships = profile['memberships'] as List;
      if (memberships.isEmpty) {
        throw StateError('Create a merchant workspace on the web first.');
      }
      api.tenant = (memberships.first as Json)['tenant_id'] as String;
      final stores = await api.request('/stores') as List;
      storeId ??= (stores.first as Json)['id'] as String;
      products = (await api.request('/products?store_id=$storeId') as List)
          .cast<Json>();
      queued = await outbox.list(userId!, api.tenant!);
    } else {
      receipts = (await api.request('/wallet') as List).cast<Json>();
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
      message = 'Sync finished. Accepted sales have server invoices.';
    } on SocketException {
      message =
          'Provisional sale saved. Reconnect and sync to issue the invoice.';
    } on http.ClientException {
      message =
          'Provisional sale saved. Reconnect and sync to issue the invoice.';
    }
  }

  Future<void> logout() async {
    if (widget.merchant && queued.isNotEmpty) {
      final discard = await showDialog<bool>(
        context: context,
        builder: (context) => AlertDialog(
          title: const Text('Clear provisional sales?'),
          content: const Text(
            'Signing out clears this account’s local sale queue. Sync before signing out to keep these sales.',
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
    if (userId != null && widget.merchant) await outbox.clear(userId!);
    await storage.delete(key: 'session');
    api.token = null;
    api.tenant = null;
    userId = null;
    products = [];
    receipts = [];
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
    final parsed = Uri.tryParse(token);
    final value = parsed != null && parsed.hasScheme
        ? parsed.pathSegments.last
        : token;
    await api.request('/wallet/claim', method: 'POST', body: {'token': value});
    await load();
  }

  Future<void> privacy() async {
    await api.request('/privacy-requests?kind=delete', method: 'POST');
    message =
        'Deletion request recorded for operator identity and retention review.';
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(
      title: Text(widget.merchant ? 'OpenBillX Merchant' : 'OpenBillX Wallet'),
      actions: [
        if (userId != null)
          IconButton(
            onPressed: busy ? null : () => perform(logout),
            tooltip: 'Sign out',
            icon: const Icon(Icons.logout),
          ),
      ],
    ),
    body: SafeArea(
      child: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 720),
          child: Padding(
            padding: const EdgeInsets.all(20),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                if (busy) const LinearProgressIndicator(),
                if (message.isNotEmpty)
                  Padding(
                    padding: const EdgeInsets.symmetric(vertical: 12),
                    child: Text(message, semanticsLabel: 'Status $message'),
                  ),
                if (userId == null) ...[
                  const SizedBox(height: 30),
                  Text(
                    'Your daily workspace',
                    style: Theme.of(context).textTheme.headlineMedium,
                  ),
                  const SizedBox(height: 20),
                  TextField(
                    controller: email,
                    keyboardType: TextInputType.emailAddress,
                    autofillHints: const [AutofillHints.email],
                    decoration: const InputDecoration(
                      labelText: 'Email address',
                    ),
                  ),
                  TextField(
                    controller: password,
                    obscureText: true,
                    autofillHints: const [AutofillHints.password],
                    decoration: const InputDecoration(labelText: 'Password'),
                  ),
                  const SizedBox(height: 20),
                  FilledButton(
                    onPressed: busy ? null : () => perform(login),
                    child: const Text('Sign in'),
                  ),
                  const Text(
                    'Create your account through the web workspace. Use API_URL to configure your server.',
                  ),
                ] else if (widget.merchant) ...[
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
                                                cart[product['id'] as String] =
                                                    (cart[product['id']] ?? 0) +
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
                  Expanded(
                    child: receipts.isEmpty
                        ? const Center(
                            child: Text(
                              'Your saved receipts will appear here.',
                            ),
                          )
                        : ListView(
                            children: [
                              for (final receipt in receipts)
                                Card(
                                  child: ListTile(
                                    title: Text(receipt['merchant'] as String),
                                    subtitle: Text(
                                      '${receipt['purchased_on']} · ${receipt['category']}',
                                    ),
                                    trailing: Text(
                                      '${receipt['currency']} ${((receipt['amount_minor'] as int) / 100).toStringAsFixed(2)}',
                                    ),
                                  ),
                                ),
                            ],
                          ),
                  ),
                  FilledButton(
                    onPressed: busy ? null : () => perform(claim),
                    child: const Text('Claim receipt link'),
                  ),
                  TextButton(
                    onPressed: busy ? null : () => perform(privacy),
                    child: const Text('Request account deletion'),
                  ),
                ],
                if (userId != null)
                  TextButton(
                    onPressed: busy ? null : () => perform(load),
                    child: const Text('Refresh records'),
                  ),
              ],
            ),
          ),
        ),
      ),
    ),
  );
}
