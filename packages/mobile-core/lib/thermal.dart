import 'dart:convert';
import 'dart:typed_data';

/// The platform implementation must require selection of a paired device.
/// A successful write is not a physical print acknowledgement.
abstract interface class BluetoothPrinter {
  Future<void> send(String pairedDevice, Uint8List bytes);
}

enum PaperWidth {
  mm58(32),
  mm80(48);

  const PaperWidth(this.columns);
  final int columns;
}

class EscPosService {
  const EscPosService(this.printer);
  final BluetoothPrinter printer;

  /// An operator must reconcile uncertain writes. Never retry a partial job.
  Future<void> printCopy({
    required String device,
    required PaperWidth width,
    required String invoice,
    required List<String> lines,
    required int totalMinor,
  }) async {
    if (device.trim().isEmpty ||
        totalMinor < 0 ||
        totalMinor > 100000000 ||
        lines.isEmpty ||
        lines.length > 200 ||
        invoice.trim().isEmpty) {
      throw const FormatException('Invalid receipt copy');
    }
    final text = StringBuffer();
    for (final line in [
      'RECEIPT COPY',
      invoice,
      ...lines,
      'TOTAL INR ${totalMinor ~/ 100}.${(totalMinor % 100).toString().padLeft(2, '0')}',
    ]) {
      if (!RegExp(r'^[\x20-\x7e]{1,256}$').hasMatch(line)) {
        throw const FormatException(
          'Use PDF for non-ASCII content or long lines',
        );
      }
      for (int start = 0; start < line.length; start += width.columns) {
        text.writeln(
          line.substring(start, (start + width.columns).clamp(0, line.length)),
        );
      }
    }
    final job = Uint8List.fromList([
      0x1b,
      0x40,
      ...ascii.encode(text.toString()),
      10,
      10,
      10,
    ]);
    await printer.send(device, job);
  }
}
