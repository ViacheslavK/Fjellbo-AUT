"""Isolated parallel-safe testkit scenarios (Section 7)."""

from __future__ import annotations

import secrets
from datetime import date, timedelta
from typing import Any

from django.contrib.auth.models import User
from django.db import transaction

from apps.accounts.models import UserProfile
from apps.bookings.models import BookedNight, Booking, BookingStatus
from apps.bookings.services.errors import ValidationDomainError
from apps.bookings.services.holds import HoldRequest, create_hold
from apps.bookings.services.pricing import PricingInput, calculate_quote
from apps.bookings.services.state_machine import transition_booking
from apps.cabins.models import Cabin, CabinPhoto, CabinStatus, CabinType
from apps.payments.models import Payment, PaymentKind, PaymentStatus
from config import clock


def _unique_tag() -> str:
    return secrets.token_hex(6)


def _make_user(*, role: str, verified: bool = True, is_host: bool = False) -> tuple[User, str]:
    tag = _unique_tag()
    email = f"{role}-{tag}@fjellbo.test"
    password = f"TestPass-{tag}1"
    now_dt = clock.now()
    user = User.objects.create_user(username=email, email=email, password=password)
    UserProfile.objects.create(
        user=user,
        email_normalized=email,
        full_name=f"Scenario {role.title()} {tag}",
        date_of_birth=date(1992, 6, 15),
        is_verified=verified,
        is_host=is_host,
        created_at=now_dt,
        updated_at=now_dt,
    )
    return user, password


def _make_cabin(
    host: User,
    *,
    status: str = CabinStatus.PUBLISHED,
    instant_book: bool = True,
) -> Cabin:
    tag = _unique_tag()
    now_dt = clock.now()
    cabin = Cabin.objects.create(
        host=host,
        status=status,
        title=f"Scenario Cabin {tag}",
        description_html="<p>Isolated scenario cabin for parallel automated testing.</p>",
        region="Vestland",
        municipality="Aurland",
        cabin_type=CabinType.FJORD,
        amenities=["wifi", "sauna", "fireplace"],
        max_guests=6,
        min_nights=2,
        base_price_cents=12_000,
        cleaning_fee_cents=6_000,
        instant_book=instant_book,
        pets_allowed=True,
        created_at=now_dt,
        updated_at=now_dt,
    )
    for pos in range(3):
        CabinPhoto.objects.create(
            cabin=cabin,
            image_url=f"/cabins/cabin-{(pos % 6) + 1}.svg",
            alt_text=f"{cabin.title} photo {pos + 1}",
            position=pos,
        )
    return cabin


@transaction.atomic
def create_scenario(name: str, params: dict[str, Any]) -> dict[str, Any]:
    """Create isolated, uniquely named entities for the requested scenario (Section 7)."""
    today = clock.oslo_today()

    if name == "verified_guest":
        guest, pw = _make_user(role="guest", verified=True)
        return {"user_id": guest.pk, "email": guest.email, "password": pw}

    if name == "published_cabin":
        host, host_pw = _make_user(role="host", verified=True, is_host=True)
        instant = bool(params.get("instant_book", True))
        cabin = _make_cabin(host, status=CabinStatus.PUBLISHED, instant_book=instant)
        return {
            "cabin_id": cabin.pk,
            "host_id": host.pk,
            "host_email": host.email,
            "host_password": host_pw,
        }

    if name == "cabin_in_review":
        host, host_pw = _make_user(role="host", verified=True, is_host=True)
        cabin = _make_cabin(host, status=CabinStatus.IN_REVIEW)
        return {
            "cabin_id": cabin.pk,
            "host_id": host.pk,
            "host_email": host.email,
            "host_password": host_pw,
        }

    if name == "active_hold":
        host, _ = _make_user(role="host", verified=True, is_host=True)
        guest, guest_pw = _make_user(role="guest", verified=True)
        cabin = _make_cabin(host, status=CabinStatus.PUBLISHED, instant_book=True)
        days = int(params.get("days_until_checkin", 20))
        nights = int(params.get("nights", 3))
        check_in = today + timedelta(days=days)
        booking = create_hold(
            HoldRequest(
                cabin=cabin,
                guest=guest,
                check_in=check_in,
                check_out=check_in + timedelta(days=nights),
            )
        )
        return {
            "booking_id": booking.pk,
            "cabin_id": cabin.pk,
            "guest_id": guest.pk,
            "guest_email": guest.email,
            "guest_password": guest_pw,
        }

    if name == "confirmed_booking":
        host, host_pw = _make_user(role="host", verified=True, is_host=True)
        guest, guest_pw = _make_user(role="guest", verified=True)
        cabin = _make_cabin(host, status=CabinStatus.PUBLISHED, instant_book=True)
        days = int(params.get("days_until_checkin", 20))
        nights = int(params.get("nights", 3))
        check_in = today + timedelta(days=days)
        hold = create_hold(
            HoldRequest(
                cabin=cabin,
                guest=guest,
                check_in=check_in,
                check_out=check_in + timedelta(days=nights),
            )
        )
        confirmed = transition_booking(hold.pk, BookingStatus.CONFIRMED)
        Payment.objects.create(
            booking=confirmed,
            kind=PaymentKind.CHARGE,
            status=PaymentStatus.CAPTURED,
            amount_cents=confirmed.total_cents,
            card_last4="0001",
            created_at=clock.now(),
            updated_at=clock.now(),
        )
        return {
            "booking_id": confirmed.pk,
            "cabin_id": cabin.pk,
            "guest_id": guest.pk,
            "guest_email": guest.email,
            "guest_password": guest_pw,
            "host_id": host.pk,
            "host_email": host.email,
            "host_password": host_pw,
        }

    if name == "pending_request":
        host, host_pw = _make_user(role="host", verified=True, is_host=True)
        guest, guest_pw = _make_user(role="guest", verified=True)
        cabin = _make_cabin(host, status=CabinStatus.PUBLISHED, instant_book=False)
        days = int(params.get("days_until_checkin", 20))
        check_in = today + timedelta(days=days)
        hold = create_hold(
            HoldRequest(
                cabin=cabin,
                guest=guest,
                check_in=check_in,
                check_out=check_in + timedelta(days=3),
            )
        )
        requested = transition_booking(hold.pk, BookingStatus.REQUESTED)
        return {
            "booking_id": requested.pk,
            "cabin_id": cabin.pk,
            "guest_id": guest.pk,
            "guest_email": guest.email,
            "guest_password": guest_pw,
            "host_id": host.pk,
            "host_email": host.email,
            "host_password": host_pw,
        }

    if name in ("completed_stay", "open_dispute"):
        host, host_pw = _make_user(role="host", verified=True, is_host=True)
        guest, guest_pw = _make_user(role="guest", verified=True)
        cabin = _make_cabin(host, status=CabinStatus.PUBLISHED, instant_book=True)
        check_out = today - timedelta(days=1)
        check_in = check_out - timedelta(days=3)
        now_dt = clock.now()
        quote = calculate_quote(
            PricingInput(
                base_price_cents=cabin.base_price_cents,
                cleaning_fee_cents=cabin.cleaning_fee_cents,
                check_in=check_in,
                num_nights=3,
                counted_guests=2,
            )
        )
        booking = Booking.objects.create(
            cabin=cabin,
            guest=guest,
            status=BookingStatus.COMPLETED,
            check_in=check_in,
            check_out=check_out,
            adults=2,
            locked_base_price_cents=cabin.base_price_cents,
            locked_cleaning_fee_cents=cabin.cleaning_fee_cents,
            nights_sum_cents=quote.nights_sum_cents,
            length_discount_cents=quote.length_discount_cents,
            promo_discount_cents=quote.promo_discount_cents,
            extras_cents=quote.extras_cents,
            service_fee_cents=quote.service_fee_cents,
            total_cents=quote.total_cents,
            confirmed_at=now_dt - timedelta(days=20),
            completed_at=now_dt - timedelta(days=1),
            created_at=now_dt - timedelta(days=20),
            updated_at=now_dt - timedelta(days=1),
        )
        BookedNight.objects.bulk_create(
            [
                BookedNight(cabin=cabin, booking=booking, date=check_in + timedelta(days=i))
                for i in range(3)
            ]
        )
        Payment.objects.create(
            booking=booking,
            kind=PaymentKind.CHARGE,
            status=PaymentStatus.CAPTURED,
            amount_cents=booking.total_cents,
            card_last4="0001",
            created_at=now_dt - timedelta(days=20),
            updated_at=now_dt - timedelta(days=20),
        )
        return {
            "booking_id": booking.pk,
            "cabin_id": cabin.pk,
            "guest_id": guest.pk,
            "guest_email": guest.email,
            "guest_password": guest_pw,
            "host_id": host.pk,
            "host_email": host.email,
            "host_password": host_pw,
        }

    raise ValidationDomainError(f"Unknown testkit scenario: {name}.", code="unknown_scenario")
