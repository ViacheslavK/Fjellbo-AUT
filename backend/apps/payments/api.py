"""Payment tokenization API endpoint (BR-PAY-01, BR-PAY-02)."""

from __future__ import annotations

from django.http import HttpRequest
from ninja import Router, Schema

from apps.payments.models import CardBehavior
from apps.payments.services.provider import tokenize_test_card

router = Router(tags=["payments"])


class TokenizeCardIn(Schema):
    card_number: str
    expiry: str
    cvc: str


class TokenizeCardOut(Schema):
    token: str
    card_last4: str
    requires_3ds: bool


@router.post("/tokenize", response=TokenizeCardOut)
def tokenize_card(request: HttpRequest, payload: TokenizeCardIn) -> TokenizeCardOut:
    """BR-PAY-01: Called by the payment iframe; returns an opaque token without storing PAN."""
    token_obj = tokenize_test_card(
        card_number=payload.card_number,
        expiry=payload.expiry,
        cvc=payload.cvc,
    )
    return TokenizeCardOut(
        token=token_obj.token,
        card_last4=token_obj.card_last4,
        requires_3ds=token_obj.behavior == CardBehavior.REQUIRES_3DS,
    )
