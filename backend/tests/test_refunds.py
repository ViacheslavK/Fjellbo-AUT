"""Unit and boundary tests for pure refund calculations (BR-CAN-01..BR-CAN-04)."""

from datetime import UTC, date, datetime, timedelta

import pytest

from apps.bookings.services.errors import ConflictDomainError
from apps.bookings.services.pricing import PricingInput, calculate_quote
from apps.bookings.services.refunds import CancelActor, RefundInput, calculate_refund

CHECK_IN = datetime(2027, 4, 15, 13, 0, tzinfo=UTC)  # 15:00 Europe/Oslo (CEST)
CONFIRMED_LONG_AGO = CHECK_IN - timedelta(days=30)


class TestWorkedExampleHalfRefunds:
    """50% refunds (no grace): E1 240.00, E2 419.64, E3 373.89, E4 1047.25."""

    @pytest.mark.parametrize(
        ("pricing_input", "expected_refund_cents"),
        [
            (
                PricingInput(
                    base_price_cents=12_000,
                    cleaning_fee_cents=6_000,
                    check_in=date(2027, 3, 1),
                    num_nights=3,
                    counted_guests=2,
                ),
                24_000,
            ),
            (
                PricingInput(
                    base_price_cents=12_000,
                    cleaning_fee_cents=6_000,
                    check_in=date(2027, 3, 4),
                    num_nights=7,
                    counted_guests=2,
                    promo_code="WELCOME10",
                ),
                41_964,
            ),
            (
                PricingInput(
                    base_price_cents=9_995,
                    cleaning_fee_cents=6_000,
                    check_in=date(2027, 6, 13),
                    num_nights=4,
                    counted_guests=3,
                    breakfast=True,
                ),
                37_389,
            ),
            (
                PricingInput(
                    base_price_cents=15_000,
                    cleaning_fee_cents=6_000,
                    check_in=date(2027, 8, 14),
                    num_nights=14,
                    counted_guests=2,
                    sauna=True,
                    firewood_bundles=3,
                    promo_code="FJELL50",
                ),
                104_725,
            ),
        ],
    )
    def test_e1_to_e4_50_percent_refunds(
        self,
        pricing_input: PricingInput,
        expected_refund_cents: int,
    ) -> None:
        quote = calculate_quote(pricing_input)
        refund = calculate_refund(
            RefundInput(
                accommodation_after_discounts_cents=quote.accommodation_after_discounts_cents,
                extras_cents=quote.extras_cents,
                cleaning_fee_cents=quote.cleaning_fee_cents,
                service_fee_cents=quote.service_fee_cents,
                check_in_at=CHECK_IN,
                confirmed_at=CONFIRMED_LONG_AGO,
                cancelled_at=CHECK_IN - timedelta(hours=200),  # between 168h and 336h
                actor="guest",
            )
        )
        assert refund.tier == "tier_50"
        assert refund.service_fee_refund_cents == 0
        assert refund.cleaning_fee_refund_cents == 6_000
        assert refund.total_refund_cents == expected_refund_cents


class TestRefundBoundaries:
    """BR-CAN-01..BR-CAN-04 exact boundary tests."""

    def _make_input(
        self,
        *,
        cancelled_at: datetime,
        confirmed_at: datetime = CONFIRMED_LONG_AGO,
        actor: CancelActor = "guest",
        accom: int = 10_001,
        extras: int = 0,
        cleaning: int = 5_000,
        service: int = 1_200,
    ) -> RefundInput:
        return RefundInput(
            accommodation_after_discounts_cents=accom,
            extras_cents=extras,
            cleaning_fee_cents=cleaning,
            service_fee_cents=service,
            check_in_at=CHECK_IN,
            confirmed_at=confirmed_at,
            cancelled_at=cancelled_at,
            actor=actor,
        )

    def test_guest_exact_336h_boundary_is_100_percent(self) -> None:
        r = calculate_refund(self._make_input(cancelled_at=CHECK_IN - timedelta(hours=336)))
        assert r.tier == "tier_100"
        assert r.accommodation_and_extras_refund_cents == 10_001
        assert r.cleaning_fee_refund_cents == 5_000
        assert r.service_fee_refund_cents == 0
        assert r.total_refund_cents == 15_001

    def test_guest_one_second_under_336h_is_50_percent_half_up(self) -> None:
        r = calculate_refund(
            self._make_input(cancelled_at=CHECK_IN - timedelta(hours=336) + timedelta(seconds=1))
        )
        assert r.tier == "tier_50"
        # 50% of 10001 = 5000.5 -> 5001 half-up
        assert r.accommodation_and_extras_refund_cents == 5_001
        assert r.cleaning_fee_refund_cents == 5_000
        assert r.service_fee_refund_cents == 0
        assert r.total_refund_cents == 10_001

    def test_guest_exact_168h_boundary_is_50_percent(self) -> None:
        r = calculate_refund(self._make_input(cancelled_at=CHECK_IN - timedelta(hours=168)))
        assert r.tier == "tier_50"
        assert r.total_refund_cents == 10_001

    def test_guest_one_second_under_168h_is_0_percent_plus_cleaning(self) -> None:
        r = calculate_refund(
            self._make_input(cancelled_at=CHECK_IN - timedelta(hours=168) + timedelta(seconds=1))
        )
        assert r.tier == "tier_0"
        assert r.accommodation_and_extras_refund_cents == 0
        assert r.cleaning_fee_refund_cents == 5_000
        assert r.service_fee_refund_cents == 0
        assert r.total_refund_cents == 5_000

    def test_grace_period_exact_24h_and_168h_boundaries(self) -> None:
        confirmed = CHECK_IN - timedelta(hours=192)
        # Exactly 24h after confirmation, exactly 168h before check-in -> grace applies
        in_grace = calculate_refund(
            self._make_input(
                confirmed_at=confirmed,
                cancelled_at=confirmed + timedelta(hours=24),
            )
        )
        assert in_grace.tier == "grace"
        assert in_grace.service_fee_refund_cents == 1_200
        assert in_grace.total_refund_cents == 16_201

        # 1 second past 24h -> grace does not apply (falls back to tier_50 since < 168h -> tier_0)
        past_grace = calculate_refund(
            self._make_input(
                confirmed_at=confirmed,
                cancelled_at=confirmed + timedelta(hours=24, seconds=1),
            )
        )
        assert past_grace.tier == "tier_0"
        assert past_grace.service_fee_refund_cents == 0

        # Within 24h of confirmation, but < 168h before check-in -> grace does NOT apply
        too_close_to_checkin = calculate_refund(
            self._make_input(
                confirmed_at=CHECK_IN - timedelta(hours=160),
                cancelled_at=CHECK_IN - timedelta(hours=159),
            )
        )
        assert too_close_to_checkin.tier == "tier_0"
        assert too_close_to_checkin.service_fee_refund_cents == 0

        # Cancelled timestamp before confirmed timestamp -> grace does NOT apply
        before_confirmed = calculate_refund(
            self._make_input(
                confirmed_at=CHECK_IN - timedelta(hours=200),
                cancelled_at=CHECK_IN - timedelta(hours=201),
            )
        )
        assert before_confirmed.tier == "tier_50"

    @pytest.mark.parametrize("actor", ["host", "admin"])
    def test_host_and_admin_always_refund_everything(self, actor: CancelActor) -> None:
        r = calculate_refund(
            self._make_input(
                cancelled_at=CHECK_IN - timedelta(minutes=1),
                actor=actor,
            )
        )
        assert r.tier == "full_actor"
        assert r.accommodation_and_extras_refund_cents == 10_001
        assert r.cleaning_fee_refund_cents == 5_000
        assert r.service_fee_refund_cents == 1_200
        assert r.total_refund_cents == 16_201

    def test_cancel_at_or_after_checkin_rejected(self) -> None:
        with pytest.raises(ConflictDomainError):
            calculate_refund(self._make_input(cancelled_at=CHECK_IN))
        with pytest.raises(ConflictDomainError):
            calculate_refund(self._make_input(cancelled_at=CHECK_IN + timedelta(seconds=1)))
