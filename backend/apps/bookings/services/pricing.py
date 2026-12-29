"""Pure pricing calculations in integer euro cents (BR-PRC-01..BR-PRC-07).

This module has NO database access and NO clock access. All money values are
non-negative integer euro cents, with half-up rounding at each named step.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from apps.bookings.services.errors import ValidationDomainError

# BR-PRC-01: Base price bounds in euro cents (EUR 20.00 - EUR 2,000.00).
MIN_BASE_PRICE_CENTS = 2_000
MAX_BASE_PRICE_CENTS = 200_000

# BR-PRC-05: Cleaning fee bounds in euro cents (EUR 0.00 - EUR 300.00).
MIN_CLEANING_FEE_CENTS = 0
MAX_CLEANING_FEE_CENTS = 30_000

# BR-BKG-01 / BR-BKG-03 / BR-BKG-04 / BR-PRC-04 bounds.
MIN_STAY_NIGHTS = 2
MAX_STAY_NIGHTS = 21
MIN_COUNTED_GUESTS = 1
MAX_COUNTED_GUESTS = 12
MAX_FIREWOOD_BUNDLES = 10
MAX_PETS = 2

# BR-PRC-04: Extras prices in euro cents.
SAUNA_FEE_CENTS = 2_500
FIREWOOD_BUNDLE_CENTS = 1_200
BREAKFAST_PER_GUEST_NIGHT_CENTS = 1_400
PET_FEE_PER_PET_CENTS = 3_000

# BR-PRC-03: Promo thresholds and values in euro cents.
WELCOME10_MIN_A1_CENTS = 20_000
FJELL50_MIN_A1_CENTS = 30_000
FJELL50_DISCOUNT_CENTS = 5_000

# BR-PRC-06: Service fee percentage.
SERVICE_FEE_PERCENT = 8


def round_percent_half_up(amount_cents: int, percent: int) -> int:
    """Compute `amount_cents * percent / 100` using exact integer half-up rounding."""
    return (amount_cents * percent + 50) // 100


def is_weekend_night(night: date) -> bool:
    """BR-PRC-01: Friday (4) and Saturday (5) nights add 20%."""
    return night.weekday() in (4, 5)


def is_peak_night(night: date) -> bool:
    """BR-PRC-01: Nights from 15 June to 15 August inclusive add 30%."""
    if night.month == 6:
        return night.day >= 15
    if night.month == 7:
        return True
    if night.month == 8:
        return night.day <= 15
    return False


def price_night(base_price_cents: int, night: date) -> int:
    """BR-PRC-01: Calculate single night price with additive weekend (+20%) and peak (+30%)."""
    surcharge_percent = 0
    if is_weekend_night(night):
        surcharge_percent += 20
    if is_peak_night(night):
        surcharge_percent += 30
    if surcharge_percent == 0:
        return base_price_cents
    return base_price_cents + round_percent_half_up(base_price_cents, surcharge_percent)


def calculate_length_discount(nights_sum_cents: int, num_nights: int) -> int:
    """BR-PRC-02: 7-13 nights -> 10%, 14+ nights -> 15%, rounded half-up."""
    if num_nights >= 14:
        return round_percent_half_up(nights_sum_cents, 15)
    if num_nights >= 7:
        return round_percent_half_up(nights_sum_cents, 10)
    return 0


def calculate_promo_discount(
    a1_cents: int,
    promo_code: str | None,
    *,
    is_first_booking: bool,
    drop_if_ineligible: bool = False,
) -> tuple[str | None, int]:
    """BR-PRC-03: Apply one promo code to A1 (accommodation after length discount).

    Codes are trimmed and case-insensitive.
    - WELCOME10: 10% off A1, first booking only, A1 >= EUR 200.00.
    - FJELL50: EUR 50.00 off, A1 >= EUR 300.00.
    When `drop_if_ineligible=True` (BR-CHG-02 date-change recalculation), an ineligible
    promo drops cleanly to `(None, 0)` instead of raising `ValidationDomainError`.
    """
    if promo_code is None:
        return None, 0
    normalized = promo_code.strip().upper()
    if not normalized:
        return None, 0

    if normalized == "WELCOME10":
        if not is_first_booking or a1_cents < WELCOME10_MIN_A1_CENTS:
            if drop_if_ineligible:
                return None, 0
            raise ValidationDomainError(
                "Promo code WELCOME10 requires a first booking and at least EUR 200.00.",
                code="promo_ineligible",
            )
        return "WELCOME10", round_percent_half_up(a1_cents, 10)

    if normalized == "FJELL50":
        if a1_cents < FJELL50_MIN_A1_CENTS:
            if drop_if_ineligible:
                return None, 0
            raise ValidationDomainError(
                "Promo code FJELL50 requires accommodation of at least EUR 300.00.",
                code="promo_ineligible",
            )
        return "FJELL50", FJELL50_DISCOUNT_CENTS

    raise ValidationDomainError(f"Unknown promo code: {normalized}.", code="invalid_promo")


def calculate_extras(
    *,
    num_nights: int,
    counted_guests: int,
    sauna: bool = False,
    firewood_bundles: int = 0,
    breakfast: bool = False,
    pets: int = 0,
) -> int:
    """BR-PRC-04: Calculate total extras in cents."""
    if firewood_bundles < 0 or firewood_bundles > MAX_FIREWOOD_BUNDLES:
        raise ValidationDomainError("Firewood bundles must be between 0 and 10.")
    if pets < 0 or pets > MAX_PETS:
        raise ValidationDomainError("Pets must be between 0 and 2.")

    total = 0
    if sauna:
        total += SAUNA_FEE_CENTS
    total += firewood_bundles * FIREWOOD_BUNDLE_CENTS
    if breakfast:
        total += counted_guests * num_nights * BREAKFAST_PER_GUEST_NIGHT_CENTS
    total += pets * PET_FEE_PER_PET_CENTS
    return total


def calculate_service_fee(taxable_subtotal_cents: int) -> int:
    """BR-PRC-06: 8% of (accommodation after discounts + cleaning + extras), half-up."""
    return round_percent_half_up(taxable_subtotal_cents, SERVICE_FEE_PERCENT)


@dataclass(frozen=True)
class PricingInput:
    base_price_cents: int
    cleaning_fee_cents: int
    check_in: date
    num_nights: int
    counted_guests: int
    sauna: bool = False
    firewood_bundles: int = 0
    breakfast: bool = False
    pets: int = 0
    promo_code: str | None = None
    is_first_booking: bool = True
    drop_ineligible_promo: bool = False


@dataclass(frozen=True)
class PriceBreakdown:
    nights_sum_cents: int
    length_discount_cents: int
    a1_cents: int
    applied_promo_code: str | None
    promo_discount_cents: int
    accommodation_after_discounts_cents: int
    extras_cents: int
    cleaning_fee_cents: int
    service_fee_cents: int
    total_cents: int


def calculate_quote(inp: PricingInput) -> PriceBreakdown:
    """Compute full booking price breakdown in exact BR-PRC-01..BR-PRC-06 order."""
    if inp.base_price_cents < MIN_BASE_PRICE_CENTS or inp.base_price_cents > MAX_BASE_PRICE_CENTS:
        raise ValidationDomainError("Base price must be between EUR 20.00 and EUR 2,000.00.")
    if (
        inp.cleaning_fee_cents < MIN_CLEANING_FEE_CENTS
        or inp.cleaning_fee_cents > MAX_CLEANING_FEE_CENTS
    ):
        raise ValidationDomainError("Cleaning fee must be between EUR 0.00 and EUR 300.00.")
    if inp.num_nights < MIN_STAY_NIGHTS or inp.num_nights > MAX_STAY_NIGHTS:
        raise ValidationDomainError("Stay length must be between 2 and 21 nights.")
    if inp.counted_guests < MIN_COUNTED_GUESTS or inp.counted_guests > MAX_COUNTED_GUESTS:
        raise ValidationDomainError("Counted guests must be between 1 and 12.")

    # Step 1 (BR-PRC-01): Nightly prices with additive surcharges, rounded half-up per night.
    nights_sum_cents = sum(
        price_night(inp.base_price_cents, inp.check_in + timedelta(days=offset))
        for offset in range(inp.num_nights)
    )

    # Step 2 (BR-PRC-02): Length discount on sum of nights.
    length_discount_cents = calculate_length_discount(nights_sum_cents, inp.num_nights)
    a1_cents = nights_sum_cents - length_discount_cents

    # Step 3 (BR-PRC-03): Promo code applied to A1.
    applied_promo, promo_discount_cents = calculate_promo_discount(
        a1_cents,
        inp.promo_code,
        is_first_booking=inp.is_first_booking,
        drop_if_ineligible=inp.drop_ineligible_promo,
    )
    accommodation_after_discounts_cents = a1_cents - promo_discount_cents

    # Step 4 (BR-PRC-04): Extras.
    extras_cents = calculate_extras(
        num_nights=inp.num_nights,
        counted_guests=inp.counted_guests,
        sauna=inp.sauna,
        firewood_bundles=inp.firewood_bundles,
        breakfast=inp.breakfast,
        pets=inp.pets,
    )

    # Step 5 & 6 (BR-PRC-05 & BR-PRC-06): Cleaning fee + 8% service fee.
    taxable_subtotal = accommodation_after_discounts_cents + inp.cleaning_fee_cents + extras_cents
    service_fee_cents = calculate_service_fee(taxable_subtotal)
    total_cents = taxable_subtotal + service_fee_cents

    return PriceBreakdown(
        nights_sum_cents=nights_sum_cents,
        length_discount_cents=length_discount_cents,
        a1_cents=a1_cents,
        applied_promo_code=applied_promo,
        promo_discount_cents=promo_discount_cents,
        accommodation_after_discounts_cents=accommodation_after_discounts_cents,
        extras_cents=extras_cents,
        cleaning_fee_cents=inp.cleaning_fee_cents,
        service_fee_cents=service_fee_cents,
        total_cents=total_cents,
    )
