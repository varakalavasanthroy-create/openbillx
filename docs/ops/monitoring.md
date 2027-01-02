# Private operations dashboard

The [collector](../../scripts/ops_snapshot.py) produces a local HTML dashboard, Prometheus text file, structured history and alert file. It processes an operator-supplied window of production API logs and one [read-only PostgreSQL aggregate](../../scripts/ops_metrics.sql). The production middleware writes a random request ID, route template, response status and elapsed milliseconds. Keep Uvicorn access logging off. The collector discards IDs and routes, including unmatched routes. It never exports message content, account, store, recipient or document data.

## Collect one sample

Use Bash on a trusted Linux host with Python 3.12. Select the correct Compose project and environment. Use the private web IP on port 3000, the local backup file and an owner-only directory outside every web root. Do not place a secret in the command line. The interactive operator must be authorized to read global aggregates. Keep the application on its restricted database role. A row-filtered query fails rather than presenting one tenant's counts as the whole system.

```bash
set -o pipefail
umask 077
docker compose exec -T db psql -XqAt -v ON_ERROR_STOP=1 -U grove_owner -d grove \
  < scripts/ops_metrics.sql |
python3 scripts/ops_snapshot.py \
  --web-ip "${PRIVATE_WEB_IP:?}" --backup "${BACKUP_FILE:?}" \
  --api-log <(docker compose logs --no-color --no-log-prefix --since 10m --tail 5000 api 2>&1) \
  --output "${PRIVATE_REPORT_DIR:?}"
```

Open index.html only in the protected directory. Read alerts.json for current alarms and history.jsonl for transitions. A fresh sample replaces openbillx.prom atomically. A local textfile collector may scrape the directory with equivalent access restrictions. Keep each worker's input bounded to 16 MiB and each log line to 4096 bytes. Inspect the command's exit status, sample count and age. A missing report, stale timestamp or broken input pipe needs investigation even if an old snapshot is clear. Rotate history under the operator's reviewed retention policy.

## Interpret the measures

- The API window counts valid structured records, 4xx and 5xx responses, p95 and maximum latency. Authentication rejection, invalid input and deliberate access tests contribute to 4xx responses. Review spikes against the traffic mix. Completeness depends on log capture. The separate web check expects three anonymous requests to the current-account endpoint to return 401. Treat any anonymous success as an immediate [incident](incident-response.md).
- Database connections are for the current database. The configured limit is server-wide. Alert at 80% and check connection pools across all databases. Reject samples with unexpected fields, non-integer values or clock differences over 120 seconds. Readiness must also report the expected migration.
- OCR, reminders and delivery clocks report the oldest overdue job. A delay over 90 seconds, failed OCR or a dead letter raises an alarm. Check the worker, storage and exception class. Reconfirm consent, quotas and expiry before retrying.
- Sync counts pending change events and the subset pulled at least once without acknowledgement. Confirm that the intended consumer processed the event before acknowledging it. These counts do not indicate the size of an offline device queue. Campaign cost is the sum of reviewed unit estimates in paise for recorded sandbox deliveries. There is no live billing feed.
- Backup file age is based on local modification time. An empty, missing, future-dated or over-24-hour file raises an alarm. Check the encrypted offsite inventory and [restore a matched copy](backup-restore.md). A recent local file alone cannot demonstrate recoverability.

## Exercise the alarm path

Use synthetic staging. First take a normal sample. Repeat the collector with an empty database stream and check for database_sample_unavailable, a nonzero exit and an entry in history. Repeat with a fresh aggregate and confirm the alarm clears. The [staging exercise](../quality/ops-probe.json) supplied a synthetic identifying field instead of a database sample. The collector rejected it and retained only the error category. [Regression cases](../../tests/test_ops_snapshot.py) cover HTTP failures, redaction, unsafe directories, a stale backup and recovery.

This is a one-shot private tool. Production still needs scheduled collection with freshness alarms, log rotation, a protected operator role, independent monitoring for collector failure and a tested on-call route. Also check worker heartbeat, disk use, certificate renewal, trial balance, checkout probes, backup transfer and restoration. The local drill sends no remote notifications.
