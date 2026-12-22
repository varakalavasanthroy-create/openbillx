# Dependency decisions

The [comparison](component-matrix.csv) records engineering judgments from 1 (weak or uncertain) to 5 (strong). Multiply license and fit by 25 each, security by 20, maintainability by 15, portability by 10 and cost by 5. Divide the sum by 100. Scores help prioritize investigation. Any unknown distribution right or unresolved critical issue blocks distribution regardless of score. Existing investment favors stacks that can reuse current contracts and tests.

See the [server](../compliance/python-dependencies.csv), [browser](../compliance/web-dependencies.csv) and [mobile](../compliance/mobile-dependencies.csv) inventories for installed version evidence. Keep the lockfiles and notices together. Review driver and codec binaries, system fonts, mobile plugins and SDK terms separately before shipping. Treat the 105 repository rows, 21 grouped model rows and 15 dataset rows as research candidates. The [46 individual analysis tools](../research/analysis-candidates.csv) inherit source IDs from the four groups. No license from the input report grants permission here.

## Local baseline

One API owns sessions, authorization, tax arithmetic, journal posting and validation. Alembic owns schema changes. SQL queues avoid another service for OCR and local previews. Private files stay outside the web root. Cairo renders PDFs and Segno creates receipt QR codes. Search uses the existing database. No research model weights or external datasets enter the build. Server cost depends on volume and hosting. The synthetic checkout path incurs no message or payment provider fees.

Reproduce the decisions with the [developer checks](../../README.md), including PostgreSQL role isolation, invoice retries, OCR, receipt downloads and Flutter queue tests. Review fresh advisory output and update the inventory whenever a pin changes. Prioritize Playwright and axe for observable local UI, then Lighthouse for local performance. Reserve mobile analyzers for authorized in-house builds.
