"""Booking quote, holds, checkout, payments, cancellation, and receipt API (F1, F5)."""

from __future__ import annotations

from datetime import date, datetime
from html import escape
from typing import Any

from django.contrib.auth.models import User
from django.http import HttpRequest, HttpResponse
from ninja import Router, Schema
from ninja.errors import HttpError

from apps.bookings.models import Booking, BookingStatus
from apps.bookings.services.errors import ConflictDomainError, ValidationDomainError
from apps.bookings.services.holds import HoldRequest, create_hold, update_hold_options
from apps.bookings.services.pricing import PricingInput, calculate_quote
from apps.bookings.services.refunds import RefundInput, calculate_refund
from apps.bookings.services.state_machine import (
    evaluate_lazy_transitions,
    has_prior_confirmed_or_completed_booking,
    transition_booking,
)
from apps.cabins.models import Cabin, CabinStatus
from apps.payments.models import Payment, PaymentKind, PaymentStatus
from apps.payments.services.provider import process_payment, verify_three_ds
from config import clock

router = Router(tags=["bookings"])


class QuoteIn(Schema):
    cabin_id: int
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


class QuoteOut(Schema):
    num_nights: int
    nights_sum_cents: int
    length_discount_cents: int
    applied_promo_code: str | None
    promo_discount_cents: int
    extras_cents: int
    cleaning_fee_cents: int
    service_fee_cents: int
    total_cents: int
    server_now: datetime


class CreateHoldIn(Schema):
    cabin_id: int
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
    guest_name: str = ""
    guest_email: str = ""
    guest_phone: str = ""
    special_requests: str = ""


class UpdateHoldIn(Schema):
    extras_sauna: bool | None = None
    extras_firewood: int | None = None
    extras_breakfast: bool | None = None
    promo_code: str | None = None
    clear_promo: bool = False
    guest_name: str | None = None
    guest_email: str | None = None
    guest_phone: str | None = None
    special_requests: str | None = None


class PaymentRecordOut(Schema):
    id: int
    kind: str
    status: str
    amount_cents: int
    card_last4: str
    failure_code: str
    created_at: datetime


class BookingOut(Schema):
    id: int
    cabin_id: int
    cabin_title: str
    cabin_region: str
    cabin_instant_book: bool
    status: str
    check_in: date
    check_out: date
    num_nights: int
    adults: int
    children: int
    infants: int
    pets: int
    extras_sauna: bool
    extras_firewood: int
    extras_breakfast: bool
    promo_code: str
    locked_base_price_cents: int
    locked_cleaning_fee_cents: int
    nights_sum_cents: int
    length_discount_cents: int
    promo_discount_cents: int
    extras_cents: int
    service_fee_cents: int
    total_cents: int
    guest_name: str
    guest_email: str
    guest_phone: str
    special_requests: str
    hold_expires_at: datetime | None
    confirmed_at: datetime | None
    cancelled_at: datetime | None
    refund_cents: int
    payments: list[PaymentRecordOut]
    server_now: datetime


class PayBookingIn(Schema):
    payment_token: str


class Verify3DSIn(Schema):
    payment_id: int
    code: str


class CancelPreviewOut(Schema):
    booking_id: int
    tier: str
    accommodation_and_extras_refund_cents: int
    cleaning_fee_refund_cents: int
    service_fee_refund_cents: int
    total_refund_cents: int
    server_now: datetime


class CancelBookingIn(Schema):
    confirmation_text: str
    expected_refund_cents: int


def _require_user(request: HttpRequest) -> User:
    if not request.user.is_authenticated or not isinstance(request.user, User):
        raise HttpError(401, "Authentication required.")
    return request.user


def _get_guest_booking_or_404(booking_id: int, guest_id: int) -> Booking:
    """BR-SEC-01: Other users' bookings return 404, not 403."""
    evaluate_lazy_transitions(booking_id=booking_id)
    booking = (
        Booking.objects.select_related("cabin")
        .prefetch_related("payments")
        .filter(pk=booking_id, guest_id=guest_id)
        .first()
    )
    if booking is None:
        raise HttpError(404, "Booking not found.")
    return booking


def _serialize_booking(booking: Booking) -> BookingOut:
    return BookingOut(
        id=booking.pk,
        cabin_id=booking.cabin_id,
        cabin_title=booking.cabin.title,
        cabin_region=booking.cabin.region,
        cabin_instant_book=booking.cabin.instant_book,
        status=booking.status,
        check_in=booking.check_in,
        check_out=booking.check_out,
        num_nights=booking.num_nights,
        adults=booking.adults,
        children=booking.children,
        infants=booking.infants,
        pets=booking.pets,
        extras_sauna=booking.extras_sauna,
        extras_firewood=booking.extras_firewood,
        extras_breakfast=booking.extras_breakfast,
        promo_code=booking.promo_code,
        locked_base_price_cents=booking.locked_base_price_cents,
        locked_cleaning_fee_cents=booking.locked_cleaning_fee_cents,
        nights_sum_cents=booking.nights_sum_cents,
        length_discount_cents=booking.length_discount_cents,
        promo_discount_cents=booking.promo_discount_cents,
        extras_cents=booking.extras_cents,
        service_fee_cents=booking.service_fee_cents,
        total_cents=booking.total_cents,
        guest_name=booking.guest_name,
        guest_email=booking.guest_email,
        guest_phone=booking.guest_phone,
        special_requests=booking.special_requests,
        hold_expires_at=booking.hold_expires_at,
        confirmed_at=booking.confirmed_at,
        cancelled_at=booking.cancelled_at,
        refund_cents=booking.refund_cents,
        payments=[
            PaymentRecordOut(
                id=p.pk,
                kind=p.kind,
                status=p.status,
                amount_cents=p.amount_cents,
                card_last4=p.card_last4,
                failure_code=p.failure_code,
                created_at=p.created_at,
            )
            for p in booking.payments.all()
        ],
        server_now=clock.now(),
    )


@router.post("/quote", response=QuoteOut)
def quote_booking(request: HttpRequest, payload: QuoteIn) -> QuoteOut:
    """Return a live price breakdown without creating a hold."""
    cabin = Cabin.objects.filter(pk=payload.cabin_id, status=CabinStatus.PUBLISHED).first()
    if cabin is None:
        raise HttpError(404, "Cabin not found.")

    num_nights = (payload.check_out - payload.check_in).days
    is_first = True
    if request.user.is_authenticated and request.user.pk is not None:
        is_first = not has_prior_confirmed_or_completed_booking(request.user.pk)

    quote = calculate_quote(
        PricingInput(
            base_price_cents=cabin.base_price_cents,
            cleaning_fee_cents=cabin.cleaning_fee_cents,
            check_in=payload.check_in,
            num_nights=num_nights,
            counted_guests=payload.adults + payload.children,
            sauna=payload.extras_sauna,
            firewood_bundles=payload.extras_firewood,
            breakfast=payload.extras_breakfast,
            pets=payload.pets,
            promo_code=payload.promo_code,
            is_first_booking=is_first,
        )
    )
    return QuoteOut(
        num_nights=num_nights,
        nights_sum_cents=quote.nights_sum_cents,
        length_discount_cents=quote.length_discount_cents,
        applied_promo_code=quote.applied_promo_code,
        promo_discount_cents=quote.promo_discount_cents,
        extras_cents=quote.extras_cents,
        cleaning_fee_cents=quote.cleaning_fee_cents,
        service_fee_cents=quote.service_fee_cents,
        total_cents=quote.total_cents,
        server_now=clock.now(),
    )


@router.get("", response=list[BookingOut])
def list_my_bookings(request: HttpRequest) -> list[BookingOut]:
    user = _require_user(request)
    evaluate_lazy_transitions(guest_id=user.pk)
    bookings = (
        Booking.objects.filter(guest_id=user.pk)
        .select_related("cabin")
        .prefetch_related("payments")
        .order_by("-created_at", "-id")
    )
    return [_serialize_booking(b) for b in bookings]


@router.post("/holds", response={201: BookingOut})
def create_booking_hold(request: HttpRequest, payload: CreateHoldIn) -> tuple[int, BookingOut]:
    user = _require_user(request)
    cabin = Cabin.objects.filter(pk=payload.cabin_id, status=CabinStatus.PUBLISHED).first()
    if cabin is None:
        raise HttpError(404, "Cabin not found.")

    booking = create_hold(
        HoldRequest(
            cabin=cabin,
            guest=user,
            check_in=payload.check_in,
            check_out=payload.check_out,
            adults=payload.adults,
            children=payload.children,
            infants=payload.infants,
            pets=payload.pets,
            extras_sauna=payload.extras_sauna,
            extras_firewood=payload.extras_firewood,
            extras_breakfast=payload.extras_breakfast,
            promo_code=payload.promo_code,
        )
    )
    booking.guest_name = payload.guest_name.strip()
    booking.guest_email = payload.guest_email.strip() or user.email
    booking.guest_phone = payload.guest_phone.strip()
    booking.special_requests = payload.special_requests.strip()
    booking.save(update_fields=["guest_name", "guest_email", "guest_phone", "special_requests"])
    booking = _get_guest_booking_or_404(booking.pk, user.pk)
    return 201, _serialize_booking(booking)


@router.get("/{booking_id}", response=BookingOut)
def get_booking(request: HttpRequest, booking_id: int) -> BookingOut:
    user = _require_user(request)
    booking = _get_guest_booking_or_404(booking_id, user.pk)
    return _serialize_booking(booking)


@router.patch("/{booking_id}/hold", response=BookingOut)
def patch_booking_hold(
    request: HttpRequest,
    booking_id: int,
    payload: UpdateHoldIn,
) -> BookingOut:
    """BR-PRC-07 & BR-BKG-09: Update extras, promo, and guest details during an active HOLD."""
    user = _require_user(request)
    booking = _get_guest_booking_or_404(booking_id, user.pk)

    if (
        any(
            val is not None
            for val in (
                payload.extras_sauna,
                payload.extras_firewood,
                payload.extras_breakfast,
                payload.promo_code,
            )
        )
        or payload.clear_promo
    ):
        booking = update_hold_options(
            booking.pk,
            extras_sauna=payload.extras_sauna,
            extras_firewood=payload.extras_firewood,
            extras_breakfast=payload.extras_breakfast,
            promo_code=payload.promo_code,
            clear_promo=payload.clear_promo,
        )

    update_fields: list[str] = []
    if payload.guest_name is not None:
        booking.guest_name = payload.guest_name.strip()
        update_fields.append("guest_name")
    if payload.guest_email is not None:
        booking.guest_email = payload.guest_email.strip()
        update_fields.append("guest_email")
    if payload.guest_phone is not None:
        booking.guest_phone = payload.guest_phone.strip()
        update_fields.append("guest_phone")
    if payload.special_requests is not None:
        booking.special_requests = payload.special_requests.strip()
        update_fields.append("special_requests")
    if update_fields:
        booking.updated_at = clock.now()
        update_fields.append("updated_at")
        booking.save(update_fields=update_fields)

    return _serialize_booking(_get_guest_booking_or_404(booking.pk, user.pk))


@router.post(
    "/{booking_id}/pay", response={200: dict[str, Any], 402: dict[str, Any], 409: dict[str, Any]}
)
def pay_booking(
    request: HttpRequest,
    booking_id: int,
    payload: PayBookingIn,
) -> tuple[int, dict[str, Any]]:
    user = _require_user(request)
    idempotency_key = request.headers.get("Idempotency-Key", "")
    status_code, body = process_payment(
        booking_id=booking_id,
        guest_id=user.pk,
        payment_token=payload.payment_token,
        idempotency_key=idempotency_key,
    )
    return status_code, body


@router.post(
    "/{booking_id}/3ds",
    response={200: dict[str, Any], 400: dict[str, Any], 402: dict[str, Any], 409: dict[str, Any]},
)
def verify_booking_3ds(
    request: HttpRequest,
    booking_id: int,
    payload: Verify3DSIn,
) -> tuple[int, dict[str, Any]]:
    user = _require_user(request)
    status_code, body = verify_three_ds(
        booking_id=booking_id,
        guest_id=user.pk,
        payment_id=payload.payment_id,
        code=payload.code,
    )
    return status_code, body


@router.get("/{booking_id}/cancel-preview", response=CancelPreviewOut)
def cancel_preview(request: HttpRequest, booking_id: int) -> CancelPreviewOut:
    """BR-CAN-05: Return exact refund preview before guest confirms cancellation."""
    user = _require_user(request)
    booking = _get_guest_booking_or_404(booking_id, user.pk)
    if booking.status != BookingStatus.CONFIRMED or booking.confirmed_at is None:
        raise ConflictDomainError("Only confirmed bookings have a cancellation refund preview.")

    now_dt = clock.now()
    refund = calculate_refund(
        RefundInput(
            accommodation_after_discounts_cents=booking.accommodation_after_discounts_cents,
            extras_cents=booking.extras_cents,
            cleaning_fee_cents=booking.locked_cleaning_fee_cents,
            service_fee_cents=booking.service_fee_cents,
            check_in_at=booking.check_in_at,
            confirmed_at=booking.confirmed_at,
            cancelled_at=now_dt,
            actor="guest",
        )
    )
    return CancelPreviewOut(
        booking_id=booking.pk,
        tier=refund.tier,
        accommodation_and_extras_refund_cents=refund.accommodation_and_extras_refund_cents,
        cleaning_fee_refund_cents=refund.cleaning_fee_refund_cents,
        service_fee_refund_cents=refund.service_fee_refund_cents,
        total_refund_cents=refund.total_refund_cents,
        server_now=now_dt,
    )


@router.post("/{booking_id}/cancel", response=BookingOut)
def cancel_booking(
    request: HttpRequest,
    booking_id: int,
    payload: CancelBookingIn,
) -> BookingOut:
    """F5 / BR-CAN-05: Guest cancels by typing CANCEL; refuses if refund tier changed."""
    user = _require_user(request)
    booking = _get_guest_booking_or_404(booking_id, user.pk)

    if payload.confirmation_text.strip() != "CANCEL":
        raise ValidationDomainError(
            "You must type CANCEL to confirm cancellation.",
            code="confirmation_required",
        )

    if booking.status == BookingStatus.CONFIRMED and booking.confirmed_at is not None:
        now_dt = clock.now()
        current_refund = calculate_refund(
            RefundInput(
                accommodation_after_discounts_cents=booking.accommodation_after_discounts_cents,
                extras_cents=booking.extras_cents,
                cleaning_fee_cents=booking.locked_cleaning_fee_cents,
                service_fee_cents=booking.service_fee_cents,
                check_in_at=booking.check_in_at,
                confirmed_at=booking.confirmed_at,
                cancelled_at=now_dt,
                actor="guest",
            )
        )
        if current_refund.total_refund_cents != payload.expected_refund_cents:
            raise ConflictDomainError(
                f"Refund amount changed to EUR {current_refund.total_refund_cents / 100:.2f}. "
                "Please review the updated refund and confirm again.",
                code="refund_tier_changed",
            )

    cancelled = transition_booking(
        booking.pk, BookingStatus.CANCELLED, actor="guest", reason="guest_cancel"
    )

    # Record refund in payment history (F5).
    if cancelled.refund_cents > 0:
        Payment.objects.create(
            booking=cancelled,
            kind=PaymentKind.REFUND,
            status=PaymentStatus.REFUNDED,
            amount_cents=cancelled.refund_cents,
            created_at=clock.now(),
            updated_at=clock.now(),
        )

    return _serialize_booking(_get_guest_booking_or_404(cancelled.pk, user.pk))


@router.get("/{booking_id}/receipt")
def booking_receipt(request: HttpRequest, booking_id: int) -> HttpResponse:
    """Printable HTML receipt opened in a new tab (Section 6 UI variety checklist)."""
    user = _require_user(request)
    booking = _get_guest_booking_or_404(booking_id, user.pk)
    def _eur(cents: int) -> str:
        return f"EUR {cents / 100:.2f}"

    promo_label = escape(booking.promo_code or "None")
    html = (
        "<!doctype html><html lang='en'><head><meta charset='utf-8'/>"
        f"<title>Fjellbo Receipt #{booking.pk}</title>"
        "<style>body{font-family:system-ui,sans-serif;max-width:640px;"
        "margin:2rem auto;padding:1rem;color:#1c1917;}"
        "table{width:100%;border-collapse:collapse;margin-top:1rem;}"
        "td,th{text-align:left;padding:8px;border-bottom:1px solid #d6d3d1;}"
        ".right{text-align:right;}</style></head><body>"
        f"<h1>Fjellbo Booking Receipt #{booking.pk}</h1>"
        f"<p><strong>Cabin:</strong> {escape(booking.cabin.title)}"
        f" ({escape(booking.cabin.region)})</p>"
        f"<p><strong>Status:</strong> {escape(booking.status)}</p>"
        f"<p><strong>Dates:</strong> {booking.check_in} to {booking.check_out}"
        f" ({booking.num_nights} nights)</p>"
        f"<p><strong>Guest:</strong> {escape(booking.guest_name or user.username)}</p>"
        "<table><tbody>"
        f"<tr><td>Accommodation</td><td class='right'>{_eur(booking.nights_sum_cents)}</td></tr>"
        f"<tr><td>Length discount</td>"
        f"<td class='right'>-{_eur(booking.length_discount_cents)}</td></tr>"
        f"<tr><td>Promo ({promo_label})</td>"
        f"<td class='right'>-{_eur(booking.promo_discount_cents)}</td></tr>"
        f"<tr><td>Extras</td><td class='right'>{_eur(booking.extras_cents)}</td></tr>"
        f"<tr><td>Cleaning fee</td>"
        f"<td class='right'>{_eur(booking.locked_cleaning_fee_cents)}</td></tr>"
        f"<tr><td>Service fee</td><td class='right'>{_eur(booking.service_fee_cents)}</td></tr>"
        f"<tr><th>Total</th><th class='right'>{_eur(booking.total_cents)}</th></tr>"
        "</tbody></table>"
        "<p style='margin-top:1.5rem'>"
        "<button type='button' id='print-btn'>Print receipt</button></p>"
        "<script>document.getElementById('print-btn')"
        ".addEventListener('click',()=>window.print());</script>"
        "</body></html>"
    )
    return HttpResponse(html, content_type="text/html; charset=utf-8")
