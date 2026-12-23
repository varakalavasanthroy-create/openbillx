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
