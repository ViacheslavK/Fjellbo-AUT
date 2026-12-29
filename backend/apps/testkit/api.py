"""Testkit API endpoints: reset, scenarios, and dev mailbox (Section 7).

All routes return 404 unless TESTKIT_ENABLED=true AND X-Testkit-Token matches.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from django.http import HttpRequest
from ninja import Router, Schema
from ninja.errors import HttpError

from apps.testkit.models import CapturedEmail
from apps.testkit.services.scenarios import create_scenario
from apps.testkit.services.seed import reset_and_seed
from config.middleware import is_testkit_authorized

router = Router(tags=["testkit"])


class ResetOut(Schema):
    users: int
    cabins: int
    bookings: int
    reviews: int


class CapturedEmailOut(Schema):
    id: int
    to_email: str
    subject: str
    body_text: str
    action_url: str
    created_at: datetime


def _require_testkit(request: HttpRequest) -> None:
    if not is_testkit_authorized(request):
        raise HttpError(404, "Not found.")


@router.post("/reset", response=ResetOut)
def reset_dataset(request: HttpRequest) -> ResetOut:
    _require_testkit(request)
    counts = reset_and_seed()
    return ResetOut(**counts)


@router.post("/scenarios/{name}", response=dict[str, Any])
def run_scenario(
    request: HttpRequest,
    name: str,
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    _require_testkit(request)
    return create_scenario(name, payload or {})


@router.get("/mailbox", response=list[CapturedEmailOut])
def read_mailbox(request: HttpRequest, to: str = "") -> list[CapturedEmailOut]:
    _require_testkit(request)
    qs = CapturedEmail.objects.all()
    if to.strip():
        qs = qs.filter(to_email__iexact=to.strip())
    return [
        CapturedEmailOut(
            id=item.pk,
            to_email=item.to_email,
            subject=item.subject,
            body_text=item.body_text,
            action_url=item.action_url,
            created_at=item.created_at,
        )
        for item in qs[:100]
    ]
