# Governance

The repository owner appoints maintainers and controls repository permissions, licensing decisions and release authorization. A component maintainer reviews correctness, backwards compatibility, tests, dependencies and migration impact. A reviewer independent of the author evaluates financial, privacy and security changes. The operator rehearses restore, verifies monitoring and records rollback authority. Store submissions require the authorized publisher. Report security concerns through the [private process](SECURITY.md).

## Versions and releases

Use semantic versioning. A breaking public contract requires a major increment after 1.0, additive functionality a minor increment and a compatible fix a patch. During 0.x, signal breaking changes in a new minor and provide migration notes. Identify candidates with a prerelease suffix. Use one reviewed version across the web and API contract and identify native build numbers separately.

Check the [milestones](docs/implementation/milestones.csv), [contribution guide](CONTRIBUTING.md), test evidence, licenses, supported platforms, changelog and deployment or rollback notes before approval. Run the production gate and verify artifacts against the approved commit. A blocked gate leaves the build in preview. Follow the [publication checklist](docs/release/publication-checklist.md) after approval. Record artifact hashes and support dates. A rollback retains every issued invoice and reconciles writes separately.
