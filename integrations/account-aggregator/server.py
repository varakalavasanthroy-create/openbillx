"""Loopback-only simulator. No production app imports or environment configuration."""

import asyncio
import secrets
from contextlib import asynccontextmanager
from pathlib import Path
from threading import Lock
from time import monotonic

import uvicorn
from aa_sandbox import Denied, Review, SyntheticSource
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from starlette.concurrency import run_in_threadpool

HOST = "127.0.0.1:8118"
ORIGIN = "http://" + HOST
ROOT = Path(__file__).parent
sessions: dict[str, tuple[float, Review]] = {}
session_lock = Lock()


def cleanup():
    now = monotonic()
    with session_lock:
        for key, (end, review) in list(sessions.items()):
            review.expire()
            if now >= end:
                del sessions[key]


@asynccontextmanager
async def lifespan(app):
    async def reap():
        while True:
            await asyncio.sleep(1)
            await run_in_threadpool(cleanup)

    task = asyncio.create_task(reap())
    try:
        yield
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        with session_lock:
            sessions.clear()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def local_only(request: Request, call_next):
    headers = request.headers
    if (
        headers.get("host") != HOST
        or not request.client
        or request.client.host != "127.0.0.1"
        or request.url.query
        or "transfer-encoding" in headers
        or headers.get("content-length", "0") != "0"
        or headers.get("origin", ORIGIN) != ORIGIN
        or (request.method == "POST" and headers.get("origin") != ORIGIN)
    ):
        response = JSONResponse({"detail": "Only local demo requests are allowed."}, 403)
    else:
        response = await call_next(request)
    response.headers.update(
        {
            "Cache-Control": "no-store",
            "Referrer-Policy": "no-referrer",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": (
                "default-src 'self'; frame-ancestors 'none'; object-src 'none'; "
                "form-action 'none'; base-uri 'none'"
            ),
        }
    )
    return response


@app.get("/")
def index():
    return FileResponse(ROOT / "index.html")


@app.get("/demo.js")
def script():
    return FileResponse(ROOT / "demo.js", media_type="text/javascript")


@app.get("/demo.css")
def style():
    return FileResponse(ROOT / "demo.css")


@app.post("/api/session")
def start():
    cleanup()
    with session_lock:
        if len(sessions) >= 64:
            return JSONResponse({"detail": "Demo session limit reached. Try later."}, 429)
        key = secrets.token_urlsafe(32)
        sessions[key] = monotonic() + 1800, Review(SyntheticSource())
        return {"session": key, "synthetic": True}


@app.get("/api/review")
@app.post("/api/review/{action}")
def review(request: Request, action: str = "view"):
    with session_lock:
        entry = sessions.get(request.headers.get("x-demo-session", ""))
        if not entry or monotonic() >= entry[0]:
            return JSONResponse({"detail": "Demo ended. Reload to start again."}, 401)
        session = entry[1]
    headers = request.headers
    grant = headers.get("x-grant", "")
    account = headers.get("x-account", "")
    try:
        if action == "approve":
            if account not in {"A", "B", "AB"}:
                raise Denied("Choose one or both demo accounts.")
            session.approve(frozenset(account), headers.get("x-window", ""))
        elif action == "refresh":
            session.refresh(grant)
        elif action == "withdraw":
            session.withdraw(grant, account or None)
        elif action == "confirm":
            session.confirm(grant, account, headers.get("x-reference", ""))
        elif action != "view" or request.method != "GET":
            raise Denied("Unknown action.")
    except Denied as exc:
        return JSONResponse({"detail": str(exc), "current": session.view()}, 409)
    return session.view()


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8118, proxy_headers=False, access_log=False)
