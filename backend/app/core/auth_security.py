"""Password hashing, opaque session IDs, and browser CSRF protection."""

import hashlib
import hmac
import re
import secrets

N = 2**17
R = 8
P = 1
MAXMEM = 256 * 1024 * 1024
USERNAME = re.compile(r"[a-z0-9][a-z0-9_.-]{2,63}\Z")
TOKEN = re.compile(r"[A-Za-z0-9_-]{43}\Z")
DUMMY = "scrypt$" + "00" * 16 + "$" + "00" * 32


def normalize_username(value: str) -> str:
    value = value.strip().lower()
    if not USERNAME.fullmatch(value):
        raise ValueError("Username must be 3–64 English letters, numbers, . _ or -.")
    return value


def _derive(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=N,
        r=R,
        p=P,
        maxmem=MAXMEM,
        dklen=32,
    )


def hash_password(password: str) -> str:
    if not 12 <= len(password) <= 128:
        raise ValueError("Use a password of 12–128 characters.")
    salt = secrets.token_bytes(16)
    return f"scrypt${salt.hex()}${_derive(password, salt).hex()}"


def verify_password(password: str, stored: str) -> bool:
    if len(password) > 128:
        return False
    try:
        scheme, salt_hex, digest_hex = stored.split("$")
        salt, expected = bytes.fromhex(salt_hex), bytes.fromhex(digest_hex)
        if scheme != "scrypt" or len(salt) != 16 or len(expected) != 32:
            return False
        return hmac.compare_digest(_derive(password, salt), expected)
    except (UnicodeError, ValueError):
        return False


def token_digest(token: str | None) -> str | None:
    if not token or not TOKEN.fullmatch(token):
        return None
    return hashlib.sha256(token.encode("ascii")).hexdigest()


def new_token() -> str:
    return secrets.token_urlsafe(32)


def csrf_token(token: str) -> str:
    return hmac.new(token.encode("ascii"), b"ptbiz-csrf-v1", hashlib.sha256).hexdigest()
