"""Apply due time-based booking transitions in bulk (`manage.py tick`)."""

from typing import Any

from django.core.management.base import BaseCommand

from apps.bookings.services.state_machine import evaluate_lazy_transitions


class Command(BaseCommand):
    help = "Evaluate and apply all due time-based booking state transitions."

    def handle(self, *args: Any, **options: Any) -> None:
        counts = evaluate_lazy_transitions()
        self.stdout.write(
            self.style.SUCCESS(
                f"Tick applied: expired_holds={counts['expired_holds']}, "
                f"expired_requests={counts['expired_requests']}, "
                f"completed={counts['completed']}"
            )
        )
