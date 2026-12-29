"""API tests for cabin search, availability, sorting, and detail (BR-SRC-01..05, BR-REV-02)."""

from datetime import UTC, date, datetime

import pytest
from django.contrib.auth.models import User
from django.test import Client

from apps.accounts.models import UserProfile
from apps.bookings.services.holds import HoldRequest, create_hold
from apps.cabins.models import Cabin, CabinReview, CabinStatus, CabinType
from config import clock

NOW = datetime(2027, 3, 1, 10, 0, tzinfo=UTC)


def _setup_cabins() -> tuple[User, Cabin, Cabin, Cabin]:
    host = User.objects.create_user(username="h@ex.com", email="h@ex.com", password="Password123")
    UserProfile.objects.create(
        user=host, email_normalized="h@ex.com", is_verified=True, is_host=True
    )
    guest = User.objects.create_user(username="g@ex.com", email="g@ex.com", password="Password123")
    UserProfile.objects.create(user=guest, email_normalized="g@ex.com", is_verified=True)

    c1 = Cabin.objects.create(
        host=host,
        status=CabinStatus.PUBLISHED,
        title="Alpha Fjord Cabin",
        region="Vestland",
        municipality="Aurland",
        cabin_type=CabinType.FJORD,
        amenities=["wifi", "sauna"],
        max_guests=4,
        min_nights=2,
        base_price_cents=12_000,
        cleaning_fee_cents=6_000,
        instant_book=True,
        pets_allowed=True,
    )
    c2 = Cabin.objects.create(
        host=host,
        status=CabinStatus.PUBLISHED,
        title="Beta Mountain Lodge",
        region="Innlandet",
        municipality="Trysil",
        cabin_type=CabinType.MOUNTAIN,
        amenities=["wifi", "sauna", "hot_tub"],
        max_guests=6,
        min_nights=2,
        base_price_cents=12_000,
        cleaning_fee_cents=6_000,
        instant_book=False,
        pets_allowed=False,
    )
    c3 = Cabin.objects.create(
        host=host,
        status=CabinStatus.DRAFT,
        title="Hidden Draft Cabin",
        region="Vestland",
        municipality="Voss",
        cabin_type=CabinType.FJORD,
        amenities=["wifi"],
        max_guests=4,
        min_nights=2,
        base_price_cents=10_000,
        cleaning_fee_cents=0,
    )
    # BR-REV-02: mean of [4, 5] = 4.5
    CabinReview.objects.create(
        cabin=c1, author=guest, rating=4, body="Great stay!", is_published=True
    )
    CabinReview.objects.create(
        cabin=c1, author=guest, rating=5, body="Loved it!", is_published=True
    )
    return guest, c1, c2, c3


@pytest.mark.django_db
def test_search_filters_sorting_and_date_availability(client: Client) -> None:
    guest, c1, c2, c3 = _setup_cabins()

    with clock.override_now(NOW):
        # Draft cabin never appears in search or detail
        all_res = client.get("/api/cabins")
        assert all_res.status_code == 200
        ids = [item["id"] for item in all_res.json()["items"]]
        assert c1.pk in ids and c2.pk in ids and c3.pk not in ids
        assert client.get(f"/api/cabins/{c3.pk}").status_code == 404

        # BR-SRC-01: All selected amenities must match
        am_res = client.get("/api/cabins?amenities=wifi,hot_tub")
        assert [i["id"] for i in am_res.json()["items"]] == [c2.pk]

        # BR-SRC-02: Ties break by cabin ID ascending
        tie_res = client.get("/api/cabins?sort=price_asc")
        assert [i["id"] for i in tie_res.json()["items"]] == sorted([c1.pk, c2.pk])

        # BR-REV-02: c1 has 4.5, c2 has null ("New")
        detail1 = client.get(f"/api/cabins/{c1.pk}").json()
        detail2 = client.get(f"/api/cabins/{c2.pk}").json()
        assert detail1["rating"] == 4.5
        assert detail2["rating"] is None

        # BR-SRC-03 & BR-SRC-05: Book c1 for Mar 10-12 -> excluded for Mar 10-12, free for Mar 12-14
        create_hold(
            HoldRequest(
                cabin=c1, guest=guest, check_in=date(2027, 3, 10), check_out=date(2027, 3, 12)
            )
        )
        overlap = client.get("/api/cabins?check_in=2027-03-10&check_out=2027-03-12")
        assert [i["id"] for i in overlap.json()["items"]] == [c2.pk]
        assert overlap.json()["items"][0]["stay_total_cents"] is not None

        checkout_day = client.get("/api/cabins?check_in=2027-03-12&check_out=2027-03-14")
        assert c1.pk in [i["id"] for i in checkout_day.json()["items"]]
