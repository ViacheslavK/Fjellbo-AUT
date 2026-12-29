"""API tests for F1 booking, fake payment provider, 3DS, idempotency, F5 cancel, and BR-SEC-01."""

import json
from datetime import UTC, datetime, timedelta

import pytest
from django.contrib.auth.models import User
from django.test import Client, override_settings

from apps.accounts.models import UserProfile
from apps.cabins.models import Cabin, CabinStatus
from config import clock

NOW = datetime(2027, 3, 1, 10, 0, tzinfo=UTC)


def _seed_users_and_cabin() -> tuple[User, User, Cabin]:
    host = User.objects.create_user(
        username="host@ex.com", email="host@ex.com", password="Password123"
    )
    UserProfile.objects.create(
        user=host, email_normalized="host@ex.com", is_verified=True, is_host=True
    )
    guest = User.objects.create_user(
        username="guest@ex.com", email="guest@ex.com", password="Password123"
    )
    UserProfile.objects.create(user=guest, email_normalized="guest@ex.com", is_verified=True)
    other = User.objects.create_user(
        username="other@ex.com", email="other@ex.com", password="Password123"
    )
    UserProfile.objects.create(user=other, email_normalized="other@ex.com", is_verified=True)
    cabin = Cabin.objects.create(
        host=host,
        status=CabinStatus.PUBLISHED,
        title="Pine Ridge Cabin",
        region="Vestland",
        max_guests=4,
        min_nights=2,
        base_price_cents=12_000,
        cleaning_fee_cents=6_000,
        instant_book=True,
        pets_allowed=True,
    )
    return guest, other, cabin


def _tokenize(client: Client, card_number: str) -> str:
    res = client.post(
        "/api/payments/tokenize",
        data=json.dumps({"card_number": card_number, "expiry": "12/29", "cvc": "123"}),
        content_type="application/json",
    )
    assert res.status_code == 200
    return str(res.json()["token"])


@pytest.mark.django_db
def test_f1_payment_cards_idempotency_3ds_and_f5_cancel_tier_change() -> None:
    guest, other, cabin = _seed_users_and_cabin()
    c_guest = Client()
    c_other = Client()
    c_guest.force_login(guest)
    c_other.force_login(other)

    # Payment iframe serves standalone HTML with "Test payments only" (BR-PAY-01)
    frame = c_guest.get("/payments/card-frame")
    assert frame.status_code == 200
    assert "Test payments only" in frame.content.decode("utf-8")

    with clock.override_now(NOW):
        # Create hold (2027-03-20..2027-03-23 -> 19 days ahead)
        hold_res = c_guest.post(
            "/api/bookings/holds",
            data=json.dumps(
                {
                    "cabin_id": cabin.pk,
                    "check_in": "2027-03-20",
                    "check_out": "2027-03-23",
                    "adults": 2,
                    "guest_name": "Ada Guest",
                }
            ),
            content_type="application/json",
        )
        assert hold_res.status_code == 201
        booking_id = hold_res.json()["id"]

        # BR-SEC-01: Other user gets 404, not 403
        assert c_other.get(f"/api/bookings/{booking_id}").status_code == 404

        # BR-PAY-02 & BR-PAY-03: Card ...0002 declined, hold stays active
        tok_decline = _tokenize(c_guest, "4000 0000 0000 0002")
        dec = c_guest.post(
            f"/api/bookings/{booking_id}/pay",
            data=json.dumps({"payment_token": tok_decline}),
            content_type="application/json",
            HTTP_IDEMPOTENCY_KEY="idem-decline-1",
        )
        assert dec.status_code == 402
        assert c_guest.get(f"/api/bookings/{booking_id}").json()["status"] == "HOLD"

        # BR-PAY-04: Same Idempotency-Key + same body replays 402; different body -> 422
        replay = c_guest.post(
            f"/api/bookings/{booking_id}/pay",
            data=json.dumps({"payment_token": tok_decline}),
            content_type="application/json",
            HTTP_IDEMPOTENCY_KEY="idem-decline-1",
        )
        assert replay.status_code == 402
        mismatch = c_guest.post(
            f"/api/bookings/{booking_id}/pay",
            data=json.dumps({"payment_token": "tok_different"}),
            content_type="application/json",
            HTTP_IDEMPOTENCY_KEY="idem-decline-1",
        )
        assert mismatch.status_code == 422

        # BR-PAY-02: Card ...0004 triggers 3-D Secure; wrong code decrements; 123456 confirms
        tok_3ds = _tokenize(c_guest, "4000 0000 0000 0004")
        p3ds = c_guest.post(
            f"/api/bookings/{booking_id}/pay",
            data=json.dumps({"payment_token": tok_3ds}),
            content_type="application/json",
            HTTP_IDEMPOTENCY_KEY="idem-3ds-1",
        )
        assert p3ds.status_code == 200
        assert p3ds.json()["requires_3ds"] is True
        payment_id = p3ds.json()["payment_id"]

        bad_code = c_guest.post(
            f"/api/bookings/{booking_id}/3ds",
            data=json.dumps({"payment_id": payment_id, "code": "000000"}),
            content_type="application/json",
        )
        assert bad_code.status_code == 400
        assert bad_code.json()["attempts_remaining"] == 2

        good_code = c_guest.post(
            f"/api/bookings/{booking_id}/3ds",
            data=json.dumps({"payment_id": payment_id, "code": "123456"}),
            content_type="application/json",
        )
        assert good_code.status_code == 200
        assert good_code.json()["booking_status"] == "CONFIRMED"

        # Printable receipt returns 200 HTML
        receipt = c_guest.get(f"/api/bookings/{booking_id}/receipt")
        assert receipt.status_code == 200
        assert "Fjellbo Booking Receipt" in receipt.content.decode("utf-8")

        # F5 Cancel: preview inside grace period (100% incl service fee)
        preview = c_guest.get(f"/api/bookings/{booking_id}/cancel-preview")
        assert preview.status_code == 200
        grace_refund = preview.json()["total_refund_cents"]

    # Advance past 24h grace period -> refund amount drops (service fee no longer refunded)
    with clock.override_now(NOW + timedelta(hours=25)):
        # BR-CAN-05: Submitting stale expected_refund_cents is refused with 409!
        stale = c_guest.post(
            f"/api/bookings/{booking_id}/cancel",
            data=json.dumps({"confirmation_text": "CANCEL", "expected_refund_cents": grace_refund}),
            content_type="application/json",
        )
        assert stale.status_code == 409
        assert stale.json()["code"] == "refund_tier_changed"

        # Refresh preview and confirm with updated amount -> succeeds and creates REFUND payment
        new_preview = c_guest.get(f"/api/bookings/{booking_id}/cancel-preview").json()
        cancelled = c_guest.post(
            f"/api/bookings/{booking_id}/cancel",
            data=json.dumps(
                {
                    "confirmation_text": "CANCEL",
                    "expected_refund_cents": new_preview["total_refund_cents"],
                }
            ),
            content_type="application/json",
        )
        assert cancelled.status_code == 200
        body = cancelled.json()
        assert body["status"] == "CANCELLED"
        assert body["refund_cents"] == new_preview["total_refund_cents"]
        assert any(p["kind"] == "REFUND" for p in body["payments"])


@pytest.mark.django_db
@override_settings(SLOW_PAYMENT_DELAY_SECONDS=0.0)
def test_slow_card_succeeds_when_hold_active() -> None:
    guest, _other, cabin = _seed_users_and_cabin()
    client = Client()
    client.force_login(guest)

    with clock.override_now(NOW):
        hold = client.post(
            "/api/bookings/holds",
            data=json.dumps(
                {
                    "cabin_id": cabin.pk,
                    "check_in": "2027-03-20",
                    "check_out": "2027-03-22",
                    "adults": 2,
                }
            ),
            content_type="application/json",
        )
        booking_id = hold.json()["id"]
        tok_slow = _tokenize(client, "4000 0000 0000 0005")
        paid = client.post(
            f"/api/bookings/{booking_id}/pay",
            data=json.dumps({"payment_token": tok_slow}),
            content_type="application/json",
            HTTP_IDEMPOTENCY_KEY="idem-slow-1",
        )
        assert paid.status_code == 200
        assert paid.json()["booking_status"] == "CONFIRMED"
