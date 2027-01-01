# Mobile developer builds

Use Flutter 3.50.2 and Dart 3.14.2. From packages/mobile-core run `flutter pub get`, `flutter analyze` and `flutter test`. In apps/mobile-merchant and apps/mobile-consumer run `flutter pub get --enforce-lockfile`, `flutter analyze` and `flutter test`. The shared package has its own development resolution. Both application lockfiles are tracked. The [license review](../compliance/mobile-lock-review.csv) covers those app locks.

Create a synthetic account in the web workspace before login. A merchant can select a store, load its product list, review line prices, and queue a provisional sale. A consumer can search the wallet, claim a token and request deletion. The SQLite queue is protected by the device sandbox. Device encryption, revocation while offline and parity with all web functions remain open.

## Android

Use an Android SDK compatible with the pinned Flutter and Gradle versions. From either app run `flutter build apk --debug --target-platform android-arm64`. The APK is at build/app/outputs/flutter-apk/app-debug.apk. The test archive contains app-debug.apk. The Android debug default API URL is http://10.0.2.2:8004, the Android emulator alias for the host loopback service. Test with a matching ARM64 target and an available development API.

## iOS

On macOS with Xcode, run `flutter build ios --simulator --debug --no-codesign` in either app. The output is build/ios/iphonesimulator/Runner.app. CI wraps the app in simulator-app.tar.gz before archiving. This is a simulator build. For login against an API on the Mac, rebuild using `--dart-define=API_URL=http://127.0.0.1:8004` or configure the approved HTTPS endpoint. The default iOS development API runs on the Mac loopback address.

## Release boundary

See the [verification report](../release/acceptance-report.md) for native outcomes. For a separate authorized remote API, use `flutter run --dart-define=API_URL=https://YOUR_AUTHORIZED_API`. Keep signing keys out of the repository. Configure Android distribution signing and Apple provisioning separately. The app manifests use version 1.0.0+1 for development. The API and web package version is 0.1.0. Agree on a release version and verify the upgrade route before distribution. Check camera, printers, links, push, locale coverage, secure storage, physical airplane-mode recovery, account deletion and current store rules on signed builds.

## Select the deployment at build time

Both apps use the same [Flutter configuration](../../packages/mobile-core/lib/build_target.dart). The build mode and values below apply on Android and iOS. These Dart settings do not create separate native app identifiers. Use a dedicated test device or emulator for each target. Only put public configuration in Dart defines.

| APP_ENV | Build modes | API_URL and WEB_URL |
|---|---|---|
| dev | debug | Optional. Defaults use the emulator or loopback. Only local development hosts may use HTTP. |
| staging | debug, profile, release | Set both to the approved HTTPS origins. Use synthetic accounts. |
| prod | release | Set both to the reviewed production HTTPS origins. Signing and store approval are separate. |

An omitted APP_ENV selects dev in debug mode. Other modes require a value. Supply a DNS host and optional port without credentials, path, query or fragment. Invalid settings block sign-in before opening the session store. An example for a disposable staging build follows. Replace both reserved domains with approved endpoints before use.

```sh
flutter run --debug --dart-define=APP_ENV=staging \
  --dart-define=API_URL=https://api.example.test \
  --dart-define=WEB_URL=https://receipts.example.test
```

Before upgrading an existing merchant installation, sync all pending sales in the previous app against its original server. Verify accepted invoices and resolve conflicts before replacing that build. A nonempty version 1 queue has no trusted server identity. Migration refuses to change the table in that case. Preserve the installation and its data for the operator to recover using the original build. Do not clear application data or recreate the sales manually.

The new version requires a fresh login after the upgrade. Sessions and queues are scoped by role, environment and both origins. Within a deployment, the merchant queue also separates users and businesses. A timeout, transport failure, 408, 429 or server error delays retries from two seconds up to five minutes. Reconnect and use Sync now after the delay. The invoice request retains its original identity across process restarts. Session expiry and permission failures stop the batch. Queued data remains in the local sandbox. Device encryption, background delivery, physical device tests and server identity changes still need operator review.

## Configuration and release safety

Android debug uses the emulator host alias. The iOS simulator defaults to http://127.0.0.1:8004. Set `--dart-define=API_URL=https://api.example.test` and `--dart-define=WEB_URL=https://receipts.example.test` to match the authorized deployment. Release transport requires HTTPS. The app rejects API redirects. A pasted receipt URL must have the exact web origin and a single private token under /r/. Pasting a raw token is also supported. OS-level association remains a separate test.

Set ANDROID_KEYSTORE_PATH, ANDROID_STORE_PASSWORD, ANDROID_KEY_ALIAS and ANDROID_KEY_PASSWORD only in a protected signing environment. Use separate distribution identities for each app. The release task fails when these settings are missing. The debug builds use the normal development signing path. Never upload a debug build or share signing credentials in a ticket. Verify the resulting certificate, application ID and store ownership independently before submission.

## Local simulator setup

Use the pinned Flutter version and run `flutter doctor -v`. Start the disposable API and seed synthetic data first. In each app directory run `flutter pub get --enforce-lockfile`.

On Linux or macOS install Android Studio, the required Android SDK, platform tools and an emulator image. Create an AVD through Device Manager, enable hardware virtualization and run `flutter emulators`. Launch it with `flutter emulators --launch <emulator-id>`. Check `flutter devices` and run `flutter run -d <device-id> --dart-define=API_URL=http://10.0.2.2:8004` for local debugging.

On macOS install Xcode and an iOS simulator runtime, select the installed Xcode developer directory and run `xcrun simctl list devices available`. Boot a stopped simulator with `xcrun simctl boot <UDID>`, then `open -a Simulator`. Run `flutter devices` and `flutter run -d <UDID> --dart-define=API_URL=http://127.0.0.1:8004`. These loopback settings are for debug sessions only.

The build workflow uses the standard macOS 26 Apple silicon runner by default. If GitHub reports that a hosted arm64 runner could not acquire a job, open **Actions → Build test artifacts → Run workflow** on the intended branch and select **Use the standard Intel macOS 26 runner**. The equivalent CLI command is `gh workflow run build-artifacts.yml --ref BRANCH -f intel_simulator=true`. Check the selected commit before dispatch. A new run supersedes the previous build on that branch.

The fallback uses the [standard macOS 26 Intel image](https://github.com/actions/runner-images/blob/main/images/macos/macos-26-Readme.md). The selector only changes the simulator runner. Both apps still require the unsigned simulator build and artifact upload. Record which architecture ran. A simulator build cannot establish physical device behavior, a signed archive or App Store eligibility.

Set the repository variable `ENABLE_MACOS_BUILDS` to `false` when runners are unavailable. Treat any skipped build as missing evidence. Neither workflow uses store credentials.

## Compare two verified developer builds

The Flutter application and mobile-core sources were unchanged between [35d4cda](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/52703874535) and [63b5d20](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/52758672470). Both jobs used Flutter 3.50.2. The simulator jobs ran on Apple silicon and Intel respectively. Both sets of bundle properties reported Xcode build 17F113, iPhone simulator SDK 26.5 and a minimum OS version of 15.0.

The [file comparison](../quality/mobile/comparison.json) found 155 identical regular entries in the consumer APK and 156 in the merchant APK. The full APK bytes differed. In both iOS bundles, 55 files matched and seven changed, including the kernel snapshot, compiled assets and application framework. These jobs do not isolate the cause of any difference. A file-level match does not establish a reproducible signed package.

To reproduce, place each run's four original ZIPs in its own directory using the filenames in the corresponding build-artifacts.json manifest. Obtain that trusted manifest from [the earlier record](https://github.com/varakalavasanthroy-create/openbillx/blob/9971d08/docs/quality/mobile/build-artifacts.json) or the [latest record](../quality/mobile/build-artifacts.json). Check the listed run, artifact ID and SHA-256 against GitHub before using them. The workflow keeps uploads for seven days.

Run `python3 scripts/compare_mobile_builds.py FIRST_DIRECTORY SECOND_DIRECTORY` with Python 3.12. It checks both archive and payload digests, then compares file names and regular file contents in memory. Timestamps, archive ordering, signatures outside APK entries, permissions and symbolic links are outside the file comparison. Retain the full payload hashes separately. No AAB, signed release APK, iOS device archive or store submission is evidenced by these developer builds.

## Repeat on Intel simulator runners

The [c7a962c build](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/52765000408) used the Intel simulator option again. This workflow superseded the initial queued build for that commit. Git showed no differences in either Flutter app or the mobile core between 63b5d20 and c7a962c. The [artifact record](../quality/mobile/checkout-artifacts.json) covers all four new archives. The [comparison](../quality/mobile/checkout-comparison.json) checks regular files inside the APK and simulator bundle separately from the complete payload. No entries were added or removed.

| Archive | Matching files | Changed files | Identical payload |
|---|---:|---:|---|
| consumer-android-debug | 155 | 0 | false |
| consumer-ios-simulator | 60 | 2 | false |
| merchant-android-debug | 156 | 0 | false |
| merchant-ios-simulator | 60 | 2 | false |

The Android builds are debug packages and the iOS builds target simulators. Independent signing, device tests and reproducibility of distributable binaries remain open.

## Check startup on a fresh iPhone simulator

After building the unsigned app, run the corresponding command from its app directory on macOS with Xcode, an installed iOS simulator runtime and Python 3.9 or later.

```sh
# In apps/mobile-merchant
python3 ../../scripts/smoke_ios.py mobile-merchant build/ios/iphonesimulator/Runner.app
# In apps/mobile-consumer
python3 ../../scripts/smoke_ios.py mobile-consumer build/ios/iphonesimulator/Runner.app
```

The [runner](../../scripts/smoke_ios.py) checks the bundle ID and platform. It selects a locally available iPhone configuration, creates a separate simulator, installs the app and launches it twice. The [local Vision check](../../scripts/check_login.swift) looks for the expected role, email and password labels on each launch. Terminating the process must succeed both times. The runner deletes its temporary screenshots and its own simulator. It does not use an existing device, enter credentials, upload screenshots or sign a build. A missing runtime, failed launch or unreadable screen blocks the simulator artifact. Inspect the job log for both launch results.

At the repository root, run `cd packages/mobile-core && flutter test test/compact_login_test.dart` for a separate widget test. A 320 by 568 logical pixel viewport with a simulated 255 pixel keyboard verifies that the email field, masked password, masked one-time code and sign-in control remain reachable. The [connected test](../../tests/connected/verify.py) covers synthetic authenticated work against a disposable API. These checks leave physical keyboards, assistive technology, real Keychain behavior, signing, TestFlight and store review open.

A [cold Intel simulator installation](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/52820360736/job/163504446560) exceeded 90 seconds after the merchant build succeeded. That attempt supplied no launch evidence. The runner now logs each operation, allows up to eight minutes for boot and six for installation, and removes each old screenshot before checking a new launch. The workflow also limits the whole simulator check. An unreadable or missing sign-in screen still fails the job.

The [next merchant attempt](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/52822784465/job/163513923611) installed the app, then timed out waiting for the launch command before any screen could be checked. The updated runner starts the app without an output pipe, observes fresh frames during startup and requires the launch process to exit successfully. It rejects a nonzero result even if an earlier screenshot looked correct. Only the names of missing expected labels are logged. Screenshots, credentials and recognized screen content stay out of the logs.

On the [consumer job](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/52822784465/job/163513923185) a second-launch screenshot timed out. A timed-out capture is now discarded. The runner can retry within the observation period and still needs a new frame with all three expected labels.

## Simulator evidence at 4e315ab

The [macOS run](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/52826551644) used a fresh iPhone simulator for each role. The [simulator checks](../quality/mobile/simulator-checks.json) identify the SDK runtime and the two job logs. Each role displayed its title and both credential labels on first launch and relaunch. The [four archives](../quality/mobile/simulator-artifacts.json) matched the digests and sizes listed by GitHub. The payloads contained the expected Flutter libraries for ARM64 Android or the expected simulator bundle identifier for iOS. These results apply to developer builds only.

The [host checks](../quality/simulator-runner-tests.xml) include simulator selection, rejection of incompatible platforms and roles, cleanup after failed startup and the workflow order. Linux runs passed 12 shared Flutter tests, one widget test per app and the connected web and Flutter scenario. No authorized signing identity, Apple team, provisioning profile or TestFlight approval was supplied. No device archive or upload was attempted.

## Inspect a release APK pair offline

On Linux or macOS, install the reviewed Android SDK command-line tools and a stable Build Tools version. Use the project's locked Python environment. Run [the verifier](../../scripts/verify_android_release.py) against copies of the merchant and consumer APKs. Keep the originals immutable.

```sh
python scripts/verify_android_release.py --sdk "$ANDROID_HOME" --build-tools "$BUILD_TOOLS" \
  --merchant "$MERCHANT_APK" --consumer "$CONSUMER_APK" --policy "$APPROVED_POLICY"
```

Prepare the policy independently before checking a candidate. Use a JSON object with a numeric `minimum_target_sdk` and two objects named `merchant` and `consumer`. Each must contain the approved integer `version_code`, the lowercase 64-digit hex `certificate_sha256` without separators and an exact `permissions` array of Android permission names, including merged library declarations. Select the correct certificate for the distribution channel. An upload key can differ from a Play app signing key. Never derive the expected identity or permission list from the candidate being reviewed.

Check the [current Google Play target requirement](https://developer.android.com/google/play/requirements/target-sdk) for the intended app, distribution and date. Record the source and reviewer with the policy. The verifier's minimum of API 28 reflects Android's cleartext default only. It cannot establish the current Play target.

The verifier uses [apksigner](https://developer.android.com/tools/apksigner) for signature verification and [apkanalyzer](https://developer.android.com/tools/apkanalyzer) for the packaged manifest. It compares both identities, version codes and permissions, rejects debugging, test packages, backup, cleartext and unreviewed custom network configuration, and reports package hashes. Archive its JSON output together with the approved policy and build records. A debug APK, split APK or AAB cannot satisfy this check. Verify Play delivery, device permissions, supported ABIs, store policy and upgrades separately.

Run `pytest -q tests/test_android_release.py` for negative tests and a no-code test package with a one-hour synthetic certificate. The SDK exercise needs Android platform 35, Build Tools 35.0.0 and the command-line tools. An unavailable local SDK skips that exercise. The fixture has no OpenBillX app ID, production key or customer data.
