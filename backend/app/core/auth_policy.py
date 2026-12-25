"""Fail closed unless the local or explicitly configured HTTPS topology matches."""

import hmac
import os
import re
from dataclasses import dataclass
from urllib.parse import urlsplit

LOCAL = {"127.0.0.1", "::1"}
LOCAL_HOSTS = {"localhost:5173", "127.0.0.1:5173", "localhost:8000", "127.0.0.1:8000"}
LOCAL_ORIGINS = {"http://localhost:5173", "http://127.0.0.1:5173"}


@dataclass(frozen=True)
class AuthPolicy:
    production: bool = False
    origin: str = ""
    host: str = ""
    secret: str = ""

    @property
    def cookie(self):
        return "__Host-ptbiz_session" if self.production else "ptbiz_session"

    def allowed(self, request):
        if request.client is None or request.client.host not in LOCAL:
            return False
        host = request.headers.get("host", "").lower()
        if not self.production:
            return host in LOCAL_HOSTS and not any(
                key == "forwarded"
                or key.startswith("x-forwarded-")
                or key == "x-ptbiz-proxy-secret"
                for key in request.headers
            )
        supplied = request.headers.get("x-ptbiz-proxy-secret", "")
        return (
            host == self.host
            and request.headers.get("x-forwarded-proto") == "https"
            and supplied.isascii()
            and hmac.compare_digest(supplied, self.secret)
        )

    def allowed_origin(self, value):
        return value == self.origin if self.production else value in LOCAL_ORIGINS


def load_policy():
    mode = os.getenv("PTBIZ_AUTH_MODE", "local")
    if mode == "local":
        return AuthPolicy()
    if mode != "production":
        raise RuntimeError("Invalid PTBIZ_AUTH_MODE.")
    origin = os.getenv("PTBIZ_PUBLIC_ORIGIN", "")
    secret = os.getenv("PTBIZ_PROXY_SECRET", "")
    parsed = urlsplit(origin)
    # A canonical HTTPS public DNS hostname, no path, port, or credentials.
    host = parsed.hostname or ""
    valid_host = re.fullmatch(
        r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]*[a-z0-9])?)+",
        host,
    )
    if not valid_host or origin != "https://" + host or host.endswith(".localhost"):
        raise RuntimeError("Set PTBIZ_PUBLIC_ORIGIN to the exact HTTPS hostname.")
    if not re.fullmatch(r"[A-Za-z0-9_-]{43,128}", secret):
        raise RuntimeError("Set PTBIZ_PROXY_SECRET to a random URL-safe secret.")
    return AuthPolicy(True, origin, host, secret)
