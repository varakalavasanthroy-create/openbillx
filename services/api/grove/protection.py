"""Password reauthentication, encrypted TOTP enrollment and one-use recovery."""

import os
import secrets
import time
from urllib.parse import urlsplit

import pyotp
from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, Depends, Request
from pydantic import Field
from sqlalchemy import delete, select, text
from sqlalchemy.orm import Session

from . import db as m
from .access import bind_scope
from .auth import database, passwords, user
from .domain import digest, fail
from .identity_features import locked_account
from .schemas import Credentials, Input

router = APIRouter(prefix="/api/v1/auth", tags=["Account security"])


class Login(Credentials):
    code: str = Field(default="", max_length=64)


class Recovery(Login):
    recovery_key: str = Field(min_length=40, max_length=60)


class Password(Input):
    current_password: str = Field(min_length=12, max_length=128)
    code: str = Field(default="", max_length=64)


def encryption():
    try:
        return Fernet(os.environ["MFA_ENCRYPTION_KEY"])
    except (KeyError, ValueError):
        fail("Authenticator service is not configured", 503)


def validate_production(origins):
    if os.getenv("APP_ENV") != "production":
        return
    web = os.getenv("PUBLIC_WEB_URL", "")
    url = urlsplit(web)
    if (
        os.getenv("COOKIE_SECURE") != "true"
        or origins != [web]
        or url.scheme != "https"
        or not url.hostname
        or url.username is not None
        or "*" in web
        or web != "https://" + url.netloc
        or not os.getenv("DATABASE_URL", "").startswith("postgresql+psycopg://")
    ):
        raise RuntimeError(
            "Production requires PostgreSQL, secure cookies and one exact HTTPS web origin"
        )
    encryption()


def settings(db, account, create=False):
    # Login and password recovery run before a session exists. Scope the
    # transaction only to the account resolved by the server.
    if db.get_bind().dialect.name == "postgresql":
        db.execute(text("SELECT set_config('grove.user_id', :uid, true)"), {"uid": account.id})
    record = db.scalar(select(m.AccountSecurity).where(m.AccountSecurity.user_id == account.id))
    if create and record is None:
        record = m.AccountSecurity(user_id=account.id)
        db.add(record)
    return record


def check_totp(record, code):
    try:
        seed = encryption().decrypt(record.encrypted_seed.encode()).decode()
    except InvalidToken:
        fail("Authenticator service unavailable", 503)
    if len(code) != 6 or not code.isascii() or not code.isdigit():
        fail("Use a fresh authenticator or backup code", 401)
    generator = pyotp.TOTP(seed)
    now = int(time.time()) // generator.interval
    for step in (now, now - 1, now + 1):
        if (record.last_step is None or step > record.last_step) and generator.verify(
            code, for_time=step * generator.interval
        ):
            record.last_step = step
            return
    fail("Use a fresh authenticator or backup code", 401)


def second_factor(record, code):
    if record is None or record.last_step is None:
        return
    fingerprint = digest(code)
    if fingerprint in record.backup_hashes:
        record.backup_hashes = [v for v in record.backup_hashes if v != fingerprint]
    else:
        check_totp(record, code)


def authenticate(db, request, account, data):
    account, active = locked_account(db, account, request)
    if not passwords.verify(data.current_password, account.password_hash):
        fail("Current password is incorrect", 403)
    record = settings(db, account, True)
    second_factor(record, data.code)
    return record, active


def revoke_others(db, active):
    db.execute(
        delete(m.LoginSession).where(
            m.LoginSession.user_id == active.user_id, m.LoginSession.id != active.id
        )
    )


@router.get("/protection")
def status(account=Depends(user), db: Session = Depends(database)):
    record = settings(db, account)
    return {
        "configured": bool(os.getenv("MFA_ENCRYPTION_KEY")),
        "enabled": bool(record and record.last_step is not None),
        "backup_codes_remaining": len(record.backup_hashes) if record else 0,
        "recovery_expires": record.recovery_expires if record else None,
    }


@router.post("/mfa/setup")
@router.post("/authenticator/start")
def start(data: Password, request: Request, account=Depends(user), db: Session = Depends(database)):
    record, _ = authenticate(db, request, account, data)
    if record.last_step is not None:
        fail("Disable your existing authenticator before replacing it", 409)
    seed = pyotp.random_base32()
    record.encrypted_seed = encryption().encrypt(seed.encode()).decode()
    record.enrollment_expires = int(time.time()) + 600
    return {"setup_key": seed, "expires_at": record.enrollment_expires}


@router.post("/mfa/verify")
@router.post("/authenticator/confirm")
def confirm(
    data: Password, request: Request, account=Depends(user), db: Session = Depends(database)
):
    record, active = authenticate(db, request, account, data)
    if not record.enrollment_expires or record.enrollment_expires <= time.time():
        fail("Start authenticator setup again", 409)
    check_totp(record, data.code)
    record.enrollment_expires = None
    backups = [secrets.token_urlsafe(18) for _ in range(8)]
    record.backup_hashes = [digest(code) for code in backups]
    revoke_others(db, active)
    return {"backup_codes": backups}


@router.post("/authenticator/disable")
def disable(
    data: Password, request: Request, account=Depends(user), db: Session = Depends(database)
):
    record, active = authenticate(db, request, account, data)
    record.last_step = record.encrypted_seed = record.enrollment_expires = None
    record.backup_hashes = []
    revoke_others(db, active)
    return {"enabled": False}


@router.post("/recovery-key")
def issue_key(
    data: Password, request: Request, account=Depends(user), db: Session = Depends(database)
):
    record, _ = authenticate(db, request, account, data)
    key = secrets.token_urlsafe(32)
    record.recovery_hash = digest(key)
    record.recovery_expires = int(time.time()) + 365 * 86400
    return {"recovery_key": key, "expires_at": record.recovery_expires}


@router.post("/password-reset")
@router.post("/recover")
def recover(data: Recovery, db: Session = Depends(database)):
    bind_scope(db, "lookup_email", data.email.lower())
    account = db.scalar(select(m.User).where(m.User.email == data.email.lower()).with_for_update())
    if not account or account.disabled:
        fail("Invalid recovery credentials", 401)
    record = settings(db, account)
    if (
        not record
        or not record.recovery_hash
        or not record.recovery_expires
        or record.recovery_expires <= time.time()
        or not secrets.compare_digest(record.recovery_hash, digest(data.recovery_key))
    ):
        fail("Invalid recovery credentials", 401)
    second_factor(record, data.code)
    record.recovery_hash = record.recovery_expires = None
    if record.last_step is None:
        record.encrypted_seed = record.enrollment_expires = None
    account.password_hash = passwords.hash(data.password)
    db.execute(delete(m.LoginSession).where(m.LoginSession.user_id == account.id))
    return {"password_reset": True}
