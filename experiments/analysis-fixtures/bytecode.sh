#!/usr/bin/env bash
# Only process the class built here, with no user-selected input or target.
set -euo pipefail
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
cd "$work"
export HOME="$work" XDG_CONFIG_HOME="$work/config" XDG_CACHE_HOME="$work/cache"
mkdir -p fixture
cat >fixture/Label.java <<'JAVA'
package fixture;
public final class Label {
    // The comment-only term ignored_marker should never appear in compiled output.
    public static String button() { return "Review receipt"; }
    public static int count(int previous) { return previous + 1; }
}
JAVA
if [[ -n "${ECJ_JAR:-}" ]]; then
    echo "05cc22a24e7982970f63a405fc6c820bc80b806f27f3c5a6236fc475f8f7152b  $ECJ_JAR" | sha256sum -c - > /dev/null
    java -jar "$ECJ_JAR" -11 -g:none -proc:none fixture/Label.java
else
    javac --release 11 -g:none fixture/Label.java
fi
zip -q own-test.jar fixture/Label.class
test "$(jadx --version | tail -n1)" = 1.5.7
jadx -j 1 --no-res --output-dir result own-test.jar > run.log 2>&1
output=result/sources/fixture/Label.java
test -s "$output"
grep -Fq '"Review receipt"' "$output"
grep -Fq 'int count(int ' "$output"
if grep -Fq ignored_marker "$output"; then exit 1; fi
printf '%s\n' '{"jadx":"1.5.7","target":"generated fixture.Label only","button_literal":true,"count_signature":true,"comment_in_output":false}'
