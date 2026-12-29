"""Account profile and single-use token models (BR-ACC-01..BR-ACC-06)."""

from django.conf import settings
from django.db import models

from config import clock


class UserProfile(models.Model):
    """Domain profile extending Django's built-in User (1:1 for zero-friction migrations)."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="profile",
    )
    # BR-ACC-01: Email is unique, case-insensitive, trimmed.
    email_normalized = models.EmailField(unique=True)
    full_name = models.CharField(max_length=120, blank=True)
    # BR-ACC-03: Must be >= 18 on registration day (Europe/Oslo).
    date_of_birth = models.DateField(null=True, blank=True)
    # BR-ACC-04: Unverified users cannot book or host.
    is_verified = models.BooleanField(default=False)
    is_host = models.BooleanField(default=False)
    # BR-ACC-05: 5 consecutive failed logins lock for 15 minutes.
    failed_login_attempts = models.PositiveSmallIntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)
    # BR-UI-03 & BR-UI-05: Remembered per user.
    preferred_locale = models.CharField(max_length=5, default="en")
    preferred_theme = models.CharField(max_length=10, default="light")
    created_at = models.DateTimeField(default=clock.now)
    updated_at = models.DateTimeField(default=clock.now)

    class Meta:
        indexes = [
            models.Index(fields=["email_normalized"]),
        ]

    def __str__(self) -> str:
        return f"UserProfile({self.email_normalized})"


class AccountTokenPurpose(models.TextChoices):
    EMAIL_VERIFY = "EMAIL_VERIFY", "Email verification"
    PASSWORD_RESET = "PASSWORD_RESET", "Password reset"


class AccountToken(models.Model):
    """Single-use expiring token for email verification (24h) and password reset (30m)."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="account_tokens",
    )
    purpose = models.CharField(max_length=20, choices=AccountTokenPurpose.choices)
    token_hash = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(default=clock.now)

    class Meta:
        indexes = [
            models.Index(fields=["user", "purpose"]),
        ]

    def __str__(self) -> str:
        return f"AccountToken({self.purpose}, user={self.user_id})"
