"""Exercise the merchant's CLI using a private folder and no network services."""

import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

AGENT = Path(__file__).resolve().parents[1] / "services" / "pos-agent" / "agent.py"
HEADER = b"source_event_id,store_id,product_id,quantity,price_minor,tax_bps,tax_inclusive,place_of_supply,tender\n"
SALE = (
    HEADER
    + b"unique-event-7,S,A,2,2300,0,false,36,cash\nunique-event-7,S,B,1.5,200,500,true,36,cash\n"
)
PRINT = b"\x1b@OpenBillX test sale v1\n" + SALE + b"\x1dV\x00"


class FileAgent(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.work = Path(home.name).resolve()
        self.folder = self.work / "Till exports"
        self.folder.mkdir()
        self.db = self.work / "private.sqlite"

    def run_cli(self, *args, expected=0):
        result = subprocess.run(
            [sys.executable, str(AGENT), *map(str, args)],
            cwd=self.work,
            capture_output=True,
            timeout=30,
            env={k: v for k, v in os.environ.items() if k != "GROVE_ACCESS_TOKEN"},
        )
        self.assertEqual(result.returncode, expected, result.stderr)
        for secret in (b"private-person", b"unique-event", b"Traceback"):
            self.assertNotIn(secret, result.stdout + result.stderr)
        return [json.loads(line) for line in result.stdout.splitlines()]

    def drop(self, expected=0):
        return self.run_cli("--database", self.db, "--drop", self.folder, expected=expected)[0]

    def test_explicit_drop_replay_and_quarantine(self):
        valid = self.folder / "1.ready.csv"
        valid.write_bytes(b"\xef\xbb\xbf" + SALE.replace(b"\n", b"\r\n"))
        (self.folder / "2.csv").write_bytes(b"unfinished")
        nested = self.folder / "other"
        nested.mkdir()
        (nested / "3.ready.csv").write_bytes(b"ignored")
        bad = self.folder / "private-person.ready.json"
        bad.write_text('{"private-person":"broken"}', encoding="utf8")
        self.assertEqual(self.drop(2), {"queued": 1, "duplicates": 0, "rejected": 1})
        self.assertEqual(self.drop(2), {"queued": 0, "duplicates": 1, "rejected": 1})
        bad.write_text(
            json.dumps(
                {
                    "source_event_id": "new",
                    "sale": {"store_id": "S", "lines": [{"product_id": "A", "quantity": 1}]},
                }
            )
        )
        self.assertEqual(self.drop(), {"queued": 1, "duplicates": 1, "rejected": 0})
        valid.write_bytes(SALE.replace(b",2,", b",3,"))
        self.assertEqual(self.drop(2), {"queued": 0, "duplicates": 1, "rejected": 1})
        with closing(sqlite3.connect(self.db)) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM quarantine").fetchone()[0], 2)
            rows = db.execute("SELECT payload,state FROM queue ORDER BY rowid").fetchall()
            self.assertEqual([r[1] for r in rows], ["pending", "pending"])
            self.assertEqual(json.loads(rows[0][0])["lines"][0]["quantity"], "2")
        self.assertNotIn(b"private-person", self.db.read_bytes())
        if os.name == "posix":
            self.assertEqual(self.db.stat().st_mode & 0o777, 0o600)

    def test_print_preview_cannot_write_or_send(self):
        fixture = self.work / "private-person.bin"
        fixture.write_bytes(PRINT)
        self.assertEqual(self.run_cli("--test-print", fixture), [{"fixture_lines": 2, "queued": 0}])
        for flags in (["--sync"], ["--file", fixture], ["--database", self.db]):
            self.run_cli("--test-print", fixture, *flags, expected=2)
        for invalid in (
            PRINT[:-1],
            PRINT.replace(b"unique", b"\x1bpunique"),
            b"X" + PRINT,
            PRINT + PRINT,
            PRINT.replace(b"500,", b"99999,"),
        ):
            fixture.write_bytes(invalid)
            self.run_cli("--test-print", fixture, expected=1)
        self.assertEqual(set(self.work.iterdir()), {fixture, self.folder})

    def test_reject_bad_checkout_without_changing_queue(self):
        sale = {"store_id": "S", "lines": [{"product_id": "A", "quantity": 1}]}
        changes = [
            {"store_id": " S"},
            {"tender": "paid"},
            {"place_of_supply": 123},
            {"lines": sale["lines"] * 2},
            {"customer_id": []},
            {"extra": "private-person"},
        ]
        line_changes = [
            {"quote": {"price_minor": -1, "tax_bps": 0, "tax_inclusive": False}},
            {"quantity": "0"},
            {"discount_minor": True},
            {"extra": 1},
        ]
        changes.extend({"lines": [sale["lines"][0] | update]} for update in line_changes)
        for i, update in enumerate(changes):
            (self.folder / f"{i}.ready.json").write_text(
                json.dumps({"source_event_id": "unique-event", "sale": sale | update})
            )
        (self.folder / "duplicate.ready.json").write_bytes(
            b'{"source_event_id":"a","source_event_id":"b","sale":{"store_id":"S","lines":[{"product_id":"A","quantity":1}]}}'
        )
        (self.folder / "file.ready.csv").write_bytes(b"x" * (1024 * 1024 + 1))
        self.assertEqual(self.drop(2), {"queued": 0, "duplicates": 0, "rejected": len(changes) + 2})
        self.assertEqual(self.run_cli("--database", self.db), [{}])

    def test_queue_separation_and_file_limits(self):
        sample = self.folder / "sale.ready.csv"
        sample.write_bytes(SALE)
        self.run_cli("--file", sample, "--database", sample, expected=1)
        self.run_cli("--drop", self.folder, "--database", self.folder / "test.sqlite", expected=1)
        self.assertEqual(sample.read_bytes(), SALE)
        for n in range(100):
            (self.folder / f"{n}.ready.csv").write_bytes(SALE)
        self.run_cli("--drop", self.folder, "--database", self.db, expected=1)
        self.assertEqual(self.run_cli("--database", self.db), [{}])
        self.assertEqual(self.run_cli("--file", sample, "--database", self.db), [{"pending": 1}])

    def test_links_cannot_redirect_input_or_queue(self):
        sample = self.work / "secret.csv"
        sample.write_bytes(SALE)
        if os.name == "nt":
            # Windows symlinks can require Developer Mode or an administrator.
            (self.folder / "selected.ready.csv").hardlink_to(sample)
        else:
            (self.folder / "selected.ready.csv").symlink_to(sample)
        self.assertEqual(self.drop(2), {"queued": 0, "duplicates": 0, "rejected": 1})
        link = self.work / "queue-link"
        link.hardlink_to(sample)
        self.run_cli("--database", link, expected=1)
        self.assertEqual(sample.read_bytes(), SALE)


if __name__ == "__main__":
    unittest.main()
