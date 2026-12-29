"""Payment and card-token models for the built-in fake payment provider (BR-PAY-01..05)."""

from django.db import models

from apps.bookings.models import Booking
from config import clock


class PaymentKind(models.TextChoices):
    CHARGE = "CHARGE", "Charge"
    AUTH = "AUTH", "Authorisation"
    REFUND = "REFUND", "Refund"


class PaymentStatus(models.TextChoices):
    PENDING_3DS = "PENDING_3DS", "Pending 3-D Secure"
    AUTHORIZED = "AUTHORIZED", "Authorized"
    CAPTURED = "CAPTURED", "Captured"
    FAILED = "FAILED", "Failed"
    RELEASED = "RELEASED", "Released"
    REFUNDED = "REFUNDED", "Refunded"


class CardBehavior(models.TextChoices):
    SUCCEED = "succeed", "Succeed"
    DECLINED = "declined", "Declined"
    INSUFFICIENT_FUNDS = "insufficient_funds", "Insufficient funds"
    REQUIRES_3DS = "requires_3ds", "Requires 3-D Secure"
    SLOW_SUCCEED = "slow_succeed", "Slow succeed (8s)"


class PaymentToken(models.Model):
    """Short-lived opaque token returned by the payment iframe (never stores PAN, BR-PAY-01)."""

    token = models.CharField(max_length=64, unique=True)
    behavior = models.CharField(max_length=24, choices=CardBehavior.choices)
    card_last4 = models.CharField(max_length=4)
    created_at = models.DateTimeField(default=clock.now)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)

    def __str__(self) -> str:
        return f"PaymentToken({self.card_last4}, {self.behavior})"


class Payment(models.Model):
    """Payment or refund ledger entry with idempotency tracking (BR-PAY-04)."""

    booking = models.ForeignKey(
        Booking,
        on_delete=models.CASCADE,
        related_name="payments",
    )
    kind = models.CharField(max_length=16, choices=PaymentKind.choices)
    status = models.CharField(max_length=16, choices=PaymentStatus.choices)
    amount_cents = models.PositiveIntegerField()
    card_last4 = models.CharField(max_length=4, blank=True)
    idempotency_key = models.CharField(max_length=128, unique=True, null=True, blank=True)
    request_hash = models.CharField(max_length=64, blank=True)
    response_status = models.PositiveSmallIntegerField(default=200)
    response_json = models.JSONField(default=dict, blank=True)
    three_ds_attempts = models.PositiveSmallIntegerField(default=0)
    failure_code = models.CharField(max_length=64, blank=True)
    created_at = models.DateTimeField(default=clock.now)
    updated_at = models.DateTimeField(default=clock.now)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self) -> str:
        return f"Payment({self.pk}: booking={self.booking_id}, {self.kind}/{self.status})"
