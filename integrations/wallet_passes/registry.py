"""Opt-in wallet pass preparation. No provider network or background delivery."""

import hashlib
import hmac
import json
import re
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

KINDS = {"receipt": "Receipt", "warranty": "Warranty", "loyalty": "Rewards"}


def canonical(data):
    return json.dumps(data, sort_keys=True, separators=(",", ":")).encode()


def _get(client, path):
    response = client.get("/api/v1/" + path, follow_redirects=False)
    if response.status_code != 200:
        raise PermissionError("Wallet record unavailable")
    return response.json()


@dataclass(frozen=True)
class Snapshot:
    provider: str
    serial: str
    kind: str
    revision: int
    revoked: bool
    expires: int

    @property
    def end(self):
        return datetime.fromtimestamp(self.expires, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


class Registry:
    """One private database and independent key per trusted OpenBillX deployment."""

    def __init__(self, path, key, origin):
        if len(key) < 32 or not re.fullmatch(r"https://[a-z0-9.-]+(?::[0-9]{1,5})?", origin):
            raise ValueError("Supply a protected key and a canonical HTTPS API origin")
        self.path = path
        self.key = key
        self.origin = origin
        binding = self._tag(["deployment", origin])
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS binding (id INTEGER PRIMARY KEY, tag TEXT)")
            db.execute("INSERT OR IGNORE INTO binding VALUES (1, ?)", (binding,))
            if db.execute("SELECT tag FROM binding WHERE id=1").fetchone() != (binding,):
                raise ValueError("Deployment or registry key changed")
            db.execute(
                "CREATE TABLE IF NOT EXISTS passes (serial TEXT PRIMARY KEY, revision INTEGER "
                "NOT NULL, revoked INTEGER NOT NULL, expires INTEGER NOT NULL)"
            )

    def _tag(self, fields):
        return hmac.new(self.key, canonical(fields), hashlib.sha256).hexdigest()

    def prepare(self, client, provider, kind, record, *, opt_in=False, revoke=False):
        """Always derive the account from the active session, including on revocation."""
        if str(client.base_url).rstrip("/") != self.origin:
            raise PermissionError("Unexpected API origin")
        if provider not in ("google", "apple") or kind not in KINDS:
            raise ValueError("Unknown provider or pass type")
        if not re.fullmatch(r"[a-f0-9]{32}", record) or type(revoke) is not bool:
            raise ValueError("Invalid request")
        if not revoke and opt_in is not True:
            raise PermissionError("Require a separate pass request")
        actor = _get(client, "me")["user"]["id"]
        serial = self._tag(["pass", self.origin, actor, provider, kind, record])
        ref = self._tag(["registry", serial, provider, kind])
        now = datetime.now(UTC).replace(microsecond=0)
        expires = now if revoke else now + timedelta(days=1)
        if not revoke:
            if kind == "loyalty":
                if not any(row["id"] == record for row in _get(client, "rewards")):
                    raise PermissionError("Rewards link unavailable")
            else:
                source = _get(client, "wallet/" + record + "/portable")
                if source["verification"]["method"] != "issuer_lookup":
                    raise PermissionError("An issuer-linked receipt is required")
                if kind == "warranty":
                    until = source["personal"]["warranty_until"]
                    if not until or date.fromisoformat(until) < now.date():
                        raise PermissionError("No current warranty reminder")
        # Do not store receipt data, identifiers, private claim tokens or customer balances.
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            prior = db.execute(
                "SELECT revision, revoked, expires FROM passes WHERE serial=?", (ref,)
            ).fetchone()
            if prior and prior[1]:
                if revoke:
                    return Snapshot(provider, serial, kind, prior[0], True, prior[2])
                raise PermissionError("This pass has been revoked")
            if revoke and not prior:
                raise PermissionError("No pass for this account")
            revision = prior[0] + 1 if prior else 1
            stamp = int(expires.timestamp())
            db.execute(
                "INSERT OR REPLACE INTO passes VALUES (?,?,?,?)", (ref, revision, revoke, stamp)
            )
            return Snapshot(provider, serial, kind, revision, revoke, stamp)

    def check(self, snapshot, provider):
        if (
            snapshot.provider != provider
            or snapshot.kind not in KINDS
            or not re.fullmatch(r"[0-9a-f]{64}", snapshot.serial)
        ):
            raise ValueError("Invalid pass")
        ref = self._tag(["registry", snapshot.serial, provider, snapshot.kind])
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute(
                "SELECT revision, revoked, expires FROM passes WHERE serial=?", (ref,)
            ).fetchone()
        if row != (snapshot.revision, snapshot.revoked, snapshot.expires):
            raise PermissionError("Stale pass revision")
        if not snapshot.revoked and snapshot.expires <= datetime.now(UTC).timestamp():
            raise PermissionError("Expired pass")

    def withdraw(self, client, record, kinds, publish):
        """Invalidate every local pass before attempting any provider delivery.

        The source must call this under the owner's session on withdrawal. Replaying a
        withdrawal retries the same revision using a stable provider idempotency key.
        """
        if (
            str(client.base_url).rstrip("/") != self.origin
            or not re.fullmatch(r"[a-f0-9]{32}", record)
            or not kinds
            or not set(kinds) <= KINDS.keys()
        ):
            raise PermissionError("Invalid wallet source")
        actor = _get(client, "me")["user"]["id"]
        now = int(datetime.now(UTC).timestamp())
        changes = []
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute(
                "CREATE TABLE IF NOT EXISTS withdrawn (tag TEXT PRIMARY KEY, revision INTEGER)"
            )
            for provider in ("apple", "google"):
                for kind in sorted(set(kinds)):
                    serial = self._tag(["pass", self.origin, actor, provider, kind, record])
                    ref = self._tag(["registry", serial, provider, kind])
                    row = db.execute(
                        "SELECT revision,revoked,expires FROM passes WHERE serial=?", (ref,)
                    ).fetchone()
                    if not row:
                        # A delayed issuer must not recreate a pass after source withdrawal.
                        db.execute("INSERT INTO passes VALUES(?,0,1,?)", (ref, now))
                        continue
                    revision, revoked, expires = row
                    if revision == 0:
                        continue
                    if not revoked:
                        revision += 1
                        expires = now
                        db.execute(
                            "UPDATE passes SET revoked=1,revision=?,expires=? WHERE serial=?",
                            (revision, expires, ref),
                        )
                    if not db.execute(
                        "SELECT 1 FROM withdrawn WHERE tag=? AND revision=?", (ref, revision)
                    ).fetchone():
                        changes.append(
                            (ref, Snapshot(provider, serial, kind, revision, True, expires))
                        )
        counts = {"confirmed": 0, "pending": 0}
        for ref, change in changes:
            key = self._tag(["withdraw", ref, change.revision])
            try:
                confirmed = publish(change, key) == key
            except (ConnectionError, TimeoutError):
                confirmed = False
            if confirmed:
                with closing(sqlite3.connect(self.path)) as db, db:
                    db.execute(
                        "INSERT OR IGNORE INTO withdrawn VALUES(?,?)", (ref, change.revision)
                    )
            counts["confirmed" if confirmed else "pending"] += 1
        return counts
