# Database access at migration 0017

REQ-S04-002 covers the database boundary. PostgreSQL checks all 53 application tables under the restricted account. The remaining public table is Alembic migration history. The owner gives the application read access to that table. See [upgrade and rollback](../ops/deploy.md), the [migration](../../services/api/migrations/versions/0017_identity_scope.py), [tests](../../tests/test_identity_scope.py) and [runtime guard](../../services/api/grove/access.py).

## Trust and permissions

The database owner runs migrations and restores from a separate connection. It can read all data and must remain inaccessible to the API and worker. The production API and worker check each new database connection. They reject a different login, privileged memberships, schema creation, writable migration history, table ownership and inactive row policies. A database with unrelated public tables must be reviewed before migration.

Authorization begins with server checks of the session, membership, role, store assignment and resource ownership. The API binds context with transaction-local PostgreSQL settings. Rollback and commit clear them. No tenant header by itself grants permission. A service with arbitrary SQL execution could set those variables itself. Restrict the service credentials and private network, keep query parameters bound, and require independent review. The policies protect against missing filters and accidental scope reuse. SQLite development uses application filters and does not exercise the PostgreSQL policies.

| Record | Required access |
|---|---|
| Users | Account creation assigns a fresh ID. Login and recovery bind an exact email before the password or recovery checks. Wallet sharing asks only for the recipient ID. Staff lookups use membership in the selected business. Password hashes never appear in API responses. |
| Sessions | Before sign-in, an exact unexpired session digest permits one lookup. The invoker function takes the account lock on writes. A second statement verifies expiry and revocation after the wait. Session creation and revocation require the matching account. |
| Memberships | Users can enumerate their own memberships. A tenant-scoped directory sees members of that business. Tenant selection precedes membership changes. The API checks the assigned stores and employee role. |
| Tenants | Membership allows business selection. A consumer can see business names through a claimed rewards link. The dispatch worker locks one eligible tenant before reading any campaign payload. Updating a tenant requires its current scope. |
| Invitations | The business issues the invitation. An exact digest exposes only a pending, unexpired invitation. The application verifies the recipient email and binds the selected tenant before modifying the invitation or creating access. |
| Documents | Owners see their own records. OCR claims pending work and can mark it failed or ready for review. The deletion task processes only pending removals. The transaction records the locked IDs so PostgreSQL can validate visibility while changing state. The application never serves an original through a worker route. |
| Delivery clock | Users reach a timer through their alert. Cancellation binds the single detached timer before removal. The reminder worker updates opaque timer IDs and delivery times without reading alert payloads. |
| Work ticks | Only the selected tenant can mutate its dispatch records. The scheduler starts with routing IDs and times, locks an eligible tenant and clears routing access before handling the delivery. |

The migration adds indexes for account sessions, account memberships, owner document history, the OCR queue and per-store stock history. Existing audit, outbox and invoice indexes remain. It adds no account, ledger, wallet or device records. A session is revocable across devices. A separately enrolled physical device and a scoped service credential remain distinct open requirements.

## Verification

Use a fresh disposable PostgreSQL database for the suite. The test setup resets its application tables. Never point the test connection at a deployed database. Set the test connection using the isolated runner's secret store. Run this command from the repository root.

```sh
PYTHONPATH=services/api .venv/bin/pytest -q tests/test_{identity_scope,runtime_migration,integrity,private_expenses,session_lock,cart_queries,identity_features}.py
```

The [22 passing PostgreSQL cases](../quality/identity-scope-tests.xml) include a non-owner account, cross-tenant denial, two invitation paths, worker task separation, document changes, alert cancellation, consumer claims and a logout during a lock wait. The 200-item checkout regression still checks five reads on a completed retry. [Recovery evidence](../quality/identity-recovery.json) records the staged backup comparison and the count of rows readable without an application scope. Repeat the exercise after any migration or change to role membership.

## Extension at 0018

Four additional application tables and nine policies cover organizations, devices, service credentials and retry records. Owners manage the devices in their selected tenant. The server binds the presented credential digest before resolving its tenant and checks expiry again after locking the pairing row. Only a pending, unexpired credential can transition to an active store reader. The replacement digest is bound before the update to permit PostgreSQL's check of the new row. Device access never sets a user identity. Application queries recheck tenant and store together. The database and application remain a shared trust boundary. Receipt access, user login and device authorization use distinct paths. See [setup and tests](../ops/tenant-devices.md).
