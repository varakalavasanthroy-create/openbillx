"""Volatile, synthetic consent and reconciliation. No credentials or transport."""

import re
import secrets
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from threading import Lock
from typing import Callable, Protocol

ACCOUNTS = frozenset({"A", "B"})
START = date(2026, 4, 1)
END = date(2026, 4, 30)
WINDOWS = {"month": START, "second-half": date(2026, 4, 16)}
PURPOSE = "Review synthetic collections"
RECIPIENT = "Demo shop"
LIFETIME = timedelta(minutes=5)
LIMIT = 12


class Denied(ValueError):
    """Safe, fixed message for user-facing explanations."""


@dataclass(frozen=True)
class Consent:
    id: str
    subject: str
    accounts: frozenset[str]
    start: date
    end: date
    created: datetime
    expires: datetime
    purpose: str = PURPOSE
    recipient: str = RECIPIENT


@dataclass(frozen=True)
class Entry:
    account: str
    event: str
    reference: str
    booked: date
    minor: int
    currency: str = "INR"


class StatementSource(Protocol):
    def fetch(self, consent: Consent) -> tuple[Entry, ...]:
        """Return the complete authorized snapshot or fail without a partial result."""
        ...


TEA = Entry("A", "S001", "T101", START, 12345)
BOOK = Entry("B", "S002", "T102", END, 8000)
EXPECTED = {("A", "T101"): 12345, ("B", "T102"): 8000, ("A", "T103"): 850}
EXAMPLES = (
    TEA,
    TEA,  # identical redelivery
    BOOK,
    Entry("A", "S003", "T103", END, 849),
    Entry("B", "S004", "T104", END, 900),
)


class SyntheticSource:
    """No live adapter or configurable endpoint."""

    def fetch(self, consent: Consent) -> tuple[Entry, ...]:
        return tuple(
            row
            for row in EXAMPLES
            if row.account in consent.accounts and consent.start <= row.booked <= consent.end
        )


def validate(rows, grant):
    if type(rows) is not tuple or len(rows) > 100:
        raise Denied("The source returned an invalid batch.")
    for entry in rows:
        if (
            type(entry) is not Entry
            or type(entry.account) is not str
            or entry.account not in grant.accounts
            or type(entry.booked) is not date
            or not grant.start <= entry.booked <= grant.end
            or type(entry.minor) is not int
            or not 0 < entry.minor <= 10**10
            or entry.currency != "INR"
            or not all(
                type(value) is str and re.fullmatch(r"[A-Z0-9]{1,24}", value)
                for value in (entry.event, entry.reference)
            )
        ):
            raise Denied("The source returned invalid or out-of-scope entries.")


class Review:
    """One synthetic subject. Never writes to an invoice, wallet or journal."""

    def __init__(
        self,
        source: StatementSource,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ):
        self.source = source
        self.now = now
        self.lock = Lock()
        self.subject = secrets.token_hex(12)
        self.grant: Consent | None = None
        self.history: list[dict] = []
        self.events: dict[str, Entry] = {}
        self.conflicts: set[tuple[str, str]] = set()
        self.reviewed: set[tuple[str, str]] = set()
        self.state = "No consent"
        self.uses = 0
        self.busy = False

    def _log(self, action):
        self.history.append({"at": self.now().isoformat(), "action": action})
        self.history = self.history[-30:]

    def _clear(self, reason):
        self.grant = None
        self.events.clear()
        self.conflicts.clear()
        self.reviewed.clear()
        self.state = reason
        self.uses = 0
        self._log(reason)

    def _expire(self):
        if self.grant and self.now() >= self.grant.expires:
            self._clear("Expired")

    def expire(self):
        with self.lock:
            self._expire()

    def _active(self, grant_id):
        self._expire()
        if not self.grant or self.grant.id != grant_id:
            raise Denied("Consent is absent, changed or expired. Check the current scope.")
        return self.grant

    def approve(self, accounts: frozenset[str], window: str):
        with self.lock:
            self._expire()
            if self.grant:
                raise Denied("Withdraw the current consent before approving a new one.")
            if not accounts or not accounts <= ACCOUNTS or window not in WINDOWS:
                raise Denied("Choose at least one demo account and a valid date range.")
            now = self.now()
            self.grant = Consent(
                secrets.token_hex(16),
                self.subject,
                frozenset(accounts),
                WINDOWS[window],
                END,
                now,
                now + LIFETIME,
            )
            self.state = "Active"
            self._log("Consent approved")
            return self.grant.id

    def withdraw(self, grant_id: str, account: str | None = None):
        with self.lock:
            old = self._active(grant_id)
            if account is not None and account not in old.accounts:
                raise Denied("That account is outside this consent.")
            remaining = old.accounts - {account} if account else frozenset()
            uses = self.uses
            self._clear("Withdrawn")
            if remaining:
                # Discard all old results. A new scope cannot extend the time or use limit.
                self.grant = Consent(
                    secrets.token_hex(16),
                    self.subject,
                    remaining,
                    old.start,
                    old.end,
                    self.now(),
                    old.expires,
                )
                self.uses = uses
                self.state = "Active"
                self._log("Scope reduced. Refresh the remaining account.")

    def refresh(self, grant_id: str):
        with self.lock:
            grant = self._active(grant_id)
            if self.busy or self.uses >= LIMIT:
                raise Denied("A refresh is running or this consent reached its access limit.")
            self.busy = True
            self.uses += 1
            self._log("Statement requested")
        try:
            # No lock during source I/O. Withdrawal must be able to win while waiting.
            try:
                entries = self.source.fetch(grant)
            except (ConnectionError, TimeoutError, OSError):
                raise Denied("Source unavailable. No automatic retry.") from None
            with self.lock:
                self._active(grant.id)
                validate(entries, grant)
                known = {(r.account, r.reference): r.event for r in self.events.values()}
                for row in entries:
                    key = row.account, row.reference
                    previous = self.events.get(row.event)
                    if previous is not None and previous != row:
                        self.conflicts.update({key, (previous.account, previous.reference)})
                    if key in known and known[key] != row.event:
                        self.conflicts.add(key)
                    self.events.setdefault(row.event, row)
                    known.setdefault(key, row.event)
                self.reviewed.difference_update(self.conflicts)
                self._log("Statement checked")
        except Denied:
            with self.lock:
                self._expire()
                if self.grant == grant:
                    self._log("Refresh rejected")
            raise
        finally:
            with self.lock:
                self.busy = False

    def _rows(self):
        rows = {}
        for entry in self.events.values():
            key = entry.account, entry.reference
            expected = EXPECTED.get(key)
            if key in self.conflicts:
                status = "Conflicting entries"
            elif expected is None:
                status = "No collection"
            elif entry.minor != expected:
                status = "Amount differs"
            elif key in self.reviewed:
                status = "Reviewed"
            else:
                status = "Match"
            rows[key] = dict(
                account=entry.account,
                reference=entry.reference,
                amount=entry.minor,
                expected=expected,
                status=status,
            )
        return rows

    def confirm(self, grant_id: str, account: str, reference: str):
        with self.lock:
            self._active(grant_id)
            key = account, reference
            row = self._rows().get(key)
            if self.busy or not row or row["status"] not in ("Match", "Reviewed"):
                raise Denied("Only an exact match can be reviewed after refresh finishes.")
            if key not in self.reviewed:
                self.reviewed.add(key)
                self._log("Match reviewed")

    def view(self):
        with self.lock:
            self._expire()
            grant = self.grant
            return {
                "synthetic": True,
                "state": self.state,
                "purpose": PURPOSE,
                "recipient": RECIPIENT,
                "uses": self.uses,
                "limit": LIMIT,
                "grant": None
                if grant is None
                else {
                    "id": grant.id,
                    "accounts": sorted(grant.accounts),
                    "start": grant.start.isoformat(),
                    "end": grant.end.isoformat(),
                    "created": grant.created.isoformat(),
                    "expires": grant.expires.isoformat(),
                },
                "rows": list(self._rows().values()),
                "history": list(self.history),
            }
