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

## Upgrade to 0013

Drain traffic and stop the worker, API and web processes. Back up PostgreSQL in custom format and copy the document volume at the same cutoff. Protect the matching application release, deployment configuration and encryption keys. Verify the dump inventory and rehearse restore separately. Allow a maintenance window for indexing wallet, invoice, stock, audit and outbox data. Run the new migration image once as database owner using the existing network and volume. Check that Alembic reports 0013, runtime still has no superuser or RLS bypass privilege and business counts agree before accepting writes. The change preserves historical null request IDs and enables previously used modules. Start the corresponding API, worker and web build, wait for readiness, then run synthetic staging checks. On failure keep writes stopped. Recover to isolated volumes from the matching backup and verify the previous release before switching back. There is no destructive in-place downgrade.
