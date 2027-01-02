# Evidence and deployment scope

Use the [complete matrix](review-matrix.csv) to filter by owner, prerequisite, target, test or remaining work. The [source matrix](source-matrix.csv) joins the benchmark, every competitor and all priority stories to a specific requirement and its evidence. The [milestones](../implementation/milestones.csv) describe stage exits. A milestone priority applies to the exit, while individual opportunity priorities come from the research report.

The tracker has 203 rows. Of the 141 original instructions, 95 have local test evidence. Separate checks have evidence for 62 of 62 narrower behaviors. These overlap and do not add up to product coverage. There are 46 open rows. No live integration has been verified.

Follow the [completion plan](completion-plan.md) for dependencies, remaining work, mandatory cases and acceptance gates.

## Platform scopes

Each row retains the original target label. Shared contracts, documents and local cases do not imply signed device coverage.

| Scope | Tested | Implemented without passing evidence | Open or blocked | Live verified |
|---|---:|---:|---:|---:|
| Linux | 1 | 0 | 0 | 0 |
| OCR parser | 1 | 0 | 0 | 0 |
| POS agent | 1 | 0 | 0 | 0 |
| api | 57 | 0 | 0 | 0 |
| release | 2 | 0 | 0 | 0 |
| shared | 95 | 0 | 46 | 0 |

## Stage dependencies by target

This view groups stages touching each target. A single requirement can belong to several targets through its stage. The counts below describe dependencies, not executed platform tests.

| Target | Stages | Open instructions in those stages |
|---|---|---:|
| API | 3, 4, 5, 6, 7, 8, 10, 11, 12, 13, 14 | 31 |
| Android | 3, 4, 5, 8, 9, 10, 12, 13, 14 | 33 |
| Dependencies | 2 | 5 |
| Documentation | 14 | 3 |
| Linux | 3, 13, 14 | 8 |
| POS | 5, 12 | 8 |
| Providers | 7, 11, 12 | 11 |
| Research | 1 | 1 |
| Web | 3, 4, 5, 6, 7, 8, 10, 11, 12, 13, 14 | 31 |
| Worker | 10, 13 | 11 |
| iOS | 3, 4, 5, 8, 9, 10, 12, 13, 14 | 33 |

## Source reconciliation

The [delta register](delta.csv) covers each unresolved instruction, the 15 priority scenarios, the 68 competitor entries and 29 benchmark areas. A local test checks the linked product behavior only. The evidence limit identifies additional verification, including where the primary link has already passed. Review requirements identify dependencies and do not imply permission for payment, aggregation, messaging or clinical services.

The archive contains 68 competitor entries plus one separate benchmark with 29 areas. Crater and InvoiceShelf share one source number. The report's 25 model references occupy 21 grouped rows. The inventory also has 105 software rows, 15 dataset rows and four tool groups expanded to 46 candidates. See the [hash and counts](../research/provenance.json), [section and URL index](../research/source-index.csv) and [observations](../research/verification-recovery.csv).

All 69 profiles have limited evidence. A source can substantiate one observation while availability, limitations, pricing, user complaints or region remain unverified. Unsupported claims remain unverified. This report never infers that a competitor lacks a capability.

| Source classification | Profiles |
|---|---:|
| historical partner | 1 |
| license text | 4 |
| official documentation | 12 |
| official pricing | 19 |
| publisher announcement | 2 |
| publisher article | 1 |
| publisher faq | 2 |
| publisher marketing | 14 |
| publisher metadata | 3 |
| regional pricing | 5 |
| repository metadata | 1 |
| retrieval limited | 1 |
| store listing | 3 |
| unresolved identity | 1 |

## Original work and reused components

The original application implements billing rules, tenant authorization, inventory and journal posting, wallet workflows and local provider simulations. It reuses FastAPI, SQLAlchemy, PostgreSQL, Next.js, Flutter, Cairo, Segno and Tesseract. Refer to the [weighted component review](../architecture/component-matrix.csv) and [license policy](../compliance/license-policy.md). The [stage report](../implementation/status.md) and [acceptance record](../release/acceptance-report.md) explain device and operating limits.
