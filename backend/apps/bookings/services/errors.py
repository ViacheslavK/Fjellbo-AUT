"""Domain exception hierarchy for booking services."""


class DomainError(Exception):
    """Base domain error carrying a stable error code and HTTP status."""

    http_status: int = 400
    code: str = "domain_error"

    def __init__(
        self,
        message: str,
        *,
        code: str | None = None,
        http_status: int | None = None,
    ) -> None:
        super().__init__(message)
        if code is not None:
            self.code = code
        if http_status is not None:
            self.http_status = http_status


class ValidationDomainError(DomainError):
    """Raised when business input violates numeric or rule constraints (HTTP 422)."""

    http_status = 422
    code = "validation_error"


class ConflictDomainError(DomainError):
    """Raised on state-transition or availability conflicts (HTTP 409)."""

    http_status = 409
    code = "conflict"


class DatesUnavailableError(ConflictDomainError):
    """Raised when requested nights overlap existing BookedNight or blocked nights (BR-BKG-07)."""

    code = "dates_unavailable"


class InvalidTransitionError(ConflictDomainError):
    """Raised when a booking state transition is not permitted (BR-BKG-10)."""

    code = "invalid_transition"
