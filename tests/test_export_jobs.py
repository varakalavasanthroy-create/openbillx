from conftest import register
from grove import export_jobs
from test_engagement import request
from test_identity_scope import scoped as scoped
from test_lots_shifts import keyed, team
from test_workflows import checkout


def verify_jobs(client, shop, monkeypatch):
    h, store, _, sale = shop
    invoice = checkout(client, h, sale)
    path = "reports/exports"
    other = register(client, "another@example.test")
    cashier = team(client, h, store["id"], "cashier")
    jobs = {}
    for fmt in ("csv", "json", "pdf"):
        data = dict(store_id=store["id"], format=fmt, sku="TEA")
        job = request(client, keyed(h, fmt), path, data, 201)
        assert request(client, keyed(h, fmt), path, data, 201) == job
        assert job["count"] == 1 and job["state"] == "ready"
        assert "sku" not in job and "digest" not in job
        jobs[fmt] = job
    checkout(client, h, sale, key="second-sale-0002")
    for fmt, job in jobs.items():
        url = path + "/" + job["id"] + "/download"
        data = dict(store_id=store["id"], format=fmt, sku="TEA")
        request(client, other, url, data, 404)
        request(client, cashier, url, data, 403)
        request(client, h, url, dict(data, sku="OTHER"), 409)
        download = client.post("/api/v1/" + url, json=data, headers=h)
        assert download.status_code == 200 and "no-store" in download.headers["cache-control"]
        assert download.headers["content-disposition"].endswith("issued-sales." + fmt + '"')
        if fmt == "json":
            assert len(download.json()) == 1 and download.json()[0]["number"] == invoice["number"]
        if fmt == "csv":
            assert len(download.text.splitlines()) == 2
        if fmt == "pdf":
            assert download.content.startswith(b"%PDF-") and b"%%EOF" in download.content

    class Clock:
        @staticmethod
        def time():
            return jobs["pdf"]["expires"]

    monkeypatch.setattr(export_jobs, "time", Clock)
    request(
        client,
        h,
        path + "/" + jobs["pdf"]["id"] + "/download",
        dict(store_id=store["id"], format="pdf", sku="TEA"),
        410,
    )


def test_job_format_authorization_expiry_and_snapshot(client, shop, monkeypatch):
    verify_jobs(client, shop, monkeypatch)


def test_restricted_report_jobs(client, shop, monkeypatch, scoped):
    verify_jobs(client, shop, monkeypatch)
