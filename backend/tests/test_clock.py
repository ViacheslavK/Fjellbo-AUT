"""Tests for single clock source and X-Test-Now / X-Test-Chaos request isolation."""

from datetime import UTC, datetime

import pytest
from django.test import Client, override_settings

from config import clock


def test_clock_override_is_scoped() -> None:
    fixed = datetime(2027, 6, 15, 13, 0, tzinfo=UTC)
    with clock.override_now(fixed):
        assert clock.now() == fixed
        # Europe/Oslo is CEST (UTC+2) in June
        assert clock.oslo_now().hour == 15
        assert clock.oslo_today().isoformat() == "2027-06-15"

    assert clock.now() != fixed


@pytest.mark.django_db
@override_settings(TESTKIT_ENABLED=False, TESTKIT_TOKEN="valid-testkit-token-1234")
def test_chaos_header_ignored_when_testkit_disabled(client: Client) -> None:
    response = client.get(
        "/api/health",
        HTTP_X_TESTKIT_TOKEN="valid-testkit-token-1234",
        HTTP_X_TEST_CHAOS="status=503",
    )
    assert response.status_code == 200


@pytest.mark.django_db
@override_settings(TESTKIT_ENABLED=True, TESTKIT_TOKEN="valid-testkit-token-1234")
def test_chaos_header_triggers_503_when_authorized(client: Client) -> None:
    response = client.get(
        "/api/health",
        HTTP_X_TESTKIT_TOKEN="valid-testkit-token-1234",
        HTTP_X_TEST_CHAOS="status=503",
    )
    assert response.status_code == 503
    body = response.json()
    assert body["code"] == "test_chaos"
    assert body["request_id"] == response["X-Request-ID"]
