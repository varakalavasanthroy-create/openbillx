# Release gates

The full-product gate is PARTIAL. Conditions include complete requirement disposition, financial and isolation regression, clean builds, audited redistributions, verified recovery, remediated security findings, device/platform evidence and operator privacy workflows. Live integrations and store acceptance need separate results. Remaining work is preserved in docs/release/blockers.md.

## Checking a candidate

Run `make production-check` in a bootstrapped, clean checkout. The command checks sources, contracts, test evidence, dependency notices and the [stage tracker](../requirements/traceability.csv). It exits unsuccessfully when evidence is missing. Development checks use the reporting mode so a draft can be tested. Generate the list of outstanding requirement IDs with `python3 scripts/release_readiness.py --report --json`.

Each stage needs a separate review in [reviews.json](../release/reviews.json). After an authorized review, store a non-sensitive decision record under docs/release/evidence and record its repository path, SHA-256, reviewer and approved status. Include the exact application revision, scope, date and limits in the record. Never commit keys, customer records or private provider correspondence. Missing, altered or out-of-tree records fail the check. The script cannot authenticate a reviewer or validate the substance of an approval. Independent review remains necessary.

A tested requirement needs a matching successful automated case. An inapplicable item requires a documented reason. Open work remains visible even after a review file is supplied. Audits are snapshots. Rerun them on the exact candidate. Recheck the [operator requirements](../release/blockers.md), device builds, regulatory evidence, release authority and rollback plan before any deployment.
