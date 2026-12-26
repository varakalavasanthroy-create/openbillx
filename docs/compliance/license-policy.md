# Dependency policy

Original code uses Apache-2.0. Preserve upstream copyright and license notices. Read exact version license files and nested exceptions before redistribution. Model weights, datasets and native SDKs require their own review. Distinguish permissive, copyleft, source-available and restricted candidates. Complete LGPL obligations for backend driver binaries. The current source archive references dependencies through lockfiles and includes installed notices. Full binary distribution and candidate audits remain release conditions.

The media path now uses pyvips, pyvips-binary and system Cairo. Review libvips and bundled codec licenses, including LGPL redistribution requirements, before shipping an image or binary. The Python notice inventory collects license text files and excludes bytecode.

## Screening allowlist

For source-only evaluation, consider MIT, BSD-2-Clause, BSD-3-Clause, ISC and Apache-2.0 components when the exact pinned files confirm those terms and the notice and attribution obligations can be met. The allowlist is a triage rule. A dependency with a missing notice, a mixed license, a separately licensed binary, a model, a copyleft obligation or a mobile SDK restriction must be reviewed separately. Never infer an exception from public availability.

Any exception needs the exact version, scope and delivery format, source URL, license and notice hashes, compliance steps, named reviewer, explicit owner approval, date and recheck trigger. Absent approval means excluded from distribution. No exception has been granted by this document. The [dependency decision](../architecture/adr/0004-delivery.md) identifies paid adapters and conditional delivery.
