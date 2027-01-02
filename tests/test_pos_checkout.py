"""Pass the actual file-agent requests to the in-process API and lose an acknowledgement."""

import importlib.util
import json
import sqlite3
from contextlib import closing
from pathlib import Path

import httpx
import pytest


def test_file_drop_lost_ack_replay_and_revoked_session(tmp_path, client, shop, monkeypatch):
    path = Path(__file__).parents[1] / "services/pos-agent/agent.py"
    spec = importlib.util.spec_from_file_location("pos_agent", path)
    agent = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(agent)
    auth, store, product, _ = shop
    tenant = client.get("/api/v1/me", headers=auth).json()["memberships"][0]["tenant_id"]
    token = auth["Authorization"].removeprefix("Bearer ")
    rice = client.post(
        "/api/v1/products", headers=auth, json={"name": "Rice", "sku": "RICE", "price_minor": 2500}
    ).json()
    assert (
        client.post(
            "/api/v1/inventory/adjust",
            headers=auth,
            json={
                "store_id": store["id"],
                "product_id": rice["id"],
                "quantity": "3",
                "reason": "Opening stock",
            },
        ).status_code
        == 201
    )
    drop = tmp_path / "drop"
    drop.mkdir()
    f = drop / "receipt.ready.csv"
    body = (
        ",".join(agent.COLUMNS)
        + "\n"
        + f"till-001,{store['id']},{product['id']},1,10001,1800,false,36,cash\n"
        + f"till-001,{store['id']},{rice['id']},2,2500,0,false,36,cash\n"
    )
    f.write_text(body)
    database = tmp_path / "private.sqlite"
    with closing(sqlite3.connect(database)) as queue:
        queue.execute("CREATE TABLE queue(id TEXT PRIMARY KEY,payload TEXT,state TEXT,error TEXT)")
        assert agent.ingest_drop(queue, drop) == {"queued": 1, "duplicates": 0, "rejected": 0}
    base = "https://merchant.example.test"
    attempts = []
    original = httpx.Client.post

    def send(self, url, *args, **kwargs):
        if self is client:
            return original(self, url, *args, **kwargs)
        assert url == base + "/api/v1/pos/checkout"
        response = client.post("/api/v1/pos/checkout", **kwargs)
        attempts.append((kwargs["headers"]["Idempotency-Key"], response))
        if len(attempts) == 1:
            assert response.status_code == 201, response.text
            raise httpx.ReadTimeout("Response dropped after commit")
        return response

    monkeypatch.setattr(httpx.Client, "post", send)
    for state in ["pending", "acknowledged"]:
        with closing(sqlite3.connect(database)) as queue:
            assert agent.ingest_drop(queue, drop)["duplicates"] == 1
            agent.sync(queue, base, token, tenant)
            assert queue.execute("SELECT state FROM queue").fetchall() == [(state,)]
    (key, created), (replayed, confirmed) = attempts
    assert key == replayed
    invoice = created.json()["id"]
    assert confirmed.json()["id"] == invoice and confirmed.json()["replayed"]
    with closing(sqlite3.connect(database)) as queue:
        f.write_text(body.replace(",2,2500", ",1,2500"))
        assert agent.ingest_drop(queue, drop)["rejected"] == 1
        with pytest.raises(ValueError):
            agent.sync(queue, base, token, "another-business")
        f.write_text(body.replace("till-001", "till-002"))
        assert agent.ingest_drop(queue, drop)["queued"] == 1
        assert client.post("/api/v1/auth/logout", headers=auth).status_code == 200
        agent.sync(queue, base, token, tenant)
        assert attempts[-1][1].status_code == 401
        assert dict(queue.execute("SELECT state,count(*) FROM queue GROUP BY state")) == {
            "pending": 1,
            "acknowledged": 1,
        }
        assert all(
            json.loads(row[0])["store_id"] == store["id"]
            for row in queue.execute("SELECT payload FROM queue")
        )

    from conftest import PASSWORD

    login = client.post(
        "/api/v1/auth/login",
        json={"email": "owner@example.test", "password": PASSWORD},
        headers={"Origin": "http://localhost:3000"},
    )
    auth = {"Authorization": "Bearer " + login.json()["access_token"]}
    invoices = client.get("/api/v1/invoices", headers=auth).json()
    assert [i["id"] for i in invoices] == [invoice]
    history = client.get("/api/v1/inventory/history", headers=auth).json()
    sold = [(i["product_id"], i["quantity_text"]) for i in history if i["reference"] == invoice]
    assert sorted(sold) == sorted([(product["id"], "-1.000"), (rice["id"], "-2.000")])
    assert client.get("/api/v1/accounting/trial-balance", headers=auth).json()["balanced"]
