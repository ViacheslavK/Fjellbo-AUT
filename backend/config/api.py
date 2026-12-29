"""Main Django Ninja API entrypoint, unified error shape, and /api/health."""

from typing import Any

from django.conf import settings
from django.db import connection
from django.http import HttpRequest, HttpResponse
from ninja import NinjaAPI, Schema
from ninja.errors import AuthenticationError, HttpError, ValidationError

from config.logging import request_id_var


class ErrorResponse(Schema):
    code: str
    message: str
    fields: dict[str, list[str]] | None = None
    request_id: str


class HealthResponse(Schema):
    status: str
    version: str
    db_engine: str


api = NinjaAPI(
    title="Fjellbo API",
    version=settings.APP_VERSION,
    urls_namespace="api",
)


def _error_payload(
    *,
    code: str,
    message: str,
    fields: dict[str, list[str]] | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "code": code,
        "message": message,
        "request_id": request_id_var.get(),
    }
    if fields:
        payload["fields"] = fields
    return payload


@api.exception_handler(HttpError)
def handle_http_error(request: HttpRequest, exc: HttpError) -> HttpResponse:
    code = f"http_{exc.status_code}"
    return api.create_response(
        request,
        _error_payload(code=code, message=str(exc.message)),
        status=exc.status_code,
    )


@api.exception_handler(AuthenticationError)
def handle_auth_error(request: HttpRequest, exc: AuthenticationError) -> HttpResponse:
    return api.create_response(
        request,
        _error_payload(code="unauthenticated", message="Authentication required."),
        status=401,
    )


@api.exception_handler(ValidationError)
def handle_validation_error(request: HttpRequest, exc: ValidationError) -> HttpResponse:
    fields: dict[str, list[str]] = {}
    for err in exc.errors:
        loc = err.get("loc", ())
        key = ".".join(str(part) for part in loc[1:]) if len(loc) > 1 else "non_field"
        fields.setdefault(key, []).append(str(err.get("msg", "Invalid value")))
    return api.create_response(
        request,
        _error_payload(
            code="validation_error",
            message="Request validation failed.",
            fields=fields,
        ),
        status=422,
    )


@api.exception_handler(Exception)
def handle_unexpected_error(request: HttpRequest, exc: Exception) -> HttpResponse:
    return api.create_response(
        request,
        _error_payload(code="internal_error", message="An unexpected error occurred."),
        status=500,
    )


@api.get("/health", response=HealthResponse, tags=["system"])
def health(request: HttpRequest) -> HealthResponse:
    """Return service health, version, and active database engine."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
    return HealthResponse(
        status="ok",
        version=settings.APP_VERSION,
        db_engine=connection.vendor,
    )
