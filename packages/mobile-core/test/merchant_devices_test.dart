import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mobile_core/merchant_devices.dart';
import 'package:mobile_core/thermal.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  final channel =
      TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;
  tearDown(
    () => channel.setMockMethodCallHandler(MerchantDevices.channel, null),
  );
  test(
    'Speech is local, ambiguous or partial results never pick an item',
    () async {
      channel.setMockMethodCallHandler(MerchantDevices.channel, (call) async {
        expect(call.method, 'speak');
        expect(call.arguments, isNull);
        return 'tea';
      });
      final items = [
        {'name': 'Tea', 'sku': '001'},
      ];
      final heard = await MerchantDevices().speech();
      expect(spokenProduct(items, heard!), same(items.first));
      expect(spokenProduct(items, 'te'), isNull);
      expect(spokenProduct(items, 'tea\n'), isNull);
      expect(
        spokenProduct([
          ...items,
          {'sku': 'TEA'},
        ], 'tea'),
        isNull,
      );
    },
  );
  test(
    'Print uses selected bond, verified total and no implicit retry',
    () async {
      final devices = MerchantDevices();
      int sends = 0;
      channel.setMockMethodCallHandler(MerchantDevices.channel, (call) async {
        if (call.method == 'paired') return {'bond': 'Shop'};
        expect(call.method, 'print');
        expect(call.arguments['id'], 'bond');
        expect(
          String.fromCharCodes(call.arguments['data'] as Uint8List),
          contains('Tea x1 INR 1.05'),
        );
        sends++;
        throw PlatformException(code: 'partial');
      });
      final row = <String, dynamic>{
        'store_id': 's',
        'number': 'F1',
        'refunded_minor': 0,
        'payment_status': 'cash_recorded',
        'total_minor': 105,
        'snapshot': {
          'lines': [
            {'quantity': '1', 'name': 'Tea', 'total_minor': 105},
          ],
        },
      };
      expect(await devices.paired(), {'bond': 'Shop'});
      for (final change in [
        {'store_id': 'x'},
        {'refunded_minor': 1},
        {'payment_status': 'pending'},
        {'total_minor': 106},
      ]) {
        await expectLater(
          devices.copy('s', {...row, ...change}, 'bond', PaperWidth.mm58),
          throwsFormatException,
        );
      }
      expect(sends, 0);
      await expectLater(
        devices.copy('s', row, 'bond', PaperWidth.mm80),
        throwsA(isA<PlatformException>()),
      );
      expect(sends, 1);
    },
  );
}
