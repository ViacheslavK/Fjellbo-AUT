"""Unit and boundary tests for pure pricing logic (BR-PRC-01..BR-PRC-07)."""

from datetime import date

import pytest

from apps.bookings.services.errors import ValidationDomainError
from apps.bookings.services.pricing import (
    PricingInput,
    calculate_extras,
    calculate_length_discount,
    calculate_promo_discount,
    calculate_quote,
    calculate_service_fee,
    is_peak_night,
    is_weekend_night,
    price_night,
    round_percent_half_up,
)


class TestWorkedExamples:
    """Worked examples E1-E4 from docs/REQUIREMENTS.md (cleaning fee EUR 60.00 in all four)."""

    def test_e1_regular_3_nights(self) -> None:
        quote = calculate_quote(
            PricingInput(
                base_price_cents=12_000,
                cleaning_fee_cents=6_000,
                check_in=date(2027, 3, 1),  # Mon
                num_nights=3,
                counted_guests=2,
            )
        )
        assert quote.nights_sum_cents == 36_000
        assert quote.length_discount_cents == 0
        assert quote.applied_promo_code is None
        assert quote.promo_discount_cents == 0
        assert quote.extras_cents == 0
        assert quote.service_fee_cents == 3_360
        assert quote.total_cents == 45_360

    def test_e2_7_nights_weekend_and_welcome10(self) -> None:
        quote = calculate_quote(
            PricingInput(
                base_price_cents=12_000,
                cleaning_fee_cents=6_000,
                check_in=date(2027, 3, 4),  # Thu
                num_nights=7,
                counted_guests=2,
                promo_code="  welcome10 ",
                is_first_booking=True,
            )
        )
        assert quote.nights_sum_cents == 88_800
        assert quote.length_discount_cents == 8_880
        assert quote.applied_promo_code == "WELCOME10"
        assert quote.promo_discount_cents == 7_992
        assert quote.extras_cents == 0
        assert quote.service_fee_cents == 6_234
        assert quote.total_cents == 84_162

    def test_e3_peak_boundary_half_up_and_breakfast(self) -> None:
        quote = calculate_quote(
            PricingInput(
                base_price_cents=9_995,
                cleaning_fee_cents=6_000,
                check_in=date(2027, 6, 13),  # Sun
                num_nights=4,
                counted_guests=3,
                breakfast=True,
            )
        )
        assert quote.nights_sum_cents == 45_978
        assert quote.length_discount_cents == 0
        assert quote.promo_discount_cents == 0
        assert quote.extras_cents == 16_800
        assert quote.service_fee_cents == 5_502
        assert quote.total_cents == 74_280

    def test_e4_14_nights_peak_saturday_fjell50_and_extras(self) -> None:
        quote = calculate_quote(
            PricingInput(
                base_price_cents=15_000,
                cleaning_fee_cents=6_000,
                check_in=date(2027, 8, 14),  # Sat (peak + weekend = +50%)
                num_nights=14,
                counted_guests=2,
                sauna=True,
                firewood_bundles=3,
                promo_code="FJELL50",
            )
        )
        assert quote.nights_sum_cents == 231_000
        assert quote.length_discount_cents == 34_650
        assert quote.applied_promo_code == "FJELL50"
        assert quote.promo_discount_cents == 5_000
        assert quote.extras_cents == 6_100
        assert quote.service_fee_cents == 16_276
        assert quote.total_cents == 219_726


class TestNightSurchargesAndRounding:
    """BR-PRC-01 boundaries: half-up rounding, weekend days, peak dates, additive +50%."""

    @pytest.mark.parametrize(
        ("amount", "percent", "expected"),
        [
            (105, 10, 11),  # 10.5 -> 11 (half-up)
            (104, 10, 10),  # 10.4 -> 10
            (9_995, 30, 2_999),  # 2998.5 -> 2999
            (1, 50, 1),  # 0.5 -> 1
            (0, 50, 0),
        ],
    )
    def test_round_percent_half_up(self, amount: int, percent: int, expected: int) -> None:
        assert round_percent_half_up(amount, percent) == expected

    @pytest.mark.parametrize(
        ("day", "expected"),
        [
            (date(2027, 3, 4), False),  # Thu
            (date(2027, 3, 5), True),  # Fri
            (date(2027, 3, 6), True),  # Sat
            (date(2027, 3, 7), False),  # Sun
        ],
    )
    def test_weekend_boundaries(self, day: date, expected: bool) -> None:
        assert is_weekend_night(day) is expected

    @pytest.mark.parametrize(
        ("day", "expected"),
        [
            (date(2027, 5, 31), False),
            (date(2027, 6, 14), False),
            (date(2027, 6, 15), True),
            (date(2027, 7, 1), True),
            (date(2027, 7, 31), True),
            (date(2027, 8, 15), True),
            (date(2027, 8, 16), False),
            (date(2027, 9, 1), False),
        ],
    )
    def test_peak_boundaries(self, day: date, expected: bool) -> None:
        assert is_peak_night(day) is expected

    def test_additive_peak_saturday_is_plus_50_percent(self) -> None:
        # 2027-07-17 is Saturday in peak season
        assert price_night(10_001, date(2027, 7, 17)) == 15_002  # +5000.5 -> +5001
        assert price_night(10_000, date(2027, 3, 1)) == 10_000  # plain weekday
        assert price_night(10_000, date(2027, 3, 5)) == 12_000  # weekend +20%
        assert price_night(10_000, date(2027, 7, 15)) == 13_000  # peak Thu +30%


class TestDiscountsExtrasAndBounds:
    """BR-PRC-02..BR-PRC-06 boundary tests."""

    @pytest.mark.parametrize(
        ("nights", "expected"),
        [
            (2, 0),
            (6, 0),
            (7, 1_000),
            (13, 1_000),
            (14, 1_500),
            (21, 1_500),
        ],
    )
    def test_length_discount_boundaries(self, nights: int, expected: int) -> None:
        assert calculate_length_discount(10_000, nights) == expected

    def test_promo_boundaries_and_errors(self) -> None:
        assert calculate_promo_discount(20_000, None, is_first_booking=True) == (None, 0)
        assert calculate_promo_discount(20_000, "   ", is_first_booking=True) == (None, 0)
        assert calculate_promo_discount(20_000, "welcome10", is_first_booking=True) == (
            "WELCOME10",
            2_000,
        )
        assert calculate_promo_discount(30_000, " fjell50 ", is_first_booking=False) == (
            "FJELL50",
            5_000,
        )

        # Below minimum or returning user rejected when drop_if_ineligible=False
        with pytest.raises(ValidationDomainError):
            calculate_promo_discount(19_999, "WELCOME10", is_first_booking=True)
        with pytest.raises(ValidationDomainError):
            calculate_promo_discount(20_000, "WELCOME10", is_first_booking=False)
        with pytest.raises(ValidationDomainError):
            calculate_promo_discount(29_999, "FJELL50", is_first_booking=True)
        with pytest.raises(ValidationDomainError):
            calculate_promo_discount(50_000, "INVALID", is_first_booking=True)

        # BR-CHG-02 / Q-003: Promo drops when drop_if_ineligible=True
        assert calculate_promo_discount(
            19_999, "WELCOME10", is_first_booking=True, drop_if_ineligible=True
        ) == (None, 0)
        assert calculate_promo_discount(
            29_999, "FJELL50", is_first_booking=True, drop_if_ineligible=True
        ) == (None, 0)

    def test_extras_and_bounds(self) -> None:
        assert (
            calculate_extras(
                num_nights=3,
                counted_guests=2,
                sauna=True,
                firewood_bundles=10,
                breakfast=True,
                pets=2,
            )
            == 2_500 + 12_000 + (2 * 3 * 1_400) + 6_000
        )
        assert calculate_extras(num_nights=2, counted_guests=1) == 0

        with pytest.raises(ValidationDomainError):
            calculate_extras(num_nights=2, counted_guests=1, firewood_bundles=-1)
        with pytest.raises(ValidationDomainError):
            calculate_extras(num_nights=2, counted_guests=1, firewood_bundles=11)
        with pytest.raises(ValidationDomainError):
            calculate_extras(num_nights=2, counted_guests=1, pets=-1)
        with pytest.raises(ValidationDomainError):
            calculate_extras(num_nights=2, counted_guests=1, pets=3)

    def test_service_fee_rounding(self) -> None:
        assert calculate_service_fee(10_000) == 800
        assert calculate_service_fee(1_007) == 81  # 80.56 -> 81

    @pytest.mark.parametrize(
        "inp",
        [
            PricingInput(1_999, 0, date(2027, 3, 1), 2, 1),
            PricingInput(200_001, 0, date(2027, 3, 1), 2, 1),
            PricingInput(10_000, -1, date(2027, 3, 1), 2, 1),
            PricingInput(10_000, 30_001, date(2027, 3, 1), 2, 1),
            PricingInput(10_000, 0, date(2027, 3, 1), 1, 1),
            PricingInput(10_000, 0, date(2027, 3, 1), 22, 1),
            PricingInput(10_000, 0, date(2027, 3, 1), 2, 0),
            PricingInput(10_000, 0, date(2027, 3, 1), 2, 13),
        ],
    )
    def test_quote_numeric_bounds_rejected(self, inp: PricingInput) -> None:
        with pytest.raises(ValidationDomainError):
            calculate_quote(inp)

    def test_quote_exact_min_and_max_bounds_accepted(self) -> None:
        low = calculate_quote(
            PricingInput(
                base_price_cents=2_000,
                cleaning_fee_cents=0,
                check_in=date(2027, 3, 1),
                num_nights=2,
                counted_guests=1,
            )
        )
        assert low.total_cents == 4_320

        high = calculate_quote(
            PricingInput(
                base_price_cents=200_000,
                cleaning_fee_cents=30_000,
                check_in=date(2027, 3, 1),
                num_nights=21,
                counted_guests=12,
            )
        )
        assert high.total_cents > 0
