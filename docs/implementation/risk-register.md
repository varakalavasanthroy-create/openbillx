# Risk register and delivery order

The numbered prompts and [backlog](backlog.md) define the full scope. Integration owners must retain a tested local path when a live adapter is unavailable.

| Priority | Exposure | Owner and stage | Control and evidence needed |
|---|---|---|---|
| P0 | Incorrect product or license claims | Research and maintainers, 01–02 | Trace a source observation to each decision. Require exact license and nested notices before distribution. |
| P0 | Stale checkout or duplicate invoice | POS, 03–05 and 09 | Bootstrap cleanly. Enrol two clients, lose a response, replay, reject changed prices and reconcile stock. Keep disconnected sales provisional. |
| P0 | Cross-tenant disclosure, stolen links or promotional misuse | Identity and CRM, 04, 07, 08 and 13 | Revoke access and repeat reads and writes. Test denied consent at send. Verify retention and DPDP scope with counsel. |
| P0 | Wrong statutory particulars, rates or correction | Billing and finance, 05 and 11 | Preserve original snapshots. Gate IRP, tax rules, correction documents and production use on current law and specialist review. |
| P0 | Funds incorrectly credited or paid out | Finance, 06 and 11 | Reconcile journal debits and credits, settlements and returns. Require authorized providers and a real reconciliation drill before activation. |
| P1 | Unreadable receipt or incorrect AI suggestion | Wallet and OCR, 08–10 | Test accessibility, human confirmation, duplicate import, script-specific quality and native reviewer signoff. |
| P1 | Device rejection or native SDK license conflict | Mobile, 09 and 14 | Verify SDK, privacy declarations, deletion routes and permissions on signed builds with current store policy. |
| P1 | Unbounded vendor cost, data transfer or printer failure | Integrations, 07, 11–12 | Require owner opt-in, provider terms, test device, price limits, retries and revocation. Leave dispatch off by default. |
| P0 | Irrecoverable deployment or secret disclosure | Operations, 13–14 | Verify migration, role grants, notices, clean archive and isolated restore of database plus documents before release. |

## Implementation sequence

1. Validate source and dependency references before changing the contract (REQ-S01-012, REQ-S02-004, REQ-S03-001).
2. Preserve append-only data and existing idempotency hashes. Apply additive migrations to a backup copy. Test access, replay, financial boundaries and stock on SQLite and disposable PostgreSQL (stages 04–07 and 11).
3. Exercise the shared contract in the web and Flutter clients and opt-in agent. Gate OCR writes on review and isolate private copies (08–10 and 12).
4. Rebuild and check the source manifest, contract, coverage, audits and restore evidence (13–14). Roll back by stopping writers and restoring a matched database, documents and application revision. Reconcile later entries separately.
