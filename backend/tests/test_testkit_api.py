"""API tests for testkit gating, deterministic seed, scenarios, and dev mailbox (Section 7)."""

import json

import pytest
from django.test import Client, override_settings

TOKEN = "testkit-secret-token-phase2"


@pytest.mark.django_db
@override_settings(TESTKIT_ENABLED=False, TESTKIT_TOKEN=TOKEN)
def test_testkit_routes_return_404_when_disabled(client: Client) -> None:
    assert client.post("/api/testkit/reset", HTTP_X_TESTKIT_TOKEN=TOKEN).status_code == 404
    assert client.get("/api/testkit/mailbox", HTTP_X_TESTKIT_TOKEN=TOKEN).status_code == 404


@pytest.mark.django_db
@override_settings(TESTKIT_ENABLED=True, TESTKIT_TOKEN=TOKEN)
def test_testkit_routes_return_404_with_wrong_token(client: Client) -> None:
    assert client.post("/api/testkit/reset", HTTP_X_TESTKIT_TOKEN="wrong").status_code == 404


@pytest.mark.django_db
@override_settings(TESTKIT_ENABLED=True, TESTKIT_TOKEN=TOKEN)
def test_testkit_reset_and_all_eight_scenarios(client: Client) -> None:
    reset = client.post("/api/testkit/reset", HTTP_X_TESTKIT_TOKEN=TOKEN)
    assert reset.status_code == 200
    counts = reset.json()
    assert counts["users"] == 25
    assert counts["cabins"] == 60
    assert counts["bookings"] == 200
    assert counts["reviews"] > 0

    scenarios = [
        ("verified_guest", {}),
        ("published_cabin", {}),
        ("active_hold", {}),
        ("confirmed_booking", {"days_until_checkin": 10}),
        ("pending_request", {}),
        ("completed_stay", {}),
        ("open_dispute", {}),
        ("cabin_in_review", {}),
    ]
    for name, body in scenarios:
        res = client.post(
            f"/api/testkit/scenarios/{name}",
            data=json.dumps(body),
            content_type="application/json",
            HTTP_X_TESTKIT_TOKEN=TOKEN,
        )
        assert res.status_code == 200, f"Scenario {name} failed: {res.content!r}"
        assert res.json()
