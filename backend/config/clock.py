"""Single source of time for Fjellbo.

All application code must call `config.clock.now()` instead of
`datetime.now()` or `django.utils.timezone.now()`.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar, Token
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

OSLO_TZ = ZoneInfo("Europe/Oslo")

_now_override: ContextVar[datetime | None] = ContextVar("fjellbo_now_override", default=None)


def now() -> datetime:
    """Return the current timezone-aware UTC datetime (or active test override)."""
    override = _now_override.get()
    if override is not None:
        return override
    return datetime.now(UTC)


def oslo_now() -> datetime:
    """Return the current datetime in Europe/Oslo timezone."""
    return now().astimezone(OSLO_TZ)


def oslo_today() -> date:
    """Return the current calendar date in Europe/Oslo timezone."""
    return oslo_now().date()


def parse_iso_datetime(value: str) -> datetime:
    """Parse an ISO-8601 timestamp string into a timezone-aware UTC datetime."""
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def set_override(dt: datetime | None) -> Token[datetime | None]:
    """Set a per-context clock override. Always pair with `reset_override`."""
    if dt is not None and dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return _now_override.set(dt.astimezone(UTC) if dt is not None else None)


def reset_override(token: Token[datetime | None]) -> None:
    """Restore the previous clock override."""
    _now_override.reset(token)


@contextmanager
def override_now(dt: datetime) -> Iterator[None]:
    """Temporarily override `clock.now()` within a context."""
    token = set_override(dt)
    try:
        yield
    finally:
        reset_override(token)
