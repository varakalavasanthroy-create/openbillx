import 'dart:convert';
import 'dart:typed_data';
import 'package:flutter_test/flutter_test.dart';
import 'package:mobile_core/capture.dart';
import 'package:mobile_core/thermal.dart';

class FakePrinter implements BluetoothPrinter {
  final jobs = <Uint8List>[];
  bool disconnected = false;
  @override
  Future<void> send(String pairedDevice, Uint8List bytes) async {
    jobs.add(bytes);
    if (disconnected) throw StateError('Partial print');
  }
}

void main() {
  test(
    'Only one readable code and an exact unique catalog match can be reviewed',
    () {
      expect(singleCode(['abc', 'def']), isNull);
      expect(singleCode(['abc\n']), isNull);
      expect(singleCode(['a' * 513]), isNull);
      expect(singleCode([null]), isNull);
      expect(singleCode(['abc']), equals('abc'));
      final rows = [
        {'sku': 'AB', 'barcode': '12345'},
        {'sku': '12345', 'barcode': '98765'},
      ];
      expect(exactProduct(rows, '12345'), isNull);
      expect(exactProduct(rows, 'ab'), isNull);
      expect(exactProduct(rows, '98765'), same(rows.last));
      expect(exactProduct(rows, 'AB'), same(rows.first));
    },
  );

  for (final width in PaperWidth.values) {
    test(
      'Copy wraps to ${width.columns} columns and does not reprint failed jobs',
      () async {
        final fake = FakePrinter();
        final service = EscPosService(fake);
        Future<void> issue(String item) => service.printCopy(
          device: 'test-device',
          width: width,
          invoice: 'INV-1',
          lines: [item],
          totalMinor: 10001,
        );
        await issue('A' * 70);
        final job = fake.jobs.single;
        expect(job.take(2).toList(), [27, 64]);
        final text = ascii.decode(job.sublist(2));
        expect(text, contains('TOTAL INR 100.01'));
        expect(
          text.split('\n').every((s) => s.length <= width.columns),
          isTrue,
        );
        await expectLater(issue('Bad\x1b@'), throwsFormatException);
        expect(fake.jobs, hasLength(1));
        fake.disconnected = true;
        await expectLater(issue('Item'), throwsStateError);
        expect(fake.jobs, hasLength(2));
      },
    );
  }
}
