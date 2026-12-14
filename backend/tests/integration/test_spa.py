"""The API process serves the built frontend (app/spa.py): no API shadowing, no file leaks."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def dist(tmp_path):
    d = tmp_path / "dist"
    (d / "assets").mkdir(parents=True)
    (d / "index.html").write_text("<!doctype html><title>DataSheet Pilot</title>", encoding="utf-8")
    (d / "assets" / "index-abc123.js").write_text("console.log(1)", encoding="utf-8")
    (d / "favicon.svg").write_text("<svg/>", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("outside the build", encoding="utf-8")
    return d


@pytest.fixture()
def client(app_env, dist, monkeypatch):
    from app.settings import get_settings

    monkeypatch.setenv("DSP_SERVE_FRONTEND", "true")
    monkeypatch.setenv("DSP_FRONTEND_DIST", str(dist))
    get_settings.cache_clear()
    from app.main import create_app

    return TestClient(create_app())


def test_root_and_client_routes_return_the_app_page(client):
    for path in ("/", "/tbe", "/projects/123?project=x", "/login"):
        r = client.get(path)
        assert r.status_code == 200, path
        assert "DataSheet Pilot" in r.text
        assert r.headers["cache-control"] == "no-cache"


def test_build_assets_are_served_and_cached(client):
    r = client.get("/assets/index-abc123.js")
    assert r.status_code == 200
    assert r.text == "console.log(1)"
    assert "immutable" in r.headers["cache-control"]
    assert client.get("/favicon.svg").status_code == 200


def test_missing_asset_is_404_not_the_app_page(client):
    assert client.get("/assets/missing.js").status_code == 404


def test_api_paths_are_never_shadowed(client):
    assert client.get("/api/health").json() == {"status": "ok"}
    r = client.get("/api/v1/does-not-exist")
    assert r.status_code == 404
    assert r.headers["content-type"].startswith("application/problem+json")
    # Unauthenticated API calls still get 401, not the page.
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.get("/openapi.json").json()["info"]["title"] == "DataSheet Pilot API"


def test_files_outside_the_build_are_not_served(client):
    for path in ("/../secret.txt", "/%2e%2e/secret.txt", "/assets/../../secret.txt"):
        r = client.get(path)
        assert "outside the build" not in r.text, path


def test_no_build_means_nothing_mounted(app_env, tmp_path, monkeypatch):
    from app.settings import get_settings

    monkeypatch.setenv("DSP_SERVE_FRONTEND", "true")
    monkeypatch.setenv("DSP_FRONTEND_DIST", str(tmp_path / "no-build"))
    get_settings.cache_clear()
    from app.main import create_app

    c = TestClient(create_app())
    assert c.get("/").status_code == 404
    assert c.get("/api/health").status_code == 200
