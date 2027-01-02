# Dependency decisions

The [comparison](component-matrix.csv) records engineering judgments from 1 (weak or uncertain) to 5 (strong). Multiply license and fit by 25 each, security by 20, maintainability by 15, portability by 10 and cost by 5. Divide the sum by 100. Scores help prioritize investigation. Any unknown distribution right or unresolved critical issue blocks distribution regardless of score. Existing investment favors stacks that can reuse current contracts and tests.

See the [server](../compliance/python-dependencies.csv), [browser](../compliance/web-dependencies.csv) and [mobile](../compliance/mobile-dependencies.csv) inventories for installed version evidence. Keep the lockfiles and notices together. Review driver and codec binaries, system fonts, mobile plugins and SDK terms separately before shipping. Treat the 105 repository rows, 21 grouped model rows and 15 dataset rows as research candidates. The [46 individual analysis tools](../research/analysis-candidates.csv) inherit source IDs from the four groups. No license from the input report grants permission here.

## Local baseline

One API owns sessions, authorization, tax arithmetic, journal posting and validation. Alembic owns schema changes. SQL queues avoid another service for OCR and local previews. Private files stay outside the web root. Cairo renders PDFs and Segno creates receipt QR codes. Search uses the existing database. The API image installs four Debian Tesseract language packs. No external training dataset enters the build. Server cost depends on volume and hosting. The synthetic checkout path incurs no message or payment provider fees.

Reproduce the decisions with the [developer checks](../../README.md), including PostgreSQL role isolation, invoice retries, OCR, receipt downloads and Flutter queue tests. Review fresh advisory output and update the inventory whenever a pin changes. Prioritize Playwright and axe for observable local UI, then Lighthouse for local performance. Reserve mobile analyzers for authorized in-house builds.

## App dependency review

After resolving the two applications using Flutter 3.50.2, run `.venv/bin/python scripts/mobile_inventory.py` to produce the [lockfile review](../compliance/mobile-lock-review.csv). It joins the app lockfiles, package configuration and earlier license records. The archive digest is from the lockfile. The license digest is measured from the installed file. A digest match means the file matches the prior inventory.

The two application locks contain 77 distinct versions. Seventy-three license digests match the previous notice inventory. The shared mobile core is project code. The SDK packages flutter_localizations, flutter_test and flutter_web_plugins lacked a package-level license in their installed directories. Their entry points name the Flutter authors and BSD terms. The inventory checks those headers and the Flutter 3.50.2 root LICENSE against the existing Flutter notice digest. This establishes the SDK source notice. Binary engine and native plugin distribution rights still require review. See [mobile package notices](../../THIRD_PARTY_MOBILE_LICENSES.md).

A maintenance-only Gitleaks 8.28.0 binary was checked against the upstream release checksum and used outside the app dependency tree. See the [MIT license at the pin](https://github.com/gitleaks/gitleaks/blob/v8.28.0/LICENSE) and [review results](../security/remediation.md).

## Versioned component decisions

Use PyOTP 2.12.5 under MIT for time-based codes and cryptography 51.0.1 under Apache-2.0 or BSD-3-Clause for Fernet authenticated encryption. The [installed notices](../../THIRD_PARTY_LICENSES.md) preserve the license choices. A randomly generated key remains outside the database. Password recovery uses a separately generated high-entropy secret with a stored digest. Authenticator codes remain susceptible to phishing. A future identity provider needs a separate review.

The installed wheels for two audit tools omitted standalone notices. The [packageurl-python notice](../compliance/notices/packageurl-python-0.17.6.txt) records the tagged upstream source and Git blob. The [pip-requirements-parser notice](../compliance/notices/pip-requirements-parser-32.0.1.txt) includes MIT and Apache texts from the hash-verified PyPI source archive. Run `.venv/bin/python scripts/license_inventory.py` in the locked environment. The release preflight detects missing pins, version drift and changes to these notice files.

The Hindi, Telugu and Tamil trial packs came from Debian tesseract-lang 4.1.0-2. Their packaged copyright records identify [tessdata_fast](https://github.com/tesseract-ocr/tessdata_fast) under Apache-2.0. Review the exact OS packages, font rights, codecs, bundled OpenSSL, operating system notices and mobile SDK obligations before binary redistribution. The new preflight checks evidence completeness and does not grant rights.

## Core selection gate

One authority issues opaque revocable server sessions. Use the transactional SQL queue for durable events and review work. Cairo renders the invoice and Segno encodes only its QR. Alembic owns migrations. The device protocol sends a scoped sale with frozen quote and stable key to the versioned checkout route. Optional broker, OIDC migration, embedding service, GPU model and message gateways require separate adapter review. A higher comparison score can never clear missing license permission or an unresolved critical security finding. See the [release check](../../scripts/release_readiness.py) and the [independent reviews](../release/reviews.json).

## OpenAPI tooling audit

On 2026-12-31, npm flagged [GHSA-2xrw-5p2q-h55j](https://github.com/advisories/GHSA-2xrw-5p2q-h55j) for js-yaml 4.3.2 and the development dependency that pinned it. Updating @redocly/openapi-core from 1.34.24 to [1.34.25](https://registry.npmjs.org/@redocly/openapi-core/1.34.25) selects [js-yaml 4.3.3](https://registry.npmjs.org/js-yaml/4.3.3) without an override. Both archives matched their SHA-512 lock entries. The packaged js-yaml license and the Redocly source license at the new registry commit match the previous MIT notice digests. The fresh npm audit reported zero known vulnerabilities. Re-run `npm audit --audit-level=high` before distribution.

## Web notice recovery

The [web inventory](../compliance/web-dependencies.csv) includes 114 package lock entries. The project workspace points at apps/web and uses the repository license. The existing installed-file inventory covers 65 entries. For the other 48 archives the review checked each registry download against the SHA-512 integrity in package-lock.json, confirmed the package name and version, and read top-level license, copying and notice files without installing or executing those archives.

Thirty-five packages contained notices. Two more had MIT notices at the exact source commit reported by npm. These were [Redocly](https://github.com/Redocly/redocly-cli/blob/bf632129902389409c4a4d2936300cd8e6c5e3c8/LICENSE.md) and [change-case](https://github.com/blakeembrey/change-case/blob/8aaff31471c918d3eac2b40939c601bee37375dd/LICENSE). Their Git blob IDs were verified. The [index](../compliance/web-notices/index.json) maps each original notice and source digest to the adjacent file named by the digest of its UTF-8 text with normalized line endings, blank edges and trailing whitespace. Identical texts share one file. The release check enforces stored text integrity and each recorded lock archive identity.

One web archive still lacks attribution. Ten sharp-libvips platform archives now have [upstream notices](../compliance/license-policy.md) and still require native redistribution review. They declare LGPL-3.0-or-later and require a full library and codec review, including applicable source availability, relinking and attribution duties. The [build repository license](https://github.com/lovell/sharp-libvips/blob/2f980c03e4bdb18da89c4761bfd9828d6b4dd158/LICENSE) covers build code and cannot establish the terms of the bundled native libraries. The client-only 0.0.1 archive had no standalone notice or pinned upstream commit in the metadata checked. Do not infer a copyright holder. Collecting evidence does not authorize redistribution of a binary or image.

## Single-page document imports

The Linux API image installs Poppler utilities and util-linux from its distribution. The application invokes pdfinfo and pdftoppm as local processes under prlimit. No PDF originals are distributed to clients. Record the exact package versions, security advisories, copyright files, applicable GPL source obligations and transitive libraries for each shipped image. Image redistribution remains subject to that review. See [receipt operations](../ops/private-receipts.md) for parser limits and scanner deployment requirements.

## Repository observations on 2027-01-01

The [upstream register](../research/upstream-observations.csv) preserves the order, IDs and URLs of all 105 original component rows. GitHub returned a HEAD commit for 102 entries. A root license file was retrieved at that commit for 101. The recorded blob IDs identify the Git objects returned by GitHub. The commit date is repository metadata. It does not establish release freshness, maintainer support, signature validity or security status.

For each GitHub URL, resolve HEAD and request LICENSE, LICENSE.md, LICENSE.txt, license.txt or COPYING at the resulting SHA. For a project with a different naming convention, inspect the project tree and record the relevant file. Check the original and resolved repository identity before adopting any dependency. Source rows and reported terms stay unchanged. The [consistency check](../../tests/test_component_observations.py) validates the source mapping and requires license links to use the recorded commit.

- COMPONENTS-011 points to SourceForge and needs separate retrieval. GitHub could not confirm HEAD for COMPONENTS-075 and COMPONENTS-083. Do not substitute similarly named repositories without establishing provenance.
- COMPONENTS-034 resolves to an API catalog entry. The lookup found no conventional root license. It cannot establish the terms of the underlying service.
- COMPONENTS-005, 012, 015, 048 and 078 report a commit date earlier than 2026-01-01. Check supported releases and meaningful fixes separately before selection.
- COMPONENTS-033 has an MIT file alongside [enterprise terms](https://github.com/novuhq/novu/blob/f5611df6010a6410e9a9257476ad517cda3f3d89/LICENSE-ENTERPRISE) and a [separate proprietary notice](https://github.com/novuhq/novu/blob/f5611df6010a6410e9a9257476ad517cda3f3d89/EE-PACKAGES-LICENSE). Review the boundary of each package.
- COMPONENTS-043 provides AGPL terms and a [commercial license route](https://github.com/element-hq/synapse/blob/e223e522f4618ace57bacb400eb99330b2525a0f/LICENSE-COMMERCIAL). COMPONENTS-100 has a root file and [source-available provisions](https://github.com/Dokploy/dokploy/blob/d60ee4e3d7523c780cd84742b1a31714d41101c9/LICENSE_PROPRIETARY.md). Record the files and features selected before making a redistribution decision.

The register lists a single starting file per candidate. A complete review needs all applicable notices, dependency versions, security advisories, signatures, subdirectory exceptions, platform terms and qualified review of the intended distribution. No candidate code was added to OpenBillX through this inventory.
