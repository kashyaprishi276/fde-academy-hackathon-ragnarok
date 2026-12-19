"""Demo sign-in for the web page: role-based accounts checked against app/users.json.

This is an RBAC-like layer for the UI, not a production identity system:
  * app/users.json holds each account's username, role, LaneSure user ID and a salted PBKDF2-SHA256 hash of its
    password. No plain-text password is ever stored in it. Add or change accounts with tools/add_user.py.
  * POST /login checks username + password + the role picked on the login page, and returns a signed token
    (HMAC-SHA256, expires after AUTH_TTL_HOURS, default 12).
  * When a request carries that token (Authorization: Bearer ...), /ask and /source use the token's role and ID,
    so the page cannot be used to ask as someone else. Requests without a token keep the original /ask contract
    (the user in the body), so the scorer and the judges' runner work unchanged.
The signing key comes from AUTH_SECRET (app/.env). Without it a random key is made at start-up, which signs
everyone out when the server restarts.
"""
import base64
import hashlib
import hmac
import json
import os
import secrets
import time

HERE = os.path.dirname(os.path.abspath(__file__))
USERS_FILE = os.environ.get("USERS_FILE", os.path.join(HERE, "users.json"))
ITERATIONS = 200_000
TTL = int(float(os.environ.get("AUTH_TTL_HOURS", "12")) * 3600)
_SECRET = (os.environ.get("AUTH_SECRET") or secrets.token_hex(32)).encode()
ROLES = ("customer", "claims_executive", "claims_manager")


def hash_password(password, salt=None, iterations=ITERATIONS):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), iterations).hex()
    return {"salt": salt, "hash": digest, "iterations": iterations}


def load_users():
    if not os.path.isfile(USERS_FILE):
        return []
    with open(USERS_FILE, encoding="utf-8") as f:
        return json.load(f).get("users", [])


def save_users(users):
    with open(USERS_FILE, "w", encoding="utf-8") as f:
        json.dump({"_note": "Passwords are salted PBKDF2-SHA256 hashes. Manage with tools/add_user.py.",
                   "users": users}, f, indent=2)
        f.write("\n")


def public(u):
    return {"username": u["username"], "id": u["user_id"], "role": u["role"], "name": u.get("name") or u["username"]}


def check_login(username, password, role):
    """The account if username, password and role all match, else None. Same work either way (no user probing)."""
    username = (username or "").strip().lower()
    u = next((x for x in load_users() if x["username"].lower() == username), None)
    ref = u or {"salt": "00" * 16, "hash": "", "iterations": ITERATIONS}
    ok = hmac.compare_digest(hash_password(password or "", ref["salt"], ref.get("iterations", ITERATIONS))["hash"],
                             ref["hash"])
    if not (u and ok and u["role"] == role):
        return None
    return public(u)


def _b64(b):
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def _unb64(s):
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def make_token(user):
    body = _b64(json.dumps({**user, "exp": int(time.time()) + TTL}).encode())
    return body + "." + _b64(hmac.new(_SECRET, body.encode(), hashlib.sha256).digest())


def read_token(token):
    """The signed-in account for a token, or None if it is missing, tampered with or expired."""
    try:
        body, sig = (token or "").split(".", 1)
        if not hmac.compare_digest(_unb64(sig), hmac.new(_SECRET, body.encode(), hashlib.sha256).digest()):
            return None
        data = json.loads(_unb64(body))
        if data.get("exp", 0) < time.time() or data.get("role") not in ROLES:
            return None
        return {k: data[k] for k in ("username", "id", "role", "name")}
    except Exception:
        return None


def bearer(authorization):
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    return None
