"""Make a signed, replaceable Apple Wallet generic pass entirely in memory."""

import hashlib
import io
import re
import zipfile
from datetime import UTC, datetime

from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import Encoding, pkcs7

from .registry import KINDS, canonical


def _subject(cert, field):
    values = cert.subject.get_attributes_for_oid(field)
    return values[0].value if len(values) == 1 else None


class AppleWallet:
    def __init__(self, registry, pass_type, team, icons):
        if not re.fullmatch(r"pass\.[A-Za-z0-9.-]{2,128}", pass_type):
            raise ValueError("Pass type identifier required")
        if not re.fullmatch(r"[A-Z0-9]{10}", team):
            raise ValueError("Team identifier required")
        expected = {"icon.png": 29, "icon@2x.png": 58, "icon@3x.png": 87}
        if icons.keys() != expected.keys():
            raise ValueError("Provide exactly three approved icon assets")
        for name, dimension in expected.items():
            data = icons[name]
            if (not isinstance(data, bytes) or len(data) > 256 * 1024
                    or not data.startswith(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR")
                    or data[16:24] != dimension.to_bytes(4, "big") * 2):
                raise ValueError("Invalid icon size or header")
        self.icons = dict(icons)
        self.registry = registry
        self.pass_type = pass_type
        self.team = team

    def package(self, snapshot, key, signer, intermediate, trusted_fingerprint):
        """The operator supplies an independently pinned Apple WWDR intermediate."""
        self.registry.check(snapshot, "apple")
        if intermediate.fingerprint(hashes.SHA256()) != trusted_fingerprint:
            raise ValueError("Unrecognized signing authority")
        signer.verify_directly_issued_by(intermediate)
        now = datetime.now(UTC)
        for cert in (signer, intermediate):
            if not cert.not_valid_before_utc <= now < cert.not_valid_after_utc:
                raise ValueError("Signing certificate outside validity period")
        if (_subject(signer, x509.NameOID.USER_ID) != self.pass_type
                or _subject(signer, x509.NameOID.ORGANIZATIONAL_UNIT_NAME) != self.team):
            raise ValueError("Signing identity mismatch")
        if (not isinstance(key, rsa.RSAPrivateKey) or key.key_size < 2048
                or key.public_key() != signer.public_key()):
            raise ValueError("Expected the matching Pass Type ID private key")
        data = {
            "formatVersion": 1,
            "organizationName": "OpenBillX",
            "passTypeIdentifier": self.pass_type,
            "teamIdentifier": self.team,
            "serialNumber": snapshot.serial,
            "description": "OpenBillX",
            "expirationDate": snapshot.end,
            "voided": snapshot.revoked,
            "generic": {"primaryFields": [{
                "key": "kind",
                "label": "OpenBillX",
                "value": "Revoked" if snapshot.revoked else KINDS[snapshot.kind],
            }]},
        }
        files = {**self.icons, "pass.json": canonical(data)}
        # PassKit specifies SHA-1 for manifest entries. The detached CMS uses SHA-256.
        manifest = canonical({
            name: hashlib.sha1(raw, usedforsecurity=False).hexdigest()
            for name, raw in files.items()
        })
        signature = (
            pkcs7.PKCS7SignatureBuilder()
            .set_data(manifest)
            .add_signer(signer, key, hashes.SHA256())
            .add_certificate(intermediate)
            .sign(Encoding.DER, [pkcs7.PKCS7Options.DetachedSignature, pkcs7.PKCS7Options.Binary])
        )
        output = io.BytesIO()
        with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
            for name, content in files.items():
                archive.writestr(name, content)
            archive.writestr("manifest.json", manifest)
            archive.writestr("signature", signature)
        self.registry.check(snapshot, "apple")
        return output.getvalue()
