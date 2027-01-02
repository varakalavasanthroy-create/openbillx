"""Exercise an authenticated wallet owner's opt-in and a content-free device wakeup."""

import re
from dataclasses import dataclass, field
from threading import Lock
from typing import Literal, Protocol

import httpx


@dataclass(frozen=True)
class Device:
    owner: str
    platform: Literal["fcm", "apns"]
    token: str = field(repr=False)


class PushProvider(Protocol):
    def submit(self, device: Device) -> Literal["accepted", "unregistered", "retry", "review"]: ...


class MockPush:
    """Only httpx mock transports. No credentials, real hosts or receipt identifiers."""

    def __init__(self, transport: httpx.MockTransport):
        if not isinstance(transport, httpx.MockTransport):
            raise TypeError("Provide a mock transport")
        self.transport = transport

    def submit(self, device: Device) -> Literal["accepted", "unregistered", "retry", "review"]:
        with httpx.Client(
            transport=self.transport, trust_env=False, follow_redirects=False
        ) as client:
            try:
                if device.platform == "apns":
                    response = client.post(
                        "https://apns.invalid/3/device/" + device.token,
                        json={"aps": {"content-available": 1}},
                        headers={
                            "apns-push-type": "background",
                            "apns-priority": "5",
                            "apns-expiration": "0",
                            "apns-topic": "test.openbillx.wallet",
                        },
                    )
                else:
                    response = client.post(
                        "https://fcm.invalid/v1/projects/test/messages:send",
                        json={
                            "message": {
                                "token": device.token,
                                "data": {"action": "refresh"},
                                "android": {"ttl": "0s"},
                            }
                        },
                    )
            except httpx.TransportError:
                return "retry"
        if response.status_code == 200:
            return "accepted"
        if response.status_code == 429 or response.status_code >= 500:
            return "retry"
        try:
            body = response.json()
            if isinstance(body, dict):
                if (
                    device.platform == "apns"
                    and response.status_code == 410
                    and body.get("reason") == "Unregistered"
                ):
                    return "unregistered"
                if device.platform == "fcm" and response.status_code == 404:
                    error = body.get("error")
                    details = error.get("details") if isinstance(error, dict) else None
                    if isinstance(details, list) and any(
                        isinstance(d, dict) and d.get("errorCode") == "UNREGISTERED"
                        for d in details
                    ):
                        return "unregistered"
        except ValueError:
            pass
        return "review"


class DeviceTrial:
    """Single installation. Keep an opaque authenticated owner ID outside the payload."""

    def __init__(self, provider: PushProvider):
        self.provider = provider
        self.current = None
        self.lock = Lock()

    def register(self, device: Device, *, opted_in: bool):
        if not device.owner or opted_in is not True:
            self.remove(device.owner)
            raise PermissionError("Require an authenticated owner and explicit opt-in")
        patterns = {"fcm": "[A-Za-z0-9_:-]{16,4096}", "apns": "[0-9a-fA-F]{64}"}
        if device.platform not in patterns or not re.fullmatch(
            patterns[device.platform], device.token
        ):
            raise ValueError("Invalid platform or test token")
        with self.lock:
            if self.current and self.current.owner != device.owner:
                raise PermissionError("Remove the previous registration first")
            self.current = device

    def remove(self, owner):
        with self.lock:
            if self.current and self.current.owner == owner:
                self.current = None

    def wake(self, owner):
        with self.lock:
            if not self.current or self.current.owner != owner:
                return "disabled"
            outcome = self.provider.submit(self.current)
            if outcome == "unregistered":
                self.current = None
            return outcome
