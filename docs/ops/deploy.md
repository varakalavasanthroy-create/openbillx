# Deployment

The [Linux container job](https://github.com/varakalavasanthroy-create/openbillx/actions/runs/51185280915/job/158090052668) built the developer stack and verified the API ready endpoint, web render and anonymous 401 response. No production deployment has been made.

1. Use a fresh working directory. Run `python3 scripts/configure.py` to create random database credentials in a new .env. Keep that file private and outside Git.
2. Run `docker compose config --quiet` and `docker compose up --build -d --wait --wait-timeout 240`. The migration job uses the owner role. The API and worker use the restricted runtime role. The database has no host port. The web service listens through loopback port 3000.
3. Check the home page with `curl --fail http://localhost:3000/`. A request without authentication to `/api/v1/me` must return 401. Check the API container health with `docker compose ps`. Verify a synthetic store and product survive a restart using the same named volume.
4. Set PUBLIC_WEB_URL to the exact HTTPS origin and run `docker compose -f compose.yaml -f compose.production.yaml config --quiet` for a configuration-only review. Check certificate trust, ingress, cookie settings, role privileges, encrypted backup and [restoration](backup-restore.md) in staging before authorizing public traffic.

In networks with a private build proxy, provide the approved public trust bundle as a build-only secret for the dependency installation steps. The local verification used NODE_EXTRA_CA_CERTS for npm and PIP_CERT for pip with an ephemeral Dockerfile override. Certificate verification remained enabled. The repository contains no workstation CA or secret files.

On a Linux host with a restrictive umask, check `ls -l infra/postgres/01-runtime.sh` before first startup. The PostgreSQL container reads this public initialization script as a different user. Restore the tracked executable mode with `chmod 0755 infra/postgres/01-runtime.sh` if needed. Grant no additional access to .env or to data volumes. A failure after PostgreSQL created its cluster can leave the runtime role uninitialized. Restarting the same cluster skips initialization. For a fresh test use a new empty named volume. For existing data, verify backups and ask the database administrator to review the role and grants before running any missing initialization steps.

## Planned restarts

From a previously built development stack, use `make restart-dev`. It stops the clients and worker before PostgreSQL and then waits for dependencies and migration readiness. Restarting the database alone can interrupt a polling OCR worker. The default development stack does not automatically restart stopped processes. Use `docker compose up --no-build -d --wait` to recover them and check `docker compose ps`. The production override sets an automatic restart policy. Test unplanned database failover separately in staging.

## Migration 0012

Follow [account security](account-security.md) before starting the production profile. Check the exact web origin, ingress routing and TLS termination. Configure the server to discard untrusted forwarded headers. Apply per-client and account throttling at trusted ingress. The in-process limit resets on restart and is local to each API process. Run the migration as the owner, then start the limited role. The readiness probe checks revision 0012 and tenant reads. The worker retries database connection failures after 1, 2, 4, 8, 16 and at most 30 seconds. A successful poll resets the delay. Check actual failover and alarms in staging. A failed file integrity check requires investigating private storage before a retry.

## Private staging checklist

- Use a new Compose project, named volumes, synthetic accounts and a private hostname. Generate independent database passwords and a stable MFA key with restricted file permissions. Use separate staging and production key stores. Keep the sandbox signing key absent unless testing the local simulator.
- Resolve API and web build images by their pinned digests. Run Compose with both configuration files, a single trusted HTTPS origin and secure cookies. Expose only web behind the authenticated gateway. Keep port 5432 unpublished. Use an ingress upload limit, suppress access logs containing capabilities and require a certificate for the exact hostname.
- Check database and web readiness, fresh worker heartbeat and a completed migration. Run the [synthetic exercise](../../scripts/staging_check.py) only on disposable test data. It creates financial history. Use the local private IP and the external HTTPS origin. An example for a local loopback deployment is `.venv/bin/python scripts/staging_check.py --origin https://billing.example.test`.
- Rehearse restart and restore. Compare invoice count, trial balance, file checksums, checkout uniqueness and worker progress. Record actual limits of the deployment, including sleep and persistence. Never copy private accounts to staging.

## Production checklist

1. Confirm exact target, owner, TLS renewal, storage encryption, region, funding, upgrade window and rollback authority. Verify rate limits, log scrubbing and privileged access. Check a restore with the correct separately stored MFA key.
2. Run `make production-check` on the tagged candidate. Require evidence for all stages, compatibility of the previous image, security and tax review, and incident contacts. Keep serving the previous release on any failure.
3. For each paid integration verify legal role, current terms, India eligibility, budgets, consent, data regions, redirect URLs, scoped credentials, revocation, key rotation, replay controls, and provider approval. Test only in an authorized sandbox using distinct keys. Enable each live provider only with explicit authorization.
4. Freeze writes, save a restorable image and database/document pair, run migration once as owner, verify health as runtime, switch ingress and monitor. Revert routing if health, balances or ownership checks fail. Reconcile writes before restoring a backup. Follow the [rollback plan](rollback.md).

## Host configuration and upgrades

No geographic region is prescribed. Confirm applicable data residency and cross-border processing rules for the primary database, backups, logs and external processors with the operator before choosing a region. Use [Compose](../../compose.production.yaml) on a private single host for the staging layout. Keep documents on an encrypted persistent filesystem accessible only to the API and read-only worker. No object storage service is required. Before migrating to object storage, provision a private bucket with least-privilege read and write roles, versioning, encryption and lifecycle retention. Reconcile hashes and counts under a write freeze before cutover. The application requires a tested adapter before that change.

Put the web endpoint behind a trusted HTTPS reverse proxy with automatic renewal. Limit request sizes and rate, strip untrusted forwarding headers, omit URLs with receipt tokens from logs and set a separate certificate expiry alert at 30 days. Rehearse renewal with a test certificate and connect from a clean client before cutover. Never expose a database port or allow insecure cookies on an HTTPS deployment.

The single-host path uses a maintenance window. If multiple replicas become necessary, use backward-compatible schema expansion, test the prior binary against it, drain one replica, run one migration job, bring up one candidate and compare readiness, error rate and ledger checks before replacing subsequent replicas. Abort on mismatch and restore routing to the old build. Defer any destructive cleanup to an independently approved later release. Never roll back a financial migration by deleting records. Follow [backup and recovery](backup-restore.md) and [monitoring](monitoring.md).

## Operations and privacy requests

Keep database owner, runtime, MFA, backup and provider secrets in separate stores. For database rotation, issue a replacement least-privilege role or update the role password in a maintenance window, update the API and worker together, recycle connections, verify RLS and remove the retired access. Changing only the initial Compose password does not rotate a persisted role. Retain versioned decryption keys for the full backup retention window. Follow [authenticator recovery](account-security.md) before changing an MFA key. Block enrollment if key custody fails.

For a privacy request verify identity and scope, assign a private case number, record the requested purposes and stop optional processing on valid withdrawal. Collect only the account's data, distinguish merchant fiscal records from wallet notes and document the legal basis for mandatory retention. Track processor actions, backup expiry, applicable response deadline, appeal path and delivery confirmation. Preserve a minimal decision log. No automatic deletion of legally required invoice history is authorized. Adapt the [notice template](privacy-template.md). Escalate unauthorized disclosure using [incident response](incident-response.md). Operators can use the [synthetic rehearsal](../user/staging-demo.md) and the fake payment simulator for training.

## Upgrade to 0014

Drain traffic and stop the worker, API and web processes. Back up PostgreSQL in custom format and copy the document volume at the same cutoff. Protect the matching application release, deployment configuration and encryption keys. Verify the dump inventory and rehearse restore separately. Install the [private receipt dependencies](private-receipts.md) and allow a maintenance window for indexing documents and migrating reminder preferences. Recreate the persistent migration service from the same release as the API, using the existing network and volume. With the deployment Compose files and secrets already selected, use `docker compose up --no-deps --no-build --force-recreate --exit-code-from migrate migrate` against a healthy database. Check the exit status. A disposable migration alone can leave an obsolete stopped container. Compose can start that old container at the next restart and fail to recognize 0014. Do not edit the database version to bypass that error. Replace the migration container and rerun the idempotent upgrade. Check that Alembic reports 0014, runtime still has no superuser or RLS bypass privilege and business counts agree before accepting writes. An upgrade from 0013 adds four owner policies for a total of 38 on the reference installation. Check that existing opt-ins have matching scheduled jobs and the worker drains due entries. Start the corresponding API, worker and web build, wait for readiness, then run synthetic staging checks. On failure keep writes stopped. Recover to isolated volumes from the matching backup and verify the previous release before switching back. There is no destructive in-place downgrade.

## Upgrade to 0015

Stop writes and back up the database and private files together. Verify the archive inventory and keep the previous application bundle. Restore a rehearsal copy with the matching documents before trusting a backup. Stage the new API, migration, worker and web code as a unit. Apply the Alembic upgrade using the owner role. Check that readiness expects 0015 and that the runtime role is neither superuser nor exempt from row security. This schema has 46 public policies. Compare invoice, journal, stock, document and wallet counts before resuming requests.

The new customer and messaging tables start empty. Existing campaign previews are never promoted to deliveries. Review [sandbox setup and recovery](customer-engagement.md) before activating any test queue. If the upgrade fails, take services offline and restore the matching application, database and documents. The downgrade is intentionally unsupported.

## Upgrade to 0016

Stop application and worker writes. Preserve the database, private documents and prior application bundle together. Check archive contents and rehearse a restore into separate volumes. Deploy the API, web, worker and migration files together. Apply the restricted migration below and verify that readiness reports 0016 and the runtime role has read-only access to the migration version.

The four new wallet tables start empty. Existing receipts retain their owner and category. New rules apply to future receipts. Compare invoice, refund, stock, journal, wallet, document, audit and outbox totals before reopening the web service. Confirm 53 public policies and test private group acceptance, field selection, revocation, split rounding and refund handling using synthetic accounts. If validation fails, keep writes paused and restore the matched pre-upgrade version into isolated volumes. Reconcile changes and invalidate any grant revoked since the backup before resuming traffic.

## Migration permissions

Use `compose.yaml` with `compose.production.yaml` for the restricted staging and production profile. Its migration service mounts [the migration command](../../scripts/migrate_runtime.py) read-only. Deploy this file with the Compose definitions. Recreate the migration service when switching from the development command or an older image. Running a previously created container can reuse its old command.

The owner runs the upgrade and grants the API and worker read access to the Alembic version table in one transaction. The command removes direct write privileges on this table and refuses privileged roles, inherited write access and permission to create tables in the public schema. The plain development migration does not apply this step. Apply the restricted profile after a restore or a development upgrade before accepting traffic.

With writes stopped and a verified backup available, use the same Compose project and environment as the running stack. Start a healthy database first. Run the commands from the checkout root.

```sh
docker compose -f compose.yaml -f compose.production.yaml up --no-deps --force-recreate --exit-code-from migrate migrate
docker compose -f compose.yaml -f compose.production.yaml up -d --wait --wait-timeout 240 api worker web
```

If the migration fails, keep traffic paused. Verify the owner, runtime role, inherited memberships, public grants and schema privileges. Restore the previous compatible service only after checking migration history and data. Do not grant schema ownership to the runtime account.

The [0016 baseline](../quality/runtime-grants.json) found 53 policies on 45 application tables. The [0017 checks](../quality/identity-grants.json) cover all 53 application tables, including identity and job routing. Migration history retains separate read-only access.

## Upgrade to 0017

Use the [database boundary guide](../security/database-boundaries.md) to review the new access paths. No new credentials, data tables or external connections are required. Five indexes are created. Measure the effect of index construction on a restore of production-sized data before scheduling downtime.

1. Pause writes. Stop the web, API and worker, then back up the database, private documents, existing configuration and matching 0016 application together. Rehearse restoration and run the migration against a copy first.
2. Use the updated Compose profiles, migration command and application images together. Recreate the migration service as above. The migration creates a security-invoker session lookup and enables 80 policies across 53 application tables. The production API and worker now verify their database role on connection. Recreate the worker to pick up its production setting.
3. Before resuming writes, compare invoice, refund, journal, stock, wallet, document, audit and outbox totals. Confirm migration 0017, no runtime writes to migration history and no visible application records on a fresh unscoped runtime connection. Check login, invitation replay, receipt claims, worker delivery and private document processing with synthetic fixtures.
4. If acceptance fails, keep services offline. Restore the matched database and documents to separate storage, reconcile revocations and any writes after the cutoff and resume only with the matching previous configuration and service versions. Never disable a policy to get a health check to pass.

## Upgrade from 0017 to 0018

1. Stop writes and workers. Back up the database, documents and matching services. Keep the backup private. Rehearse the migration on a clone before changing the target.
2. Run the owner migration once with the restricted runtime role configured. Reapply the upgrade to verify it is a no-op. One new organization should match each existing tenant's original display name. Existing stores must retain their IDs. No preexisting session or staff invitation should enroll a device.
3. Verify revision 0018, 89 policies and 57 protected application tables. The metadata table is separate. Check that the runtime cannot change migration history. It should see no rows in an unscoped transaction. Compare the original data and file digests. Confirm the store and credential composite keys in the [migration](../../services/api/migrations/versions/0018_tenant_devices.py).
4. Start the matching API, worker and web build. Run a synthetic [enrollment and revocation](tenant-devices.md), verify store isolation and repeat the readiness checks after restart. For rollback before accepting writes, restore the prior dump, files and matching 0017 services together. If subsequent writes exist, stop and reconcile them first. Restoring an old backup can revive an earlier credential. Keep the service isolated until revoked grants have been reconciled.

## Disposable restart verification

Use Python 3.12, Git, GNU Make and Docker Compose v2 on a Linux test host with the local Docker socket and free loopback port 3000. Run this only from a trusted checkout. The build executes the code at the committed revision.

```sh
python3 scripts/verify_compose_restart.py > /tmp/openbillx-restart.json
```

The verifier exports Git HEAD into a temporary directory and creates new local credentials, a random Compose project and separate volumes. It builds and migrates the developer stack, runs synthetic merchant and wallet checks through the web proxy, and issues a 200-line sale. It then calls `make restart-dev` and compares the schema version, ordered rows from nine populated tables, 93 public policy definitions with row security enabled, retained document checksums and four running image IDs. A second set of workflows must pass on those same images. On exit it asks Compose to remove only this temporary project and its volumes. If the host loses power, check the unique project name in the job output before cleaning up orphaned test resources.

Both workflow passes require at least 47 distinct checks and the 200-line cart. The additional merchant uses a store price list and a held basket. It validates and issues the basket, retries the same request without revealing the receipt token again, and checks chargeback limits and a debit note reversal. It also verifies the balanced cash report and rejects an unrelated business on all three export formats. The restart comparison now includes inventory events and bank entries. These checks create synthetic accounting history. Run only on an isolated installation.

Require a successful exit and check the commit in the JSON report before recording results. The Self-host restart workflow retains that report for seven days. It excludes database contents, file identifiers and credentials. This exercises a planned restart in development. Verify HTTPS ingress, failover and recovery from independent backups separately.

## Single-host HTTPS deployment at revision 0024

Use Docker Compose 2.24.4 or later on a dedicated host. Check that the subnet 172.30.247.0/24 is free. Set DNS and allow inbound TCP 80 and 443 only after domain and certificate issuance approval. Keep every subdomain HTTPS-capable before enabling the HSTS policy. Copy the template once to a private location with mode 0600. Set SITE_HOST to the actual fully qualified hostname, set both origins to the corresponding HTTPS URL without a trailing slash, and retain the exact Caddy /32. Provision separate 32-byte random hexadecimal owner and runtime passwords and a persistent Fernet key using the secret manager. Omit shell overrides. Do not put signing or provider secrets in this file.

```bash
envfile=/etc/openbillx/production.env
stack() { docker compose --env-file "$envfile" -f compose.yaml -f compose.production.yaml -f compose.tls.yaml "$@"; }
.venv/bin/python scripts/check_production.py "$envfile" &&
stack config --quiet &&
make production-check
```

Stop if any check fails. Review the [release requirements](../release/blockers.md) and rehearse the [backup](backup-restore.md) and [rollback](rollback.md) first. The first start can issue a certificate. With an approved candidate, a clean host or a stopped-write maintenance window, run the following in the same shell.

```bash
stack up --build -d --wait --wait-timeout 300 &&
stack ps &&
stack exec -T api python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8004/health/ready',timeout=5).close()"
origin=$(sed -n 's/^PUBLIC_WEB_URL=//p' "$envfile")
curl --fail --silent --show-error -I "$origin/" | grep -i '^strict-transport-security:'
test "$(curl -sS -o /dev/null -w '%{http_code}' "$origin/api/v1/me")" = 401
```

Caddy sends API requests directly to the API service and replaces untrusted client forwarding headers. Only its static gateway address is trusted. Keep Uvicorn proxy processing disabled. Do not place another forwarding proxy in front without separately reviewing that trust boundary. The API requires Poppler and resource limits for upload validation. The worker alone needs Tesseract. The OCR worker has no public network, reads documents without write access and is limited to one CPU and 512 MiB. A remote VLM would require a distinct reviewed egress path.
