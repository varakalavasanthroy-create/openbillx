"""Private, one-shot operational dashboard. Reads only aggregate SQL results from stdin."""

import argparse
import http.client
import ipaddress
import json
import os
import re
import stat
import sys
import tempfile
import time
from pathlib import Path

KEYS = {
    "sample_time_seconds",
    "database_connections",
    "connection_limit",
    "ocr_failed",
    "ocr_pending",
    "ocr_queue_seconds",
    "delivery_queue_seconds",
    "reminder_queue_seconds",
    "sync_pending",
    "sync_unacknowledged",
    "message_dead_letters",
    "campaign_estimate_paise",
}


def read_metrics(raw: bytes, now: int) -> dict[str, int]:
    if len(raw) > 8192:
        return {}
    try:
        data = json.loads(raw)
    except (ValueError, RecursionError):
        return {}
    if not isinstance(data, dict) or data.keys() != KEYS:
        return {}
    if any(type(value) is not int or not 0 <= value < 2**63 for value in data.values()):
        return {}
    if abs(now - data["sample_time_seconds"]) > 120 or data["connection_limit"] == 0:
        return {}
    return data


def probe(host):
    # No cookies, credentials, bodies, redirects, paths from input or proxy environment.
    address = ipaddress.ip_address(host)
    if not address.is_private or address.is_unspecified or address.is_link_local:
        raise ValueError("A private web address is required")
    timings = []
    failed = unexpected_success = 0
    for _ in range(3):
        start = time.monotonic()
        conn = http.client.HTTPConnection(str(address), 3000, timeout=5)
        try:
            conn.request("GET", "/api/v1/me")
            status = conn.getresponse().status
            failed += int(status != 401)
            unexpected_success += int(200 <= status < 300)
        except (http.client.HTTPException, OSError):
            failed += 1
        finally:
            conn.close()
            timings.append(round(1000 * (time.monotonic() - start)))
    return {
        "web_probes": len(timings),
        "web_probe_errors": failed,
        "anonymous_successes": unexpected_success,
        "web_probe_max_ms": max(timings),
        "web_probe_median_ms": sorted(timings)[1],
    }


def backup_age(path, now):
    try:
        info = path.lstat()
    except OSError:
        return None
    age = now - int(info.st_mtime)
    if not stat.S_ISREG(info.st_mode) or info.st_size == 0 or age < 0:
        return None
    return age


def api_totals(stream):
    """Read a bounded Uvicorn log window, dropping all identifiers and route strings."""
    samples = []
    errors = client_errors = 0
    consumed = 0
    while line := stream.readline(4097):
        consumed += len(line)
        if consumed > 16 * 1024 * 1024 or len(line) > 4096:
            return {}
        record = line.removeprefix(b"INFO:").strip()
        if not record.startswith(b"{"):
            continue
        try:
            row = json.loads(record)
        except (ValueError, RecursionError):
            continue
        if not isinstance(row, dict) or set(row) != {"request_id", "route", "status", "elapsed_ms"}:
            continue
        if not isinstance(row["request_id"], str) or not re.fullmatch(
            "[0-9a-f]{24}", row["request_id"]
        ):
            continue
        status, ms = row["status"], row["elapsed_ms"]
        if (
            type(status) is not int
            or type(ms) is not int
            or not (100 <= status < 600 and 0 <= ms <= 86400000)
        ):
            continue
        errors += int(status >= 500)
        client_errors += int(400 <= status < 500)
        samples.append(ms)
    if not samples:
        return {}
    samples.sort()
    return {
        "api_requests": len(samples),
        "api_5xx": errors,
        "api_4xx": client_errors,
        "api_p95_ms": samples[(len(samples) * 95 - 1) // 100],
        "api_max_ms": samples[-1],
    }


def collect(raw, host, backup, now, stream):
    api = api_totals(stream)
    sql = read_metrics(raw, now)
    metrics = {
        "observed_seconds": now,
        "database_sample_valid": int(bool(sql)),
        **sql,
        **api,
        **probe(host),
    }
    age = backup_age(backup, now)
    alarms = []
    if not api:
        alarms.append("api_sample_unavailable")
    elif api["api_5xx"]:
        alarms.append("api_server_errors")
    if age is None:
        alarms.append("backup_missing")
    else:
        metrics["backup_file_age_seconds"] = age
        if age > 86400:
            alarms.append("backup_stale")
    if not sql:
        alarms.append("database_sample_unavailable")
    else:
        if 5 * sql["database_connections"] >= 4 * sql["connection_limit"]:
            alarms.append("database_pressure")
        for group in ("ocr", "delivery", "reminder"):
            if sql[group + "_queue_seconds"] > 90:
                alarms.append(group + "_delayed")
        if sql["message_dead_letters"]:
            alarms.append("delivery_failures")
        if sql["ocr_failed"]:
            alarms.append("ocr_failures")
    if metrics["anonymous_successes"]:
        alarms.append("unexpected_anonymous_access")
    if metrics["web_probe_errors"]:
        alarms.append("web_probe_failed")
    return {"metrics": metrics, "alerts": alarms}


def replace(directory, name, contents):
    with tempfile.NamedTemporaryFile(mode="w", dir=directory, delete=False) as f:
        f.write(contents)
    os.replace(f.name, directory / name)


def publish(directory: Path, report):
    directory.mkdir(mode=0o700, exist_ok=True)
    info = directory.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError("Use a private owner-only directory")
    metrics = report["metrics"]
    alerts = report["alerts"]
    fd = os.open(
        directory / "history.jsonl",
        os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW | os.O_NONBLOCK,
        0o600,
    )
    with os.fdopen(fd, "a") as log:
        if not stat.S_ISREG(os.fstat(log.fileno()).st_mode):
            raise ValueError("Expected a regular history file")
        log.write(json.dumps(report, separators=(",", ":")) + "\n")
    replace(
        directory,
        "alerts.json",
        json.dumps({"observed_seconds": metrics["observed_seconds"], "alerts": alerts}) + "\n",
    )
    replace(
        directory, "openbillx.prom", "".join(f"openbillx_{k} {v}\n" for k, v in metrics.items())
    )
    rows = "".join(
        f"<tr><th scope=row>{k.replace('_', ' ')}</th><td>{v}</td></tr>" for k, v in metrics.items()
    )
    notice = ", ".join(alerts) or "No active checks triggered"
    replace(
        directory,
        "index.html",
        f"""<!doctype html><html lang=en><meta charset=utf-8>
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline'">
<title>OpenBillX operations</title><style>body{{max-width:42rem;margin:auto;padding:1rem;font:1rem/1.6 system-ui;color:#153940}}
th,td{{padding:.3rem;border-bottom:1px solid #ccd8d8}}th{{text-align:left}}td{{text-align:right}}table{{width:100%}}</style>
<h1>OpenBillX operations</h1><p>{notice}</p><table><caption>Private service snapshot</caption>{rows}</table>
<p>API latency covers the supplied log window. Web latency covers three anonymous requests. Sync covers the event outbox.
Campaign estimates are for recorded test deliveries. Backup age measures the local file only.</p></html>""",
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--web-ip", required=True)
    p.add_argument("--backup", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--api-log", type=Path, required=True)
    args = p.parse_args()
    with args.api_log.open("rb") as stream:
        report = collect(
            sys.stdin.buffer.read(8193), args.web_ip, args.backup, int(time.time()), stream
        )
    publish(args.output, report)
    print(json.dumps(report))
    return int(bool(report["alerts"]))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError):
        sys.exit(
            "Cannot collect or persist private metrics. Check local configuration and permissions."
        )
