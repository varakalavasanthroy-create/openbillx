# Security review

The file agent uses parsed HTTPS/local origins, disables redirects and retains source-event identity. The earlier URL-handler medium finding was removed by this change. The [review register](findings.csv) records the source digest and assessment for each service finding. Full production and native scans remain pending.

## Developer build review

Bandit 1.9.4 scanned the services tree and found twelve low and eight medium warnings. Six refer to response labels, booleans or an absent receipt token. Two cover the Poppler subprocesses with restricted programs, timeouts, resource limits and no shell. See [private receipt operations](../ops/private-receipts.md) for patch and isolation controls. Three concern calling Tesseract. Arguments are bounded and selected from a fixed language list. The path is restricted to system directories. Protect the OCR executable, isolate the worker and install only reviewed language data. The remaining low warning flags a string containing a PostgreSQL setting name in migration 0017. It has no credential value.

Six medium B608 findings refer to SQL constructed in migration 0017. The expressions inserted into the policy definitions are constants defined in that file. PostgreSQL reads user, tenant and task values at execution time. The migration does not insert these values into SQL text. The findings remain visible at their scanner severity. This assessment covers only these fixed expressions in the reviewed source.

Two additional medium B608 findings concern the owner and credential checks in migration 0018. The policy definitions use fixed SQL expressions for tenant ID, account ID, token digest and the expiry time. Bound transaction settings supply the values at runtime. No credentials or request strings are interpolated into the migration. The updated main module still has two bearer labels and an absent receipt token on replay.

Run `.venv/bin/python scripts/release_readiness.py --ci` to rescan the services tree and compare the findings with the committed report. A changed file digest invalidates its reviews even if the line numbers stay the same. Review changes before recording new digests. Generate a candidate report with `.venv/bin/bandit -r services -f json -o candidate-scan.json`. Bandit exits with status 1 when findings exist.

On the public history through dc73f07, `gitleaks git --redact=100 --log-opts='--all' .` with Gitleaks 8.28.0 reported two generic key matches. Both occur in test-only password fixtures used to create synthetic accounts in disposable databases. The matches were in tests/test_identity_features.py at 8e89593d and tests/conftest.py at 1df58541. The scanner returned a nonzero status. No suppression was added. This scan covers recognized patterns in Git diffs and cannot establish that no sensitive data or third-party assets exist. Review binary assets and provenance separately.

The Python and npm audits returned no known advisories for the checked dependency sets. Recheck with current databases before distribution. Hosted secret management, incident response, signed device testing, full runtime-role coverage and third-party redistribution remain open.
