"""Tests for testkit startup safety guard (Section 7)."""

import pytest
from django.core.exceptions import ImproperlyConfigured

from apps.testkit.apps import validate_testkit_config


@pytest.mark.parametrize("bad_token", ["", "   ", "changeme", "default", "secret", "short"])
def test_testkit_refuses_empty_or_default_token_when_enabled(bad_token: str) -> None:
    with pytest.raises(ImproperlyConfigured):
        validate_testkit_config(enabled=True, token=bad_token)


def test_testkit_allows_empty_token_when_disabled() -> None:
    validate_testkit_config(enabled=False, token="")


def test_testkit_accepts_strong_token_when_enabled() -> None:
    validate_testkit_config(enabled=True, token="local-dev-token-987654321")
