# Architecture decision 0004

## Delivery and dependency review

Use a single host with a private database and separate application, migration and worker identities. Keep a read-only worker view of documents. PostgreSQL row policies and transaction locks cover shared writes. SQLite supports isolated developer tests and local device queues. A managed cluster introduces additional secrets and replication failure modes without a measured capacity requirement. Revisit when a representative trial exceeds the checkout budget. The [comparison](../component-matrix.csv) records alternatives. The [deployment procedure](../../ops/deploy.md) covers upgrades and rollback.

## Capacity and cost assumptions

A starting estimate for a small staging host is four CPU cores, 8 GiB of RAM and a 40 GiB working volume, with separate capacity for backups and builds. These are planning figures for a test installation. No supported production minimum has been established. The constrained OCR worker has a 512 MiB limit and one CPU. Budget retained upload space using the actual distribution of file sizes. At an assumed 250 files per day averaging 500 KiB, 30 days need about 3.6 GiB before replication, indexes and backup copies.

The self-hosted core requires no paid service calls. For an illustrative monthly budget, a hypothetical ₹2,000 host, ₹400 encrypted backup allocation and ₹100 domain allocation total ₹2,500 before tax, support, network overages and monitoring. These figures are assumptions and carry no provider quotation. Estimate extra charges as message volume times approved per-message tariff plus payment volume times the contractual rate plus onboarding, device, developer account, dispute, per-settlement and applicable taxes. Obtain current terms before selection. No subscriptions are enabled.

## Component decisions

| Boundary | Requirement | Reuse or original work | Delivery condition |
|---|---|---|---|
| Application and database | REQ-S04-002 | Reuse FastAPI, SQLAlchemy, Alembic and PostgreSQL. Original scope and policy rules | Python lock, driver notices and pinned base image |
| Billing | REQ-S05-003 | Original tax, journal and idempotency logic | Monetary regression and professional review |
| Receipts | REQ-S08-009 | Segno and Cairo render original snapshots | Font and native library review |
| Clients | REQ-S03-003 | Next.js, React and Flutter with original screens | Web and mobile lockfiles, native SDK privacy review |
| Recognition | REQ-S10-002 | Tesseract, pyvips and original field checks | Validate language files and codecs, keep review mandatory |
| POS | REQ-S12-005 | Original CSV and JSON adapter | Approved exports and test fixtures |
| Messaging | REQ-S07-004 | Optional paid provider adapter | Opt-in, current templates and commercial approval |
| Settlement | REQ-S11-002 | Manual ledger plus optional paid gateway | Official credentials, sandbox, settlement and independent review |
| Passes and banking | REQ-S12-009 and REQ-S12-010 | Optional issuer and regulated partner | Signing, approved role and documented revocation |

Use exact lockfile resolutions and the pinned image digests. Review updates per [contribution guidance](../../../CONTRIBUTING.md). The [license policy](../../compliance/license-policy.md) governs additions. The [release gates](../../quality/release-gates.md) check inventories and audit evidence. A maintenance PR must include dependency changes, regenerated notices and SBOM, isolated install tests, failure recovery, and an explicit rollback candidate.
