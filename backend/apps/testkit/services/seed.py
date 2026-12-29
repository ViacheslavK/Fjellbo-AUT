"""Deterministic seed: 60 cabins, 25 users, 200 bookings, multilingual reviews (Section 7)."""

from __future__ import annotations

import os
import random
from datetime import UTC, date, datetime, time, timedelta

from django.contrib.auth.hashers import make_password
from django.contrib.auth.models import User
from django.db import transaction

from apps.accounts.models import AccountToken, UserProfile
from apps.bookings.models import BLOCKING_STATUSES, BookedNight, Booking, BookingStatus
from apps.bookings.services.pricing import PricingInput, calculate_quote
from apps.cabins.models import (
    Cabin,
    CabinBlockedNight,
    CabinPhoto,
    CabinReview,
    CabinStatus,
    CabinType,
    Favourite,
)
from apps.payments.models import Payment, PaymentKind, PaymentStatus, PaymentToken
from apps.testkit.models import CapturedEmail
from config import clock

REGIONS: list[tuple[str, list[str]]] = [
    ("Vestland", ["Aurland", "Voss", "Odda", "Sogndal"]),
    ("Innlandet", ["Trysil", "Hemsedal", "Lillehammer", "Geilo"]),
    ("Nordland", ["Lofoten", "Bodø", "Narvik", "Henningsvær"]),
    ("Troms og Finnmark", ["Tromsø", "Lyngen", "Alta", "Senja"]),
    ("Trøndelag", ["Røros", "Oppdal", "Trondheim"]),
    ("Agder", ["Hovden", "Kristiansand", "Arendal"]),
]

AMENITY_POOL = [
    "wifi",
    "sauna",
    "fireplace",
    "hot_tub",
    "lake_view",
    "mountain_view",
    "ev_charger",
    "ski_in_out",
    "kitchen",
    "washer",
]

CABIN_ADJECTIVES = [
    "Nordic",
    "Fjordside",
    "Timber",
    "Aurora",
    "Alpine",
    "Glacier",
    "Pinecone",
    "Birch",
    "Midnight",
    "Summit",
]

CABIN_NOUNS = [
    "Hytte",
    "Lodge",
    "Retreat",
    "Refuge",
    "Sanctuary",
    "Chalet",
]

MULTILINGUAL_REVIEWS = [
    "Incredible fjord views from the terrace and a spotless wood-fired sauna! 🏔️🔥",
    "Fantastisk hytte med nydelig utsikt over fjellet og perfekt turterreng rett utenfor døren.",
    "Superbe chalet scandinave, très calme et chaleureux. Nous reviendrons sans hésiter!",
    (
        "Wunderschöne Donaudampfschifffahrtsgesellschaftskapitänsmützen-worthy "
        "panoramas and cozy hearth."
    ),
    "إقامة رائعة جداً في كوخ خشبي هادئ مع إطلالة ساحرة على المضيق البحري والثلوج! ❄️✨",
    "בקתה מקסימה ושקטה מול ההרים, נקי מאוד ומאובזר בכל מה שצריך לחופשה מושלמת.",
    "Great value for families—kids loved the snow trails and warm breakfast every morning. ⛷️🌲",
    "Very peaceful off-grid vibe with reliable Wi-Fi for remote work and fast EV charging.",
]


def get_seed_date() -> date:
    raw = os.environ.get("SEED_DATE", "").strip()
    if raw:
        return date.fromisoformat(raw)
    return clock.oslo_today()


@transaction.atomic
def reset_and_seed(*, seed_date: date | None = None) -> dict[str, int]:
    """Wipe domain tables and restore the deterministic 60-cabin / 25-user / 200-booking dataset."""
    rng = random.Random(42)
    base_date = seed_date or get_seed_date()
    now_dt = datetime.combine(base_date, time(10, 0), tzinfo=UTC)

    # Clear all domain data in FK-safe order.
    Payment.objects.all().delete()
    PaymentToken.objects.all().delete()
    BookedNight.objects.all().delete()
    Booking.objects.all().delete()
    CabinReview.objects.all().delete()
    Favourite.objects.all().delete()
    CabinBlockedNight.objects.all().delete()
    CabinPhoto.objects.all().delete()
    Cabin.objects.all().delete()
    CapturedEmail.objects.all().delete()
    AccountToken.objects.all().delete()
    UserProfile.objects.all().delete()
    User.objects.all().delete()

    # Pre-hash one password once so seeding 25 users stays super fast (<0.5s).
    demo_pw_hash = make_password("FjellboDemo123")

    # 25 deterministic users: 1 admin, 8 hosts, 14 verified guests, 2 unverified guests.
    users: list[User] = []
    hosts: list[User] = []
    verified_guests: list[User] = []

    for idx in range(1, 26):
        is_admin = idx == 1
        is_host = 2 <= idx <= 9
        is_verified = idx <= 23
        role_label = "admin" if is_admin else ("host" if is_host else "guest")
        email = f"{role_label}{idx}@fjellbo.test"
        user = User(
            username=email,
            email=email,
            password=demo_pw_hash,
            is_staff=is_admin,
            is_superuser=is_admin,
        )
        users.append(user)
    User.objects.bulk_create(users)
    users = list(User.objects.all().order_by("id"))

    profiles: list[UserProfile] = []
    for idx, user in enumerate(users, start=1):
        is_host = 2 <= idx <= 9
        is_verified = idx <= 23
        profiles.append(
            UserProfile(
                user=user,
                email_normalized=user.email,
                full_name=f"Fjellbo User {idx}",
                date_of_birth=date(1985 + (idx % 15), ((idx - 1) % 12) + 1, 10),
                is_verified=is_verified,
                is_host=is_host,
                created_at=now_dt,
                updated_at=now_dt,
            )
        )
        if is_host:
            hosts.append(user)
        elif is_verified and idx > 1:
            verified_guests.append(user)
    UserProfile.objects.bulk_create(profiles)

    # 60 deterministic cabins: 50 PUBLISHED, 4 IN_REVIEW, 2 DRAFT, 2 REJECTED, 2 PAUSED.
    cabin_types = list(CabinType.values)
    cabins: list[Cabin] = []
    for idx in range(1, 61):
        host = hosts[(idx - 1) % len(hosts)]
        region, municipalities = REGIONS[(idx - 1) % len(REGIONS)]
        municipality = municipalities[idx % len(municipalities)]
        adj = CABIN_ADJECTIVES[(idx - 1) % len(CABIN_ADJECTIVES)]
        noun = CABIN_NOUNS[(idx - 1) % len(CABIN_NOUNS)]

        if idx <= 50:
            status = CabinStatus.PUBLISHED
        elif idx <= 54:
            status = CabinStatus.IN_REVIEW
        elif idx <= 56:
            status = CabinStatus.DRAFT
        elif idx <= 58:
            status = CabinStatus.REJECTED
        else:
            status = CabinStatus.PAUSED

        amenity_count = rng.randint(3, 7)
        amenities = sorted(rng.sample(AMENITY_POOL, amenity_count))
        base_price = rng.choice([7500, 9500, 11000, 12000, 14500, 16500, 19000, 24000, 32000])
        cleaning_fee = rng.choice([0, 3500, 5000, 6000, 8500])

        cabins.append(
            Cabin(
                host=host,
                status=status,
                title=f"{adj} {municipality} {noun} #{idx}",
                description_html=(
                    f"<p>Authentic Scandinavian cabin in {municipality}, {region}. "
                    f"Enjoy panoramic nature, Nordic craftsmanship, and quiet evenings.</p>"
                ),
                region=region,
                municipality=municipality,
                cabin_type=cabin_types[(idx - 1) % len(cabin_types)],
                amenities=amenities,
                max_guests=rng.choice([2, 4, 6, 8, 10]),
                min_nights=rng.choice([2, 2, 2, 3, 4]),
                base_price_cents=base_price,
                cleaning_fee_cents=cleaning_fee,
                instant_book=(idx % 4 != 0),
                pets_allowed=(idx % 3 != 0),
                rejection_reason=(
                    "Please add at least three clear interior photos before resubmitting."
                    if status == CabinStatus.REJECTED
                    else ""
                ),
                created_at=now_dt,
                updated_at=now_dt,
            )
        )
    Cabin.objects.bulk_create(cabins)
    cabins = list(Cabin.objects.all().order_by("id"))
    published_cabins = [c for c in cabins if c.status == CabinStatus.PUBLISHED]

    # 3 bundled SVG photos per cabin (zero CDN).
    photos: list[CabinPhoto] = []
    for idx, cabin in enumerate(cabins):
        for pos in range(3):
            img_num = ((idx + pos) % 6) + 1
            photos.append(
                CabinPhoto(
                    cabin=cabin,
                    image_url=f"/cabins/cabin-{img_num}.svg",
                    alt_text=f"{cabin.title} — view {pos + 1}",
                    position=pos,
                )
            )
    CabinPhoto.objects.bulk_create(photos)

    # Multilingual reviews across the first 40 published cabins (leaving 10 cabins with "New").
    reviews: list[CabinReview] = []
    for idx, cabin in enumerate(published_cabins[:40]):
        num_rev = (idx % 3) + 1
        for r_idx in range(num_rev):
            author = verified_guests[(idx + r_idx) % len(verified_guests)]
            reviews.append(
                CabinReview(
                    cabin=cabin,
                    author=author,
                    rating=rng.choice([3, 4, 4, 5, 5]),
                    body=MULTILINGUAL_REVIEWS[(idx + r_idx) % len(MULTILINGUAL_REVIEWS)],
                    is_published=True,
                    created_at=now_dt - timedelta(days=rng.randint(2, 60)),
                )
            )
    CabinReview.objects.bulk_create(reviews)

    # 200 deterministic bookings spanning ALL 7 states, with zero overlapping BookedNights.
    status_cycle = (
        [BookingStatus.COMPLETED] * 70
        + [BookingStatus.CONFIRMED] * 60
        + [BookingStatus.CANCELLED] * 30
        + [BookingStatus.EXPIRED] * 15
        + [BookingStatus.DECLINED] * 10
        + [BookingStatus.REQUESTED] * 10
        + [BookingStatus.HOLD] * 5
    )
    occupied: set[tuple[int, date]] = set()
    bookings_created = 0
    booked_nights_to_create: list[BookedNight] = []
    payments_to_create: list[Payment] = []

    for b_idx, b_status in enumerate(status_cycle):
        cabin = published_cabins[b_idx % len(published_cabins)]
        guest = verified_guests[b_idx % len(verified_guests)]
        num_nights = max(cabin.min_nights, rng.choice([2, 3, 4, 7]))

        if b_status == BookingStatus.COMPLETED:
            offset_days = -rng.randint(10, 120)
        else:
            offset_days = rng.randint(5, 180)

        check_in = base_date + timedelta(days=offset_days)
        nights = [check_in + timedelta(days=d) for d in range(num_nights)]

        # Ensure unique (cabin, date) for blocking statuses.
        if b_status in BLOCKING_STATUSES:
            while any((cabin.pk, d) in occupied for d in nights):
                check_in += timedelta(days=num_nights + 1)
                nights = [check_in + timedelta(days=d) for d in range(num_nights)]
            for d in nights:
                occupied.add((cabin.pk, d))

        check_out = check_in + timedelta(days=num_nights)
        quote = calculate_quote(
            PricingInput(
                base_price_cents=cabin.base_price_cents,
                cleaning_fee_cents=cabin.cleaning_fee_cents,
                check_in=check_in,
                num_nights=num_nights,
                counted_guests=min(2, cabin.max_guests),
            )
        )
        booking = Booking.objects.create(
            cabin=cabin,
            guest=guest,
            status=b_status,
            check_in=check_in,
            check_out=check_out,
            adults=min(2, cabin.max_guests),
            locked_base_price_cents=cabin.base_price_cents,
            locked_cleaning_fee_cents=cabin.cleaning_fee_cents,
            nights_sum_cents=quote.nights_sum_cents,
            length_discount_cents=quote.length_discount_cents,
            promo_discount_cents=quote.promo_discount_cents,
            extras_cents=quote.extras_cents,
            service_fee_cents=quote.service_fee_cents,
            total_cents=quote.total_cents,
            guest_name=f"Fjellbo Guest {guest.pk}",
            guest_email=guest.email,
            created_at=now_dt - timedelta(days=2),
            updated_at=now_dt - timedelta(days=2),
            hold_expires_at=(now_dt + timedelta(minutes=15))
            if b_status == BookingStatus.HOLD
            else None,
            requested_at=(now_dt - timedelta(hours=2))
            if b_status == BookingStatus.REQUESTED
            else None,
            request_expires_at=(now_dt + timedelta(hours=22))
            if b_status == BookingStatus.REQUESTED
            else None,
            confirmed_at=(
                now_dt - timedelta(days=2)
                if b_status
                in (BookingStatus.CONFIRMED, BookingStatus.COMPLETED, BookingStatus.CANCELLED)
                else None
            ),
            cancelled_at=(now_dt - timedelta(days=1))
            if b_status == BookingStatus.CANCELLED
            else None,
            completed_at=(now_dt - timedelta(days=1))
            if b_status == BookingStatus.COMPLETED
            else None,
        )
        bookings_created += 1

        if b_status in BLOCKING_STATUSES:
            for d in nights:
                booked_nights_to_create.append(BookedNight(cabin=cabin, booking=booking, date=d))

        if b_status in (BookingStatus.CONFIRMED, BookingStatus.COMPLETED):
            payments_to_create.append(
                Payment(
                    booking=booking,
                    kind=PaymentKind.CHARGE,
                    status=PaymentStatus.CAPTURED,
                    amount_cents=booking.total_cents,
                    card_last4="0001",
                    created_at=now_dt - timedelta(days=2),
                    updated_at=now_dt - timedelta(days=2),
                )
            )
        elif b_status == BookingStatus.REQUESTED:
            payments_to_create.append(
                Payment(
                    booking=booking,
                    kind=PaymentKind.AUTH,
                    status=PaymentStatus.AUTHORIZED,
                    amount_cents=booking.total_cents,
                    card_last4="0001",
                    created_at=now_dt - timedelta(hours=2),
                    updated_at=now_dt - timedelta(hours=2),
                )
            )

    BookedNight.objects.bulk_create(booked_nights_to_create)
    Payment.objects.bulk_create(payments_to_create)

    return {
        "users": len(users),
        "cabins": len(cabins),
        "bookings": bookings_created,
        "reviews": len(reviews),
    }
