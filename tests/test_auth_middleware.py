"""
tests/test_auth_middleware.py
-----------------------------
Verify authentication middleware enforces API key protection across endpoints.
"""

import os
import pytest
from fastapi.testclient import TestClient
from backend.main import app

TEST_KEY = "test-secret-api-key-12345"


@pytest.fixture
def client_with_auth(monkeypatch):
    """Enable auth enforcement for test."""
    monkeypatch.setenv("API_KEY", TEST_KEY)
    monkeypatch.setenv("REQUIRE_AUTH", "true")
    monkeypatch.setenv("TEST_REQUIRE_AUTH", "true")
    return TestClient(app)


def test_public_health_accessible_without_key(client_with_auth):
    """Public /health must succeed without authentication."""
    resp = client_with_auth.get("/health")
    assert resp.status_code == 200
    assert resp.json().get("status") == "healthy"


def test_public_root_accessible_without_key(client_with_auth):
    """Public / must succeed without authentication."""
    resp = client_with_auth.get("/")
    assert resp.status_code == 200


def test_protected_endpoint_rejects_missing_key(client_with_auth):
    """Protected endpoints return 401 when X-API-Key header is missing."""
    resp = client_with_auth.get("/files")
    assert resp.status_code == 401
    assert "Invalid or missing API key" in resp.json().get("detail", "")


def test_protected_endpoint_rejects_invalid_key(client_with_auth):
    """Protected endpoints return 401 with wrong key."""
    resp = client_with_auth.get(
        "/files",
        headers={"X-API-Key": "wrong-key-value"}
    )
    assert resp.status_code == 401


def test_protected_endpoint_accepts_valid_key(client_with_auth):
    """Protected endpoints succeed with valid X-API-Key."""
    resp = client_with_auth.get(
        "/files",
        headers={"X-API-Key": TEST_KEY}
    )
    assert resp.status_code == 200
