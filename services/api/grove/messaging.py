"""Private receipt handoff. No server-side provider is registered by default."""

import os
import re
from typing import Protocol
from urllib.parse import urlencode, urlsplit

import httpx


def receipt_url(token: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9_-]{32,128}", token):
        raise ValueError("Invalid receipt token")
    public = os.getenv("PUBLIC_WEB_URL", "http://localhost:3000").rstrip("/")
    origin = urlsplit(public)
    if not origin.hostname or origin.username or origin.password or origin.query or origin.fragment:
        raise ValueError("Invalid public web URL")
    if origin.scheme != "https" and not (
        origin.scheme == "http" and origin.hostname in {"localhost", "127.0.0.1", "::1"}
    ):
        raise ValueError("Secure public web URL required")
    return f"{public}/r/{token}"


def destination(phone: str) -> str:
    digits = phone.removeprefix("+")
    if not re.fullmatch(r"[1-9][0-9]{7,14}", digits):
        raise ValueError("Use an international phone number including the country code")
    return digits


def click_to_share(token: str, phone: str | None = None) -> str:
    target = destination(phone) if phone else ""
    query = urlencode({"text": "Your private receipt: " + receipt_url(token)})
    return f"https://wa.me/{target}?{query}"


class ReceiptMessenger(Protocol):
    def send(self, phone: str, token: str, *, consent: bool) -> str: ...


class WhatsAppCloudAdapter:
    """Utility template with one body variable containing the private link.

    Callers must recheck receipt expiry, revocation, recipient and delivery consent.
    Deliberately disconnected from automatic dispatch and from the preview outbox.
    """

    def __init__(self, transport: httpx.BaseTransport | None = None):
        self.transport = transport

    def send(self, phone: str, token: str, *, consent: bool) -> str:
        if consent is not True or os.getenv("WHATSAPP_ENABLED") != "true":
            raise PermissionError("WhatsApp dispatch needs both authorization and consent")
        sender = os.getenv("WHATSAPP_PHONE_NUMBER_ID", "")
        secret = os.getenv("WHATSAPP_ACCESS_TOKEN", "")
        template = os.getenv("WHATSAPP_UTILITY_TEMPLATE", "")
        version = os.getenv("WHATSAPP_GRAPH_VERSION", "")
        url = receipt_url(token)
        if (
            not re.fullmatch(r"\d{5,24}", sender)
            or not secret.strip()
            or not re.fullmatch(r"[a-z0-9_]{1,128}", template)
            or not re.fullmatch(r"v[0-9]{1,3}\.[0-9]{1,2}", version)
            or not url.startswith("https://")
        ):
            raise ValueError("Incomplete WhatsApp configuration")
        data = {
            "messaging_product": "whatsapp",
            "to": destination(phone),
            "type": "template",
            "template": {
                "name": template,
                "language": {"code": "en_US"},
                "components": [
                    {"type": "body", "parameters": [{"type": "text", "text": url}]}
                ],
            },
        }
        try:
            with httpx.Client(
                transport=self.transport, timeout=8, follow_redirects=False, trust_env=False
            ) as client:
                result = client.post(
                    f"https://graph.facebook.com/{version}/{sender}/messages",
                    headers={"Authorization": "Bearer " + secret},
                    json=data,
                )
                result.raise_for_status()
                message = result.json()["messages"][0]["id"]
                if not isinstance(message, str) or not message:
                    raise ValueError("Missing message ID")
                return message
        except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError):
            raise RuntimeError("Provider did not confirm acceptance. Check before retrying.") from None
