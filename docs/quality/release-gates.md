# Release gates

The full-product gate is PARTIAL. Conditions include complete requirement disposition, financial and isolation regression, clean builds, audited redistributions, verified recovery, remediated security findings, device/platform evidence and operator privacy workflows. Live integrations and store acceptance need separate results. Remaining work is preserved in docs/release/blockers.md.

## Checking a candidate

Run `make production-check` in a bootstrapped, clean checkout. The command checks sources, contracts, test evidence, dependency notices and the [stage tracker](../requirements/traceability.csv). It exits unsuccessfully when evidence is missing. Development checks use the reporting mode so a draft can be tested. Generate the list of outstanding requirement IDs with `python3 scripts/release_readiness.py --report --json`.

Each stage needs a separate review in [reviews.json](../release/reviews.json). After an authorized review, store a non-sensitive decision record under docs/release/evidence and record its repository path, SHA-256, reviewer and approved status. Include the exact application revision, scope, date and limits in the record. Never commit keys, customer records or private provider correspondence. Missing, altered or out-of-tree records fail the check. The script cannot authenticate a reviewer or validate the substance of an approval. Independent review remains necessary.

A tested requirement needs a matching successful automated case. An inapplicable item requires a documented reason. Open work remains visible even after a review file is supplied. Audits are snapshots. Rerun them on the exact candidate. Recheck the [operator requirements](../release/blockers.md), device builds, regulatory evidence, release authority and rollback plan before any deployment.

## Evidence checks

The gate compares the CycloneDX inventories against every Python pin and every non-link web lockfile dependency, including optional platform packages. Generate the web inventory with `npm sbom --sbom-format cyclonedx --package-lock-only > docs/quality/web-sbom.json`. Run the pinned pip-audit CycloneDX export against requirements.lock for the server. A version mismatch requires a reviewed regeneration. An inventory documents a component and version. It cannot establish the right to redistribute a binary.

The release gate reads both complete JUnit results and requires passing money, concurrency, receipt isolation and immutable history cases. The database-specific checks require restricted-role testing on PostgreSQL and private file restoration on SQLite. Missing, skipped or failed required test cases block release. The restore check verifies a successful comparison for the principal ledgers, private account data, wallet and the reviewed 0014 schema with 38 policies. Update that baseline with a new migration and a fresh recovery drill.

Critical and high findings block publication. Record impact, affected version, reproduction on a controlled fixture, owner, remediation and a reviewed retest before marking an item fixed. The dependency audit fails on outstanding advisories or skipped dependencies. The static report also rejects unknown severities and scanner errors. The [threat model](../security/threat-model.md) assigns residual work. Pending container and native assessments still require review, even if these automated checks pass. Store only synthetic or sanitized evidence and require the security reviewer to confirm the candidate revision and scan dates.

Current checks also bind each captured static finding to a matching file, line, severity and rule in the security review. PostgreSQL recovery evidence must include audit and outbox rows. Additional npm archives are checked against the lockfile and stored notice text. See the [web inventory review](../architecture/dependency-audit.md) for unresolved terms.
