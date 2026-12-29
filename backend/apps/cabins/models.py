"""Cabin listing and host-blocked calendar models (BR-HST-01..06, BR-BKG-01..04, BR-PRC-01/05)."""

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from config import clock


class CabinStatus(models.TextChoices):
    DRAFT = "DRAFT", "Draft"
    IN_REVIEW = "IN_REVIEW", "In review"
    PUBLISHED = "PUBLISHED", "Published"
    REJECTED = "REJECTED", "Rejected"
    PAUSED = "PAUSED", "Paused"


class CabinType(models.TextChoices):
    MOUNTAIN = "mountain", "Mountain cabin"
    FJORD = "fjord", "Fjord cabin"
    FOREST = "forest", "Forest cabin"
    COASTAL = "coastal", "Coastal cabin"


class Cabin(models.Model):
    """Scandinavian cabin listing managed by a host."""

    host = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="cabins",
    )
    status = models.CharField(
        max_length=16,
        choices=CabinStatus.choices,
        default=CabinStatus.DRAFT,
    )
    # BR-HST-02: Title 10-80 chars, description 50-2000 chars (sanitised HTML).
    title = models.CharField(max_length=80)
    description_html = models.TextField(blank=True)
    region = models.CharField(max_length=64, blank=True)
    municipality = models.CharField(max_length=64, blank=True)
    cabin_type = models.CharField(
        max_length=16,
        choices=CabinType.choices,
        default=CabinType.MOUNTAIN,
    )
    amenities = models.JSONField(default=list, blank=True)

    # BR-BKG-03: Cabin capacity 1-12; BR-BKG-01: host min_nights 2-7.
    max_guests = models.PositiveSmallIntegerField(
        default=4,
        validators=[MinValueValidator(1), MaxValueValidator(12)],
    )
    min_nights = models.PositiveSmallIntegerField(
        default=2,
        validators=[MinValueValidator(2), MaxValueValidator(7)],
    )

    # BR-PRC-01: Base price EUR 20.00-2,000.00 (integer euro cents).
    base_price_cents = models.PositiveIntegerField(
        validators=[MinValueValidator(2000), MaxValueValidator(200000)],
    )
    # BR-PRC-05: Cleaning fee EUR 0.00-300.00 (integer euro cents).
    cleaning_fee_cents = models.PositiveIntegerField(
        default=0,
        validators=[MinValueValidator(0), MaxValueValidator(30000)],
    )

    instant_book = models.BooleanField(default=True)
    pets_allowed = models.BooleanField(default=False)

    # BR-HST-05: Published cabin stays searchable while edited content is in review.
    has_pending_review = models.BooleanField(default=False)
    pending_title = models.CharField(max_length=80, blank=True)
    pending_description_html = models.TextField(blank=True)

    # BR-HST-04: Rejection reason 20-500 chars.
    rejection_reason = models.TextField(blank=True)

    created_at = models.DateTimeField(default=clock.now)
    updated_at = models.DateTimeField(default=clock.now)

    class Meta:
        indexes = [
            models.Index(fields=["status", "region"]),
            models.Index(fields=["host", "status"]),
        ]

    def __str__(self) -> str:
        return f"Cabin({self.pk}: {self.title})"


class CabinBlockedNight(models.Model):
    """Host-blocked unavailable night (BR-HST-06)."""

    cabin = models.ForeignKey(
        Cabin,
        on_delete=models.CASCADE,
        related_name="blocked_nights",
    )
    date = models.DateField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["cabin", "date"],
                name="uniq_cabin_blocked_night",
            ),
        ]
        indexes = [
            models.Index(fields=["cabin", "date"]),
        ]

    def __str__(self) -> str:
        return f"CabinBlockedNight(cabin={self.cabin_id}, date={self.date})"


class CabinPhoto(models.Model):
    """Ordered cabin photo (first photo is the cover, BR-HST-03)."""

    cabin = models.ForeignKey(
        Cabin,
        on_delete=models.CASCADE,
        related_name="photos",
    )
    image_url = models.CharField(max_length=500)
    alt_text = models.CharField(max_length=200, blank=True)
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["position", "id"]

    def __str__(self) -> str:
        return f"CabinPhoto(cabin={self.cabin_id}, pos={self.position})"


class Favourite(models.Model):
    """Saved cabin favourite (BR-ACC-04: unverified users may save favourites)."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="favourites",
    )
    cabin = models.ForeignKey(
        Cabin,
        on_delete=models.CASCADE,
        related_name="favourited_by",
    )
    created_at = models.DateTimeField(default=clock.now)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "cabin"], name="uniq_user_cabin_favourite"),
        ]

    def __str__(self) -> str:
        return f"Favourite(user={self.user_id}, cabin={self.cabin_id})"


class CabinReview(models.Model):
    """Published guest review for a cabin (BR-REV-01, BR-REV-02, BR-SRC-02)."""

    cabin = models.ForeignKey(
        Cabin,
        on_delete=models.CASCADE,
        related_name="reviews",
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="cabin_reviews",
    )
    rating = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)],
    )
    body = models.TextField()
    is_published = models.BooleanField(default=True)
    created_at = models.DateTimeField(default=clock.now)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self) -> str:
        return f"CabinReview(cabin={self.cabin_id}, rating={self.rating})"
