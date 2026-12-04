from __future__ import annotations

import sys


def test_server_entrypoint_binds_loopback_and_uses_one_worker(monkeypatch):
    import dz_news_radar.server as server

    captured = {}
    monkeypatch.setattr(sys, "argv", ["dz-news-radar-server", "--host", "127.0.0.1", "--port", "8765"])
    monkeypatch.setattr(server.uvicorn, "run", lambda app, **kwargs: captured.update(kwargs))

    server.main()

    assert captured["host"] == "127.0.0.1"
    assert captured["port"] == 8765
    assert captured["workers"] == 1
    assert captured["access_log"] is False
