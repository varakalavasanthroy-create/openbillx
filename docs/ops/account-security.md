# Authentication and recovery operations

## Before migration 0012

1. Stop writes and back up the database and private documents together. Record the revision and verify restoration into a separate instance.
2. For a new local Compose project, run `python3 scripts/configure.py` once. It generates the database passwords and a random Fernet key. It preserves existing configuration.
3. For an existing installation, generate one key in an authorized secret manager using `cryptography.fernet.Fernet.generate_key()`. Set MFA_ENCRYPTION_KEY for every API replica. Keep it stable across restarts. Never commit the value, place it in a mobile build, log it or include it in the database dump. Protect a separate recovery copy. A wrong key makes authenticator seeds unreadable. In local mode without a key, enrollment is unavailable.
4. Set APP_ENV to production for production API processes. Use COOKIE_SECURE=true, a single exact HTTPS PUBLIC_WEB_URL with no trailing slash, the same ALLOWED_ORIGINS value, and a PostgreSQL psycopg URL for the application role. Check the deployment profile before serving any traffic.
5. Apply `alembic upgrade head` as the migration owner. Check readiness, sign in with a synthetic account, enroll and confirm an authenticator, test recovery, verify session revocation and review logs for sensitive data. Restore the matching database, document storage, key and application revision for rollback. Reconcile later writes and invalidate sessions or codes restored from older state before reopening traffic.

## Security behavior

Enrollment requires current credentials and expires after ten minutes. The server encrypts seeds with Fernet. Codes use a 30-second step and a one-step clock tolerance. Synchronize server clocks. A row lock serializes code consumption. The server stores the last accepted time step and digests of eight high-entropy single-use backup codes. Confirmation or disabling ends other sessions. A backup code also works if the authenticator is unavailable. Password changes require the current password and an enabled second factor.

A recovery key replaces the previous key, expires in one year and is consumed on successful reset. Password changes invalidate it. Recovery never disables an enrolled second factor. A reset revokes all active sessions. Codes and keys appear once and are excluded from account exports. Resetting the password does not restore deleted local queues.

## Operating limits

TOTP is vulnerable to phishing. The app cannot recover a lost encryption key or independently adjudicate identity when all recovery material is lost. Do not bypass the second factor. A reviewed key-rotation process, recovery support, OIDC, backup custody, trusted ingress rate limiting and independent security tests remain release requirements. No live email or SMS delivery is enabled.

Platform administration has no application role or cross-tenant route. Never add a support user to the owner role to troubleshoot another business. An exceptional database operation requires separately authorized, time-limited administrative access outside the app, a recorded reason and scope, audit capture and independent review. Record revocation and verify the account cannot reconnect. Production access remains disabled until this operational process has been provisioned and verified.
