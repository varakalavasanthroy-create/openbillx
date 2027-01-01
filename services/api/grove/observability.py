"""Process-local Prometheus counters with no identity, URLs or user-controlled labels."""

import os
import secrets
from collections import Counter
from threading import Lock

from fastapi import APIRouter, HTTPException, Request, Response

router = APIRouter()
lock = Lock()
requests: Counter[int] = Counter()
elapsed = 0.0


def observe(status: int, seconds: float):
    global elapsed
    with lock:
        requests[status // 100] += 1
        elapsed += seconds


@router.get("/metrics", response_class=Response, include_in_schema=False)
def metrics(request: Request):
    key = os.getenv("METRICS_BEARER_TOKEN", "")
    if len(key) < 32:
        raise HTTPException(404)
    received = request.headers.get("authorization", "")
    if not secrets.compare_digest(received.encode(), ("Bearer " + key).encode()):
        raise HTTPException(401, headers={"WWW-Authenticate": "Bearer"})
    with lock:
        counts = sorted(requests.items())
        seconds = elapsed
    lines = [
        "# HELP openbillx_requests_total HTTP requests by response class.",
        "# TYPE openbillx_requests_total counter",
        *[f'openbillx_requests_total{{status="{code}xx"}} {n}' for code, n in counts],
        "# HELP openbillx_request_duration_seconds_total Time spent awaiting HTTP responses.",
        "# TYPE openbillx_request_duration_seconds_total counter",
        f"openbillx_request_duration_seconds_total {seconds:.6f}",
    ]
    return Response("\n".join(lines) + "\n", media_type="text/plain; version=0.0.4")
