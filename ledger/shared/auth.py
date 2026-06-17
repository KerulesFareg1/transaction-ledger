from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time
from typing import Annotated, Any

from fastapi import Header, HTTPException

from ledger.shared.schemas import LoginRequest, LoginResponse


DEFAULT_TOKEN_TTL_SECONDS = 3600


def authenticate(login: LoginRequest) -> LoginResponse:
    expected_username = os.getenv("LEDGER_AUTH_USERNAME", "admin")
    expected_password = os.getenv("LEDGER_AUTH_PASSWORD", "password")
    if not (
        hmac.compare_digest(login.username, expected_username)
        and hmac.compare_digest(login.password, expected_password)
    ):
        raise HTTPException(status_code=401, detail="invalid credentials")

    expires_in = int(os.getenv("LEDGER_AUTH_TOKEN_TTL_SECONDS", str(DEFAULT_TOKEN_TTL_SECONDS)))
    access_token = create_access_token(login.username, expires_in)
    return LoginResponse(
        tokenType="Bearer",
        accessToken=access_token,
        authorization=f"Bearer {access_token}",
        expiresIn=expires_in,
    )


def require_authorization(
    authorization: Annotated[str | None, Header(alias="Authorization")] = None,
) -> str:
    if not authorization:
        raise HTTPException(status_code=401, detail="authorization token required")

    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(status_code=401, detail="invalid authorization token")

    verify_access_token(token)
    return authorization


def create_access_token(username: str, expires_in_seconds: int) -> str:
    expires_at = int(time.time()) + expires_in_seconds
    payload = {"sub": username, "exp": expires_at}
    encoded_payload = _base64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signature = _sign(encoded_payload)
    return f"{encoded_payload}.{signature}"


def verify_access_token(token: str) -> dict[str, Any]:
    encoded_payload, separator, signature = token.partition(".")
    if not separator or not encoded_payload or not signature:
        raise HTTPException(status_code=401, detail="invalid authorization token")

    expected_signature = _sign(encoded_payload)
    if not hmac.compare_digest(signature, expected_signature):
        raise HTTPException(status_code=401, detail="invalid authorization token")

    try:
        payload = json.loads(_base64url_decode(encoded_payload))
    except (json.JSONDecodeError, ValueError):
        raise HTTPException(status_code=401, detail="invalid authorization token") from None

    expires_at = payload.get("exp")
    if not isinstance(expires_at, int) or expires_at < int(time.time()):
        raise HTTPException(status_code=401, detail="authorization token expired")
    return payload


def _sign(encoded_payload: str) -> str:
    digest = hmac.new(
        _token_secret(),
        encoded_payload.encode("ascii"),
        hashlib.sha256,
    ).digest()
    return _base64url_encode(digest)


def _token_secret() -> bytes:
    return os.getenv("LEDGER_AUTH_TOKEN_SECRET", "ledger-dev-token-secret").encode("utf-8")


def _base64url_encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def _base64url_decode(value: str) -> str:
    padding = "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode(f"{value}{padding}").decode("utf-8")
