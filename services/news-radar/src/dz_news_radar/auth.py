from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import Request, Response

from .database import connect
from .normalization import utc_now

SESSION_COOKIE = "dz_media_session"


def hash_password(password: str, salt_hex: str | None = None) -> tuple[str, str]:
    salt = bytes.fromhex(salt_hex) if salt_hex else secrets.token_bytes(16)
    digest = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=2**14,
        r=8,
        p=1,
        dklen=64,
    )
    return salt.hex(), digest.hex()


def verify_password(password: str, salt_hex: str, expected_hash: str) -> bool:
    _, actual = hash_password(password, salt_hex)
    return hmac.compare_digest(actual, expected_hash)


def token_digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def current_admin(request: Request, database_path: Any) -> dict | None:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        return None
    with connect(database_path) as connection:
        row = connection.execute(
            """
            SELECT admin_users.id, admin_users.username, admin_sessions.id AS session_id
            FROM admin_sessions
            JOIN admin_users ON admin_users.id = admin_sessions.user_id
            WHERE admin_sessions.token_hash = ?
              AND admin_sessions.revoked_at IS NULL
              AND admin_sessions.expires_at > ?
            """,
            (token_digest(token), utc_now()),
        ).fetchone()
    return dict(row) if row else None


def issue_session(user_id: int, settings: Any, request: Request, response: Response, database_path: Any) -> None:
    token = secrets.token_urlsafe(32)
    now = datetime.now(UTC)
    expires = now + timedelta(hours=settings.session_ttl_hours)
    with connect(database_path) as connection:
        connection.execute(
            """
            INSERT INTO admin_sessions(user_id, token_hash, expires_at, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (user_id, token_digest(token), expires.isoformat(), now.isoformat()),
        )
    response.set_cookie(
        key=SESSION_COOKIE,
        value=token,
        httponly=True,
        secure=request.url.scheme == "https",
        samesite="strict",
        path="/",
        max_age=settings.session_ttl_hours * 60 * 60,
    )


def revoke_current_session(request: Request, database_path: Any) -> None:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        return
    with connect(database_path) as connection:
        connection.execute(
            "UPDATE admin_sessions SET revoked_at = ? WHERE token_hash = ? AND revoked_at IS NULL",
            (utc_now(), token_digest(token)),
        )


def clear_session_cookie(response: Response, *, secure: bool = False) -> None:
    response.delete_cookie(
        key=SESSION_COOKIE,
        path="/",
        httponly=True,
        samesite="strict",
        secure=secure,
    )
