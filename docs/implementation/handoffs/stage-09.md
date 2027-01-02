# Stage 09 · Android and iOS

Gate is PARTIAL.

## Implemented or recorded

Two Flutter apps share an authenticated API client, secure token store, merchant catalog/cart and persistent provisional-sale SQLite queue. Consumer app supports wallet listing, token claim and deletion requests. Shared client/outbox tests and signed-out widget tests are included.

Flutter labels distinguish inclusive products. CI builds debug APKs and macOS 26 simulator apps, with bounded retries for transient Android dependency downloads.

## Sign-in on small screens

A 320 by 568 widget test reproduced a six-pixel overflow on both sign-in forms before opening the keyboard. The form now scrolls independently of the authenticated lists. The [regression tests](../../../packages/mobile-core/test/compact_login_test.dart) enter synthetic input in all three fields, confirm that both secrets remain masked and bring the sign-in button into view with the keyboard open.

The [simulator workflow](../../mobile/build.md#check-startup-on-a-fresh-iphone-simulator) now requires startup and relaunch checks on a fresh iPhone before packaging either iOS bundle. At 4e315ab both roles passed [two launches each](../../quality/mobile/simulator-checks.json). The verification applies to the signed-out screen. The local developer checks for REQ-S09-009 do not establish stage acceptance. Physical devices, store identities and release signing remain outstanding.

## Prior runner availability

For REQ-S09-009, GitHub [reported a runner capacity failure](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/52710174911) before either simulator build started. The [build guide](../../mobile/build.md) describes the optional standard Intel runner when Apple silicon capacity is unavailable. The local workflow test verifies that both targets still require an unsigned simulator build. This change does not establish signing, simulator interaction or device coverage. No signing identity or store credentials are supplied.

The shared Flutter package now provides design tokens and initial account labels in four languages. The [wallet window](../../mobile/wallet-sync.md) limits foreground memory, discards stale responses and avoids durable receipt caching. Ten shared and two app tests passed. Native review and physical-device trials are outstanding.

Both clients accept authenticator or backup codes and block API redirects. Switching a merchant workspace isolates the store, catalog and provisional queue. Sign-out checks every business. The consumer client restricts pasted receipt links to the configured web origin. Release builds require operator-supplied Android signing credentials.

## Earlier work

The Flutter client sends quoted prices and uses integer minor units for inclusive and exclusive previews. The merchant selects a store. Offline sales retain user and tenant scope. A lost session clears credentials. The consumer view supports search and deadlines. See the [build guide](../../mobile/build.md).

## Simulator and debug comparison

The [new comparison](../../quality/mobile/comparison.json) covers two builds with the same Flutter application sources. The first used Apple silicon for the iOS simulator. The second used Intel. All Android package entries matched, but the complete APK bytes differed. Both simulator bundles had seven changed files. See [build instructions and interpretation](../../mobile/build.md). Device testing and release signing remain open.

## Deployment changes and retries

The [build guide](../../mobile/build.md) describes dev, staging and prod settings and the required pre-upgrade sync. [Configuration tests](../../../packages/mobile-core/test/build_target_test.dart) cover invalid hosts, mode selection and session isolation. [SQLite tests](../../../packages/mobile-core/test/outbox_test.dart) exercise upgrade rollback, separation, delayed replay, stable request identity and authorization errors. Validate an actual device upgrade separately using synthetic sales.

## Remaining work

The shared scanner, receipt link review and print transport interface have local checks. Camera and printer hardware, domain association, push, complete translations, offline device acceptance and production signing remain. Native build results are separate from physical device acceptance.

## Reproduction and evidence

See the [acceptance report and commands](../../release/acceptance-report.md), [requirements](../../requirements/traceability.csv) and [recovery instructions](../../ops/backup-restore.md). Test evidence covers the specific behaviors named in the tracker.
