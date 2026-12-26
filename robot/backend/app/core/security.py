"""Password hashing (PBKDF2-SHA256) and JWT sessions. No secrets are hard-coded: JWT_SECRET comes from the environment,
or a random one is generated once and kept in the document store."""
from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import time

import jwt

from app.core import runtime
from app.storage.docstore import DocStore

ITER = 310_000
_FAILS: dict[str, list[float]] = {}


def hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ITER)
    return f"pbkdf2${ITER}${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, it, salt, dk = stored.split("$")
        calc = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(it))
        return hmac.compare_digest(calc.hex(), dk)
    except Exception:
        return False


def _secret(store: DocStore) -> str:
    if runtime.CFG.jwt_secret:
        return runtime.CFG.jwt_secret
    with store.lock:
        doc = store.get("meta", "jwt_secret")
        if not doc:
            doc = {"v": secrets.token_urlsafe(48)}
            store.put("meta", "jwt_secret", doc)
        return doc["v"]


def create_token(store: DocStore, username: str) -> str:
    now = int(time.time())
    return jwt.encode({"sub": username, "iat": now, "exp": now + runtime.CFG.jwt_expire_minutes * 60}, _secret(store), algorithm="HS256")


def decode_token(store: DocStore, token: str) -> str | None:
    try:
        return jwt.decode(token, _secret(store), algorithms=["HS256"])["sub"]
    except Exception:
        return None


def check_throttle(key: str, limit: int = 5, window: int = 300) -> bool:
    now = time.time()
    hits = [t for t in _FAILS.get(key, []) if now - t < window]
    _FAILS[key] = hits
    return len(hits) < limit


def record_failure(key: str) -> None:
    _FAILS.setdefault(key, []).append(time.time())


def clear_failures(key: str) -> None:
    _FAILS.pop(key, None)


def validate_password_strength(pw: str) -> str | None:
    if len(pw) < 10:
        return "Şifre en az 10 karakter olmalı"
    if pw.lower() == pw or pw.upper() == pw or not any(c.isdigit() for c in pw):
        return "Şifre büyük harf, küçük harf ve rakam içermeli"
    return None
