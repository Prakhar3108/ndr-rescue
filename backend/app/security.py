"""Desk login tokens, and encryption for TMS keys that eval conversations bring along."""

import base64
import hashlib
import hmac
from datetime import UTC, datetime, timedelta

import jwt
from cryptography.fernet import Fernet
from fastapi import HTTPException, Request


class Vault:
    def __init__(self, secret: str):
        self._fernet = Fernet(base64.urlsafe_b64encode(hashlib.sha256(secret.encode()).digest()))

    def seal(self, value: str) -> str:
        return self._fernet.encrypt(value.encode()).decode()

    def open(self, sealed: str) -> str:
        return self._fernet.decrypt(sealed.encode()).decode()


def check_password(given: str, expected: str) -> bool:
    return bool(expected) and hmac.compare_digest(given.encode(), expected.encode())


def make_token(name: str, secret: str) -> str:
    return jwt.encode({"sub": name, "exp": datetime.now(UTC) + timedelta(hours=12)}, _key(secret), algorithm="HS256")


def desk_user(request: Request) -> str:
    """FastAPI dependency: the name of the signed-in desk agent."""
    header = request.headers.get("Authorization", "")
    try:
        return jwt.decode(header.removeprefix("Bearer "), _key(request.app.state.settings.app_secret), algorithms=["HS256"])["sub"]
    except jwt.PyJWTError:
        raise HTTPException(401, "Please sign in") from None


def _key(secret: str) -> bytes:
    return hashlib.sha256(b"desk-token:" + secret.encode()).digest()
