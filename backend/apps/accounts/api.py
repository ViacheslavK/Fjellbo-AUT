"""Account & Favourites API endpoints (F8, BR-ACC-01..06)."""

from __future__ import annotations

from datetime import date

from django.conf import settings
from django.http import HttpRequest
from django.middleware.csrf import get_token
from ninja import Router, Schema
from ninja.errors import HttpError

from apps.accounts.models import UserProfile
from apps.accounts.services.auth import (
    confirm_password_reset,
    login_account,
    logout_account,
    register_account,
    request_password_reset,
    verify_email_token,
)
from apps.cabins.models import Cabin, CabinStatus, Favourite

router = Router(tags=["auth"])


class UserOut(Schema):
    id: int
    email: str
    full_name: str
    is_verified: bool
    is_host: bool
    is_admin: bool
    preferred_locale: str
    preferred_theme: str
    testkit_enabled: bool


class RegisterIn(Schema):
    email: str
    password: str
    full_name: str
    date_of_birth: date


class LoginIn(Schema):
    email: str
    password: str


class VerifyEmailIn(Schema):
    token: str


class PasswordResetRequestIn(Schema):
    email: str


class PasswordResetConfirmIn(Schema):
    token: str
    new_password: str


class MessageOut(Schema):
    message: str


class CsrfOut(Schema):
    csrf_token: str
    testkit_enabled: bool


class FavouriteOut(Schema):
    cabin_id: int
    is_favourite: bool


def _serialize_user(profile: UserProfile) -> UserOut:
    return UserOut(
        id=profile.user_id,
        email=profile.email_normalized,
        full_name=profile.full_name,
        is_verified=profile.is_verified,
        is_host=profile.is_host,
        is_admin=bool(profile.user.is_staff),
        preferred_locale=profile.preferred_locale,
        preferred_theme=profile.preferred_theme,
        testkit_enabled=bool(settings.TESTKIT_ENABLED),
    )


def _require_user_profile(request: HttpRequest) -> UserProfile:
    if not request.user.is_authenticated:
        raise HttpError(401, "Authentication required.")
    profile = UserProfile.objects.select_related("user").filter(user_id=request.user.pk).first()
    if profile is None:
        raise HttpError(401, "Account profile not found.")
    return profile


@router.get("/csrf", response=CsrfOut)
def get_csrf(request: HttpRequest) -> CsrfOut:
    """Ensure CSRF cookie is set for same-origin SPA mutations."""
    return CsrfOut(
        csrf_token=get_token(request),
        testkit_enabled=bool(settings.TESTKIT_ENABLED),
    )


@router.get("/me", response=UserOut)
def me(request: HttpRequest) -> UserOut:
    profile = _require_user_profile(request)
    return _serialize_user(profile)


@router.post("/register", response={201: UserOut})
def register(request: HttpRequest, payload: RegisterIn) -> tuple[int, UserOut]:
    _user, profile = register_account(
        email=payload.email,
        password=payload.password,
        full_name=payload.full_name,
        date_of_birth=payload.date_of_birth,
    )
    return 201, _serialize_user(profile)


@router.post("/verify-email", response=UserOut)
def verify_email(request: HttpRequest, payload: VerifyEmailIn) -> UserOut:
    profile = verify_email_token(payload.token)
    return _serialize_user(profile)


@router.post("/login", response=UserOut)
def login_view(request: HttpRequest, payload: LoginIn) -> UserOut:
    _user, profile = login_account(request, email=payload.email, password=payload.password)
    return _serialize_user(profile)


@router.post("/logout", response=MessageOut)
def logout_view(request: HttpRequest) -> MessageOut:
    logout_account(request)
    return MessageOut(message="Logged out.")


@router.post("/password-reset/request", response=MessageOut)
def password_reset_request(request: HttpRequest, payload: PasswordResetRequestIn) -> MessageOut:
    """BR-ACC-06: Always returns the exact same message whether or not the email exists."""
    request_password_reset(email=payload.email)
    return MessageOut(
        message="If an account with that email exists, a password reset link has been sent."
    )


@router.post("/password-reset/confirm", response=MessageOut)
def password_reset_confirm(request: HttpRequest, payload: PasswordResetConfirmIn) -> MessageOut:
    keep_key = request.session.session_key if request.user.is_authenticated else None
    confirm_password_reset(
        raw_token=payload.token,
        new_password=payload.new_password,
        keep_session_key=keep_key,
    )
    return MessageOut(message="Password has been reset.")


@router.get("/favourites", response=list[int])
def list_favourites(request: HttpRequest) -> list[int]:
    """BR-ACC-04: Unverified and verified users can list their saved favourites."""
    profile = _require_user_profile(request)
    return list(
        Favourite.objects.filter(user_id=profile.user_id).values_list("cabin_id", flat=True)
    )


@router.post("/favourites/{cabin_id}", response=FavouriteOut)
def add_favourite(request: HttpRequest, cabin_id: int) -> FavouriteOut:
    profile = _require_user_profile(request)
    if not Cabin.objects.filter(pk=cabin_id, status=CabinStatus.PUBLISHED).exists():
        raise HttpError(404, "Cabin not found.")
    Favourite.objects.get_or_create(user_id=profile.user_id, cabin_id=cabin_id)
    return FavouriteOut(cabin_id=cabin_id, is_favourite=True)


@router.delete("/favourites/{cabin_id}", response=FavouriteOut)
def remove_favourite(request: HttpRequest, cabin_id: int) -> FavouriteOut:
    profile = _require_user_profile(request)
    Favourite.objects.filter(user_id=profile.user_id, cabin_id=cabin_id).delete()
    return FavouriteOut(cabin_id=cabin_id, is_favourite=False)
