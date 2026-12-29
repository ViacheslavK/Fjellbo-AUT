"""Booking and BookedNight models (BR-BKG-01..11, BR-PRC-07, BR-CAN-01..05)."""

from datetime import datetime, time
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import models

from apps.cabins.models import Cabin
from config import clock

OSLO_TZ = ZoneInfo("Europe/Oslo")


class BookingStatus(models.TextChoices):
    HOLD = "HOLD", "Hold"
    REQUESTED = "REQUESTED", "Requested"
    CONFIRMED = "CONFIRMED", "Confirmed"
    DECLINED = "DECLINED", "Declined"
    EXPIRED = "EXPIRED", "Expired"
    CANCELLED = "CANCELLED", "Cancelled"
    COMPLETED = "COMPLETED", "Completed"


# BR-BKG-10: HOLD, REQUESTED, CONFIRMED, and COMPLETED block nights; the rest do not.
BLOCKING_STATUSES: frozenset[str] = frozenset(
    {
        BookingStatus.HOLD,
        BookingStatus.REQUESTED,
        BookingStatus.CONFIRMED,
        BookingStatus.COMPLETED,
    }
)

ACTIVE_GUEST_LIMIT_STATUSES: frozenset[str] = frozenset(
    {
        BookingStatus.HOLD,
        BookingStatus.REQUESTED,
    }
)


class Booking(models.Model):
    """A cabin booking with locked integer-cent pricing snapshot."""

    cabin = models.ForeignKey(
        Cabin,
        on_delete=models.CASCADE,
        related_name="bookings",
    )
    guest = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="bookings",
    )
    status = models.CharField(
        max_length=16,
        choices=BookingStatus.choices,
        default=BookingStatus.HOLD,
    )

    check_in = models.DateField()
    check_out = models.DateField()

    # BR-BKG-03 & BR-BKG-04
    adults = models.PositiveSmallIntegerField(default=1)
    children = models.PositiveSmallIntegerField(default=0)
    infants = models.PositiveSmallIntegerField(default=0)
    pets = models.PositiveSmallIntegerField(default=0)

    # BR-PRC-04
    extras_sauna = models.BooleanField(default=False)
    extras_firewood = models.PositiveSmallIntegerField(default=0)
    extras_breakfast = models.BooleanField(default=False)
    promo_code = models.CharField(max_length=32, blank=True)

    # BR-PRC-07: Locked pricing snapshot (integer euro cents, no floats).
    locked_base_price_cents = models.PositiveIntegerField()
    locked_cleaning_fee_cents = models.PositiveIntegerField(default=0)
    nights_sum_cents = models.PositiveIntegerField()
    length_discount_cents = models.PositiveIntegerField(default=0)
    promo_discount_cents = models.PositiveIntegerField(default=0)
    extras_cents = models.PositiveIntegerField(default=0)
    service_fee_cents = models.PositiveIntegerField(default=0)
    total_cents = models.PositiveIntegerField()

    # Lifecycle timestamps (all UTC, driven by config.clock.now()).
    created_at = models.DateTimeField(default=clock.now)
    updated_at = models.DateTimeField(default=clock.now)
    hold_expires_at = models.DateTimeField(null=True, blank=True)
    requested_at = models.DateTimeField(null=True, blank=True)
    request_expires_at = models.DateTimeField(null=True, blank=True)
    confirmed_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    cancelled_by = models.CharField(max_length=16, blank=True)
    refund_cents = models.PositiveIntegerField(default=0)

    # BR-BKG-09: Guest details entered during checkout persist across reloads within the hold.
    guest_name = models.CharField(max_length=120, blank=True)
    guest_email = models.EmailField(blank=True)
    guest_phone = models.CharField(max_length=40, blank=True)
    special_requests = models.TextField(blank=True)

    class Meta:
        indexes = [
            models.Index(fields=["cabin", "status"]),
            models.Index(fields=["guest", "status"]),
            models.Index(fields=["status", "hold_expires_at"]),
            models.Index(fields=["status", "request_expires_at"]),
        ]

    @property
    def num_nights(self) -> int:
        return (self.check_out - self.check_in).days

    @property
    def counted_guests(self) -> int:
        return self.adults + self.children

    @property
    def accommodation_after_discounts_cents(self) -> int:
        return self.nights_sum_cents - self.length_discount_cents - self.promo_discount_cents

    @property
    def check_in_at(self) -> datetime:
        """BR-BKG-11: Check-in is 15:00 Europe/Oslo."""
        return datetime.combine(self.check_in, time(15, 0), tzinfo=OSLO_TZ)

    @property
    def check_out_at(self) -> datetime:
        """BR-BKG-11: Checkout is 11:00 Europe/Oslo."""
        return datetime.combine(self.check_out, time(11, 0), tzinfo=OSLO_TZ)

    def __str__(self) -> str:
        return f"Booking({self.pk}: cabin={self.cabin_id}, {self.status})"


class BookedNight(models.Model):
    """DB-enforced double-booking guard: one row per (cabin, night) while blocking (BR-BKG-07)."""

    cabin = models.ForeignKey(
        Cabin,
        on_delete=models.CASCADE,
        related_name="booked_nights",
    )
    booking = models.ForeignKey(
        Booking,
        on_delete=models.CASCADE,
        related_name="booked_nights",
    )
    date = models.DateField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["cabin", "date"],
                name="uniq_booked_night_cabin_date",
            ),
        ]
        indexes = [
            models.Index(fields=["cabin", "date"]),
            models.Index(fields=["booking"]),
        ]

    def __str__(self) -> str:
        return f"BookedNight(cabin={self.cabin_id}, date={self.date}, booking={self.booking_id})"
