# Mobile developer builds

Use Flutter 3.50.2 and Dart 3.14.2. From packages/mobile-core run `flutter pub get`, `flutter analyze` and `flutter test`. In apps/mobile-merchant and apps/mobile-consumer run `flutter pub get --enforce-lockfile`, `flutter analyze` and `flutter test`. The shared package has its own development resolution. Both application lockfiles are tracked. The [license review](../compliance/mobile-lock-review.csv) covers those app locks.

Create a synthetic account in the web workspace before login. A merchant can select a store, load its product list, review line prices, and queue a provisional sale. A consumer can search the wallet, claim a token and request deletion. The SQLite queue is protected by the device sandbox. Device encryption, revocation while offline and parity with all web functions remain open.

## Android

Use an Android SDK compatible with the pinned Flutter and Gradle versions. From either app run `flutter build apk --debug --target-platform android-arm64`. The APK is at build/app/outputs/flutter-apk/app-debug.apk. The test archive contains app-debug.apk. The default API URL is http://10.0.2.2:8004, the Android emulator alias for the host loopback service. Test with a matching ARM64 target and an available development API.

## iOS

On macOS with Xcode, run `flutter build ios --simulator --debug --no-codesign` in either app. The output is build/ios/iphonesimulator/Runner.app. CI wraps the app in simulator-app.tar.gz before archiving. This is a simulator build. For login against an API on the Mac, rebuild using `--dart-define=API_URL=http://127.0.0.1:8004` or configure the approved HTTPS endpoint. The CI app inherits the Android emulator URL by default.

## Release boundary

See the [verification report](../release/acceptance-report.md) for native outcomes. For a separate authorized remote API, use `flutter run --dart-define=API_URL=https://YOUR_AUTHORIZED_API`. Keep signing keys out of the repository. Replace the template's Android debug signing before release and configure Apple provisioning separately. The app manifests use version 1.0.0+1 for development. The API and web package version is 0.1.0. Agree on a release version and verify the upgrade route before distribution. Check camera, printers, links, push, locale coverage, secure storage, physical airplane-mode recovery, account deletion and current store rules on signed builds.
