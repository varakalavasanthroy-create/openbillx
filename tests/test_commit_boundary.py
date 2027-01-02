"""Exercise the real FastAPI dependency stack at the HTTP response boundary."""

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from grove import auth


def probe(monkeypatch, failure):
    events = []

    class Transaction:
        def __enter__(self):
            events.append("begin")
            self.info = {}
            return self

        def __exit__(self, *args):
            events.append("closed")

        def commit(self):
            events.append("commit")
            if failure:
                raise RuntimeError("simulated commit failure")

        def rollback(self):
            events.append("rollback")

    monkeypatch.setattr(auth, "Session", Transaction)
    api = FastAPI()

    def authenticated(db=Depends(auth.database)):
        return db

    @api.delete("/receipt")
    def revoke(session=Depends(authenticated), db=Depends(auth.database)):
        assert db is session
        events.append("revoked")
        return {"status": "revoked"}

    async def monitor(scope, receive, send):
        async def capture(message):
            if message["type"] == "http.response.start":
                events.append(message["status"])
            await send(message)

        await api(scope, receive, capture)

    with TestClient(monitor, raise_server_exceptions=False) as client:
        result = client.delete("/receipt")
    return result.status_code, events


def test_commit_before_receipt_revocation_response(monkeypatch):
    assert probe(monkeypatch, False) == (200, ["begin", "revoked", "commit", "closed", 200])


def test_commit_failure_cannot_acknowledge_a_write(monkeypatch):
    assert probe(monkeypatch, True) == (
        500,
        ["begin", "revoked", "commit", "rollback", "closed", 500],
    )
