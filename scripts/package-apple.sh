#!/usr/bin/env bash
set -euo pipefail
umask 077
if [[ -z "$APPLE_CERT_P12$APPLE_PROVISIONING_PROFILE$APP_STORE_CONNECT_API_KEY" ]]; then
  echo "Simulator only. Apple signing is not configured." >> "$GITHUB_STEP_SUMMARY"
  exit 0
fi
: "${APPLE_CERT_P12:?}" "${APPLE_PROVISIONING_PROFILE:?}" "${APP_STORE_CONNECT_API_KEY:?}"
: "${APP_STORE_CONNECT_KEY_ID:?}" "${APP_STORE_CONNECT_ISSUER:?}" "${PUBLIC_WEB_URL:?}"
[[ "$PUBLIC_WEB_URL" =~ ^https://[a-z0-9.-]+\.[a-z]+$ && "$APP_STORE_CONNECT_KEY_ID" =~ ^[A-Z0-9]+$ ]]
role=$(basename "$PWD")
export ROLE=${role#mobile-}
work=$(mktemp -d "$RUNNER_TEMP/signing.XXXXXXXX")
keychain="$work/build.keychain-db"
password=$(openssl rand -hex 32)
profile=
cleanup() {
  security delete-keychain "$keychain" || true
  if [[ -n "$profile" ]]; then rm -f "$profile"; fi
  rm -rf "$work"
}
trap cleanup EXIT
printf '%s' "$APPLE_CERT_P12" | base64 -D > "$work/cert.p12"
# Two separate profiles are required for the distinct application IDs.
printf '%s' "$APPLE_PROVISIONING_PROFILE" | jq -er '.[env.ROLE]' | base64 -D > "$work/profile"
security cms -D -i "$work/profile" > "$work/profile.plist"
uuid=$(/usr/libexec/PlistBuddy -c 'Print :UUID' "$work/profile.plist")
export TEAM=$(/usr/libexec/PlistBuddy -c 'Print :TeamIdentifier:0' "$work/profile.plist")
export PROFILE=$(/usr/libexec/PlistBuddy -c 'Print :Name' "$work/profile.plist")
[[ "$uuid" =~ ^[A-Fa-f0-9-]+$ ]]
[[ "$(/usr/libexec/PlistBuddy -c 'Print :Entitlements:application-identifier' "$work/profile.plist")" == "$TEAM.dev.openbillx.$ROLE" ]]
profiles="$HOME/Library/Developer/Xcode/UserData/Provisioning Profiles"
mkdir -p "$profiles"
test ! -e "$profiles/$uuid.mobileprovision"
profile="$profiles/$uuid.mobileprovision"
cp "$work/profile" "$profile"
security create-keychain -p "$password" "$keychain"
security unlock-keychain -p "$password" "$keychain"
security import "$work/cert.p12" -k "$keychain" -P "$APPLE_CERT_PASSWORD" -T /usr/bin/codesign
security set-key-partition-list -S apple-tool:,apple:,codesign: -s -k "$password" "$keychain" >/dev/null
security list-keychains -d user -s "$keychain" login.keychain-db
mkdir "$work/private_keys"
printf '%s' "$APP_STORE_CONNECT_API_KEY" | base64 -D > "$work/private_keys/AuthKey_$APP_STORE_CONNECT_KEY_ID.p8"
unset APPLE_CERT_P12 APPLE_CERT_PASSWORD APPLE_PROVISIONING_PROFILE APP_STORE_CONNECT_API_KEY
ruby -rxcodeproj - <<'RUBY'
project = Xcodeproj::Project.open('ios/Runner.xcodeproj')
target = project.targets.find { |t| t.name == 'Runner' }
release = target.build_configurations.find { |c| c.name == 'Release' }
release.build_settings.update('DEVELOPMENT_TEAM' => ENV.fetch('TEAM'), 'CODE_SIGN_STYLE' => 'Manual',
  'CODE_SIGN_IDENTITY[sdk=iphoneos*]' => 'Apple Distribution',
  'PROVISIONING_PROFILE_SPECIFIER' => ENV.fetch('PROFILE'))
project.save
RUBY
python3 - "$work/options.plist" <<'PY'
import os, plistlib, sys
with open(sys.argv[1], 'wb') as f:
    plistlib.dump(dict(method="app-store-connect", signingStyle="manual", teamID=os.environ["TEAM"],
        provisioningProfiles={"dev.openbillx." + os.environ["ROLE"]: os.environ["PROFILE"]}), f)
PY
flutter build ipa --release "--export-options-plist=$work/options.plist" --dart-define=APP_ENV=prod \
  "--dart-define=API_URL=$PUBLIC_WEB_URL" "--dart-define=WEB_URL=$PUBLIC_WEB_URL" "--build-number=$GITHUB_RUN_NUMBER"
files=(build/ios/ipa/*.ipa)
test "${#files[@]}" = 1
cp "${files[0]}" "dist/openbillx-$ROLE-ios.ipa"
ipa="$PWD/dist/openbillx-$ROLE-ios.ipa"
(cd "$work" && xcrun altool --validate-app -f "$ipa" --type ios --apiKey "$APP_STORE_CONNECT_KEY_ID" --apiIssuer "$APP_STORE_CONNECT_ISSUER")
