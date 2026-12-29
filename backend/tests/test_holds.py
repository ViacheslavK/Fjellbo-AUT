"""Tests for hold validation, price locking, and concurrent double-booking (BR-BKG-01..08)."""

import threading
from datetime import UTC, date, datetime, timedelta

import pytest
from django.contrib.auth.models import User
from django.db import close_old_connections, connection

from apps.accounts.models import UserProfile
from apps.bookings.models import BookedNight, Booking
from apps.bookings.services.errors import (
    ConflictDomainError,
    DatesUnavailableError,
    ValidationDomainError,
)
from apps.bookings.services.holds import HoldRequest, create_hold, update_hold_options
from apps.cabins.models import Cabin, CabinBlockedNight, CabinStatus
from config import clock

# 2027-03-01 10:00 UTC == 2027-03-01 11:00 Europe/Oslo
BASE_TIME = datetime(2027, 3, 1, 10, 0, tzinfo=UTC)
OSLO_TODAY = date(2027, 3, 1)


def _create_user(username: str, *, verified: bool = True, is_host: bool = False) -> User:
    email = f"{username}@example.com"
    user = User.objects.create_user(username=email, email=email, password="Password123")
    UserProfile.objects.create(
        user=user,
        email_normalized=email,
        full_name=username,
        date_of_birth=date(1992, 5, 10),
        is_verified=verified,
        is_host=is_host,
    )
    return user


def _create_cabin(
    host: User,
    *,
    min_nights: int = 2,
    max_guests: int = 4,
    pets_allowed: bool = True,
    status: str = CabinStatus.PUBLISHED,
) -> Cabin:
    return Cabin.objects.create(
        host=host,
        status=status,
        title="Fjord View Cabin",
        description_html="<p>Peaceful cabin overlooking the fjord with sauna and fireplace.</p>",
        region="Vestland",
        max_guests=max_guests,
        min_nights=min_nights,
        base_price_cents=12_000,
        cleaning_fee_cents=6_000,
        instant_book=True,
        pets_allowed=pets_allowed,
    )


@pytest.mark.django_db
def test_booking_window_and_stay_length_boundaries() -> None:
    """BR-BKG-01 & BR-BKG-02: tomorrow..+365d (Oslo date), 2..21 nights & cabin min_nights."""
    host = _create_user("host_b1", is_host=True)
    guest = _create_user("guest_b1")
    cabin = _create_cabin(host, min_nights=3)

    with clock.override_now(BASE_TIME):
        # Today rejected; tomorrow accepted
        with pytest.raises(ValidationDomainError):
            create_hold(
                HoldRequest(
                    cabin=cabin,
                    guest=guest,
                    check_in=OSLO_TODAY,
                    check_out=OSLO_TODAY + timedelta(days=3),
                )
            )

        # +366 days rejected; +365 days accepted
        with pytest.raises(ValidationDomainError):
            create_hold(
                HoldRequest(
                    cabin=cabin,
                    guest=guest,
                    check_in=OSLO_TODAY + timedelta(days=366),
                    check_out=OSLO_TODAY + timedelta(days=369),
                )
            )

        # Below cabin min_nights (2 < 3) rejected
        with pytest.raises(ValidationDomainError):
            create_hold(
                HoldRequest(
                    cabin=cabin,
                    guest=guest,
                    check_in=OSLO_TODAY + timedelta(days=1),
                    check_out=OSLO_TODAY + timedelta(days=3),
                )
            )

        # 22 nights rejected
        with pytest.raises(ValidationDomainError):
            create_hold(
                HoldRequest(
                    cabin=cabin,
                    guest=guest,
                    check_in=OSLO_TODAY + timedelta(days=1),
                    check_out=OSLO_TODAY + timedelta(days=23),
                )
            )

        # Exact boundaries succeed: tomorrow + 3 nights, and +365 days + 21 nights
        b_min = create_hold(
            HoldRequest(
                cabin=cabin,
                guest=guest,
                check_in=OSLO_TODAY + timedelta(days=1),
                check_out=OSLO_TODAY + timedelta(days=4),
            )
        )
        assert b_min.num_nights == 3

        b_max = create_hold(
            HoldRequest(
                cabin=cabin,
                guest=guest,
                check_in=OSLO_TODAY + timedelta(days=365),
                check_out=OSLO_TODAY + timedelta(days=386),
            )
        )
        assert b_max.num_nights == 21


@pytest.mark.django_db
def test_guests_infants_pets_unverified_and_self_booking_rules() -> None:
    """BR-ACC-04, BR-BKG-03, BR-BKG-04, BR-BKG-08."""
    host = _create_user("host_b2", is_host=True)
    guest = _create_user("guest_b2")
    unverified = _create_user("unverified_b2", verified=False)
    cabin_no_pets = _create_cabin(host, max_guests=4, pets_allowed=False)

    with clock.override_now(BASE_TIME):
        # Unverified cannot book (BR-ACC-04)
        with pytest.raises(ValidationDomainError) as exc:
            create_hold(
                HoldRequest(
                    cabin=cabin_no_pets,
                    guest=unverified,
                    check_in=date(2027, 3, 5),
                    check_out=date(2027, 3, 7),
                )
            )
        assert exc.value.http_status == 403

        # Host cannot book own cabin (BR-BKG-08)
        with pytest.raises(ValidationDomainError) as exc2:
            create_hold(
                HoldRequest(
                    cabin=cabin_no_pets,
                    guest=host,
                    check_in=date(2027, 3, 5),
                    check_out=date(2027, 3, 7),
                )
            )
        assert exc2.value.http_status == 403

        # 0 adults, > max_guests, 3 infants, or pet on no-pets cabin are rejected
        with pytest.raises(ValidationDomainError):
            create_hold(
                HoldRequest(
                    cabin=cabin_no_pets,
                    guest=guest,
                    check_in=date(2027, 3, 5),
                    check_out=date(2027, 3, 7),
                    adults=0,
                    children=2,
                )
            )
        with pytest.raises(ValidationDomainError):
            create_hold(
                HoldRequest(
                    cabin=cabin_no_pets,
                    guest=guest,
                    check_in=date(2027, 3, 5),
                    check_out=date(2027, 3, 7),
                    adults=3,
                    children=2,
                )
            )
        with pytest.raises(ValidationDomainError):
            create_hold(
                HoldRequest(
                    cabin=cabin_no_pets,
                    guest=guest,
                    check_in=date(2027, 3, 5),
                    check_out=date(2027, 3, 7),
                    adults=2,
                    infants=3,
                )
            )
        with pytest.raises(ValidationDomainError):
            create_hold(
                HoldRequest(
                    cabin=cabin_no_pets,
                    guest=guest,
                    check_in=date(2027, 3, 5),
                    check_out=date(2027, 3, 7),
                    adults=2,
                    pets=1,
                )
            )

        # 4 counted guests + 2 free infants succeeds (BR-BKG-03)
        ok = create_hold(
            HoldRequest(
                cabin=cabin_no_pets,
                guest=guest,
                check_in=date(2027, 3, 5),
                check_out=date(2027, 3, 7),
                adults=2,
                children=2,
                infants=2,
            )
        )
        assert ok.counted_guests == 4
        assert ok.infants == 2


@pytest.mark.django_db
def test_checkout_day_overlap_active_limit_blocked_nights_and_price_lock() -> None:
    """BR-SRC-05, BR-BKG-06, BR-HST-06, BR-PRC-07."""
    host = _create_user("host_b3", is_host=True)
    guest1 = _create_user("guest_b3_a")
    guest2 = _create_user("guest_b3_b")
    cabin = _create_cabin(host)

    # Host blocks 2027-03-25
    CabinBlockedNight.objects.create(cabin=cabin, date=date(2027, 3, 25))

    with clock.override_now(BASE_TIME):
        # Blocked night raises 409
        with pytest.raises(DatesUnavailableError):
            create_hold(
                HoldRequest(
                    cabin=cabin,
                    guest=guest1,
                    check_in=date(2027, 3, 24),
                    check_out=date(2027, 3, 26),
                )
            )

        # BR-SRC-05: guest1 checks out Mar 12, guest2 checks in Mar 12 -> allowed!
        h1 = create_hold(
            HoldRequest(
                cabin=cabin,
                guest=guest1,
                check_in=date(2027, 3, 10),
                check_out=date(2027, 3, 12),
            )
        )
        h2 = create_hold(
            HoldRequest(
                cabin=cabin,
                guest=guest2,
                check_in=date(2027, 3, 12),
                check_out=date(2027, 3, 14),
            )
        )
        assert h1.pk != h2.pk

        # BR-PRC-07: Host raises base price; updating extras during HOLD uses locked price
        cabin.base_price_cents = 50_000
        cabin.save(update_fields=["base_price_cents"])
        updated = update_hold_options(h1.pk, extras_sauna=True)
        assert updated.locked_base_price_cents == 12_000
        assert updated.extras_cents == 2_500
        # 2 nights @ 120 + cleaning 60 + sauna 25 = 325.00 + 8% (26.00) = 351.00
        assert updated.total_cents == 35_100

        # BR-BKG-06: Guest1 can create 2 more holds (total 3), 4th fails with 409
        create_hold(
            HoldRequest(
                cabin=cabin,
                guest=guest1,
                check_in=date(2027, 3, 15),
                check_out=date(2027, 3, 17),
            )
        )
        create_hold(
            HoldRequest(
                cabin=cabin,
                guest=guest1,
                check_in=date(2027, 3, 18),
                check_out=date(2027, 3, 20),
            )
        )
        with pytest.raises(ConflictDomainError) as exc:
            create_hold(
                HoldRequest(
                    cabin=cabin,
                    guest=guest1,
                    check_in=date(2027, 3, 21),
                    check_out=date(2027, 3, 23),
                )
            )
        assert exc.value.http_status == 409
        assert exc.value.code == "active_limit_reached"


@pytest.mark.django_db
def test_overlapping_holds_sequential_returns_409() -> None:
    """BR-BKG-07: Overlapping hold on already-held nights raises DatesUnavailableError (409)."""
    host = _create_user("host_seq", is_host=True)
    guest_a = _create_user("guest_seq_a")
    guest_b = _create_user("guest_seq_b")
    cabin = _create_cabin(host)

    with clock.override_now(BASE_TIME):
        create_hold(
            HoldRequest(
                cabin=cabin,
                guest=guest_a,
                check_in=date(2027, 4, 1),
                check_out=date(2027, 4, 4),
            )
        )
        with pytest.raises(DatesUnavailableError) as exc:
            create_hold(
                HoldRequest(
                    cabin=cabin,
                    guest=guest_b,
                    check_in=date(2027, 4, 3),
                    check_out=date(2027, 4, 6),
                )
            )
        assert exc.value.http_status == 409


@pytest.mark.django_db(transaction=True)
def test_concurrent_overlapping_holds_exactly_one_succeeds_and_one_gets_409() -> None:
    """BR-BKG-07: Concurrent overlapping holds -> 1 success, 1 HTTP 409 (DatesUnavailableError)."""
    if connection.vendor != "postgresql":
        pytest.skip(
            "Multi-threaded concurrent hold test targets PostgreSQL "
            "(pytest-django uses :memory: SQLite); sequential overlap is tested separately."
        )

    host = _create_user("host_conc", is_host=True)
    guest_a = _create_user("guest_conc_a")
    guest_b = _create_user("guest_conc_b")
    cabin = _create_cabin(host)

    barrier = threading.Barrier(2)
    results: list[Booking | Exception] = []
    lock = threading.Lock()

    def worker(guest: User, check_in: date, check_out: date) -> None:
        close_old_connections()
        try:
            with clock.override_now(BASE_TIME):
                barrier.wait(timeout=5)
                booking = create_hold(
                    HoldRequest(
                        cabin=cabin,
                        guest=guest,
                        check_in=check_in,
                        check_out=check_out,
                    )
                )
                with lock:
                    results.append(booking)
        except Exception as exc:  # noqa: BLE001
            with lock:
                results.append(exc)
        finally:
            close_old_connections()

    t1 = threading.Thread(target=worker, args=(guest_a, date(2027, 4, 1), date(2027, 4, 4)))
    t2 = threading.Thread(target=worker, args=(guest_b, date(2027, 4, 3), date(2027, 4, 6)))
    t1.start()
    t2.start()
    t1.join(timeout=15)
    t2.join(timeout=15)

    assert len(results) == 2
    successes = [r for r in results if isinstance(r, Booking)]
    conflicts = [r for r in results if isinstance(r, DatesUnavailableError)]

    assert len(successes) == 1, f"Expected 1 success, got results={results!r}"
    assert len(conflicts) == 1, f"Expected 1 DatesUnavailableError, got results={results!r}"
    assert conflicts[0].http_status == 409
    assert BookedNight.objects.filter(cabin=cabin).count() == 3
