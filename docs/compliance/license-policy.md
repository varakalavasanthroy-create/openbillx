# Dependency policy

Original code uses Apache-2.0. Preserve upstream copyright and license notices. Read exact version license files and nested exceptions before redistribution. Model weights, datasets and native SDKs require their own review. Distinguish permissive, copyleft, source-available and restricted candidates. Complete LGPL obligations for backend driver binaries. The current source archive references dependencies through lockfiles and includes installed notices. Full binary distribution and candidate audits remain release conditions.

The media path now uses pyvips, pyvips-binary and system Cairo. Review libvips and bundled codec licenses, including LGPL redistribution requirements, before shipping an image or binary. The Python notice inventory collects license text files and excludes bytecode.

## Screening allowlist

For source-only evaluation, consider MIT, BSD-2-Clause, BSD-3-Clause, ISC and Apache-2.0 components when the exact pinned files confirm those terms and the notice and attribution obligations can be met. The allowlist is a triage rule. A dependency with a missing notice, a mixed license, a separately licensed binary, a model, a copyleft obligation or a mobile SDK restriction must be reviewed separately. Never infer an exception from public availability.

Any exception needs the exact version, scope and delivery format, source URL, license and notice hashes, compliance steps, named reviewer, explicit owner approval, date and recheck trigger. Absent approval means excluded from distribution. No exception has been granted by this document. The [dependency decision](../architecture/adr/0004-delivery.md) identifies paid adapters and conditional delivery.

## Web binary provenance

For all ten optional sharp-libvips 1.3.5 packages, the registry distribution integrity matched the lockfile and the registry gitHead was 2f980c03e4bdb18da89c4761bfd9828d6b4dd158. The [upstream third-party notices](https://github.com/lovell/sharp-libvips/blob/2f980c03e4bdb18da89c4761bfd9828d6b4dd158/THIRD-PARTY-NOTICES.md) name the libraries and applicable licenses. The web notice index preserves the Git blob and original and normalized checksums for that file. The packaging scripts have a separate Apache license. Before distributing a binary, identify the included platform libraries, supply the corresponding license texts and source access, and review relinking obligations. This inventory does not approve redistribution.

The [client-only 0.0.1 registry entry](https://registry.npmjs.org/client-only/0.0.1) declares MIT. On 2026-12-30 the [tarball](https://registry.npmjs.org/client-only/-/client-only-0.0.1.tgz) matched the lockfile SHA-512 integrity value. All three files matched the installed copies. The archive contains package.json, error.js and an empty index.js. There is no copyright notice. The registry metadata provides neither a repository nor a source commit. A homepage and an issue tracker cannot establish attribution. The Next.js vendored copy also omits a notice. We replaced the npm package with an independent Apache-2.0 marker in packages/client-boundary. The override applies to styled-jsx too. Keep the upstream archive excluded. Recheck any internal Next.js copies in the final distribution before shipping.
