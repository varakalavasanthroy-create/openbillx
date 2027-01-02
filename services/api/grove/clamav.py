"""Opt-in local clamd INSTREAM. Never transmit filenames or send files off-host."""

import os
import socket
import struct

from .domain import fail


def clean(raw: bytes) -> bool:
    path = os.getenv("CLAMAV_SOCKET")
    if not path:
        return True
    if not path.startswith("/") or not hasattr(socket, "AF_UNIX"):
        fail("Local file inspection unavailable", 503)
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as stream:
            stream.settimeout(5)
            stream.connect(path)
            stream.sendall(b"zINSTREAM\0")
            for pos in range(0, len(raw), 65536):
                block = raw[pos : pos + 65536]
                stream.sendall(struct.pack("!I", len(block)) + block)
            stream.sendall(b"\0" * 4)
            reply = bytearray()
            while len(reply) < 1024 and b"\0" not in reply:
                chunk = stream.recv(1024 - len(reply))
                if not chunk:
                    break
                reply.extend(chunk)
    except OSError:
        fail("Local file inspection unavailable", 503)
    if reply == b"stream: OK\0":
        return True
    if reply.startswith(b"stream: ") and reply.endswith(b" FOUND\0"):
        return False
    fail("Local file inspection unavailable", 503)
    return False
