"""Local processor withdrawal rehearsal. No personal data or erasure operations."""

import hashlib
import re
import sqlite3
from collections.abc import Mapping
from typing import Protocol


class Processor(Protocol):
    def withdraw(self, *, receipt: str, purpose: str, channel: str, key: str) -> str:
        """Return the same idempotency key only after recording the withdrawal."""
        ...


def token(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9._-]{1,96}", value):
        raise ValueError("Expected opaque reference")
    return value


class PolicyReceipts:
    """One private SQLite database per merchant, with immutable notice evidence."""

    def __init__(self, path, tenant: str, processors: Mapping[str, Processor]):
        self.tenant = token(tenant)
        self.processors = {token(k): v for k, v in processors.items()}
        if not self.processors:
            raise ValueError("Choose processors before recording policy receipts")
        self.db = sqlite3.connect(path, timeout=5)
        self.db.executescript("""
          CREATE TABLE IF NOT EXISTS scope(singleton INTEGER PRIMARY KEY CHECK(singleton=1),
            tenant TEXT NOT NULL, processors TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS notices(seq INTEGER PRIMARY KEY, receipt TEXT UNIQUE NOT NULL,
            customer TEXT NOT NULL, purpose TEXT NOT NULL, channel TEXT NOT NULL,
            decision INTEGER NOT NULL, version TEXT NOT NULL, notice_digest TEXT NOT NULL,
            basis TEXT NOT NULL, recorded INTEGER NOT NULL);
          CREATE TRIGGER IF NOT EXISTS immutable_notices BEFORE UPDATE ON notices
            BEGIN SELECT RAISE(ABORT, 'immutable notice'); END;
          CREATE TRIGGER IF NOT EXISTS preserve_notices BEFORE DELETE ON notices
            BEGIN SELECT RAISE(ABORT, 'immutable notice'); END;
          CREATE TABLE IF NOT EXISTS withdrawals(receipt TEXT NOT NULL, processor TEXT NOT NULL,
            state TEXT NOT NULL DEFAULT 'pending', failures INTEGER NOT NULL DEFAULT 0,
            retry_at INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(receipt, processor));
        """)
        scope = (self.tenant, ",".join(sorted(self.processors)))
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO scope VALUES(1,?,?)", scope)
            found = self.db.execute("SELECT tenant,processors FROM scope").fetchone()
        if found != scope:
            self.db.close()
            raise PermissionError("Review the processor register before changing scope")

    def record(self, event, *, channel, notice: bytes, observed_at: int):
        if event["tenant_id"] != self.tenant:
            raise PermissionError("Wrong controller")
        if channel not in {"email", "sms", "whatsapp", "push"}:
            raise ValueError("Unknown channel")
        purpose = event["purpose"]
        if purpose not in {"receipt_delivery", "marketing"} or type(event["granted"]) is not bool:
            raise ValueError("Invalid decision")
        if (
            not isinstance(notice, bytes)
            or not notice
            or type(observed_at) is not int
            or observed_at < 1
        ):
            raise ValueError("Record exact notice bytes and observation time")
        # No basis other than affirmative consent is supported for these optional purposes.
        receipt = token(event["id"])
        fields = (
            receipt,
            token(event["customer_id"]),
            purpose,
            channel,
            int(event["granted"]),
            token(event["policy_version"]),
            hashlib.sha256(notice).hexdigest(),
            "consent",
        )
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            prior = self.db.execute("SELECT * FROM notices WHERE receipt=?", (receipt,)).fetchone()
            if prior:
                if prior[1:-1] != fields:
                    raise ValueError("Conflicting receipt")
                return "duplicate"
            self.db.execute(
                "INSERT INTO notices VALUES(NULL,?,?,?,?,?,?,?,?,?)", (*fields, observed_at)
            )
            if not event["granted"]:
                self.db.executemany(
                    "INSERT INTO withdrawals(receipt, processor) VALUES(?,?)",
                    [(receipt, name) for name in self.processors],
                )
        return "recorded"

    def propagate(self, now: int) -> dict[str, int]:
        rows = self.db.execute(
            """
            SELECT receipt, processor, purpose, channel, failures FROM withdrawals JOIN notices
            USING(receipt) WHERE state='pending' AND retry_at<=? ORDER BY seq,processor LIMIT 100
        """,
            (now,),
        ).fetchall()
        for receipt, name, purpose, channel, failures in rows:
            key = hashlib.sha256(f"{self.tenant}:{name}:{receipt}".encode()).hexdigest()
            try:
                response = self.processors[name].withdraw(
                    receipt=receipt, purpose=purpose, channel=channel, key=key
                )
            except (TimeoutError, ConnectionError):
                response = None
            state = "confirmed" if response == key else "pending" if failures < 2 else "dead_letter"
            with self.db:
                self.db.execute(
                    """
                    UPDATE withdrawals SET state=?, failures=failures+?, retry_at=?
                    WHERE receipt=? AND processor=? AND failures=? AND state='pending'
                """,
                    (
                        state,
                        int(response != key),
                        now + (30, 120, 600)[failures],
                        receipt,
                        name,
                        failures,
                    ),
                )
        return dict(self.db.execute("SELECT state,count(*) FROM withdrawals GROUP BY state"))
