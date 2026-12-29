"""Cabin search, suggestions, and detail API endpoints (BR-SRC-01..05, BR-REV-02)."""

from __future__ import annotations

from datetime import date, datetime

from django.http import HttpRequest
from ninja import Query, Router, Schema
from ninja.errors import HttpError

from apps.cabins.models import Cabin, CabinStatus
from apps.cabins.services.search import (
    CabinSearchParams,
    compute_cabin_rating,
    destination_suggestions,
    get_published_reviews,
    get_unavailable_dates,
    search_cabins,
)

router = Router(tags=["cabins"])


class CabinPhotoOut(Schema):
    id: int
    image_url: str
    alt_text: str
    position: int


class CabinReviewOut(Schema):
    id: int
    author_name: str
    rating: int
    body: str
    created_at: datetime


class CabinCardOut(Schema):
    id: int
    title: str
    region: str
    municipality: str
    cabin_type: str
    amenities: list[str]
    max_guests: int
    min_nights: int
    base_price_cents: int
    cleaning_fee_cents: int
    instant_book: bool
    pets_allowed: bool
    cover_photo_url: str
    rating: float | None
    review_count: int
    stay_total_cents: int | None


class CabinSearchOut(Schema):
    items: list[CabinCardOut]
    total_count: int
    next_offset: int | None


class CabinDetailOut(Schema):
    id: int
    host_id: int
    title: str
    description_html: str
    region: str
    municipality: str
    cabin_type: str
    amenities: list[str]
    max_guests: int
    min_nights: int
    base_price_cents: int
    cleaning_fee_cents: int
    instant_book: bool
    pets_allowed: bool
    photos: list[CabinPhotoOut]
    rating: float | None
    review_count: int
    unavailable_dates: list[date]
    reviews: list[CabinReviewOut]


class SearchFilterQuery(Schema):
    q: str = ""
    region: str = ""
    check_in: date | None = None
    check_out: date | None = None
    guests: int | None = None
    min_price: int | None = None
    max_price: int | None = None
    cabin_type: str = ""
    amenities: str = ""
    instant_book: bool | None = None
    pets_allowed: bool | None = None
    sort: str = "recommended"
    offset: int = 0
    limit: int = 12


@router.get("/suggestions", response=list[str])
def suggestions(request: HttpRequest, q: str = "") -> list[str]:
    """Return destination suggestions for the async combobox."""
    return destination_suggestions(q)


@router.get("", response=CabinSearchOut)
def list_cabins(
    request: HttpRequest,
    filters: Query[SearchFilterQuery],
) -> CabinSearchOut:
    """BR-SRC-01..05: Search published cabins with availability and deterministic sorting."""
    amenity_tuple = tuple(a.strip() for a in filters.amenities.split(",") if a.strip())
    result = search_cabins(
        CabinSearchParams(
            q=filters.q,
            region=filters.region,
            check_in=filters.check_in,
            check_out=filters.check_out,
            guests=filters.guests,
            min_price=filters.min_price,
            max_price=filters.max_price,
            cabin_type=filters.cabin_type,
            amenities=amenity_tuple,
            instant_book=filters.instant_book,
            pets_allowed=filters.pets_allowed,
            sort=filters.sort,
            offset=filters.offset,
            limit=filters.limit,
        )
    )
    return CabinSearchOut(
        items=[
            CabinCardOut(
                id=item.cabin.pk,
                title=item.cabin.title,
                region=item.cabin.region,
                municipality=item.cabin.municipality,
                cabin_type=item.cabin.cabin_type,
                amenities=[str(a) for a in (item.cabin.amenities or [])],
                max_guests=item.cabin.max_guests,
                min_nights=item.cabin.min_nights,
                base_price_cents=item.cabin.base_price_cents,
                cleaning_fee_cents=item.cabin.cleaning_fee_cents,
                instant_book=item.cabin.instant_book,
                pets_allowed=item.cabin.pets_allowed,
                cover_photo_url=item.cover_photo_url,
                rating=item.rating,
                review_count=item.review_count,
                stay_total_cents=item.stay_total_cents,
            )
            for item in result.items
        ],
        total_count=result.total_count,
        next_offset=result.next_offset,
    )


@router.get("/{cabin_id}", response=CabinDetailOut)
def get_cabin(request: HttpRequest, cabin_id: int) -> CabinDetailOut:
    """Return full detail for a published cabin including unavailable nights and reviews."""
    cabin = (
        Cabin.objects.filter(pk=cabin_id, status=CabinStatus.PUBLISHED)
        .prefetch_related("photos")
        .first()
    )
    if cabin is None:
        raise HttpError(404, "Cabin not found.")

    reviews = get_published_reviews(cabin.pk)
    rating = compute_cabin_rating([r.rating for r in reviews])
    unavailable = get_unavailable_dates(cabin.pk)

    return CabinDetailOut(
        id=cabin.pk,
        host_id=cabin.host_id,
        title=cabin.title,
        description_html=cabin.description_html,
        region=cabin.region,
        municipality=cabin.municipality,
        cabin_type=cabin.cabin_type,
        amenities=[str(a) for a in (cabin.amenities or [])],
        max_guests=cabin.max_guests,
        min_nights=cabin.min_nights,
        base_price_cents=cabin.base_price_cents,
        cleaning_fee_cents=cabin.cleaning_fee_cents,
        instant_book=cabin.instant_book,
        pets_allowed=cabin.pets_allowed,
        photos=[
            CabinPhotoOut(
                id=p.pk,
                image_url=p.image_url,
                alt_text=p.alt_text,
                position=p.position,
            )
            for p in cabin.photos.all()
        ],
        rating=rating,
        review_count=len(reviews),
        unavailable_dates=unavailable,
        reviews=[
            CabinReviewOut(
                id=r.pk,
                author_name=getattr(getattr(r.author, "profile", None), "full_name", "")
                or r.author.username,
                rating=r.rating,
                body=r.body,
                created_at=r.created_at,
            )
            for r in reviews
        ],
    )
