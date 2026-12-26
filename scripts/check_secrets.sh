#!/usr/bin/env bash
# Scan only the current tracked tree. Keep credentials and build caches out of the input.
set -euo pipefail
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
mkdir "$work/source"
git archive HEAD | tar -x -C "$work/source"
archive=gitleaks_8.28.0_linux_x64.tar.gz
curl -fsSL --retry 3 --proto '=https' --proto-redir '=https' \
  "https://github.com/gitleaks/gitleaks/releases/download/v8.28.0/$archive" -o "$work/$archive"
(
  cd "$work"
  echo "a65b5253807a68ac0cafa4414031fd740aeb55f54fb7e55f386acb52e6a840eb  $archive" | sha256sum --check
  tar -xzf "$archive" gitleaks
  ./gitleaks dir --no-banner --redact=100 source
)
