# Mobile build

Use Flutter 3.50.2 and shared packages/mobile-core. Run flutter pub get, flutter analyze and flutter test within each package. Android setup used SDK platform 36 and build tools 36.0.0. Native dependencies and the pinned Flutter toolchain determine additional build requirements.

Use flutter run --dart-define=API_URL=http://10.0.2.2:8004 for an emulator. Remote API URLs require HTTPS. Register through the web before mobile login. The merchant app has catalog/cart and a persistent sale queue. Consumer has wallet list, token claim and deletion requests. Further parity remains in Stage 09. SQLite is protected by the device sandbox. Database encryption and revoked-device tests remain unfinished.

Build debug APKs with flutter build apk --debug --dart-define=API_URL=https://YOUR_AUTHORIZED_API. Current Android assembly attempts hit Java networking trust/proxy issues and disk exhaustion, with logs preserved in docs/quality/mobile. No APK is supplied. Replace the generated template's debug signing in the release configuration before any release AAB. Keep keystores and passwords outside Git.

On macOS use flutter build ios --simulator for the simulator, then configure authorized team, certificates and provisioning for signed archives. This Linux environment has no Mac/Xcode runner or Apple credentials. Camera, printer, verified deep links, native notifications and store metadata remain release work. Official Google deletion requirements were sampled in evidence.csv. Review other current store rules before submission.
