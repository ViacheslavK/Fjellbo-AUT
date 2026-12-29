"""Account registration, verification, login lockout, and password reset (BR-ACC-01..06)."""

from __future__ import annotations

import hashlib
import logging
import re
import secrets
from datetime import date, timedelta

from django.conf import settings
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.contrib.sessions.models import Session
from django.db import transaction
from django.http import HttpRequest

from apps.accounts.models import AccountToken, AccountTokenPurpose, UserProfile
from apps.bookings.services.errors import DomainError, ValidationDomainError
from apps.testkit.models import CapturedEmail
from config import clock

logger = logging.getLogger("fjellbo.accounts")

VERIFY_TTL = timedelta(hours=24)  # BR-ACC-04
LOCKOUT_THRESHOLD = 5  # BR-ACC-05
LOCKOUT_DURATION = timedelta(minutes=15)  # BR-ACC-05
RESET_TTL = timedelta(minutes=30)  # BR-ACC-06

_HAS_LETTER = re.compile(r"[A-Za-z]")
_HAS_DIGIT = re.compile(r"\d")


def normalize_email(raw: str) -> str:
    """BR-ACC-01: Trimmed, case-insensitive email."""
    return raw.strip().lower()


def _hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def validate_password_policy(password: str) -> None:
    """BR-ACC-02: 10-64 characters with at least one letter and one digit."""
    if len(password) < 10 or len(password) > 64:
        raise ValidationDomainError(
            "Password must be between 10 and 64 characters.",
            code="invalid_password",
        )
    if not _HAS_LETTER.search(password) or not _HAS_DIGIT.search(password):
        raise ValidationDomainError(
            "Password must include at least one letter and one digit.",
            code="invalid_password",
        )


def validate_age_18(date_of_birth: date, *, today_oslo: date | None = None) -> None:
    """BR-ACC-03: Must be at least 18 on the day of registration (Europe/Oslo date)."""
    today = today_oslo or clock.oslo_today()
    age = (
        today.year
        - date_of_birth.year
        - ((today.month, today.day) < (date_of_birth.month, date_of_birth.day))
    )
    if age < 18:
        raise ValidationDomainError(
            "You must be at least 18 years old to register.",
            code="underage",
        )


def _issue_token(user: User, purpose: AccountTokenPurpose, ttl: timedelta) -> str:
    raw = secrets.token_urlsafe(32)
    now_dt = clock.now()
    AccountToken.objects.create(
        user=user,
        purpose=purpose,
        token_hash=_hash_token(raw),
        expires_at=now_dt + ttl,
        created_at=now_dt,
    )
    return raw


def _capture_email(*, to_email: str, subject: str, body_text: str, action_url: str = "") -> None:
    CapturedEmail.objects.create(
        to_email=to_email,
        subject=subject,
        body_text=body_text,
        action_url=action_url,
        created_at=clock.now(),
    )


@transaction.atomic
def register_account(
    *,
    email: str,
    password: str,
    full_name: str,
    date_of_birth: date,
) -> tuple[User, UserProfile]:
    """Register a new unverified guest account and send a 24h verification link (BR-ACC-01..04)."""
    # Q-007 / Section 8: Public registration is disabled when testkit is off.
    if not settings.TESTKIT_ENABLED:
        raise DomainError(
            "Public registration is disabled in demo mode. Please sign in with a demo account.",
            code="registration_disabled",
            http_status=403,
        )

    cleaned_email = normalize_email(email)
    if not cleaned_email or "@" not in cleaned_email:
        raise ValidationDomainError("Please enter a valid email address.", code="invalid_email")

    if UserProfile.objects.filter(email_normalized=cleaned_email).exists():
        raise ValidationDomainError(
            "An account with this email already exists.",
            code="email_taken",
        )

    validate_password_policy(password)
    validate_age_18(date_of_birth)

    now_dt = clock.now()
    user = User.objects.create_user(
        username=cleaned_email,
        email=cleaned_email,
        password=password,
    )
    profile = UserProfile.objects.create(
        user=user,
        email_normalized=cleaned_email,
        full_name=full_name.strip(),
        date_of_birth=date_of_birth,
        is_verified=False,
        is_host=False,
        created_at=now_dt,
        updated_at=now_dt,
    )

    raw_token = _issue_token(user, AccountTokenPurpose.EMAIL_VERIFY, VERIFY_TTL)
    verify_url = f"/verify-email?token={raw_token}"
    _capture_email(
        to_email=cleaned_email,
        subject="Verify your Fjellbo email",
        body_text=f"Welcome to Fjellbo! Verify your email within 24 hours: {verify_url}",
        action_url=verify_url,
    )
    logger.info("account_registered", extra={"event": "account_registered", "user_id": user.pk})
    return user, profile


@transaction.atomic
def verify_email_token(raw_token: str) -> UserProfile:
    """BR-ACC-04: Single-use 24h email verification token."""
    now_dt = clock.now()
    token_obj = (
        AccountToken.objects.select_for_update()
        .select_related("user")
        .filter(
            token_hash=_hash_token(raw_token.strip()),
            purpose=AccountTokenPurpose.EMAIL_VERIFY,
        )
        .first()
    )
    if token_obj is None or token_obj.used_at is not None or now_dt >= token_obj.expires_at:
        raise ValidationDomainError(
            "Verification link is invalid or has expired.",
            code="invalid_or_expired_token",
        )

    token_obj.used_at = now_dt
    token_obj.save(update_fields=["used_at"])

    profile = UserProfile.objects.select_for_update().get(user=token_obj.user)
    profile.is_verified = True
    profile.updated_at = now_dt
    profile.save(update_fields=["is_verified", "updated_at"])
    logger.info("email_verified", extra={"event": "email_verified", "user_id": token_obj.user_id})
    return profile


def login_account(request: HttpRequest, *, email: str, password: str) -> tuple[User, UserProfile]:
    """BR-ACC-05: Authenticate user, enforcing 5-failure 15-minute lockout."""
    cleaned_email = normalize_email(email)
    now_dt = clock.now()

    profile = (
        UserProfile.objects.select_related("user").filter(email_normalized=cleaned_email).first()
    )
    if profile is not None and profile.locked_until is not None:
        if now_dt < profile.locked_until:
            raise DomainError(
                "Account is temporarily locked due to too many failed login attempts. "
                "Please try again later.",
                code="account_locked",
                http_status=423,
            )
        # Lockout period has elapsed; reset counter before attempting login.
        profile.failed_login_attempts = 0
        profile.locked_until = None
        profile.updated_at = now_dt
        profile.save(update_fields=["failed_login_attempts", "locked_until", "updated_at"])

    user = authenticate(request, username=cleaned_email, password=password)
    if user is None or profile is None:
        if profile is not None:
            profile.failed_login_attempts += 1
            if profile.failed_login_attempts >= LOCKOUT_THRESHOLD:
                profile.locked_until = now_dt + LOCKOUT_DURATION
                profile.updated_at = now_dt
                profile.save(update_fields=["failed_login_attempts", "locked_until", "updated_at"])
                logger.info(
                    "account_locked",
                    extra={"event": "account_locked", "user_id": profile.user_id},
                )
                raise DomainError(
                    "Account locked for 15 minutes after 5 failed login attempts.",
                    code="account_locked",
                    http_status=423,
                )
            profile.updated_at = now_dt
            profile.save(update_fields=["failed_login_attempts", "updated_at"])
        raise DomainError(
            "Invalid email or password.",
            code="invalid_credentials",
            http_status=401,
        )

    assert isinstance(user, User)
    if profile.failed_login_attempts > 0 or profile.locked_until is not None:
        profile.failed_login_attempts = 0
        profile.locked_until = None
        profile.updated_at = now_dt
        profile.save(update_fields=["failed_login_attempts", "locked_until", "updated_at"])

    login(request, user)
    logger.info("account_login", extra={"event": "account_login", "user_id": user.pk})
    return user, profile


def logout_account(request: HttpRequest) -> None:
    logout(request)


def request_password_reset(*, email: str) -> None:
    """BR-ACC-06: Issue 30-min reset link if email exists; caller always gets same message."""
    cleaned_email = normalize_email(email)
    profile = (
        UserProfile.objects.select_related("user").filter(email_normalized=cleaned_email).first()
    )
    if profile is None:
        return

    raw_token = _issue_token(profile.user, AccountTokenPurpose.PASSWORD_RESET, RESET_TTL)
    reset_url = f"/reset-password?token={raw_token}"
    _capture_email(
        to_email=cleaned_email,
        subject="Reset your Fjellbo password",
        body_text=f"Reset your password within 30 minutes: {reset_url}",
        action_url=reset_url,
    )
    logger.info(
        "password_reset_requested",
        extra={"event": "password_reset_requested", "user_id": profile.user_id},
    )


def _invalidate_user_sessions(user_id: int, *, keep_session_key: str | None = None) -> int:
    """BR-ACC-06: End all other active sessions for `user_id`."""
    deleted = 0
    for session in Session.objects.all():
        if keep_session_key and session.session_key == keep_session_key:
            continue
        data = session.get_decoded()
        if str(data.get("_auth_user_id")) == str(user_id):
            session.delete()
            deleted += 1
    return deleted


@transaction.atomic
def confirm_password_reset(
    *,
    raw_token: str,
    new_password: str,
    keep_session_key: str | None = None,
) -> User:
    """BR-ACC-06: Validate 30-min reset token, update password, and end all other sessions."""
    validate_password_policy(new_password)
    now_dt = clock.now()

    token_obj = (
        AccountToken.objects.select_for_update()
        .select_related("user")
        .filter(
            token_hash=_hash_token(raw_token.strip()),
            purpose=AccountTokenPurpose.PASSWORD_RESET,
        )
        .first()
    )
    if token_obj is None or token_obj.used_at is not None or now_dt >= token_obj.expires_at:
        raise ValidationDomainError(
            "Password reset link is invalid or has expired.",
            code="invalid_or_expired_token",
        )

    token_obj.used_at = now_dt
    token_obj.save(update_fields=["used_at"])

    user = token_obj.user
    user.set_password(new_password)
    user.save(update_fields=["password"])

    # Also clear any active login lockout on successful password reset.
    UserProfile.objects.filter(user=user).update(
        failed_login_attempts=0,
        locked_until=None,
        updated_at=now_dt,
    )

    _invalidate_user_sessions(user.pk, keep_session_key=keep_session_key)
    logger.info(
        "password_reset_confirmed", extra={"event": "password_reset_confirmed", "user_id": user.pk}
    )
    return user
