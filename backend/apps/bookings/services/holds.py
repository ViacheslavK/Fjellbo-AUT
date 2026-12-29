"""Hold creation and locked-price option updates (BR-BKG-01..08, BR-PRC-07)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from django.contrib.auth.models import User
from django.db import IntegrityError, transaction

from apps.accounts.models import UserProfile
from apps.bookings.models import (
    ACTIVE_GUEST_LIMIT_STATUSES,
    BookedNight,
    Booking,
    BookingStatus,
)
from apps.bookings.services.errors import (
    ConflictDomainError,
    DatesUnavailableError,
    InvalidTransitionError,
    ValidationDomainError,
)
from apps.bookings.services.pricing import (
    MAX_PETS,
    MAX_STAY_NIGHTS,
    MIN_STAY_NIGHTS,
    PricingInput,
    calculate_quote,
)
from apps.bookings.services.state_machine import (
    HOLD_DURATION,
    evaluate_lazy_transitions,
    has_prior_confirmed_or_completed_booking,
)
from apps.cabins.models import Cabin, CabinBlockedNight, CabinStatus
from config import clock

MAX_ACTIVE_HOLDS_AND_REQUESTS = 3  # BR-BKG-06
MAX_INFANTS = 2  # BR-BKG-03
MAX_CHECKIN_DAYS_AHEAD = 365  # BR-BKG-02


@dataclass(frozen=True)
class HoldRequest:
    cabin: Cabin
    guest: User
    check_in: date
    check_out: date
    adults: int = 1
    children: int = 0
    infants: int = 0
    pets: int = 0
    extras_sauna: bool = False
    extras_firewood: int = 0
    extras_breakfast: bool = False
    promo_code: str | None = None


def _iter_nights(check_in: date, check_out: date) -> list[date]:
    """Return every occupied night `[check_in, check_out)` (BR-SRC-05: checkout day is free)."""
    num_nights = (check_out - check_in).days
    return [check_in + timedelta(days=offset) for offset in range(num_nights)]


def _validate_hold_request(req: HoldRequest, today_oslo: date) -> None:
    """Validate all BR-BKG-01..08 and BR-ACC-04 constraints before acquiring nights."""
    # BR-ACC-04: Unverified users cannot book.
    profile = UserProfile.objects.filter(user=req.guest).first()
    if profile is None or not profile.is_verified:
        raise ValidationDomainError(
            "Email verification is required before booking.",
            code="unverified_account",
            http_status=403,
        )

    # BR-BKG-08: Hosts cannot book their own cabins.
    if req.cabin.host_id == req.guest.pk:
        raise ValidationDomainError(
            "Hosts cannot book their own cabins.",
            code="self_booking_forbidden",
            http_status=403,
        )

    if req.cabin.status != CabinStatus.PUBLISHED:
        raise ValidationDomainError("Cabin is not available for booking.", code="cabin_unavailable")

    # BR-BKG-01: Stay length 2-21 nights and >= cabin.min_nights.
    num_nights = (req.check_out - req.check_in).days
    if num_nights < MIN_STAY_NIGHTS or num_nights > MAX_STAY_NIGHTS:
        raise ValidationDomainError(
            f"Stay length must be between {MIN_STAY_NIGHTS} and {MAX_STAY_NIGHTS} nights."
        )
    if num_nights < req.cabin.min_nights:
        raise ValidationDomainError(
            f"This cabin requires a minimum stay of {req.cabin.min_nights} nights."
        )

    # BR-BKG-02: Check-in from tomorrow to 365 days ahead inclusive (Europe/Oslo date).
    earliest = today_oslo + timedelta(days=1)
    latest = today_oslo + timedelta(days=MAX_CHECKIN_DAYS_AHEAD)
    if req.check_in < earliest or req.check_in > latest:
        raise ValidationDomainError(
            "Check-in must be between tomorrow and 365 days ahead (Europe/Oslo)."
        )

    # BR-BKG-03: Counted guests 1..cabin.max_guests, >= 1 adult, <= 2 infants.
    if req.adults < 1:
        raise ValidationDomainError("At least one adult guest is required.")
    if req.children < 0 or req.infants < 0:
        raise ValidationDomainError("Guest counts cannot be negative.")
    if req.infants > MAX_INFANTS:
        raise ValidationDomainError(f"At most {MAX_INFANTS} infants are allowed.")
    counted_guests = req.adults + req.children
    if counted_guests < 1 or counted_guests > req.cabin.max_guests:
        raise ValidationDomainError(
            f"Counted guests must be between 1 and {req.cabin.max_guests}."
        )

    # BR-BKG-04: Up to 2 pets, only if cabin allows pets.
    if req.pets < 0 or req.pets > MAX_PETS:
        raise ValidationDomainError(f"At most {MAX_PETS} pets are allowed.")
    if req.pets > 0 and not req.cabin.pets_allowed:
        raise ValidationDomainError("This cabin does not allow pets.")


def create_hold(req: HoldRequest) -> Booking:
    """Create a 15-minute HOLD and reserve BookedNight rows atomically (BR-BKG-05..07).

    DB unique constraint on `(cabin, date)` guarantees that under concurrent requests
    for overlapping nights, exactly one succeeds and the other raises `DatesUnavailableError` (409).
    """
    # Lazily expire stale holds/requests before checking limits and availability.
    evaluate_lazy_transitions(cabin_id=req.cabin.pk)
    evaluate_lazy_transitions(guest_id=req.guest.pk)

    now_dt = clock.now()
    today_oslo = clock.oslo_today()
    _validate_hold_request(req, today_oslo)

    # BR-BKG-06: At most 3 active holds and requests in total per guest.
    active_count = Booking.objects.filter(
        guest=req.guest,
        status__in=ACTIVE_GUEST_LIMIT_STATUSES,
    ).count()
    if active_count >= MAX_ACTIVE_HOLDS_AND_REQUESTS:
        raise ConflictDomainError(
            "You may have at most 3 active holds and booking requests at a time.",
            code="active_limit_reached",
        )

    nights = _iter_nights(req.check_in, req.check_out)

    # BR-HST-06: Host-blocked nights cannot be booked.
    if CabinBlockedNight.objects.filter(cabin=req.cabin, date__in=nights).exists():
        raise DatesUnavailableError("Selected dates include host-blocked nights.")

    is_first_booking = not has_prior_confirmed_or_completed_booking(req.guest.pk)
    quote = calculate_quote(
        PricingInput(
            base_price_cents=req.cabin.base_price_cents,
            cleaning_fee_cents=req.cabin.cleaning_fee_cents,
            check_in=req.check_in,
            num_nights=len(nights),
            counted_guests=req.adults + req.children,
            sauna=req.extras_sauna,
            firewood_bundles=req.extras_firewood,
            breakfast=req.extras_breakfast,
            pets=req.pets,
            promo_code=req.promo_code,
            is_first_booking=is_first_booking,
        )
    )

    try:
        with transaction.atomic():
            booking = Booking.objects.create(
                cabin=req.cabin,
                guest=req.guest,
                status=BookingStatus.HOLD,
                check_in=req.check_in,
                check_out=req.check_out,
                adults=req.adults,
                children=req.children,
                infants=req.infants,
                pets=req.pets,
                extras_sauna=req.extras_sauna,
                extras_firewood=req.extras_firewood,
                extras_breakfast=req.extras_breakfast,
                promo_code=quote.applied_promo_code or "",
                locked_base_price_cents=req.cabin.base_price_cents,
                locked_cleaning_fee_cents=req.cabin.cleaning_fee_cents,
                nights_sum_cents=quote.nights_sum_cents,
                length_discount_cents=quote.length_discount_cents,
                promo_discount_cents=quote.promo_discount_cents,
                extras_cents=quote.extras_cents,
                service_fee_cents=quote.service_fee_cents,
                total_cents=quote.total_cents,
                created_at=now_dt,
                updated_at=now_dt,
                hold_expires_at=now_dt + HOLD_DURATION,
            )
            BookedNight.objects.bulk_create(
                [BookedNight(cabin=req.cabin, booking=booking, date=night) for night in nights]
            )
            return booking
    except IntegrityError as exc:
        raise DatesUnavailableError(
            "One or more selected nights are no longer available. Please pick other dates."
        ) from exc


def update_hold_options(
    booking_id: int,
    *,
    extras_sauna: bool | None = None,
    extras_firewood: int | None = None,
    extras_breakfast: bool | None = None,
    promo_code: str | None = None,
    clear_promo: bool = False,
) -> Booking:
    """BR-PRC-07: Update extras/promo during an active HOLD using the locked base price."""
    evaluate_lazy_transitions(booking_id=booking_id)

    with transaction.atomic():
        booking = Booking.objects.select_for_update().get(pk=booking_id)

        if booking.status != BookingStatus.HOLD:
            raise InvalidTransitionError("Options can only be changed while a booking is in HOLD.")

        sauna = booking.extras_sauna if extras_sauna is None else extras_sauna
        firewood = booking.extras_firewood if extras_firewood is None else extras_firewood
        breakfast = booking.extras_breakfast if extras_breakfast is None else extras_breakfast
        if clear_promo:
            effective_promo: str | None = None
        elif promo_code is not None:
            effective_promo = promo_code
        else:
            effective_promo = booking.promo_code or None

        is_first_booking = not has_prior_confirmed_or_completed_booking(
            booking.guest_id,
            exclude_booking_id=booking.pk,
        )
        quote = calculate_quote(
            PricingInput(
                base_price_cents=booking.locked_base_price_cents,
                cleaning_fee_cents=booking.locked_cleaning_fee_cents,
                check_in=booking.check_in,
                num_nights=booking.num_nights,
                counted_guests=booking.counted_guests,
                sauna=sauna,
                firewood_bundles=firewood,
                breakfast=breakfast,
                pets=booking.pets,
                promo_code=effective_promo,
                is_first_booking=is_first_booking,
            )
        )

        booking.extras_sauna = sauna
        booking.extras_firewood = firewood
        booking.extras_breakfast = breakfast
        booking.promo_code = quote.applied_promo_code or ""
        booking.nights_sum_cents = quote.nights_sum_cents
        booking.length_discount_cents = quote.length_discount_cents
        booking.promo_discount_cents = quote.promo_discount_cents
        booking.extras_cents = quote.extras_cents
        booking.service_fee_cents = quote.service_fee_cents
        booking.total_cents = quote.total_cents
        booking.updated_at = clock.now()
        booking.save()
        return booking
