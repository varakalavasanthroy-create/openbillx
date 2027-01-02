import json
import logging
import os
import secrets
import time

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError
from starlette.concurrency import run_in_threadpool

from . import db as m
from . import observability, protection, rate_limit
from .access import guard_runtime

origins = rate_limit.normalize_origins(
    os.getenv("ALLOWED_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000")
)
trusted_proxies = rate_limit.parse_trusted_proxies(os.getenv("TRUSTED_PROXY_CIDRS"))
protection.validate_production(origins)
if os.getenv("APP_ENV") == "production":
    guard_runtime(m.engine)


def install(app):
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=[
            "Content-Type",
            "Authorization",
            "X-Tenant",
            "Idempotency-Key",
            "X-Checkout-Actor",
        ],
    )
    app.include_router(observability.router)
    app.state.auth_sessions = m.Session
    app.middleware("http")(security)
    app.add_exception_handler(RequestValidationError, validation_error)
    app.add_exception_handler(IntegrityError, conflict)


async def security(request: Request, call_next):
    request_id = secrets.token_hex(12)
    marker = m.request_id.set(request_id)
    start = time.monotonic()
    response = None
    try:
        response = await dispatch(request, call_next)
    finally:
        m.request_id.reset(marker)
        observability.observe(response.status_code if response is not None else 500, time.monotonic() - start)
        # Log route templates only. Never log query strings, headers, bodies or credentials.
        if os.getenv("APP_ENV") == "production":
            logging.getLogger("uvicorn.error").info(
                json.dumps(
                    {
                        "request_id": request_id,
                        "route": getattr(request.scope.get("route"), "path", "unmatched"),
                        "status": response.status_code if response else 500,
                        "elapsed_ms": round((time.monotonic() - start) * 1000),
                    },
                    separators=(",", ":"),
                )
            )
    response.headers.update(
        {
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "Cache-Control": "no-store",
            "X-Request-ID": request_id,
            "X-Frame-Options": "DENY",
        }
    )
    if os.getenv("COOKIE_SECURE") == "true":
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return response


async def dispatch(request, call_next):
    if (
        request.method in ("POST", "PUT", "PATCH", "DELETE")
        and request.cookies.get("grove_session")
        and not request.headers.get("authorization", "").startswith("Bearer ")
    ):
        origin = request.headers.get("origin")
        if not origin or origin not in origins:
            return JSONResponse({"detail": "Origin rejected"}, status_code=403)
    if request.url.path.startswith("/api/v1/auth/") and request.method == "POST":
        peer = request.client.host if request.client else None
        key = rate_limit.resolve_client_ip(
            peer, ",".join(request.headers.getlist("x-forwarded-for")), trusted_proxies
        )
        allowed, retry_after = await run_in_threadpool(
            rate_limit.record, request.app.state.auth_sessions, key
        )
        if not allowed:
            return JSONResponse(
                {"detail": "Too many attempts. Retry in one minute."},
                status_code=429,
                headers={"Retry-After": str(retry_after)},
            )
    return await call_next(request)


async def validation_error(_, exc):
    # Input and context may include credentials, receipt tokens or private document text.
    return JSONResponse(
        {"detail": [{"loc": list(item["loc"]), "type": item["type"]} for item in exc.errors()]},
        status_code=422,
    )


async def conflict(_, exc):
    return JSONResponse({"detail": "Conflicting or duplicate record"}, status_code=409)
