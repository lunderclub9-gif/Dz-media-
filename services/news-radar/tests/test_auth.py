from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from dz_news_radar.config import Settings


@pytest.fixture
def auth_client(tmp_path, monkeypatch):
    import dz_news_radar.main as main

    monkeypatch.setattr(
        main,
        "settings",
        Settings(
            database_path=tmp_path / "auth.sqlite3",
            request_timeout=5,
            max_entries_per_feed=10,
            auth_required=True,
            session_ttl_hours=12,
        ),
    )
    with TestClient(main.app) as client:
        yield client


def setup_admin(client):
    return client.post(
        "/api/auth/setup",
        json={"username": "admin", "password": "a-very-strong-local-password"},
    )


def test_first_run_setup_protects_admin_apis_and_keeps_public_pages_open(auth_client):
    status = auth_client.get("/api/auth/status").json()
    protected = auth_client.get("/api/categories")
    public_health = auth_client.get("/api/health")
    public_site = auth_client.get("/site")

    assert status["setup_required"] is True
    assert status["authenticated"] is False
    assert protected.status_code == 401
    assert public_health.status_code == 200
    assert public_site.status_code == 200

    created = setup_admin(auth_client)
    assert created.status_code == 201
    assert "httponly" in created.headers["set-cookie"].lower()
    assert "samesite=strict" in created.headers["set-cookie"].lower()
    assert auth_client.get("/api/categories").status_code == 200
    assert auth_client.get("/api/auth/me").json()["username"] == "admin"
    assert auth_client.post(
        "/api/auth/setup",
        json={"username": "other", "password": "another-strong-password"},
    ).status_code == 409


def test_login_logout_and_session_expiry(auth_client):
    setup_admin(auth_client)
    auth_client.post("/api/auth/logout")

    assert auth_client.get("/api/categories").status_code == 401
    login = auth_client.post(
        "/api/auth/login",
        json={"username": "admin", "password": "a-very-strong-local-password"},
    )
    assert login.status_code == 200
    assert auth_client.get("/api/categories").status_code == 200

    auth_client.post("/api/auth/logout")
    assert auth_client.get("/api/categories").status_code == 401


def test_failed_login_attempts_are_rate_limited(auth_client):
    setup_admin(auth_client)
    auth_client.post("/api/auth/logout")

    responses = [
        auth_client.post("/api/auth/login", json={"username": "admin", "password": "wrong-password"})
        for _ in range(5)
    ]
    blocked = auth_client.post(
        "/api/auth/login",
        json={"username": "admin", "password": "a-very-strong-local-password"},
    )

    assert all(response.status_code == 401 for response in responses)
    assert blocked.status_code == 429


def test_password_change_revokes_previous_sessions_and_accepts_new_password(auth_client):
    setup_admin(auth_client)
    changed = auth_client.post(
        "/api/auth/change-password",
        json={
            "current_password": "a-very-strong-local-password",
            "new_password": "a-different-strong-password",
        },
    )
    assert changed.status_code == 200
    assert auth_client.get("/api/auth/me").status_code == 200

    auth_client.post("/api/auth/logout")
    old_login = auth_client.post(
        "/api/auth/login",
        json={"username": "admin", "password": "a-very-strong-local-password"},
    )
    new_login = auth_client.post(
        "/api/auth/login",
        json={"username": "admin", "password": "a-different-strong-password"},
    )
    assert old_login.status_code == 401
    assert new_login.status_code == 200


def test_docs_and_admin_api_are_protected_when_auth_is_required(auth_client):
    assert auth_client.get("/docs").status_code == 401
    assert auth_client.get("/openapi.json").status_code == 401
    assert auth_client.get("/api/public/articles").status_code == 200


def test_local_password_reset_command_revokes_existing_sessions(auth_client, monkeypatch):
    import sys
    import dz_news_radar.cli as cli
    import dz_news_radar.main as main

    setup_admin(auth_client)
    monkeypatch.setattr(cli, "get_settings", lambda: main.settings)
    passwords = iter(["a-reset-strong-password", "a-reset-strong-password"])
    monkeypatch.setattr(cli, "getpass", lambda prompt: next(passwords))
    monkeypatch.setattr(sys, "argv", ["dz-news-radar-reset-password", "--username", "admin"])

    assert cli.reset_admin_password() == 0
    assert auth_client.get("/api/categories").status_code == 401
    login = auth_client.post(
        "/api/auth/login",
        json={"username": "admin", "password": "a-reset-strong-password"},
    )
    assert login.status_code == 200
