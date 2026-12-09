"""Website accounts: passwords, and the signed links for confirming an email and
choosing a new password."""

import hashlib
import hmac
import os
import re
import time

from ..settings import SETTINGS

MIN_PASSWORD = 10
EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
LINK_HOURS = {"verify": 48, "reset": 1}


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)
    return f"scrypt$16384$8$1${salt.hex()}${digest.hex()}"


def check_password(password: str, stored: str | None) -> bool:
    try:
        _, n, r, p, salt, digest = (stored or "").split("$")
        found = hashlib.scrypt(
            password.encode(), salt=bytes.fromhex(salt), n=int(n), r=int(r), p=int(p)
        )
        return hmac.compare_digest(found.hex(), digest)
    except ValueError:
        hashlib.scrypt(password.encode(), salt=b"0" * 16, n=2**14, r=8, p=1)
        return False


def link_token(purpose: str, user_id: int, stamp: str) -> str:
    expires = int(time.time()) + LINK_HOURS[purpose] * 3600
    key = hashlib.sha256(f"Turbine Tech Assist-accounts:{SETTINGS.token}".encode())
    sig = hmac.new(
        key.digest(), f"{purpose}:{user_id}:{expires}:{stamp}".encode(), "sha256"
    ).hexdigest()
    return f"{user_id}.{expires}.{sig}"


def link_ok(purpose: str, token: str, stamp: str) -> bool:
    parts = token.split(".")
    if len(parts) != 3 or not parts[0].isdigit() or not parts[1].isdigit():
        return False
    if int(parts[1]) < time.time():
        return False
    key = hashlib.sha256(f"Turbine Tech Assist-accounts:{SETTINGS.token}".encode())
    sig = hmac.new(
        key.digest(), f"{purpose}:{parts[0]}:{parts[1]}:{stamp}".encode(), "sha256"
    ).hexdigest()
    return hmac.compare_digest(sig, parts[2])


def allowed_domains() -> list[str]:
    """The email domains that get access without the owner approving them, from
    ALLOWED_EMAIL_DOMAINS ("rwe.com, example.org"). Empty: the owner approves."""
    return [
        d.strip().lower().lstrip("@")
        for d in str(SETTINGS.allowed_email_domains or "").split(",")
        if d.strip()
    ]


def domain_allowed(email: str) -> bool:
    """Whether an email is on one of the allowed domains or their subdomains."""
    host = email.rsplit("@", 1)[-1].lower()
    return any(host == d or host.endswith(f".{d}") for d in allowed_domains())
