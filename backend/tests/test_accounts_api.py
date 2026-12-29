"""API tests for F8 account lifecycle (BR-ACC-01..06, Q-007)."""

import json
from datetime import UTC, datetime, timedelta

import pytest
from django.test import Client, override_settings

from apps.testkit.models import CapturedEmail
from config import clock

NOW = datetime(2027, 3, 1, 10, 0, tzinfo=UTC)


@pytest.mark.django_db
@override_settings(TESTKIT_ENABLED=False, TESTKIT_TOKEN="")
def test_register_disabled_returns_403_when_testkit_off_q007(client: Client) -> None:
    res = client.post(
        "/api/auth/register",
        data=json.dumps(
            {
                "email": "guest@example.com",
                "password": "Password123",
                "full_name": "Test Guest",
                "date_of_birth": "1995-03-01",
            }
        ),
        content_type="application/json",
    )
    assert res.status_code == 403
    assert res.json()["code"] == "registration_disabled"


@pytest.mark.django_db
@override_settings(TESTKIT_ENABLED=True, TESTKIT_TOKEN="phase2-secret-token-123")
def test_register_age_password_and_email_verification_flow(client: Client) -> None:
    """BR-ACC-01..04: case-insensitive email, password policy, exact 18th birthday, 24h verify."""
    with clock.override_now(NOW):
        # Under 18 by 1 day -> rejected (422)
        underage = client.post(
            "/api/auth/register",
            data=json.dumps(
                {
                    "email": "young@example.com",
                    "password": "Password123",
                    "full_name": "Too Young",
                    "date_of_birth": "2009-03-02",
                }
            ),
            content_type="application/json",
        )
        assert underage.status_code == 422

        # Weak password (no digit) -> rejected (422)
        weak = client.post(
            "/api/auth/register",
            data=json.dumps(
                {
                    "email": "weak@example.com",
                    "password": "NoDigitsHere",
                    "full_name": "Weak Pw",
                    "date_of_birth": "1990-01-01",
                }
            ),
            content_type="application/json",
        )
        assert weak.status_code == 422

        # Turning 18 today (2009-03-01 on 2027-03-01) -> accepted (201)
        ok = client.post(
            "/api/auth/register",
            data=json.dumps(
                {
                    "email": "  Alice@Example.COM ",
                    "password": "Password123",
                    "full_name": "Alice Nordic",
                    "date_of_birth": "2009-03-01",
                }
            ),
            content_type="application/json",
        )
        assert ok.status_code == 201
        assert ok.json()["email"] == "alice@example.com"
        assert ok.json()["is_verified"] is False

        # Duplicate email (different case) -> rejected (422)
        dup = client.post(
            "/api/auth/register",
            data=json.dumps(
                {
                    "email": "ALICE@example.com",
                    "password": "Password123",
                    "full_name": "Dup Alice",
                    "date_of_birth": "1990-01-01",
                }
            ),
            content_type="application/json",
        )
        assert dup.status_code == 422

        # Verification email captured in dev mailbox
        mail = CapturedEmail.objects.get(to_email="alice@example.com")
        token = mail.action_url.split("token=")[1]

        # Verify succeeds once
        ver = client.post(
            "/api/auth/verify-email",
            data=json.dumps({"token": token}),
            content_type="application/json",
        )
        assert ver.status_code == 200
        assert ver.json()["is_verified"] is True

        # Re-using token fails (BR-ACC-04 single-use)
        ver_again = client.post(
            "/api/auth/verify-email",
            data=json.dumps({"token": token}),
            content_type="application/json",
        )
        assert ver_again.status_code == 422


@pytest.mark.django_db
@override_settings(TESTKIT_ENABLED=True, TESTKIT_TOKEN="phase2-secret-token-123")
def test_login_five_failures_lockout_and_password_reset_ends_other_sessions() -> None:
    """BR-ACC-05 & BR-ACC-06: 5th failure locks for 15m; reset invalidates other sessions."""
    c1 = Client()
    c2 = Client()
    with clock.override_now(NOW):
        c1.post(
            "/api/auth/register",
            data=json.dumps(
                {
                    "email": "bob@example.com",
                    "password": "Password123",
                    "full_name": "Bob",
                    "date_of_birth": "1990-01-01",
                }
            ),
            content_type="application/json",
        )

        # 4 failed logins -> 401; 5th failed login -> 423 (locked)
        for attempt in range(1, 6):
            res = c1.post(
                "/api/auth/login",
                data=json.dumps({"email": "bob@example.com", "password": "WrongPassword1"}),
                content_type="application/json",
            )
            assert res.status_code == (423 if attempt == 5 else 401)

        # Correct password still rejected while locked (at +14m59s)
        with clock.override_now(NOW + timedelta(minutes=14, seconds=59)):
            still_locked = c1.post(
                "/api/auth/login",
                data=json.dumps({"email": "bob@example.com", "password": "Password123"}),
                content_type="application/json",
            )
            assert still_locked.status_code == 423

        # At +15m00s lockout expires -> login succeeds in both sessions
        with clock.override_now(NOW + timedelta(minutes=15)):
            ok1 = c1.post(
                "/api/auth/login",
                data=json.dumps({"email": "bob@example.com", "password": "Password123"}),
                content_type="application/json",
            )
            ok2 = c2.post(
                "/api/auth/login",
                data=json.dumps({"email": "bob@example.com", "password": "Password123"}),
                content_type="application/json",
            )
            assert ok1.status_code == 200
            assert ok2.status_code == 200

            # BR-ACC-06: Same message for existing and non-existing emails
            r_exist = c1.post(
                "/api/auth/password-reset/request",
                data=json.dumps({"email": "bob@example.com"}),
                content_type="application/json",
            )
            r_missing = c1.post(
                "/api/auth/password-reset/request",
                data=json.dumps({"email": "nobody@example.com"}),
                content_type="application/json",
            )
            assert r_exist.status_code == 200
            assert r_exist.json() == r_missing.json()

            reset_mail = CapturedEmail.objects.filter(
                to_email="bob@example.com", subject__icontains="Reset"
            ).first()
            assert reset_mail is not None
            reset_token = reset_mail.action_url.split("token=")[1]

            # Confirm reset in c1 -> c2 session is invalidated!
            conf = c1.post(
                "/api/auth/password-reset/confirm",
                data=json.dumps({"token": reset_token, "new_password": "NewPassword456"}),
                content_type="application/json",
            )
            assert conf.status_code == 200
            assert c2.get("/api/auth/me").status_code == 401
