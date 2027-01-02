# Packages and site publication

## Preview builds

On [Platform packages](https://github.com/varakalavasanthroy-create/openbillx/actions/workflows/release-artifacts.yml), choose the successful run for the reviewed commit. Sign in to GitHub to download the temporary archives. The combined openbillx-platforms artifact includes SHA256SUMS.txt. Unzip it into an empty directory and run `sha256sum -c SHA256SUMS.txt` or `shasum -a 256 -c SHA256SUMS.txt` there. On Windows use `Get-FileHash -Algorithm SHA256 .\openbillx-pos-agent-windows-x64.exe` and compare it with the reviewed digest. The same-site checksum checks integrity. Separately verify the publisher and signing status.

- Windows includes the [local POS sidecar](../../services/pos-agent/README.md). Read windows-status.txt first. Run `openbillx-pos-agent-windows-x64.exe --help` in a disposable account. Do not disable system protections for unsigned builds.
- Android debug builds target ARM64 and the emulator development service on 10.0.2.2. The individual CI jobs retain the `-debug.apk` suffix. The combined archive and GitHub Releases use the canonical names for both modes. Check android-status.txt before using `adb install -r openbillx-merchant-android-arm64.apk` or its consumer counterpart on a disposable emulator. Back up pending sales before changing signing identities.
- On a Mac with an appropriate Xcode simulator, extract a simulator archive into its own folder and run `xcrun simctl install booted Runner.app`. The development API runs on loopback port 8004. See the [mobile runbook](../mobile/build.md). These files cannot be installed on a physical iPhone.
- For iPhone testing, an authorized Apple team must review the exported IPA, submit via Transporter or Xcode to App Store Connect, complete compliance checks, then add the build to a TestFlight group and invite testers. Accept the invitation in TestFlight. No invitation or store listing is active here.

## Repository settings and secrets

1. Review and merge the draft only after acceptance. In Settings → Pages set Source to GitHub Actions. In Actions → Website run the main branch if the merge did not trigger deployment. Pages contains a static guide. Keep private billing origins out of the public site.
2. Restrict who can create version tags or change workflows. In Settings → Secrets and variables → Actions configure only approved signing identities. Provision the PUBLIC_WEB_URL repository variable with the public HTTPS origin without any path or trailing slash for signed apps. Use different credentials for test and distribution. Never enter secrets in a pull request. Dispatch Platform packages from main to inspect packages before tagging.
3. After production and redistribution approval create a protected `v0.1.0` tag on the reviewed merge commit. The tag job checks the downloads before creating a release. Never point an existing version tag at a different commit. The packaging job names both APKs before hashing and appends their exact build modes to the release notes. The unsigned Windows preview retains the fixed filename and has an explicit signing-status file. Verify the assets, release notes and checksums before sharing links.

| Target | Trusted job input |
|---|---|
| Windows | Base64 PFX in WINDOWS_CERT_PFX and its WINDOWS_CERT_PASSWORD. The job checks Authenticode after timestamping. |
| Android | ANDROID_KEYSTORE_BASE64, ANDROID_STORE_PASSWORD, ANDROID_KEY_ALIAS and ANDROID_KEY_PASSWORD. Check that the key and app IDs match the approved Play entries. |
| Apple | Base64 distribution certificate in APPLE_CERT_P12 and APPLE_CERT_PASSWORD. APPLE_PROVISIONING_PROFILE contains a JSON object mapping merchant and consumer to their individual base64 App Store profiles. Both must match the exact bundle ID and certificate. Supply APP_STORE_CONNECT_API_KEY as the base64 P8 and set APP_STORE_CONNECT_KEY_ID and APP_STORE_CONNECT_ISSUER as variables. Install the xcodeproj Ruby gem on any custom runner. The job validates the IPA without publishing to TestFlight. |

Pull request builds have read access only. Only reviewed main or trusted tag runs may access signing material. Incomplete credentials can fail a build. A new release must pass license and binary redistribution review for the exact files, including Windows bootloader terms, Flutter and native libraries. The presence of a signature alone cannot authorize distribution. Archive the logs and notices with the release. Replace or retire credentials after any unexpected use.
