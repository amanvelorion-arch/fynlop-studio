#!/usr/bin/env python3
import base64
import json
import os
import subprocess
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, urlparse

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicNumbers

REGION = os.environ.get("COGNITO_REGION", "")
POOL_ID = os.environ.get("COGNITO_USER_POOL_ID", "")
CLIENT_ID = os.environ.get("COGNITO_CLIENT_ID", "")
AUTHORIZED_EMAIL = os.environ.get("AUTHORIZED_EMAIL", "aman.velorion@gmail.com").lower()
ISSUER = f"https://cognito-idp.{REGION}.amazonaws.com/{POOL_ID}"
JWKS_URL = f"{ISSUER}/.well-known/jwks.json"
COOKIE_NAME = "fynlop_id_token"
JWKS = None
JWKS_REFRESHED_AT = 0


def b64url(value):
    return int.from_bytes(base64.urlsafe_b64decode(value + "=" * (-len(value) % 4)), "big")


def load_jwks():
    global JWKS, JWKS_REFRESHED_AT
    if JWKS and time.time() - JWKS_REFRESHED_AT < 300:
        return JWKS
    with urllib.request.urlopen(JWKS_URL, timeout=5) as response:
        JWKS = json.load(response)["keys"]
    JWKS_REFRESHED_AT = time.time()
    return JWKS


def verify_token(token):
    segments = token.split(".")
    if len(segments) != 3:
        raise ValueError("Malformed JWT")
    header = json.loads(base64.urlsafe_b64decode(segments[0] + "=" * (-len(segments[0]) % 4)))
    payload = json.loads(base64.urlsafe_b64decode(segments[1] + "=" * (-len(segments[1]) % 4)))
    if header.get("alg") != "RS256":
        raise ValueError("Unsupported JWT algorithm")
    if payload.get("iss") != ISSUER:
        raise ValueError("Invalid issuer")
    if payload.get("aud") != CLIENT_ID:
        raise ValueError("Invalid audience")
    if int(payload.get("exp", 0)) <= int(time.time()):
        raise ValueError("Expired JWT")
    email = str(payload.get("email", "")).lower()
    email_verified = payload.get("email_verified") is True or payload.get("email_verified") == "true"
    if email != AUTHORIZED_EMAIL or not email_verified:
        raise ValueError("Forbidden")
    signing_key = next((key for key in load_jwks() if key.get("kid") == header.get("kid")), None)
    if not signing_key:
        global JWKS
        JWKS = None
        signing_key = next((key for key in load_jwks() if key.get("kid") == header.get("kid")), None)
    if not signing_key:
        raise ValueError("Unrecognized signing key")
    public_key = RSAPublicNumbers(b64url(signing_key["e"]), b64url(signing_key["n"])).public_key()
    signature = base64.urlsafe_b64decode(segments[2] + "=" * (-len(segments[2]) % 4))
    signing_input = f"{segments[0]}.{segments[1]}".encode("ascii")
    public_key.verify(signature, signing_input, padding.PKCS1v15(), hashes.SHA256())
    return payload


def request_cookie(handler):
    cookie = handler.headers.get("Cookie", "")
    for entry in cookie.split(";"):
        name, separator, value = entry.strip().partition("=")
        if separator and name == COOKIE_NAME:
            return value
    return None


def request_token(handler):
    authorization = handler.headers.get("Authorization", "")
    if authorization.startswith("Bearer "):
        return authorization[7:].strip()
    return request_cookie(handler)


def run_agent(arguments):
    result = subprocess.run(
        ["/home/ubuntu/ComfyUI/venv/bin/python", "/home/ubuntu/fynlop-agent.py", *arguments],
        text=True,
        capture_output=True,
        timeout=95,
        check=False,
    )
    output = result.stdout.strip()
    if output:
        try:
            return result.returncode, json.loads(output)
        except json.JSONDecodeError:
            pass
    return result.returncode, {"error": result.stderr.strip() or "GPU management command failed."}


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format_string, *args):
        return

    def send_status(self, status, location=None):
        self.send_response(status)
        if location:
            self.send_header("Location", location)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def send_json(self, status, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/auth/verify":
            token = request_token(self)
            if not token:
                self.send_status(401)
                return
            try:
                verify_token(token)
                self.send_status(200)
            except Exception:
                self.send_status(401)
            return
        if path == "/auth/login":
            original = parse_qs(urlparse(self.path).query).get("return", ["https://studio.fynlop.com/"])[0]
            if not original.startswith("https://studio.fynlop.com/"):
                original = "https://studio.fynlop.com/"
            location = (
                f"https://app.fynlop.com/login?studio_return="
                f"{quote(original, safe='')}"
            )
            self.send_status(302, location)
            return
        if path == "/api/manage/status":
            token = request_token(self)
            if not token:
                self.send_status(401)
                return
            try:
                verify_token(token)
                code, payload = run_agent(["status"])
                self.send_json(code if code == 0 else 503, payload)
            except Exception as error:
                self.send_json(401 if "Forbidden" in str(error) or "audience" in str(error) or "issuer" in str(error) else 503,
                               {"error": str(error)})
            return
        if path.startswith("/api/manage/logs/"):
            token = request_token(self)
            if not token:
                self.send_status(401)
                return
            try:
                verify_token(token)
                parts = path.split("/")
                app_id, count = parts[-2], parts[-1]
                code, payload = run_agent(["logs", app_id, count])
                self.send_json(code if code == 0 else 503, payload)
            except Exception as error:
                self.send_json(401 if "Forbidden" in str(error) else 503, {"error": str(error)})
            return
        self.send_status(404)

    def do_POST(self):
        path = urlparse(self.path).path
        if path.startswith("/api/manage/action/"):
            token = request_token(self)
            if not token:
                self.send_json(401, {"error": "Unauthorized"})
                return
            try:
                verify_token(token)
                parts = path.split("/")
                operation, app_id = parts[-2], parts[-1]
                if operation not in ("start", "stop", "restart"):
                    self.send_json(400, {"error": "Unsupported application action."})
                    return
                code, payload = run_agent(["action", operation, app_id])
                self.send_json(code if code == 0 else 409, payload)
            except Exception as error:
                self.send_json(401 if "Forbidden" in str(error) else 503, {"error": str(error)})
            return
        self.send_status(404)


if __name__ == "__main__":
    if not REGION or not POOL_ID or not CLIENT_ID:
        raise SystemExit("Cognito environment variables are required.")
    ThreadingHTTPServer(("127.0.0.1", 7899), Handler).serve_forever()
