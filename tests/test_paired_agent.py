"""Exercise the encrypted local queue against the real in-process checkout endpoint."""

import json
import sys
from pathlib import Path
from urllib.parse import urlsplit

import httpx
import pytest
from cryptography.fernet import Fernet, InvalidToken
from test_engagement import request
from test_identity_scope import scoped as scoped
from test_provisioning import enroll, keyed

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "services" / "pos-agent"))
import paired


def check_pairing(client, shop, tmp_path, monkeypatch):
    h, store, _, sale = shop
    tenant = store["tenant_id"]
    h = {**h, "X-Tenant": tenant}
    device, token = enroll(client, h, store["id"])
    base = "https://store.example.test"
    account = h["Authorization"].removeprefix("Bearer ")
    file = tmp_path / "receipt.json"
    file.write_text(json.dumps({"source_event_id": "event-001", "sale": sale}))
    work = tmp_path / "pending.sqlite"
    secret = Fernet.generate_key().decode()
    monkeypatch.setenv("OPENBILLX_QUEUE_KEY", secret)
    responses = []

    def transfer(req):
        assert str(req.url).startswith(base + "/api/v1/")
        r = client.request(
            req.method, urlsplit(str(req.url)).path, headers=dict(req.headers), content=req.content
        )
        if req.url.path.endswith("/checkout"):
            responses.append(r)
            if len(responses) == 1:
                raise httpx.ReadTimeout("Acknowledgement lost")
        return httpx.Response(r.status_code, content=r.content)

    with httpx.Client(transport=httpx.MockTransport(transfer), trust_env=False) as link:
        with paired.vault(work, True) as connection, paired.transaction(*connection) as state:
            paired.pair(state, link, base, tenant, store["id"], token, account)
            raw_credential = state["credential"]
            assert state["device_id"] == device
            assert paired.import_file(state, file)
        saved = work.read_bytes()
        for x in (
            secret,
            token,
            account,
            raw_credential,
            store["id"],
            sale["lines"][0]["product_id"],
        ):
            assert x.encode() not in saved
        monkeypatch.setenv("OPENBILLX_QUEUE_KEY", Fernet.generate_key().decode())
        with (
            pytest.raises(InvalidToken),
            paired.vault(work) as connection,
            paired.transaction(*connection),
        ):
            pytest.fail("wrong key accepted")
        monkeypatch.setenv("OPENBILLX_QUEUE_KEY", secret)
        with paired.vault(work) as connection, paired.transaction(*connection) as state:
            assert not paired.deliver(state, link, account, 1)
        assert responses[0].status_code == 201
        assert set(responses[0].json()) == {
            "id",
            "tenant_id",
            "store_id",
            "actor_id",
            "idempotency_key",
            "replayed",
        }
        with paired.vault(work) as connection, paired.transaction(*connection) as state:
            assert not paired.deliver(state, link, account, 30)
            assert len(responses) == 1
            assert paired.deliver(state, link, account, 31)
            assert responses[1].json()["id"] == responses[0].json()["id"]
            assert responses[1].json()["replayed"]
            assert next(iter(state["sales"].values()))["state"] == "acknowledged"
            headers = responses[0].request.headers
            # Use the original proof with a different operator and with a different store.
            wrong = {
                "Authorization": h["Authorization"],
                "X-Tenant": tenant,
                "X-Device-Credential": raw_credential,
                "Idempotency-Key": headers["idempotency-key"],
                "X-Checkout-Actor": "d" * 32,
            }
            route = "devices/" + device + "/checkout"
            request(client, wrong, route, sale, 403)
            branch = request(client, h, "stores", {"name": "Branch"}, 201)
            request(
                client,
                {**wrong, "X-Checkout-Actor": state["actor_id"]},
                route,
                {**sale, "store_id": branch["id"]},
                403,
            )
            denied = {
                **wrong,
                "X-Checkout-Actor": state["actor_id"],
                "Authorization": "Bearer " + raw_credential,
            }
            request(client, denied, route, sale, 401)
            request(client, keyed(h, "retire"), "devices/" + device, method="DELETE")
            file.write_text(json.dumps({"source_event_id": "event-002", "sale": sale}))
            assert paired.import_file(state, file)
            assert not paired.deliver(state, link, account, 240)
            assert responses[-1].status_code == 403
            assert sum(item["state"] == "pending" for item in state["sales"].values()) == 1
        assert len(request(client, h, "invoices")) == 1
        assert request(client, h, "accounting/trial-balance")["balanced"]


def test_encrypted_agent_lost_ack_and_terminal_device_revocation(
    client, shop, tmp_path, monkeypatch
):
    check_pairing(client, shop, tmp_path, monkeypatch)


def test_device_person_and_store_proof_under_restricted_role(
    client, scoped, shop, tmp_path, monkeypatch
):
    check_pairing(client, shop, tmp_path, monkeypatch)
