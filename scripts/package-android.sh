#!/usr/bin/env bash
set -euo pipefail
umask 077
role=$(basename "$PWD")
role=${role#mobile-}
mode=debug
suffix=-debug
extra=()
if [[ -n "${ANDROID_KEYSTORE_BASE64:-}" ]]; then
  : "${ANDROID_STORE_PASSWORD:?}" "${ANDROID_KEY_ALIAS:?}" "${ANDROID_KEY_PASSWORD:?}" "${PUBLIC_WEB_URL:?}"
  [[ "$PUBLIC_WEB_URL" =~ ^https://[a-z0-9.-]+\.[a-z]+$ ]]
  export OPENBILLX_RECEIPT_HOST=${PUBLIC_WEB_URL#https://}
  export ANDROID_KEYSTORE_PATH="$RUNNER_TEMP/distribution.jks"
  trap 'rm -f "$ANDROID_KEYSTORE_PATH"' EXIT
  printf '%s' "$ANDROID_KEYSTORE_BASE64" | base64 --decode > "$ANDROID_KEYSTORE_PATH"
  unset ANDROID_KEYSTORE_BASE64
  mode=release
  suffix=
  extra=(--dart-define=APP_ENV=prod "--dart-define=API_URL=$PUBLIC_WEB_URL"
         "--dart-define=WEB_URL=$PUBLIC_WEB_URL" "--build-number=$GITHUB_RUN_NUMBER")
fi
for delay in 0 30 90; do
  sleep "$delay"
  if flutter build apk "--$mode" --target-platform android-arm64 "${extra[@]}" 2>&1 | tee "$RUNNER_TEMP/build.log"; then
    break
  fi
  [[ "$delay" != 90 ]] && grep -Eq 'status code (429|50[0234])|Read timed out|Connection reset' "$RUNNER_TEMP/build.log" || exit 1
done
mkdir dist
file="dist/openbillx-$role-android-arm64$suffix.apk"
cp "build/app/outputs/flutter-apk/app-$mode.apk" "$file"
signer=$(find "$ANDROID_HOME/build-tools" -name apksigner | sort -V | tail -1)
"$signer" verify --verbose "$file"
echo "Android $role · $mode ARM64" >> "$GITHUB_STEP_SUMMARY"
