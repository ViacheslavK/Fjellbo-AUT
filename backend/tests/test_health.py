"""Tests for GET /api/health, X-Request-ID, and SPA fallback."""

import pytest
from django.conf import settings
from django.db import connection
from django.test import Client


@pytest.mark.django_db
def test_health_endpoint_returns_status_version_and_db_engine(client: Client) -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response["X-Request-ID"]

    body = response.json()
    assert body == {
        "status": "ok",
        "version": settings.APP_VERSION,
        "db_engine": connection.vendor,
    }


@pytest.mark.django_db
def test_health_endpoint_echoes_provided_request_id(client: Client) -> None:
    response = client.get("/api/health", HTTP_X_REQUEST_ID="req-phase0-123")
    assert response.status_code == 200
    assert response["X-Request-ID"] == "req-phase0-123"


def test_spa_fallback_serves_html(client: Client) -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert "text/html" in response["Content-Type"]
