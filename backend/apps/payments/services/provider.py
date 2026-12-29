"""Built-in fake payment provider: tokenization, 3-D Secure, idempotency (BR-PAY-01..05)."""

from __future__ import annotations

import hashlib
import logging
import secrets
import time
from datetime import timedelta
from typing import Any

from django.conf import settings
from django.db import transaction

from apps.bookings.models import Booking, BookingStatus
from apps.bookings.services.errors import (
    ConflictDomainError,
    DomainError,
    ValidationDomainError,
)
from apps.bookings.services.state_machine import evaluate_lazy_transitions, transition_booking
from apps.payments.models import CardBehavior, Payment, PaymentKind, PaymentStatus, PaymentToken
from apps.testkit.models import CapturedEmail
from config import clock

logger = logging.getLogger("fjellbo.payments")

TOKEN_TTL = timedelta(minutes=15)
THREE_DS_CODE = "123456"  # BR-PAY-02
THREE_DS_MAX_ATTEMPTS = 3  # BR-PAY-02

# BR-PAY-02: Only these 5 fictional test cards are accepted.
TEST_CARD_BEHAVIORS: dict[str, CardBehavior] = {
    "4000000000000001": CardBehavior.SUCCEED,
    "4000000000000002": CardBehavior.DECLINED,
    "4000000000000003": CardBehavior.INSUFFICIENT_FUNDS,
    "4000000000000004": CardBehavior.REQUIRES_3DS,
    "4000000000000005": CardBehavior.SLOW_SUCCEED,
}


def tokenize_test_card(*, card_number: str, expiry: str, cvc: str) -> PaymentToken:
    """BR-PAY-01 & BR-PAY-02: Validate fictional test card and return opaque token.

    Card numbers are NEVER stored in the database or logged.
    """
    digits = "".join(ch for ch in card_number if ch.isdigit())
    behavior = TEST_CARD_BEHAVIORS.get(digits)
    if behavior is None:
        raise ValidationDomainError(
            "Only the fictional Fjellbo test cards (4000 0000 0000 0001..0005) are accepted.",
            code="unsupported_test_card",
        )
    if not expiry.strip() or len(cvc.strip()) < 3:
        raise ValidationDomainError(
            "Please enter card expiry and 3-digit CVC.", code="invalid_card"
        )

    now_dt = clock.now()
    return PaymentToken.objects.create(
        token=f"tok_{secrets.token_urlsafe(24)}",
        behavior=behavior,
        card_last4=digits[-4:],
        created_at=now_dt,
        expires_at=now_dt + TOKEN_TTL,
    )


def _hash_payment_request(booking_id: int, payment_token: str) -> str:
    raw = f"{booking_id}:{payment_token}".encode()
    return hashlib.sha256(raw).hexdigest()


def _complete_booking_payment(booking: Booking, payment: Payment) -> tuple[Booking, Payment]:
    """Finalize HOLD -> CONFIRMED (instant) or REQUESTED (request-only)."""
    now_dt = clock.now()
    if booking.cabin.instant_book:
        updated = transition_booking(booking.pk, BookingStatus.CONFIRMED, reason="payment_captured")
        payment.kind = PaymentKind.CHARGE
        payment.status = PaymentStatus.CAPTURED
        subject = f"Booking #{updated.pk} confirmed — {updated.cabin.title}"
        body = (
            f"Your stay at {updated.cabin.title} ({updated.check_in} to {updated.check_out}) "
            f"is confirmed. Total charged: EUR {updated.total_cents / 100:.2f}."
        )
    else:
        updated = transition_booking(
            booking.pk, BookingStatus.REQUESTED, reason="payment_authorized"
        )
        payment.kind = PaymentKind.AUTH
        payment.status = PaymentStatus.AUTHORIZED
        subject = f"Booking request #{updated.pk} sent — {updated.cabin.title}"
        body = (
            f"Your request for {updated.cabin.title} ({updated.check_in} to {updated.check_out}) "
            f"has been sent to the host. Payment is authorised."
        )

    payment.updated_at = now_dt
    payment.save(update_fields=["kind", "status", "updated_at"])

    to_email = updated.guest_email or updated.guest.email
    if to_email:
        CapturedEmail.objects.create(
            to_email=to_email,
            subject=subject,
            body_text=body,
            action_url=f"/bookings/{updated.pk}",
            created_at=now_dt,
        )
    return updated, payment


def process_payment(
    *,
    booking_id: int,
    guest_id: int,
    payment_token: str,
    idempotency_key: str,
) -> tuple[int, dict[str, Any]]:
    """Process a payment against a HOLD booking (BR-PAY-01..05).

    Returns `(http_status, response_payload)` so idempotent replays match the original result.
    """
    cleaned_key = idempotency_key.strip()
    if not cleaned_key:
        raise ValidationDomainError(
            "Idempotency-Key header is required for payment requests.",
            code="missing_idempotency_key",
        )

    booking = Booking.objects.select_related("cabin", "guest").filter(pk=booking_id).first()
    # BR-SEC-01: Other users' bookings return 404, not 403.
    if booking is None or booking.guest_id != guest_id:
        raise DomainError("Booking not found.", code="not_found", http_status=404)

    req_hash = _hash_payment_request(booking_id, payment_token.strip())

    # BR-PAY-04: Idempotency check.
    existing = Payment.objects.filter(idempotency_key=cleaned_key).first()
    if existing is not None:
        if existing.request_hash != req_hash:
            raise ValidationDomainError(
                "Idempotency-Key was already used with a different payment request.",
                code="idempotency_mismatch",
            )
        return existing.response_status, dict(existing.response_json)

    # Evaluate lazy expiry BEFORE processing.
    evaluate_lazy_transitions(booking_id=booking.pk)
    booking.refresh_from_db()
    if booking.status != BookingStatus.HOLD:
        raise ConflictDomainError(
            "Your hold has expired or is no longer active. Please start a new booking.",
            code="hold_expired",
        )

    now_dt = clock.now()
    token_obj = PaymentToken.objects.filter(token=payment_token.strip()).first()
    if token_obj is None or token_obj.used_at is not None or now_dt >= token_obj.expires_at:
        raise ValidationDomainError(
            "Payment token is invalid or expired. Please re-enter your card.",
            code="invalid_payment_token",
        )

    # BR-PAY-02: Card ...0005 responds after 8 seconds, then succeeds (unless hold expired).
    if token_obj.behavior == CardBehavior.SLOW_SUCCEED:
        delay = float(getattr(settings, "SLOW_PAYMENT_DELAY_SECONDS", 8.0))
        if delay > 0:
            time.sleep(delay)

    # BR-PAY-05: If the hold expired while payment was processing, nothing is charged.
    evaluate_lazy_transitions(booking_id=booking.pk)
    booking.refresh_from_db()
    if booking.status != BookingStatus.HOLD:
        payload_exp: dict[str, Any] = {
            "code": "hold_expired_during_payment",
            "message": "Your hold expired while the payment was processing. Nothing was charged.",
            "booking_status": booking.status,
        }
        Payment.objects.create(
            booking=booking,
            kind=PaymentKind.CHARGE,
            status=PaymentStatus.FAILED,
            amount_cents=booking.total_cents,
            card_last4=token_obj.card_last4,
            idempotency_key=cleaned_key,
            request_hash=req_hash,
            response_status=409,
            response_json=payload_exp,
            failure_code="hold_expired_during_payment",
            created_at=clock.now(),
            updated_at=clock.now(),
        )
        return 409, payload_exp

    token_obj.used_at = clock.now()
    token_obj.save(update_fields=["used_at"])

    # BR-PAY-02 & BR-PAY-03: Declined / insufficient funds keep the hold for another attempt.
    if token_obj.behavior in (CardBehavior.DECLINED, CardBehavior.INSUFFICIENT_FUNDS):
        fail_code = (
            "card_declined" if token_obj.behavior == CardBehavior.DECLINED else "insufficient_funds"
        )
        fail_msg = (
            "Card was declined. Your hold is still active — please try another card."
            if token_obj.behavior == CardBehavior.DECLINED
            else "Insufficient funds. Your hold is still active — please try another card."
        )
        payload_fail: dict[str, Any] = {
            "code": fail_code,
            "message": fail_msg,
            "booking_status": booking.status,
        }
        Payment.objects.create(
            booking=booking,
            kind=PaymentKind.CHARGE,
            status=PaymentStatus.FAILED,
            amount_cents=booking.total_cents,
            card_last4=token_obj.card_last4,
            idempotency_key=cleaned_key,
            request_hash=req_hash,
            response_status=402,
            response_json=payload_fail,
            failure_code=fail_code,
            created_at=clock.now(),
            updated_at=clock.now(),
        )
        return 402, payload_fail

    # BR-PAY-02: Card ...0004 requires 3-D Secure challenge (code 123456, 3 attempts).
    if token_obj.behavior == CardBehavior.REQUIRES_3DS:
        payment_3ds = Payment.objects.create(
            booking=booking,
            kind=PaymentKind.CHARGE if booking.cabin.instant_book else PaymentKind.AUTH,
            status=PaymentStatus.PENDING_3DS,
            amount_cents=booking.total_cents,
            card_last4=token_obj.card_last4,
            idempotency_key=cleaned_key,
            request_hash=req_hash,
            response_status=200,
            created_at=clock.now(),
            updated_at=clock.now(),
        )
        payload_3ds: dict[str, Any] = {
            "payment_id": payment_3ds.pk,
            "payment_status": PaymentStatus.PENDING_3DS,
            "booking_status": booking.status,
            "requires_3ds": True,
            "attempts_remaining": THREE_DS_MAX_ATTEMPTS,
            "amount_cents": payment_3ds.amount_cents,
            "card_last4": payment_3ds.card_last4,
        }
        payment_3ds.response_json = payload_3ds
        payment_3ds.save(update_fields=["response_json"])
        return 200, payload_3ds

    # Card ...0001 or ...0005 -> Succeed!
    with transaction.atomic():
        payment = Payment.objects.create(
            booking=booking,
            kind=PaymentKind.CHARGE if booking.cabin.instant_book else PaymentKind.AUTH,
            status=PaymentStatus.CAPTURED
            if booking.cabin.instant_book
            else PaymentStatus.AUTHORIZED,
            amount_cents=booking.total_cents,
            card_last4=token_obj.card_last4,
            idempotency_key=cleaned_key,
            request_hash=req_hash,
            response_status=200,
            created_at=clock.now(),
            updated_at=clock.now(),
        )
        updated_booking, payment = _complete_booking_payment(booking, payment)
        payload_ok: dict[str, Any] = {
            "payment_id": payment.pk,
            "payment_status": payment.status,
            "booking_status": updated_booking.status,
            "requires_3ds": False,
            "attempts_remaining": 0,
            "amount_cents": payment.amount_cents,
            "card_last4": payment.card_last4,
        }
        payment.response_json = payload_ok
        payment.save(update_fields=["response_json"])
        return 200, payload_ok


def verify_three_ds(
    *,
    booking_id: int,
    guest_id: int,
    payment_id: int,
    code: str,
) -> tuple[int, dict[str, Any]]:
    """BR-PAY-02 & BR-PAY-05: Verify 3-D Secure code (`123456`, max 3 attempts)."""
    booking = Booking.objects.select_related("cabin", "guest").filter(pk=booking_id).first()
    if booking is None or booking.guest_id != guest_id:
        raise DomainError("Booking not found.", code="not_found", http_status=404)

    evaluate_lazy_transitions(booking_id=booking.pk)
    booking.refresh_from_db()

    payment = Payment.objects.filter(pk=payment_id, booking_id=booking.pk).first()
    if payment is None or payment.status != PaymentStatus.PENDING_3DS:
        raise ConflictDomainError("No pending 3-D Secure challenge found.", code="no_pending_3ds")

    if booking.status != BookingStatus.HOLD:
        payment.status = PaymentStatus.FAILED
        payment.failure_code = "hold_expired_during_payment"
        payment.updated_at = clock.now()
        payment.save(update_fields=["status", "failure_code", "updated_at"])
        return 409, {
            "code": "hold_expired_during_payment",
            "message": "Your hold expired before 3-D Secure completed. Nothing was charged.",
            "booking_status": booking.status,
        }

    if code.strip() == THREE_DS_CODE:
        with transaction.atomic():
            updated_booking, payment = _complete_booking_payment(booking, payment)
            payload_ok: dict[str, Any] = {
                "payment_id": payment.pk,
                "payment_status": payment.status,
                "booking_status": updated_booking.status,
                "requires_3ds": False,
                "attempts_remaining": 0,
                "amount_cents": payment.amount_cents,
                "card_last4": payment.card_last4,
            }
            payment.response_json = payload_ok
            payment.save(update_fields=["response_json"])
            return 200, payload_ok

    payment.three_ds_attempts += 1
    remaining = max(0, THREE_DS_MAX_ATTEMPTS - payment.three_ds_attempts)
    payment.updated_at = clock.now()
    if remaining == 0:
        payment.status = PaymentStatus.FAILED
        payment.failure_code = "three_ds_declined"
        payment.save(update_fields=["three_ds_attempts", "status", "failure_code", "updated_at"])
        return 402, {
            "code": "three_ds_declined",
            "message": (
                "3-D Secure verification failed after 3 attempts. "
                "Card declined; your hold is still active."
            ),
            "attempts_remaining": 0,
            "booking_status": booking.status,
        }

    payment.save(update_fields=["three_ds_attempts", "updated_at"])
    return 400, {
        "code": "invalid_3ds_code",
        "message": f"Invalid 3-D Secure code. {remaining} attempt(s) remaining.",
        "attempts_remaining": remaining,
        "booking_status": booking.status,
    }
