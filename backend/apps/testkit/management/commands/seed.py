"""Populate the deterministic Fjellbo seed dataset (`manage.py seed`)."""

from typing import Any

from django.core.management.base import BaseCommand

from apps.testkit.services.seed import reset_and_seed


class Command(BaseCommand):
    help = "Reset and populate the deterministic Fjellbo seed dataset."

    def handle(self, *args: Any, **options: Any) -> None:
        counts = reset_and_seed()
        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded Fjellbo: users={counts['users']}, cabins={counts['cabins']}, "
                f"bookings={counts['bookings']}, reviews={counts['reviews']}"
            )
        )
