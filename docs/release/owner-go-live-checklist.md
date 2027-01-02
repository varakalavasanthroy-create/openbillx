# Owner launch checklist

1. **Review the commit.** Run `make code-release-check` on the reviewed checkout and resolve each reported engineering issue. For production run `make production-check`. Require independent redistribution, privacy, GST and device approvals for the exact build. Merge PR #4 only after review. Protect main and the `v*` tag namespace.
2. **Set up the website.** In GitHub select **Settings → Pages → Source → GitHub Actions**. After merging, use **Actions → Website → Run workflow → main** if needed. Confirm the [site](https://varakalavasanthroy-create.github.io/openbillx/) loads. It hosts documentation and download links. The [server](../ops/deploy.md) requires separate hosting.
3. **Configure trusted builds.** In **Settings → Secrets and variables → Actions** add the inputs below. Use separate test and distribution identities. Leave whole credential groups unset for previews. Never put production credentials into a PR.

| Target | Repository secrets | Repository variables |
|---|---|---|
| Windows | WINDOWS_CERT_PFX, WINDOWS_CERT_PASSWORD | — |
| Android | ANDROID_KEYSTORE_BASE64, ANDROID_STORE_PASSWORD, ANDROID_KEY_ALIAS, ANDROID_KEY_PASSWORD | PUBLIC_WEB_URL |
| iOS | APPLE_CERT_P12, APPLE_CERT_PASSWORD, APPLE_PROVISIONING_PROFILE, APP_STORE_CONNECT_API_KEY | PUBLIC_WEB_URL, APP_STORE_CONNECT_KEY_ID, APP_STORE_CONNECT_ISSUER |

Use the [profile formats](downloads.md). Run **Actions → Platform packages → Run workflow → main**. In the extracted combined artifact run `sha256sum -c SHA256SUMS.txt`. Inspect windows-status.txt and android-status.txt. An unsigned executable or debug APK is for isolated testing only. Simulator archives cannot be installed on iPhones. Apple validation does not upload to TestFlight.

4. **Check integrations on a private host.** Provision the mode-0600 environment file from [.env.production.example](../../.env.production.example) with independently approved secrets. Validate the host and start the TLS stack from the project root.

```sh
.venv/bin/python scripts/check_production.py /etc/openbillx/production.env
docker compose --env-file /etc/openbillx/production.env -f compose.yaml -f compose.production.yaml -f compose.tls.yaml up --build -d --wait
PYTHONPATH=services/api .venv/bin/pytest -q tests/test_merchant_controls.py tests/test_wallet_passes.py
```

The last command exercises local contracts. The stack has no universal live dispatch switch. For WhatsApp, configure WHATSAPP_ENABLED=true, WHATSAPP_GRAPH_VERSION, WHATSAPP_PHONE_NUMBER_ID, WHATSAPP_UTILITY_TEMPLATE, WHATSAPP_ACCESS_TOKEN and WHATSAPP_APP_SECRET only in an approved sender environment after template, consent and webhook tests. Provider trials remain isolated. Do not forward their secrets into Compose or switch on real payments, IRP, notifications or pass issuance until their production integrations and operator reviews are complete.

5. **Publish once authorized.** From the approved, synchronized main commit only, run `git tag v0.1.0 && git push origin v0.1.0`. Wait for the tag workflow to publish and verify all six [download destinations](../../README.md#website--downloads) against the signed-off assets. Check the checksums again from a clean download. Never move a published tag.
