"""Cabin search, availability, rating aggregation, and suggestions (BR-SRC-01..05, BR-REV-02)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.db.models import Q

from apps.bookings.models import BookedNight
from apps.bookings.services.errors import ValidationDomainError
from apps.bookings.services.pricing import (
    MAX_STAY_NIGHTS,
    MIN_STAY_NIGHTS,
    PricingInput,
    calculate_quote,
)
from apps.bookings.services.state_machine import evaluate_lazy_transitions
from apps.cabins.models import Cabin, CabinBlockedNight, CabinReview, CabinStatus


def compute_cabin_rating(ratings: list[int]) -> float | None:
    """BR-REV-02: Mean of published guest reviews to 1 decimal, half-up. None if no reviews."""
    if not ratings:
        return None
    mean = (Decimal(sum(ratings)) / Decimal(len(ratings))).quantize(
        Decimal("0.1"),
        rounding=ROUND_HALF_UP,
    )
    return float(mean)


@dataclass(frozen=True)
class CabinSearchParams:
    q: str = ""
    region: str = ""
    check_in: date | None = None
    check_out: date | None = None
    guests: int | None = None
    min_price: int | None = None
    max_price: int | None = None
    cabin_type: str = ""
    amenities: tuple[str, ...] = ()
    instant_book: bool | None = None
    pets_allowed: bool | None = None
    sort: str = "recommended"
    offset: int = 0
    limit: int = 12


@dataclass(frozen=True)
class CabinSummary:
    cabin: Cabin
    cover_photo_url: str
    rating: float | None
    review_count: int
    stay_total_cents: int | None


@dataclass(frozen=True)
class CabinSearchResult:
    items: list[CabinSummary]
    total_count: int
    next_offset: int | None


def search_cabins(params: CabinSearchParams) -> CabinSearchResult:
    """Execute cabin search with URL-friendly filters, deterministic sorting, and availability."""
    qs = Cabin.objects.filter(status=CabinStatus.PUBLISHED).prefetch_related("photos", "reviews")

    if params.q.strip():
        term = params.q.strip()
        qs = qs.filter(
            Q(title__icontains=term) | Q(region__icontains=term) | Q(municipality__icontains=term)
        )
    if params.region.strip():
        qs = qs.filter(region__iexact=params.region.strip())
    if params.guests is not None and params.guests > 0:
        qs = qs.filter(max_guests__gte=params.guests)
    if params.min_price is not None:
        qs = qs.filter(base_price_cents__gte=params.min_price)
    if params.max_price is not None:
        qs = qs.filter(base_price_cents__lte=params.max_price)
    if params.cabin_type.strip():
        qs = qs.filter(cabin_type=params.cabin_type.strip())
    if params.instant_book is True:
        qs = qs.filter(instant_book=True)
    if params.pets_allowed is True:
        qs = qs.filter(pets_allowed=True)

    num_nights: int | None = None
    if params.check_in is not None or params.check_out is not None:
        if params.check_in is None or params.check_out is None:
            raise ValidationDomainError(
                "Both check_in and check_out are required when filtering by dates."
            )
        num_nights = (params.check_out - params.check_in).days
        if num_nights < MIN_STAY_NIGHTS or num_nights > MAX_STAY_NIGHTS:
            raise ValidationDomainError(
                f"Stay length must be between {MIN_STAY_NIGHTS} and {MAX_STAY_NIGHTS} nights."
            )
        # Lazily expire stale holds/requests before checking availability (Section 3).
        evaluate_lazy_transitions()

        # BR-SRC-03 & BR-SRC-05: Exclude cabins with BookedNight or CabinBlockedNight in range.
        nights = [params.check_in + timedelta(days=i) for i in range(num_nights)]
        booked_ids = set(
            BookedNight.objects.filter(date__in=nights).values_list("cabin_id", flat=True)
        )
        blocked_ids = set(
            CabinBlockedNight.objects.filter(date__in=nights).values_list("cabin_id", flat=True)
        )
        qs = qs.filter(min_nights__lte=num_nights).exclude(pk__in=(booked_ids | blocked_ids))

    required_amenities = {a.strip().lower() for a in params.amenities if a.strip()}
    counted_guests = max(1, params.guests or 1)

    summaries: list[CabinSummary] = []
    for cabin in qs:
        # BR-SRC-01: All selected amenities must match.
        if required_amenities:
            cabin_amenities = {str(a).strip().lower() for a in (cabin.amenities or [])}
            if not required_amenities.issubset(cabin_amenities):
                continue

        photos = list(cabin.photos.all())
        cover_url = photos[0].image_url if photos else "/static/cabins/cabin-1.svg"
        published_ratings = [r.rating for r in cabin.reviews.all() if r.is_published]
        rating = compute_cabin_rating(published_ratings)

        stay_total: int | None = None
        if params.check_in is not None and num_nights is not None:
            quote = calculate_quote(
                PricingInput(
                    base_price_cents=cabin.base_price_cents,
                    cleaning_fee_cents=cabin.cleaning_fee_cents,
                    check_in=params.check_in,
                    num_nights=num_nights,
                    counted_guests=min(counted_guests, cabin.max_guests),
                )
            )
            stay_total = quote.total_cents

        summaries.append(
            CabinSummary(
                cabin=cabin,
                cover_photo_url=cover_url,
                rating=rating,
                review_count=len(published_ratings),
                stay_total_cents=stay_total,
            )
        )

    # BR-SRC-02: Sorting (recommended, price_asc, price_desc, rating). Ties break by cabin ID asc.
    sort_key = params.sort.strip().lower() or "recommended"
    if sort_key == "price_asc":
        summaries.sort(
            key=lambda s: (
                s.stay_total_cents if s.stay_total_cents is not None else s.cabin.base_price_cents,
                s.cabin.pk,
            )
        )
    elif sort_key == "price_desc":
        summaries.sort(
            key=lambda s: (
                -(
                    s.stay_total_cents
                    if s.stay_total_cents is not None
                    else s.cabin.base_price_cents
                ),
                s.cabin.pk,
            )
        )
    elif sort_key == "rating":
        summaries.sort(
            key=lambda s: (
                -(s.rating if s.rating is not None else -1.0),
                s.cabin.pk,
            )
        )
    else:
        # Recommended: higher rating & review count first, then instant_book, ties by ID asc.
        summaries.sort(
            key=lambda s: (
                -(s.rating if s.rating is not None else 0.0),
                -s.review_count,
                not s.cabin.instant_book,
                s.cabin.pk,
            )
        )

    total = len(summaries)
    offset = max(0, params.offset)
    limit = max(1, min(params.limit, 48))
    page = summaries[offset : offset + limit]
    next_offset = offset + limit if (offset + limit) < total else None
    return CabinSearchResult(items=page, total_count=total, next_offset=next_offset)


def get_unavailable_dates(cabin_id: int) -> list[date]:
    """Return sorted unavailable night dates for a cabin after lazy expiry."""
    evaluate_lazy_transitions(cabin_id=cabin_id)
    booked = set(BookedNight.objects.filter(cabin_id=cabin_id).values_list("date", flat=True))
    blocked = set(
        CabinBlockedNight.objects.filter(cabin_id=cabin_id).values_list("date", flat=True)
    )
    return sorted(booked | blocked)


def destination_suggestions(q: str, *, limit: int = 8) -> list[str]:
    """Return async destination suggestions (regions, municipalities, cabin titles)."""
    term = q.strip().lower()
    cabins = Cabin.objects.filter(status=CabinStatus.PUBLISHED).values_list(
        "region", "municipality", "title"
    )
    candidates: list[str] = []
    seen: set[str] = set()
    for region, municipality, title in cabins:
        for label in (region, municipality, title):
            cleaned = label.strip()
            if not cleaned:
                continue
            key = cleaned.lower()
            if key in seen:
                continue
            if not term or term in key:
                seen.add(key)
                candidates.append(cleaned)
    candidates.sort()
    return candidates[:limit]


def get_published_reviews(cabin_id: int) -> list[CabinReview]:
    return list(
        CabinReview.objects.filter(cabin_id=cabin_id, is_published=True)
        .select_related("author", "author__profile")
        .order_by("-created_at", "-id")
    )
