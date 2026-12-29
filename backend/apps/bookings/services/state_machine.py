"""Booking state machine and lazy time-based transitions (BR-BKG-05, BR-BKG-10, BR-BKG-11)."""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

from django.db import transaction

from apps.bookings.models import (
    BLOCKING_STATUSES,
    BookedNight,
    Booking,
    BookingStatus,
)
from apps.bookings.services.errors import ConflictDomainError, InvalidTransitionError
from apps.bookings.services.refunds import (
    CancelActor,
    RefundBreakdown,
    RefundInput,
    calculate_refund,
)
from config import clock

logger = logging.getLogger("fjellbo.bookings")

HOLD_DURATION = timedelta(minutes=15)  # BR-BKG-05
REQUEST_DURATION = timedelta(hours=24)  # BR-BKG-10

# Authoritative transition table (BR-BKG-10).
ALLOWED_TRANSITIONS: dict[str, frozenset[str]] = {
    BookingStatus.HOLD: frozenset(
        {
            BookingStatus.EXPIRED,
            BookingStatus.CONFIRMED,
            BookingStatus.REQUESTED,
        }
    ),
    BookingStatus.REQUESTED: frozenset(
        {
            BookingStatus.CONFIRMED,
            BookingStatus.DECLINED,
            BookingStatus.EXPIRED,
            BookingStatus.CANCELLED,
        }
    ),
    BookingStatus.CONFIRMED: frozenset(
        {
            BookingStatus.CANCELLED,
            BookingStatus.COMPLETED,
        }
    ),
    BookingStatus.DECLINED: frozenset(),
    BookingStatus.EXPIRED: frozenset(),
    BookingStatus.CANCELLED: frozenset(),
    BookingStatus.COMPLETED: frozenset(),
}


def validate_transition(current_status: str, target_status: str) -> None:
    """Raise InvalidTransitionError (HTTP 409) if current -> target is not allowed (BR-BKG-10)."""
    allowed = ALLOWED_TRANSITIONS.get(current_status, frozenset())
    if target_status not in allowed:
        raise InvalidTransitionError(
            f"Cannot transition booking from {current_status} to {target_status}."
        )


def has_prior_confirmed_or_completed_booking(
    guest_id: int,
    *,
    exclude_booking_id: int | None = None,
) -> bool:
    """BR-PRC-03: Return True if guest already has a CONFIRMED or COMPLETED booking."""
    qs = Booking.objects.filter(
        guest_id=guest_id,
        status__in=(BookingStatus.CONFIRMED, BookingStatus.COMPLETED),
    )
    if exclude_booking_id is not None:
        qs = qs.exclude(pk=exclude_booking_id)
    return qs.exists()


def transition_booking(
    booking_id: int,
    target_status: BookingStatus,
    *,
    actor: CancelActor | None = None,
    reason: str = "",
) -> Booking:
    """Atomically validate and apply a booking state transition (BR-BKG-10).

    - Evaluates due lazy time transitions in a committed step first so expired
      holds/requests remain expired even when the requested transition raises 409.
    - Releases `BookedNight` rows whenever transitioning to a non-blocking state.
    - Re-validates `WELCOME10` first-booking eligibility on confirmation (Q-006).
    """
    evaluate_lazy_transitions(booking_id=booking_id)

    with transaction.atomic():
        now_dt = clock.now()
        booking = Booking.objects.select_for_update().select_related("cabin").get(pk=booking_id)

        previous_status = booking.status
        validate_transition(previous_status, target_status)

        if target_status == BookingStatus.CONFIRMED:
            # BR-BKG-10: Instant-book: HOLD->CONFIRMED; request-only: HOLD->REQUESTED->CONFIRMED.
            if previous_status == BookingStatus.HOLD and not booking.cabin.instant_book:
                raise InvalidTransitionError(
                    "Request-only cabins must transition from HOLD to REQUESTED before CONFIRMED."
                )
            # Q-006 / BR-PRC-03: Re-validate WELCOME10 eligibility at confirmation time.
            if booking.promo_code == "WELCOME10" and has_prior_confirmed_or_completed_booking(
                booking.guest_id,
                exclude_booking_id=booking.pk,
            ):
                raise ConflictDomainError(
                    "WELCOME10 is no longer eligible (another booking is already confirmed).",
                    code="promo_no_longer_eligible",
                )
            booking.confirmed_at = now_dt

        elif target_status == BookingStatus.REQUESTED:
            if booking.cabin.instant_book:
                raise InvalidTransitionError(
                    "Instant-book cabins transition directly from HOLD to CONFIRMED."
                )
            booking.requested_at = now_dt
            # BR-BKG-10: REQUESTED expires after 24h or at check-in, whichever arrives first.
            check_in_utc = booking.check_in_at.astimezone(UTC)
            booking.request_expires_at = min(now_dt + REQUEST_DURATION, check_in_utc)

        elif target_status == BookingStatus.CANCELLED:
            if previous_status == BookingStatus.CONFIRMED:
                cancel_actor: CancelActor = actor or "guest"
                if booking.confirmed_at is None:
                    raise InvalidTransitionError(
                        "Confirmed booking is missing confirmation timestamp."
                    )
                refund: RefundBreakdown = calculate_refund(
                    RefundInput(
                        accommodation_after_discounts_cents=(
                            booking.accommodation_after_discounts_cents
                        ),
                        extras_cents=booking.extras_cents,
                        cleaning_fee_cents=booking.locked_cleaning_fee_cents,
                        service_fee_cents=booking.service_fee_cents,
                        check_in_at=booking.check_in_at,
                        confirmed_at=booking.confirmed_at,
                        cancelled_at=now_dt,
                        actor=cancel_actor,
                    )
                )
                booking.cancelled_by = cancel_actor
                booking.refund_cents = refund.total_refund_cents
            else:
                # Guest withdraws REQUESTED booking -> authorisation released.
                booking.cancelled_by = actor or "guest"
                booking.refund_cents = 0
            booking.cancelled_at = now_dt

        elif target_status == BookingStatus.COMPLETED:
            if now_dt < booking.check_out_at:
                raise InvalidTransitionError(
                    "Cannot mark booking COMPLETED before checkout time (11:00 Europe/Oslo)."
                )
            booking.completed_at = now_dt

        booking.status = target_status
        booking.updated_at = now_dt
        booking.save()

        if target_status not in BLOCKING_STATUSES:
            BookedNight.objects.filter(booking=booking).delete()

        logger.info(
            "booking_state_change",
            extra={
                "event": f"{previous_status}->{target_status}",
                "user_id": booking.guest_id,
                "route": reason or "service",
            },
        )
        return booking


def _apply_lazy_transition_locked(booking: Booking, now_dt: datetime) -> bool:
    """Apply due time-based transition on an already-locked Booking row. Returns True if changed."""
    if booking.status == BookingStatus.HOLD:
        # BR-BKG-05: At exactly 15:00 the hold is expired (`now_dt >= hold_expires_at`).
        if booking.hold_expires_at is not None and now_dt >= booking.hold_expires_at:
            booking.status = BookingStatus.EXPIRED
            booking.updated_at = now_dt
            booking.save(update_fields=["status", "updated_at"])
            BookedNight.objects.filter(booking=booking).delete()
            logger.info(
                "booking_state_change",
                extra={"event": "HOLD->EXPIRED", "user_id": booking.guest_id},
            )
            return True

    elif booking.status == BookingStatus.REQUESTED:
        # BR-BKG-10: 24 hours pass, or check-in time arrives first.
        expired_by_timer = (
            booking.request_expires_at is not None and now_dt >= booking.request_expires_at
        )
        expired_by_checkin = now_dt >= booking.check_in_at
        if expired_by_timer or expired_by_checkin:
            booking.status = BookingStatus.EXPIRED
            booking.updated_at = now_dt
            booking.save(update_fields=["status", "updated_at"])
            BookedNight.objects.filter(booking=booking).delete()
            logger.info(
                "booking_state_change",
                extra={"event": "REQUESTED->EXPIRED", "user_id": booking.guest_id},
            )
            return True

    elif booking.status == BookingStatus.CONFIRMED and now_dt >= booking.check_out_at:
        booking.status = BookingStatus.COMPLETED
        booking.completed_at = now_dt
        booking.updated_at = now_dt
        booking.save(update_fields=["status", "completed_at", "updated_at"])
        logger.info(
            "booking_state_change",
            extra={"event": "CONFIRMED->COMPLETED", "user_id": booking.guest_id},
        )
        return True

    return False


@transaction.atomic
def evaluate_lazy_transitions(
    *,
    cabin_id: int | None = None,
    guest_id: int | None = None,
    booking_id: int | None = None,
) -> dict[str, int]:
    """Evaluate all due time-based booking transitions lazily or via `manage.py tick`."""
    now_dt = clock.now()
    qs = Booking.objects.select_for_update().filter(
        status__in=(BookingStatus.HOLD, BookingStatus.REQUESTED, BookingStatus.CONFIRMED)
    )
    if cabin_id is not None:
        qs = qs.filter(cabin_id=cabin_id)
    if guest_id is not None:
        qs = qs.filter(guest_id=guest_id)
    if booking_id is not None:
        qs = qs.filter(pk=booking_id)

    counts = {"expired_holds": 0, "expired_requests": 0, "completed": 0}
    for booking in qs:
        prev = booking.status
        if _apply_lazy_transition_locked(booking, now_dt):
            if prev == BookingStatus.HOLD:
                counts["expired_holds"] += 1
            elif prev == BookingStatus.REQUESTED:
                counts["expired_requests"] += 1
            elif prev == BookingStatus.CONFIRMED:
                counts["completed"] += 1
    return counts
