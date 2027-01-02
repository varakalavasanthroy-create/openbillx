"""Signed delivery to operator-configured HTTPS routes. No redirects, proxies or URL input from clients."""

import hashlib
import hmac
import http.client
import ipaddress
import re
import socket
import ssl
from dataclasses import dataclass, field
from urllib.parse import urlsplit


@dataclass(frozen=True)
class Destination:
    url: str
    secret: bytes = field(repr=False)

    def __post_init__(self):
        if len(self.secret) < 32:
            raise ValueError("Use a dedicated signing key of at least 32 bytes")
        parts = urlsplit(self.url)
        host = parts.hostname or ""
        labels = host.split(".")
        if (
            self.url != "https://" + host + parts.path
            or len(labels) < 2
            or not labels[-1].isalpha()
            or len(host) > 253
            or any(not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label) for label in labels)
            or not re.fullmatch(r"/[a-zA-Z0-9/_-]{1,200}", parts.path)
            or "//" in parts.path
        ):
            raise ValueError("Use a canonical HTTPS hostname and a fixed callback path")


def resolve(host):
    # Accept only public IPv4 routes. Never let the HTTP library resolve again.
    rows = socket.getaddrinfo(host, 443, socket.AF_INET, socket.SOCK_STREAM)
    addresses = [ipaddress.IPv4Address(row[4][0]) for row in rows]
    if not addresses or any(
        not a.is_global or a.is_multicast or a.is_reserved or a.is_link_local
        or a in ipaddress.IPv4Network("192.0.0.0/24")
        for a in addresses
    ):
        raise ValueError("Destination does not resolve exclusively to public IPv4")
    return str(addresses[0])


def signature(secret, event_id, timestamp, body):
    prefix = f"v1.{event_id}.{timestamp}.".encode("ascii")
    return "v1=" + hmac.new(secret, prefix + body, hashlib.sha256).hexdigest()


def headers(destination, event_id, now, body):
    return {
        "Content-Type": "application/json",
        "X-Event-Id": event_id,
        "X-Event-Time": str(now),
        "X-Event-Signature": signature(destination.secret, event_id, now, body),
    }


def https_post(destination, body, fields):
    parts = urlsplit(destination.url)
    host = parts.hostname
    address = resolve(host)
    context = ssl.create_default_context()
    connection = http.client.HTTPSConnection(host, timeout=5, context=context)
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as raw:
            raw.settimeout(5)
            raw.connect((address, 443))
            # Certificate verification and SNI use the original DNS name.
            connection.sock = context.wrap_socket(raw, server_hostname=host)
            connection.request("POST", parts.path, body, fields)
            with connection.getresponse() as response:
                return response.status
    finally:
        connection.close()
