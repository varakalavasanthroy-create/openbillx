# Contributing

Read AGENTS.md, stage status and traceability before selecting work. Use a focused branch, preserve issued history and add regression cases for changed money, tenant or retry behavior. Run affected checks and record results. Keep fixtures synthetic. Review dependency license files and update notices when adding packages. Contributions are proposed under the project Apache-2.0 license. Review public contract changes before implementation.

## Translations and accessibility

Start with one documented workflow and locale. Preserve localization keys, plural forms, interpolation names, number precision, currency units, dates and spoken labels. Submit your own strings under Apache-2.0 with a sample using invented people and products. State the locale, fonts, operating system, text scale, untranslated fallbacks and reviewer. A fluent reviewer checks meaning and legal terminology. A second reviewer checks clipping, keyboard order, screen reader labels and offline fallback. Never mark a locale ready solely because its keys exist.

## Dependency changes

Open a focused PR for each update family. Review upstream maintenance, signatures where available, security advisories, redistribution terms and platform privacy disclosures. Regenerate lockfiles and dependency notices, inspect generated changes, run audit and compatibility tests, and record rollback steps and changed license obligations. Keep proposed SDKs or models disabled until review. Include the changelog entry, traceability links and a reproducible test in each behavior change. The maintainer checks the [roadmap](docs/implementation/milestones.csv) and [test matrix](docs/requirements/review-matrix.csv).
