"""Exercise the sealed queue and CLI in a temporary directory on each desktop OS."""

import json
import os
import secrets
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx
from cryptography.fernet import Fernet, InvalidToken

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "services" / "pos-agent"))
import paired

FOLDER = Path(__file__).resolve().parents[1] / "services" / "pos-agent"


class PairedFiles(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.work = Path(home.name).resolve()
        self.db = self.work / "paired.sqlite"
        self.sale = self.work / "sale.json"
        self.tenant, self.shop, self.actor, self.device, self.product = [
            secrets.token_hex(16) for _ in range(5)
        ]
        self.key = Fernet.generate_key().decode()
        self.session = secrets.token_urlsafe(40)
        self.credential = secrets.token_urlsafe(40)
        self.code = secrets.token_urlsafe(40)
        self.sale.write_text(
            json.dumps(
                {
                    "source_event_id": "private-source",
                    "sale": {
                        "store_id": self.shop,
                        "lines": [{"product_id": self.product, "quantity": "1"}],
                    },
                }
            )
        )
        self.state = dict(
            base="https://shop.example.test",
            device_id=self.device,
            actor_id=self.actor,
            tenant_id=self.tenant,
            store_id=self.shop,
            credential=self.credential,
            sales={},
            quarantine=[],
        )

    def cli(self, *args, expected=0):
        result = subprocess.run(
            [
                sys.executable,
                str(FOLDER / "paired.py"),
                "--database",
                str(self.db),
                *map(str, args),
            ],
            env={
                **os.environ,
                "OPENBILLX_QUEUE_KEY": self.key,
                "GROVE_ACCESS_TOKEN": self.session,
                "OPENBILLX_PAIRING_CODE": self.code,
            },
            cwd=self.work,
            capture_output=True,
            timeout=30,
        )
        for secret in (
            self.session,
            self.shop,
            self.credential,
            self.product,
            self.key,
            self.code,
            "private-source",
        ):
            self.assertNotIn(secret.encode(), result.stdout + result.stderr)
        self.assertEqual(result.returncode, expected)
        return json.loads(result.stdout) if result.stdout else {}

    def test_pair_quarantine_correct_deduplicate_sync_and_retire(self):
        fixture = self
        calls = []

        class Responses(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                auth = self.headers["Authorization"]
                if self.path == "/api/v1/me" and auth == "Bearer " + fixture.session:
                    return self.reply(
                        {
                            "user": {"id": fixture.actor},
                            "memberships": [
                                {
                                    "tenant_id": fixture.tenant,
                                    "role": "cashier",
                                    "store_ids": None,
                                }
                            ],
                        }
                    )
                if (
                    self.path == "/api/v1/stores?limit=2"
                    and auth == "Bearer " + fixture.session
                    and self.headers["X-Tenant"] == fixture.tenant
                ):
                    return self.reply([{"id": fixture.shop}])
                if self.path == "/api/v1/device/store" and auth == "Bearer " + fixture.credential:
                    return self.reply(
                        {
                            "device_id": fixture.device,
                            "tenant_id": fixture.tenant,
                            "store_id": fixture.shop,
                        }
                    )
                self.send_error(403)

            def do_POST(self):
                auth = self.headers["Authorization"]
                if self.path == "/api/v1/auth/device" and auth == "Bearer " + fixture.code:
                    return self.reply({"scope": "store:read", "access_token": fixture.credential})
                if (
                    self.path == "/api/v1/devices/" + fixture.device + "/checkout"
                    and auth == "Bearer " + fixture.session
                    and self.headers["X-Device-Credential"] == fixture.credential
                    and self.headers["X-Tenant"] == fixture.tenant
                    and self.headers["X-Checkout-Actor"] == fixture.actor
                ):
                    payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                    if payload["store_id"] == fixture.shop:
                        calls.append(self.headers["Idempotency-Key"])
                        return self.reply(
                            dict(
                                id=secrets.token_hex(16),
                                tenant_id=fixture.tenant,
                                actor_id=fixture.actor,
                                store_id=fixture.shop,
                                idempotency_key=calls[-1],
                            ),
                            201,
                        )
                self.send_error(403)

            def reply(self, data, status=200):
                body = json.dumps(data).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        server = ThreadingHTTPServer(("127.0.0.1", 0), Responses)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join, 5)
        self.addCleanup(server.shutdown)
        base = "http://127.0.0.1:" + str(server.server_port)
        args = ("--base-url", base, "--tenant", self.tenant, "--store", self.shop)
        self.assertTrue(self.cli("--pair", *args)["paired"])
        self.cli("--pair", *args, expected=1)
        bad = self.work / "rejected.csv"
        bad.write_bytes(b"private-source,unrecognized")
        (digest,) = self.cli("--file", bad, expected=1)["rejected"]
        self.assertEqual(self.cli("--file", self.sale, "--correct", digest)["rejected"], [])
        self.assertEqual(self.cli("--file", self.sale)["counts"], {"pending": 1})
        self.cli("--retire", expected=1)
        self.assertEqual(self.cli("--sync")["counts"], {"acknowledged": 1})
        self.assertEqual(self.cli("--sync")["counts"], {"acknowledged": 1})
        self.assertEqual(len(calls), 1)
        self.assertFalse(self.cli("--retire")["paired"])
        raw = self.db.read_bytes()
        for secret in (
            self.session,
            self.key,
            self.credential,
            self.shop,
            self.product,
            "private-source",
        ):
            self.assertNotIn(secret.encode(), raw)
        self.key = Fernet.generate_key().decode()
        self.cli(expected=1)

    def test_quarantine_never_replaces_a_queued_payload(self):
        self.assertTrue(paired.import_file(self.state, self.sale))
        original = paired.encode(self.state["sales"])
        data = json.loads(self.sale.read_text())
        data["sale"]["lines"][0]["quantity"] = "5"
        self.sale.write_text(json.dumps(data))
        self.assertFalse(paired.import_file(self.state, self.sale))
        self.assertEqual(original, paired.encode(self.state["sales"]))
        data["sale"]["store_id"] = secrets.token_hex(16)
        self.sale.write_text(json.dumps(data))
        self.assertFalse(paired.import_file(self.state, self.sale, self.state["quarantine"][0]))
        self.assertEqual(len(self.state["quarantine"]), 2)

    def test_bounded_retries_conflicts_and_invalid_ack(self):
        paired.import_file(self.state, self.sale)
        (item,) = self.state["sales"].values()
        calls = []

        def reject(req):
            calls.append(req.headers["Idempotency-Key"])
            return httpx.Response([201, 429, 503, 408, 502, 504][len(calls) - 1], json={})

        with httpx.Client(transport=httpx.MockTransport(reject)) as client:
            for i in range(paired.TRIES):
                now = item["due"]
                self.assertFalse(paired.deliver(self.state, client, self.session, now))
                self.assertFalse(paired.deliver(self.state, client, self.session, now + 1))
                self.assertEqual(item["due"] - now, 30 * 2**i)
            self.assertFalse(paired.deliver(self.state, client, self.session, 10**9))
        self.assertEqual(len(set(calls)), 1)
        self.assertEqual(item["state"], "paused")
        item.update(state="pending", tries=0, due=0)
        with httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(409))) as client:
            self.assertFalse(paired.deliver(self.state, client, self.session, 5000))
        self.assertEqual(item["state"], "review")

    def test_only_original_location_and_secure_origin_accepted(self):
        for value in (
            "http://remote.example",
            "https://host.test/path",
            "https://name@host.test",
            "https://host.test?search",
            "http://127.0.0.1:8#other",
        ):
            with self.assertRaises(ValueError):
                paired.origin(value)
        with self.assertRaises(ValueError):
            paired.pair(
                self.state,
                None,
                "https://other.example.test",
                self.tenant,
                self.shop,
                self.code,
                self.session,
                True,
            )

        for assigned in (None, [], [secrets.token_hex(16)]):

            def deny_unassigned(req):
                self.assertEqual(req.method, "GET", "Do not consume the pairing code")
                self.assertEqual(req.headers["authorization"], "Bearer " + self.session)
                if req.url.path == "/api/v1/me":
                    return httpx.Response(
                        200,
                        json={
                            "user": {"id": self.actor},
                            "memberships": [
                                {"tenant_id": self.tenant, "role": "manager", "store_ids": assigned}
                            ],
                        },
                    )
                self.assertIsNone(assigned)
                self.assertEqual(req.url.path, "/api/v1/stores")
                self.assertEqual(req.headers["x-tenant"], self.tenant)
                return httpx.Response(200, json=[{"id": self.shop}, {"id": secrets.token_hex(16)}])

            original = self.state.copy()
            with httpx.Client(transport=httpx.MockTransport(deny_unassigned)) as link:
                with self.assertRaisesRegex(ValueError, "checkout permission"):
                    paired.pair(
                        self.state,
                        link,
                        self.state["base"],
                        self.tenant,
                        self.shop,
                        self.code,
                        self.session,
                        True,
                    )
            self.assertEqual(original, self.state)

    def test_modified_ciphertext_fails_closed(self):
        with closing(sqlite3.connect(self.db)) as db:
            db.execute("CREATE TABLE vault(slot INTEGER PRIMARY KEY,sealed BLOB)")
            f = Fernet(self.key.encode())
            blob = f.encrypt(paired.encode(self.state))
            db.execute("INSERT INTO vault VALUES(1,?)", (blob[:-7] + b"invalid",))
            db.commit()
            with self.assertRaises(InvalidToken), paired.transaction(db, f):
                self.fail("Accepted corrupt state")


if __name__ == "__main__":
    unittest.main()
