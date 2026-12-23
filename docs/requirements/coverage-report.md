# Requirements coverage

Compound instructions and individually tested behaviors overlap. These counts do not measure a percentage of the product. See [stage gates](../implementation/status.md) for review decisions and [coverage by source](final-coverage.md) for the evidence trail.

| Stage | Tested behaviors | In progress | Other |
|---|---|---|---|
| [01](../implementation/handoffs/stage-01.md) | 0 | 13 | 0 |
| [02](../implementation/handoffs/stage-02.md) | 1 | 9 | 0 |
| [03](../implementation/handoffs/stage-03.md) | 0 | 9 | 0 |
| [04](../implementation/handoffs/stage-04.md) | 11 | 10 | 0 |
| [05](../implementation/handoffs/stage-05.md) | 11 | 9 | 0 |
| [06](../implementation/handoffs/stage-06.md) | 7 | 8 | 0 |
| [07](../implementation/handoffs/stage-07.md) | 5 | 8 | 0 |
| [08](../implementation/handoffs/stage-08.md) | 7 | 9 | 0 |
| [09](../implementation/handoffs/stage-09.md) | 0 | 10 | 0 |
| [10](../implementation/handoffs/stage-10.md) | 5 | 11 | 0 |
| [11](../implementation/handoffs/stage-11.md) | 6 | 10 | 0 |
| [12](../implementation/handoffs/stage-12.md) | 3 | 12 | 0 |
| [13](../implementation/handoffs/stage-13.md) | 4 | 11 | 0 |
| [14](../implementation/handoffs/stage-14.md) | 1 | 12 | 0 |

Test IDs refer to the [SQLite](../quality/api-tests.xml) and [PostgreSQL](../quality/postgres-tests.xml) reports. The same test may run on both databases.

The [Chromium run](../quality/browser-results.json) recorded 5 expected outcomes, 0 unexpected, 0 flaky and 0 skipped. Browser results apply to the web app only. [Mobile checks](../release/acceptance-report.md) distinguish package tests, native builds and physical device coverage.
