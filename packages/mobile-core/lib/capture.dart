import 'package:material_ui/material_ui.dart';
import 'package:mobile_scanner/mobile_scanner.dart';

String? singleCode(Iterable<String?> values) {
  final all = values.whereType<String>().toList();
  if (all.length != 1 ||
      all.single.isEmpty ||
      all.single.length > 512 ||
      RegExp(r'[\x00-\x1f\x7f]').hasMatch(all.single)) {
    return null;
  }
  return all.single;
}

Map<String, dynamic>? exactProduct(
  List<Map<String, dynamic>> catalog,
  String value,
) {
  if (singleCode([value]) == null) return null;
  final matches = catalog.where(
    (p) => p['barcode'] == value || p['sku'] == value,
  );
  return matches.length == 1 ? matches.single : null;
}

class ScanView extends StatefulWidget {
  const ScanView({super.key, required this.receipt});
  final bool receipt;
  @override
  State<ScanView> createState() => _ScanState();
}

class _ScanState extends State<ScanView> {
  bool returned = false;
  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(
      title: Text(widget.receipt ? 'Scan receipt QR' : 'Scan product barcode'),
    ),
    body: SafeArea(
      child: Column(
        children: [
          const Padding(
            padding: EdgeInsets.all(16),
            child: Text('Show one code at a time. Review it before saving.'),
          ),
          Expanded(
            child: MobileScanner(
              errorBuilder: (context, error) => Center(
                child: TextButton(
                  onPressed: () => Navigator.of(context).pop(),
                  child: const Text(
                    'Camera unavailable. Return to manual entry.',
                  ),
                ),
              ),
              onDetect: (capture) {
                if (returned ||
                    !mounted ||
                    ModalRoute.of(context)?.isCurrent != true) {
                  return;
                }
                final value = singleCode(
                  capture.barcodes
                      .where(
                        (b) =>
                            !widget.receipt || b.format == BarcodeFormat.qrCode,
                      )
                      .map((b) => b.rawValue),
                );
                if (value == null) return;
                returned = true;
                Navigator.of(context).pop(value);
              },
            ),
          ),
        ],
      ),
    ),
  );
}
