# Sprint 1 verification

## Upgrade from 0021

Use the [deployment procedure](deploy.md) and back up the source database and private documents at the same cutoff. Verify that the current head is 0021 before upgrading that installation. The original 0007 migration already records payment history. The forward-only 0022 migration adds a shared authentication window and verifies the existing 0010 and 0017 row-security prerequisites. It refuses to proceed when a required policy is missing. Retain the existing restrictions on revoked shares, membership writes and background access. A failed upgrade requires an isolated restore and reconciliation of any newer writes.

The runtime role has no ownership or BYPASSRLS. Registration binds the user before inserting the account and again after flushing. The worker binds the OCR task and worker identity for one transaction. The existing task policy permits the worker to read pending scans. It does not give the worker unrestricted access to previously reviewed personal documents.

## Request handling

The API stores a SHA-256 digest of the client address, the minute and the number of attempts. These are pseudonymous records. Failed logins count. A separate transaction increments the counter and prunes windows more than five intervals behind the current one. Old records can remain while traffic is idle. The fixed-window limit is 20 auth POST requests per client per minute. The API returns a 429 with the remaining seconds in Retry-After. Apply independent edge controls against large bursts.

Leave TRUSTED_PROXY_CIDRS empty unless every listed address is controlled by the operator. Use Uvicorn with --no-proxy-headers so middleware sees the actual connection peer. The API walks trusted hops from right to left. An invalid chain falls back to the peer. An API behind the development web rewrite may group clients by proxy. The TLS overlay routes API requests from Caddy directly to the API service, with the frontend on web port 3000. Only Caddy's assigned address is trusted.

## TLS rehearsal

Use Docker Compose 2.24.4 or later. Check that 172.30.247.0/24 is free. Set SITE_HOST to an approved DNS hostname and CADDY_IMAGE to the reviewed digest-pinned Caddy image. Retain secrets outside version control. Render the configuration before activation.

```sh
docker compose -f compose.yaml -f compose.tls.yaml config --quiet
```

The overlay removes the web host port and reserves 80 and 443 for Caddy. Activation can initiate certificate issuance and must wait for DNS, ownership, HTTPS on subdomains and an approved ingress runbook. The overlay is independent of the private Cloud preview. The production runtime also requires the restricted role, protected MFA encryption, backups, monitoring, a rollback rehearsal and an explicit production environment setting. Do not assume a successful configuration parse provisions TLS.

## Isolated restore

Use a disposable local PostgreSQL 17 cluster with matching client tools and a rehearsal role that can read all source rows and create a database. Seed invoices, journals, stock movements and inventory events. Set DRILL_DATABASE_URL using protected local configuration. Run `.venv/bin/python scripts/restore_drill_postgres.py`. The drill uses a repeatable read snapshot for the source checksums and the custom-format dump. It restores into a randomly named new database, verifies nonzero counts and ordered SHA-256 digests, and drops only the database it created. The temporary dump contains private information. Use an encrypted temporary volume and synthetic data.

Record results separately for the [four-table exercise](../../tests/test_sprint1_security.py), the [whole deployment procedure](backup-restore.md) and the [restart drill](deploy.md#disposable-restart-verification). The four-table exercise does not restore privileges or private file storage.
