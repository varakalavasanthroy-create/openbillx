"""Verify an opt-in Meta status feed without exposing a webhook or dispatching messages."""

import hashlib
import hmac
import json
import re
import sqlite3

from grove.payment_providers import unique


class StatusInbox:
    """Bind each outbound provider identifier to one phone ID and authorized purpose.

    All state transitions run in the same SQLite transaction as replay protection.
    No recipient number, body or template parameter is persisted.
    """

    def __init__(self, database, phone_id: str, app_secret: bytes):
        if not re.fullmatch("[0-9]{5,24}", phone_id) or len(app_secret) < 32:
            raise ValueError("Provide an app secret and phone number ID")
        self._phone = phone_id
        self._key = app_secret
        self.db = sqlite3.connect(database, timeout=5)
        self.db.execute("""CREATE TABLE IF NOT EXISTS callbacks (
            phone TEXT NOT NULL, message TEXT NOT NULL, purpose TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'accepted', updated INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY(phone, message))""")

    def close(self):
        self.db.close()

    def bind(self, message_id: str, purpose: str, *, consent: bool):
        if consent is not True or purpose not in {"receipt_delivery", "marketing"}:
            raise PermissionError("Bind only approved messages")
        if not re.fullmatch(r"wamid\.[A-Za-z0-9_=+/-]{5,240}", message_id):
            raise ValueError("Invalid message ID")
        with self.db:
            self.db.execute(
                "INSERT INTO callbacks(phone, message, purpose) VALUES (?, ?, ?)",
                (self._phone, message_id, purpose),
            )

    def consume(self, body: bytes, signature: str, now: int):
        if not 1 <= len(body) <= 65536:
            raise ValueError("Invalid event size")
        expected = "sha256=" + hmac.digest(self._key, body, hashlib.sha256).hex()
        if not signature.isascii() or not hmac.compare_digest(expected, signature):
            raise PermissionError("Invalid callback signature")
        try:
            envelope = json.loads(body.decode(), object_pairs_hook=unique)
            if envelope["object"] != "whatsapp_business_account":
                raise ValueError("Not a WhatsApp event")
            events = []
            for entry in envelope["entry"]:
                for change in entry["changes"]:
                    value = change["value"]
                    if (
                        change["field"] != "messages"
                        or value["messaging_product"] != "whatsapp"
                        or value["metadata"]["phone_number_id"] != self._phone
                    ):
                        raise PermissionError("Different sender or channel")
                    events.extend(value["statuses"])
            if not 1 <= len(events) <= 100:
                raise ValueError("Invalid batch size")
            with self.db:
                self.db.execute("BEGIN IMMEDIATE")
                return [self._apply(event, now) for event in events]
        except (KeyError, TypeError, RecursionError) as exc:
            raise ValueError("Malformed provider status") from exc

    def _apply(self, event, now):
        message, status, stamp = event["id"], event["status"], event["timestamp"]
        rank = {"accepted": 0, "sent": 1, "delivered": 2, "read": 3, "failed": 4}
        if (
            not isinstance(message, str)
            or not isinstance(stamp, str)
            or not re.fullmatch("[0-9]{1,12}", stamp)
            or abs(int(stamp) - now) > 300
            or status not in rank
            or status == "accepted"
        ):
            raise ValueError("Stale or invalid status")
        row = self.db.execute(
            "SELECT status,updated FROM callbacks WHERE phone=? AND message=?",
            (self._phone, message),
        ).fetchone()
        if row is None:
            raise PermissionError("Unknown provider message")
        prior, updated = row
        if (
            updated > int(stamp)
            or rank[status] <= rank[prior]
            or (status == "failed" and prior in ("delivered", "read"))
        ):
            return "ignored"
        self.db.execute(
            "UPDATE callbacks SET status=?, updated=? WHERE phone=? AND message=?",
            (status, int(stamp), self._phone, message),
        )
        return status
