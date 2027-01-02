import 'package:flutter/services.dart';
import 'capture.dart';
import 'thermal.dart';

typedef ProductRow = Map<String, dynamic>;

ProductRow? spokenProduct(List<ProductRow> catalog, String text) {
  if (singleCode([text]) == null || text.trim().isEmpty) return null;
  final key = text.trim().toLowerCase();
  final products = catalog.where(
    (p) => [
      p['sku'],
      p['name'],
    ].whereType<String>().any((s) => s.trim().toLowerCase() == key),
  );
  return products.length == 1 ? products.single : null;
}

class MerchantDevices implements BluetoothPrinter {
  static const channel = MethodChannel('dev.openbillx/merchant');

  Future<String?> speech() async => channel.invokeMethod<String>('speak');

  Future<Map<String, String>> paired() async =>
      await channel.invokeMapMethod<String, String>('paired') ?? {};

  @override
  Future<void> send(String pairedDevice, Uint8List bytes) async {
    await channel.invokeMethod<void>('print', {
      'id': pairedDevice,
      'data': bytes,
    });
  }

  Future<void> copy(
    String store,
    ProductRow invoice,
    String id,
    PaperWidth width,
  ) async {
    if (invoice['store_id'] != store ||
        invoice['refunded_minor'] != 0 ||
        invoice['payment_status'] != 'cash_recorded') {
      throw const FormatException('Check this invoice in the web register.');
    }
    final lines = (invoice['snapshot']['lines'] as List).cast<ProductRow>();
    final total = invoice['total_minor'] as int;
    if (lines.fold<int>(0, (sum, line) => sum + (line['total_minor'] as int)) !=
        total) {
      throw const FormatException('Check receipt totals in the web register.');
    }
    await EscPosService(this).printCopy(
      device: id,
      width: width,
      invoice: invoice['number'] as String,
      lines: [
        for (final line in lines)
          "${line['name']} x${line['quantity']} INR ${(line['total_minor'] as int) ~/ 100}.${((line['total_minor'] as int) % 100).toString().padLeft(2, '0')}",
      ],
      totalMinor: total,
    );
  }
}
