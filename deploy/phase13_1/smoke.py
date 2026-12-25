"""Validate HTTPS without changing DNS or trusting a CA system-wide."""

import getpass
import http.client
import json
import socket
import ssl
from http.cookies import SimpleCookie
from pathlib import Path


class LocalHTTPS(http.client.HTTPSConnection):
    def connect(self):
        self.sock = self._context.wrap_socket(
            socket.create_connection(("127.0.0.1", 443), timeout=15),
            server_hostname="ptbiz.test",
        )


def request(method, path, headers=None, body=None):
    context = ssl.create_default_context(
        cafile=str(Path(__file__).with_name("stage-root.crt"))
    )
    conn = LocalHTTPS("ptbiz.test", context=context, timeout=15)
    try:
        conn.request(method, path, body=body, headers=headers or {})
        response = conn.getresponse()
        return response.status, dict(response.getheaders()), response.read()
    finally:
        conn.close()


def main():
    status, _, body = request("GET", "/")
    assert status == 200 and b'id="root"' in body, "Frontend did not load."
    assert request("GET", "/api/v1/auth/session")[0] == 401, (
        "Anonymous request not denied."
    )
    username = input("Staging username: ")
    password = getpass.getpass("Staging password: ")
    payload = json.dumps({"username": username, "password": password})
    headers = {"Content-Type": "application/json", "Origin": "https://ptbiz.test"}
    status, response_headers, body = request(
        "POST", "/api/v1/auth/login", headers, payload
    )
    assert status == 200, f"Login failed ({status})."
    header = next(v for k, v in response_headers.items() if k.lower() == "set-cookie")
    cookie = SimpleCookie(header)["__Host-ptbiz_session"]
    assert (
        cookie["secure"]
        and cookie["httponly"]
        and cookie["samesite"].lower() == "strict"
    )
    headers = {"Cookie": "__Host-ptbiz_session=" + cookie.value}
    assert request("GET", "/api/v1/auth/session", headers)[0] == 200
    assert request("GET", "/api/v1/health/ready", headers)[0] == 200
    assert (
        request(
            "POST", "/api/v1/auth/logout", {**headers, "Origin": "https://ptbiz.test"}
        )[0]
        == 403
    )
    headers.update(
        {"Origin": "https://ptbiz.test", "X-PTBiz-CSRF": json.loads(body)["csrf"]}
    )
    assert request("POST", "/api/v1/auth/logout", headers)[0] == 200
    assert request("GET", "/api/v1/auth/session", headers)[0] == 401
    print(
        "PASS: frontend, HTTPS, anonymous denial, secure cookie, PostgreSQL health, CSRF, logout."
    )


if __name__ == "__main__":
    main()
