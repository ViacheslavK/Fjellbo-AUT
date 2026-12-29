from django.apps import AppConfig
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured


def validate_testkit_config(*, enabled: bool, token: str) -> None:
    """Refuse to start if testkit is enabled with an empty or default token."""
    if not enabled:
        return
    cleaned = token.strip()
    if not cleaned or cleaned.lower() in settings.TESTKIT_FORBIDDEN_TOKENS or len(cleaned) < 12:
        raise ImproperlyConfigured(
            "TESTKIT_ENABLED=true requires a non-default TESTKIT_TOKEN of at least 12 characters."
        )


class TestkitConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.testkit"

    def ready(self) -> None:
        validate_testkit_config(
            enabled=settings.TESTKIT_ENABLED,
            token=settings.TESTKIT_TOKEN,
        )
