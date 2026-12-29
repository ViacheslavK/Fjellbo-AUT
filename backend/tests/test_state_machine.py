"""Tests for booking state machine, lazy expiry, BookedNight, and tick (BR-BKG-05/10/11)."""

from datetime import UTC, date, datetime, timedelta
from io import StringIO

import pytest
from django.contrib.auth.models import User
from django.core.management import call_command

from apps.accounts.models import UserProfile
from apps.bookings.models import BookedNight, BookingStatus
from apps.bookings.services.errors import ConflictDomainError, InvalidTransitionError
from apps.bookings.services.holds import HoldRequest, create_hold
from apps.bookings.services.state_machine import (
    ALLOWED_TRANSITIONS,
    evaluate_lazy_transitions,
    transition_booking,
    validate_transition,
)
from apps.cabins.models import Cabin, CabinStatus
from config import clock

BASE_TIME = datetime(2027, 3, 1, 10, 0, tzinfo=UTC)


def _create_verified_user(username: str, *, is_host: bool = False) -> User:
    email = f"{username}@example.com"
    user = User.objects.create_user(username=email, email=email, password="Password123")
    UserProfile.objects.create(
        user=user,
        email_normalized=email,
        full_name=username,
        date_of_birth=date(1995, 1, 1),
        is_verified=True,
        is_host=is_host,
    )
    return user


def _create_cabin(host: User, *, instant_book: bool = True) -> Cabin:
    return Cabin.objects.create(
        host=host,
        status=CabinStatus.PUBLISHED,
        title="Nordic Pine Cabin",
        description_html="<p>Cozy mountain cabin near trails and fjord views.</p>",
        region="Vestland",
        max_guests=6,
        min_nights=2,
        base_price_cents=12_000,
        cleaning_fee_cents=6_000,
        instant_book=instant_book,
        pets_allowed=True,
    )


def test_transition_matrix_matches_br_bkg_10() -> None:
    all_statuses = list(BookingStatus.values)
    for src in all_statuses:
        for dst in all_statuses:
            if dst in ALLOWED_TRANSITIONS[src]:
                validate_transition(src, dst)
            else:
                with pytest.raises(InvalidTransitionError) as exc:
                    validate_transition(src, dst)
                assert exc.value.http_status == 409


@pytest.mark.django_db
def test_instant_book_lifecycle_and_booked_nights() -> None:
    host = _create_verified_user("host1", is_host=True)
    guest = _create_verified_user("guest1")
    cabin = _create_cabin(host, instant_book=True)

    with clock.override_now(BASE_TIME):
        booking = create_hold(
            HoldRequest(
                cabin=cabin,
                guest=guest,
                check_in=date(2027, 3, 20),
                check_out=date(2027, 3, 23),
            )
        )
        assert booking.status == BookingStatus.HOLD
        assert BookedNight.objects.filter(booking=booking).count() == 3

        # Instant-book cannot go HOLD -> REQUESTED
        with pytest.raises(InvalidTransitionError):
            transition_booking(booking.pk, BookingStatus.REQUESTED)

        confirmed = transition_booking(booking.pk, BookingStatus.CONFIRMED)
        assert confirmed.status == BookingStatus.CONFIRMED
        assert confirmed.confirmed_at == BASE_TIME
        assert BookedNight.objects.filter(booking=confirmed).count() == 3

        # Cannot complete before 11:00 Europe/Oslo on 2027-03-23
        with pytest.raises(InvalidTransitionError):
            transition_booking(confirmed.pk, BookingStatus.COMPLETED)

    # At exact checkout time (2027-03-23 11:00 CET = 10:00 UTC) -> lazily COMPLETED
    checkout_utc = datetime(2027, 3, 23, 10, 0, tzinfo=UTC)
    with clock.override_now(checkout_utc):
        counts = evaluate_lazy_transitions(booking_id=confirmed.pk)
        assert counts["completed"] == 1
        confirmed.refresh_from_db()
        assert confirmed.status == BookingStatus.COMPLETED
        # BR-BKG-10: COMPLETED still blocks nights
        assert BookedNight.objects.filter(booking=confirmed).count() == 3

        # Terminal state rejects any further transition with 409
        with pytest.raises(InvalidTransitionError) as exc:
            transition_booking(confirmed.pk, BookingStatus.CANCELLED)
        assert exc.value.http_status == 409


@pytest.mark.django_db
def test_hold_expires_at_exact_15_minutes_and_releases_nights() -> None:
    host = _create_verified_user("host2", is_host=True)
    guest = _create_verified_user("guest2")
    cabin = _create_cabin(host, instant_book=True)

    with clock.override_now(BASE_TIME):
        booking = create_hold(
            HoldRequest(
                cabin=cabin,
                guest=guest,
                check_in=date(2027, 3, 10),
                check_out=date(2027, 3, 12),
            )
        )
        assert BookedNight.objects.filter(booking=booking).count() == 2

    # 14:59 -> still HOLD
    with clock.override_now(BASE_TIME + timedelta(minutes=14, seconds=59)):
        counts = evaluate_lazy_transitions(booking_id=booking.pk)
        assert counts["expired_holds"] == 0
        booking.refresh_from_db()
        assert booking.status == BookingStatus.HOLD

    # BR-BKG-05: At exact 15:00 -> EXPIRED and nights released
    with clock.override_now(BASE_TIME + timedelta(minutes=15)):
        with pytest.raises(InvalidTransitionError):
            transition_booking(booking.pk, BookingStatus.CONFIRMED)
        booking.refresh_from_db()
        assert booking.status == BookingStatus.EXPIRED
        assert BookedNight.objects.filter(booking=booking).count() == 0


@pytest.mark.django_db
def test_request_only_flows_and_expiry_rules() -> None:
    host = _create_verified_user("host3", is_host=True)
    guest = _create_verified_user("guest3")
    cabin = _create_cabin(host, instant_book=False)

    # 1. Request-only cannot go directly HOLD -> CONFIRMED
    with clock.override_now(BASE_TIME):
        b1 = create_hold(
            HoldRequest(
                cabin=cabin,
                guest=guest,
                check_in=date(2027, 3, 10),
                check_out=date(2027, 3, 12),
            )
        )
        with pytest.raises(InvalidTransitionError):
            transition_booking(b1.pk, BookingStatus.CONFIRMED)

        req1 = transition_booking(b1.pk, BookingStatus.REQUESTED)
        assert req1.status == BookingStatus.REQUESTED
        assert BookedNight.objects.filter(booking=req1).count() == 2

        # Host declines -> nights released
        declined = transition_booking(req1.pk, BookingStatus.DECLINED)
        assert declined.status == BookingStatus.DECLINED
        assert BookedNight.objects.filter(booking=declined).count() == 0

    # 2. Request expires at check-in time if check-in arrives before 24h
    # Check-in 2027-03-02 15:00 CET = 14:00 UTC. Create request at 20:00 UTC (18h before).
    evening = datetime(2027, 3, 1, 20, 0, tzinfo=UTC)
    with clock.override_now(evening):
        b2 = create_hold(
            HoldRequest(
                cabin=cabin,
                guest=guest,
                check_in=date(2027, 3, 2),
                check_out=date(2027, 3, 4),
            )
        )
        req2 = transition_booking(b2.pk, BookingStatus.REQUESTED)
        assert req2.request_expires_at == datetime(2027, 3, 2, 14, 0, tzinfo=UTC)

    with clock.override_now(datetime(2027, 3, 2, 14, 0, tzinfo=UTC)):
        out = StringIO()
        call_command("tick", stdout=out)
        assert "expired_requests=1" in out.getvalue()
        req2.refresh_from_db()
        assert req2.status == BookingStatus.EXPIRED
        assert BookedNight.objects.filter(booking=req2).count() == 0


@pytest.mark.django_db
def test_welcome10_revalidated_on_concurrent_holds_q006() -> None:
    """Q-006 / BR-PRC-03: Confirming first HOLD invalidates WELCOME10 on second HOLD (409)."""
    host = _create_verified_user("host4", is_host=True)
    guest = _create_verified_user("guest4")
    cabin = _create_cabin(host, instant_book=True)

    with clock.override_now(BASE_TIME):
        h1 = create_hold(
            HoldRequest(
                cabin=cabin,
                guest=guest,
                check_in=date(2027, 3, 10),
                check_out=date(2027, 3, 13),
                promo_code="WELCOME10",
            )
        )
        h2 = create_hold(
            HoldRequest(
                cabin=cabin,
                guest=guest,
                check_in=date(2027, 3, 20),
                check_out=date(2027, 3, 23),
                promo_code="WELCOME10",
            )
        )
        transition_booking(h1.pk, BookingStatus.CONFIRMED)

        with pytest.raises(ConflictDomainError) as exc:
            transition_booking(h2.pk, BookingStatus.CONFIRMED)
        assert exc.value.http_status == 409
        assert exc.value.code == "promo_no_longer_eligible"
