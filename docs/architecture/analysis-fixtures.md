# Selecting analysis tools for OpenBillX

Rank within each task by fitness to the question, precision on a known example, data exposure and setup cost, in that order. Use a clean local fixture first. Keep the resulting reports off third-party services. Only the selected checks below were exercised. A score or a readable listing cannot establish how someone else built a product.

| Task | Preference | What to check and where to stop |
|---|---|---|
| Browser interactions | 1. Playwright | Reproduce a public journey on permitted pages or a synthetic account on the local application. Verify keyboard operation, role and visible state. No login automation against unrelated accounts. |
| Accessibility | 1. axe-core inside Playwright | Check named elements and known rules. Add manual screen-reader and keyboard review. A clean report cannot prove accessibility. |
| Page performance | 1. Lighthouse, 2. Playwright timings | Lighthouse is a candidate for repeatable local lab traces. No Lighthouse result is claimed. Use the existing application drill for server workload measurements. |
| Authorized repository | 1. Tree-sitter, 2. Repomix | Prefer deterministic syntax queries over bundled text. A parser can return partial trees on errors. If a local text bundle is needed, allowlist non-sensitive files and inspect omissions. No repository bundles were created. |
| Own Android test package | 1. JADX for a narrow code check, 2. MobSF for a broader mobile review | Start with a class generated from known source. Check bundle identity separately. A MobSF sandbox would need separate maintenance and isolation. Neither tool establishes behavior on physical phones. |

## Reproduce the selected checks

Run from the repository root after the normal JavaScript bootstrap. Use an isolated Python tool directory and the CLI from the [JADX 1.5.7 release](https://github.com/skylot/jadx/releases/tag/v1.5.7). The distribution ZIP had SHA-256 `1755e4242ade71a077438723689f404079592ec7764a3a0572f98fef94ebcbf3`. Use a JDK with javac or set ECJ_JAR to the absolute path of [Eclipse Compiler for Java 3.40.0](https://repo.maven.apache.org/maven2/org/eclipse/jdt/ecj/3.40.0/). The recorded run uses the pinned compiler on OpenJDK 21. Keep the CLI and Python packages outside the application and release archives.

```sh
CHROMIUM_PATH=/usr/bin/chromium node experiments/analysis-fixtures/browser.mjs
tool_dir="$(mktemp -d)"
.venv/bin/python -m pip install --target "$tool_dir" --only-binary=:all: --no-deps tree-sitter==0.25.2 tree-sitter-python==0.25.0
PYTHONPATH="$tool_dir" .venv/bin/python experiments/analysis-fixtures/source.py
bash experiments/analysis-fixtures/bytecode.sh
```

The [offline browser](../quality/analysis-browser.json) detected a button missing its label. The named version passed that rule and responded to Tab and Enter. The [parser](../quality/analysis-source.json) recovered one real function, ignored a decoy in a comment and reported malformed syntax. The [bytecode check](../quality/analysis-bytecode.json) verified a known method and literal, with no source comment in the result. It accepts no input app. The [mobile package inspection](../quality/mobile/build-artifacts.json) covers archive integrity and identity only. No protected app or customer data was inspected.
