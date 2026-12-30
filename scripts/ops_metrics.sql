-- Run with psql -XqAt -v ON_ERROR_STOP=1 from a protected operator session.
-- Only aggregate values leave PostgreSQL. A row-filtered result would undercount.
BEGIN READ ONLY;
SET LOCAL statement_timeout = '5s';
SET LOCAL lock_timeout = '1s';
SET LOCAL row_security = off;
SET LOCAL search_path = pg_catalog, public;
SELECT json_build_object(
    'sample_time_seconds', floor(extract(epoch FROM now()))::bigint,
    'database_connections', (SELECT count(*) FROM pg_stat_activity WHERE datname=current_database()),
    'connection_limit', current_setting('max_connections')::integer,
    'ocr_failed', (SELECT count(*) FROM documents WHERE state='failed'),
    'ocr_pending', (SELECT count(*) FROM documents WHERE state='pending'),
    'ocr_queue_seconds', (SELECT greatest(0,extract(epoch FROM now()-min(created_at))::bigint)
                          FROM documents WHERE state='pending'),
    'delivery_queue_seconds', (SELECT greatest(0,extract(epoch FROM now())::bigint-min(due_at))
                               FROM work_ticks),
    'reminder_queue_seconds', (SELECT greatest(0,extract(epoch FROM now())::bigint-min(due_at))
                               FROM delivery_clock WHERE delivered_at IS NULL),
    'sync_pending', (SELECT count(*) FROM outbox WHERE state='pending' AND
                     topic IN ('membership.revoked','consent.changed','tenant.created')),
    'sync_unacknowledged', (SELECT count(*) FROM outbox WHERE attempts>0 AND state='pending'
                            AND topic IN ('membership.revoked','consent.changed','tenant.created')),
    'message_dead_letters', (SELECT count(*) FROM local_deliveries WHERE state='dead_letter'),
    'campaign_estimate_paise', (SELECT coalesce(sum(unit_minor),0) FROM local_deliveries d
        JOIN campaign_reviews r ON d.campaign_id=r.campaign_id AND d.tenant_id=r.tenant_id
        WHERE d.state='recorded')
);
COMMIT;
