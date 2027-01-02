# Mobile receipt and product capture

The merchant and wallet entry points use the same account and deployment boundary with different signed-in screens. The scan button opens mobile_scanner 7.5.1 only on operator action. Each app declares a camera use description. An unavailable camera offers a return to manual input. Images are not copied into the outbox. The Android plugin uses CameraX and bundled Google ML Kit barcode scanning. The Darwin implementation uses native frameworks. Review these platform dependencies separately from the BSD-3-Clause Dart plugin notice.

## Merchant

Select the business and store before tapping Scan product barcode. Show one code. An exact unique SKU or barcode match opens an item confirmation. An ambiguous or missing match requires manual selection. Adding one unit changes the cart only. Cancelling, changing account or changing store discards the result. Confirm stock, tax and final payment independently at checkout.

## Consumer

Scan a receipt QR code or choose Claim receipt link. A supplied URL must use the configured web origin and have exactly the private /r/ token path with no query, credentials or fragment. The app accepts a raw token through its claim form. An incoming full HTTPS link shows a separate Review incoming receipt link action. Save requires explicit confirmation. The pending link stays in memory and is cleared on sign-out. Never paste a real private token into diagnostics.

For a verified Android host, configure OPENBILLX_RECEIPT_HOST as the DNS hostname matching the Flutter WEB_URL build value. The unconfigured manifest uses disabled.invalid. Publish the signed app's certificate association on that host only with owner authorization. For iOS, configure the associated domain in the signed target and serve an approved Apple association file. OS delivery is EXTERNAL_GATE_BLOCKED until the domain and signatures are verified. Test cold launch, background resume, signed-out claim, revoked links, wrong ports, camera refusal and interrupted confirmation on real devices.

## Printer boundary

EscPosService accepts a BluetoothPrinter implementation for an explicitly selected paired device. It prepares an ASCII receipt copy using nominal widths of 32 or 48 columns for 58 or 80 mm paper. It rejects printer control characters and unsupported glyphs. Use PDF for Indic output. A partial write is never retried automatically. A return from the transport cannot prove that paper was printed. No release build includes a live transport. Pairing, platform permission, encoding, printer status and physical output require device review.

## Verification

The isolated checkout initially omitted tests/fixtures/tender-vectors.json. It was restored from the same Git revision before repeating the run. The following local excerpts are in shared package, merchant and consumer order. The app tests cover signed-out launch. The shared tests cover scoped queues, account separation, receipt parsing, scan ambiguity and print simulation.

```text
No issues found! (ran in 48.0s)
00:15 +22: All tests passed!
No issues found! (ran in 42.2s)
00:03 +1: All tests passed!
No issues found! (ran in 41.1s)
00:03 +1: All tests passed!
```

The connected test used a disposable API and synthetic accounts. It ran with `bash tests/connected/run.sh --offline` after the package tests.

```text
00:08 +2: All tests passed!
Web client confirmed one mobile invoice, balanced journals and wallet isolation.
```

The connected check exercises the HTTP and account boundary. A signed-device trial must still exercise camera permission, verified links and a paired printer.
