#!/usr/bin/env python3
import base64
import json
import os
import subprocess
import time
import urllib.request

from flask import Flask, jsonify, redirect, request
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicNumbers

REGION = os.environ["COGNITO_REGION"]
POOL_ID = os.environ["COGNITO_USER_POOL_ID"]
CLIENT_ID = os.environ["COGNITO_CLIENT_ID"]
AUTHORIZED_EMAIL = os.environ.get("AUTHORIZED_EMAIL", "aman.velorion@gmail.com").lower()
ISSUER = f"https://cognito-idp.{REGION}.amazonaws.com/{POOL_ID}"
JWKS_URL = f"{ISSUER}/.well-known/jwks.json"
COOKIE_NAME = "fynlop_id_token"
JWKS = None
JWKS_REFRESHED_AT = 0

app = Flask(__name__)


def b64url(value):
    return int.from_bytes(base64.urlsafe_b64decode(value + "=" * (-len(value) % 4)), "big")


def load_jwks(force=False):
    global JWKS, JWKS_REFRESHED_AT
    if JWKS and not force and time.time() - JWKS_REFRESHED_AT < 300:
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
        signing_key = next((key for key in load_jwks(force=True) if key.get("kid") == header.get("kid")), None)
    if not signing_key:
        raise ValueError("Unrecognized signing key")
    public_key = RSAPublicNumbers(b64url(signing_key["e"]), b64url(signing_key["n"])).public_key()
    signature = base64.urlsafe_b64decode(segments[2] + "=" * (-len(segments[2]) % 4))
    public_key.verify(signature, f"{segments[0]}.{segments[1]}".encode("ascii"), padding.PKCS1v15(), hashes.SHA256())
    return payload


def request_token():
    authorization = request.headers.get("Authorization", "")
    if authorization.startswith("Bearer "):
        return authorization[7:].strip()
    return request.cookies.get(COOKIE_NAME)


def authorized():
    token = request_token()
    if not token:
        return None
    try:
        verify_token(token)
        return True
    except Exception:
        return None


def run_agent(arguments):
    result = subprocess.run(
        ["/home/ubuntu/ComfyUI/venv/bin/python", "/home/ubuntu/fynlop-agent.py", *arguments],
        text=True,
        capture_output=True,
        timeout=95,
        check=False,
    )
    if result.stdout.strip():
        try:
            return result.returncode, json.loads(result.stdout)
        except json.JSONDecodeError:
            pass
    return result.returncode, {"error": result.stderr.strip() or "GPU management command failed."}


@app.get("/auth/verify")
def auth_verify():
    return ("", 200) if authorized() else ("", 401)


@app.get("/auth/login")
def auth_login():
    original = request.args.get("return", "https://studio.fynlop.com/")
    if not original.startswith("https://studio.fynlop.com/"):
        original = "https://studio.fynlop.com/"
    from urllib.parse import quote
    return redirect(f"https://app.fynlop.com/login?studio_return={quote(original, safe='')}")


@app.get("/api/manage/status")
def manage_status():
    if not authorized():
        return jsonify(error="Unauthorized"), 401
    code, payload = run_agent(["status"])
    return jsonify(payload), 200 if code == 0 else 503


@app.get("/api/manage/logs/<app_id>/<count>")
def manage_logs(app_id, count):
    if not authorized():
        return jsonify(error="Unauthorized"), 401
    code, payload = run_agent(["logs", app_id, count])
    return jsonify(payload), 200 if code == 0 else 503


@app.post("/api/manage/action/<operation>/<app_id>")
def manage_action(operation, app_id):
    if operation not in ("start", "stop", "restart"):
        return jsonify(error="Unsupported application action."), 400
    if not authorized():
        return jsonify(error="Unauthorized"), 401
    code, payload = run_agent(["action", operation, app_id])
    return jsonify(payload), 200 if code == 0 else 409


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=7899, threaded=True)
