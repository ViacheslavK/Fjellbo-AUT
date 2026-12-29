"""Pure cancellation refund calculations in integer euro cents (BR-CAN-01..BR-CAN-05).

This module has NO database access and NO clock access. All timestamps are
explicit inputs; time is measured to check-in time (15:00 Europe/Oslo, BR-BKG-11).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

from apps.bookings.services.errors import ConflictDomainError
from apps.bookings.services.pricing import round_percent_half_up

FULL_REFUND_WINDOW = timedelta(hours=336)  # 14 days (BR-CAN-01)
HALF_REFUND_WINDOW = timedelta(hours=168)  # 7 days (BR-CAN-01)
GRACE_WINDOW = timedelta(hours=24)  # 24 hours from confirmation (BR-CAN-03)

CancelActor = Literal["guest", "host", "admin"]
RefundTier = Literal["full_actor", "grace", "tier_100", "tier_50", "tier_0"]


@dataclass(frozen=True)
class RefundInput:
    accommodation_after_discounts_cents: int
    extras_cents: int
    cleaning_fee_cents: int
    service_fee_cents: int
    check_in_at: datetime
    confirmed_at: datetime
    cancelled_at: datetime
    actor: CancelActor


@dataclass(frozen=True)
class RefundBreakdown:
    tier: RefundTier
    accommodation_and_extras_refund_cents: int
    cleaning_fee_refund_cents: int
    service_fee_refund_cents: int
    total_refund_cents: int


def calculate_refund(inp: RefundInput) -> RefundBreakdown:
    """Compute exact refund breakdown according to BR-CAN-01..BR-CAN-04.

    BR-BKG-10: Cancellation is only allowed strictly before check-in time.
    """
    if inp.cancelled_at >= inp.check_in_at:
        raise ConflictDomainError(
            "Cannot cancel at or after check-in time.",
            code="cannot_cancel_after_checkin",
        )

    accom_and_extras = inp.accommodation_after_discounts_cents + inp.extras_cents

    # BR-CAN-04: Host or admin cancellation refunds everything.
    if inp.actor in ("host", "admin"):
        return RefundBreakdown(
            tier="full_actor",
            accommodation_and_extras_refund_cents=accom_and_extras,
            cleaning_fee_refund_cents=inp.cleaning_fee_cents,
            service_fee_refund_cents=inp.service_fee_cents,
            total_refund_cents=accom_and_extras + inp.cleaning_fee_cents + inp.service_fee_cents,
        )

    time_until_checkin = inp.check_in_at - inp.cancelled_at
    time_since_confirmed = inp.cancelled_at - inp.confirmed_at

    # BR-CAN-03: Grace period — within 24 h of confirmation AND at least 7 days before check-in.
    if (
        time_since_confirmed >= timedelta(0)
        and time_since_confirmed <= GRACE_WINDOW
        and time_until_checkin >= HALF_REFUND_WINDOW
    ):
        return RefundBreakdown(
            tier="grace",
            accommodation_and_extras_refund_cents=accom_and_extras,
            cleaning_fee_refund_cents=inp.cleaning_fee_cents,
            service_fee_refund_cents=inp.service_fee_cents,
            total_refund_cents=accom_and_extras + inp.cleaning_fee_cents + inp.service_fee_cents,
        )

    # BR-CAN-01 & BR-CAN-02: Tiered guest refund; cleaning fee always refunded, service fee never.
    if time_until_checkin >= FULL_REFUND_WINDOW:
        tier: RefundTier = "tier_100"
        accom_refund = accom_and_extras
    elif time_until_checkin >= HALF_REFUND_WINDOW:
        tier = "tier_50"
        accom_refund = round_percent_half_up(accom_and_extras, 50)
    else:
        tier = "tier_0"
        accom_refund = 0

    return RefundBreakdown(
        tier=tier,
        accommodation_and_extras_refund_cents=accom_refund,
        cleaning_fee_refund_cents=inp.cleaning_fee_cents,
        service_fee_refund_cents=0,
        total_refund_cents=accom_refund + inp.cleaning_fee_cents,
    )
