# Security review

The file agent uses parsed HTTPS/local origins, disables redirects and retains source-event identity. The earlier URL-handler medium finding was removed by this change. Remaining Bandit findings are low and have contextual reviews in findings.csv. Full production and native scans remain pending.

## Developer build review

Bandit scanned the services tree and found eight low-severity warnings. Five refer to response labels, booleans or an absent receipt token. The other three concern calling Tesseract. Arguments are bounded and selected from a fixed language list. The path is restricted to system directories. Protect the OCR executable, isolate the worker and install only reviewed language data. The SQL expression in the wallet share policy now uses a literal session-setting expression.

On the public history through dc73f07, `gitleaks git --redact=100 --log-opts='--all' .` with Gitleaks 8.28.0 reported two generic key matches. Both occur in test-only password fixtures used to create synthetic accounts in disposable databases. The matches were in tests/test_identity_features.py at 8e89593d and tests/conftest.py at 1df58541. The scanner returned a nonzero status. No suppression was added. This scan covers recognized patterns in Git diffs and cannot establish that no sensitive data or third-party assets exist. Review binary assets and provenance separately.

The Python and npm audits returned no known advisories for the checked dependency sets. Recheck with current databases before distribution. Hosted secret management, incident response, signed device testing, full runtime-role coverage and third-party redistribution remain open.
