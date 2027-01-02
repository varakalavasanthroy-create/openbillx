"""Protect a completed backup file before moving it off the trusted host.

Linux operator utility. Uses the system GnuPG installation, without a keyring.
"""

import argparse
import os
import stat
import subprocess
import tempfile
from pathlib import Path


def process(action: str, source: Path, target: Path, keyfile: Path):
    if action not in ("seal", "open"):
        raise ValueError("Expected seal or open")
    if source.is_symlink() or not source.is_file() or not source.stat().st_size:
        raise ValueError("Expected a nonempty regular backup file")
    if target.exists() or target.is_symlink():
        raise FileExistsError("Destination must be new")
    if keyfile.is_symlink() or not keyfile.is_file() or keyfile.samefile(source):
        raise ValueError("Expected a separate, private key file")
    with keyfile.open("rb") as key:
        info = os.fstat(key.fileno())
        if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) & 0o077:
            raise ValueError("The key must be private to the operator")
        secret = key.read(258).removesuffix(b"\n")
    if not 32 <= len(secret) <= 256 or any(c < 33 or c > 126 for c in secret):
        raise ValueError("Use one line of 32 to 256 random printable ASCII characters")
    # Separate the private home and staging file. GnuPG has a short socket path limit.
    with (
        tempfile.TemporaryDirectory(prefix="obx-") as home,
        tempfile.TemporaryDirectory(dir=target.parent) as staging,
    ):
        tmp = Path(staging) / "payload"
        args = [
            "/usr/bin/gpg",
            "--no-options",
            "--homedir",
            home,
            "--batch",
            "--no-tty",
            "--no-symkey-cache",
            "--pinentry-mode",
            "loopback",
            "--passphrase-fd",
            "0",
            "--status-fd",
            "2",
            "--output",
            "-",
        ]
        if action == "seal":
            args.extend(
                [
                    "--cipher-algo",
                    "AES256",
                    "--compress-algo",
                    "none",
                    "--set-filename",
                    "",
                    "--symmetric",
                ]
            )
        else:
            args.append("--decrypt")
        args.extend(["--", str(source.resolve())])
        with tmp.open("xb") as out:
            os.fchmod(out.fileno(), 0o600)
            result = subprocess.run(
                args, input=secret + b"\n", stdout=out, stderr=subprocess.PIPE, check=False
            )
            markers = result.stderr.splitlines()
            if (
                result.returncode
                or not out.tell()
                or (
                    action == "open"
                    and (
                        b"[GNUPG:] GOODMDC" not in markers
                        or b"[GNUPG:] DECRYPTION_OKAY" not in markers
                    )
                )
            ):
                raise ValueError(
                    "Backup operation failed. Check the file and independent backup key."
                )
            out.flush()
            os.fsync(out.fileno())
        # Link only completed files, and never replace an existing backup.
        os.link(tmp, target)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["seal", "open"])
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--key-file", type=Path, required=True)
    args = parser.parse_args()
    try:
        process(args.action, args.source, args.destination, args.key_file)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
