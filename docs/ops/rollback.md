# Rollback

Back up database and documents before upgrading. Retain the previous image and configuration. Financial migrations preserve history. Restore an isolated pre-upgrade copy if an upgrade fails, validate financial/document checksums and test the previous image before cutover. Automatic destructive schema downgrade is disabled because it can lose financial history.

## Single-host HTTPS rollback

Use the same [stack function](deploy.md) and the approved environment file. Remove the host from traffic. Record the current database revision and preserve any new writes before switching.

```bash
stack stop web api worker
stack exec -T db psql -XAt -U grove_owner -d grove -c 'SELECT version_num FROM alembic_version'
stack images
```

If the old application has been exercised on the current schema, select the previous verified image digests in the approved override and start clients without rerunning migrations. Check that the rendered configuration uses the intended project and the same volumes.

```bash
stack -f /etc/openbillx/previous-images.yaml config --quiet &&
stack -f /etc/openbillx/previous-images.yaml up --no-deps --no-build --wait -d api worker web
```

If compatibility is unknown, keep the original volumes intact. Recover the previous [matched backup](backup-restore.md) and keys on a separate host. Reconcile every post-cutoff transaction and compare signed totals, receipt access and tenant boundaries before redirecting ingress. Never downgrade a financial database in place.
