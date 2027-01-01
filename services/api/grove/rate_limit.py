"""Authentication counters shared by all API workers, independent of login outcome."""

import hashlib
import ipaddress
import time

from sqlalchemy import delete, text

from .access import bind_scope
from .db import AuthRateLimit


def normalize_origins(raw: str) -> list[str]:
    return [origin for item in raw.split(",") if (origin := item.strip().rstrip("/"))]


def parse_trusted_proxies(raw: str | None):
    return tuple(
        ipaddress.ip_network(value.strip(), strict=False)
        for value in (raw or "").split(",") if value.strip()
    )


def address(value):
    if not value or "%" in value:
        raise ValueError("Invalid network address")
    ip = ipaddress.ip_address(value)
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        return ip.ipv4_mapped
    return ip


def resolve_client_ip(peer_ip, x_forwarded_for, trusted_proxies) -> str:
    try:
        peer = address(peer_ip)
    except ValueError:
        # Test transports and local sockets have no IP. Ignore their forwarded values.
        return "unknown"
    if not x_forwarded_for or not any(peer in net for net in trusted_proxies):
        return str(peer)
    if len(x_forwarded_for) > 2048 or x_forwarded_for.count(",") >= 32:
        return str(peer)
    for part in reversed(x_forwarded_for.split(",")):
        try:
            hop = address(part.strip())
        except ValueError:
            return str(peer)
        if not any(hop in net for net in trusted_proxies):
            return str(hop)
    return str(peer)


def check_and_record_auth_attempt(db, client_key, limit=20, window_seconds=60) -> tuple[bool, int]:
    if window_seconds < 1 or limit < 1:
        raise ValueError("Invalid authentication window")
    now = int(time.time())
    window, elapsed = divmod(now, window_seconds)
    hashed = hashlib.sha256(client_key.encode("utf-8")).hexdigest()
    bind_scope(db, "rate_bucket", hashed)
    bind_scope(db, "rate_cutoff", str(window - 5))
    db.execute(delete(AuthRateLimit).where(AuthRateLimit.window_epoch < window - 5))
    bind_scope(db, "rate_cutoff", "")
    # PostgreSQL and SQLite 3.35+ support the same atomic UPSERT and RETURNING.
    attempts = db.execute(
        text("""INSERT INTO auth_rate_limits (bucket_key, window_epoch, attempts)
             VALUES (:bucket, :epoch, 1)
             ON CONFLICT (bucket_key, window_epoch) DO UPDATE
             SET attempts = auth_rate_limits.attempts + 1 RETURNING attempts"""),
        {"bucket": hashed, "epoch": window},
    ).scalar_one()
    return attempts <= limit, window_seconds - elapsed


def record(factory, client_key):
    # Finish before authentication. Failed or rolled-back logins must count too.
    with factory.begin() as db:
        return check_and_record_auth_attempt(db, client_key)
