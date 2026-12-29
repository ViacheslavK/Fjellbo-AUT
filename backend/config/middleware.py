"""Request-scoped middleware for request IDs, structured access logs, and testkit hooks."""

import hmac
import logging
import time
import uuid
from collections.abc import Callable

from django.conf import settings
from django.http import HttpRequest, HttpResponse, JsonResponse

from config import clock
from config.logging import request_id_var

logger = logging.getLogger("fjellbo.http")


def is_testkit_authorized(request: HttpRequest) -> bool:
    """Return True iff TESTKIT_ENABLED is true and X-Testkit-Token matches."""
    if not settings.TESTKIT_ENABLED:
        return False
    provided = request.headers.get("X-Testkit-Token", "")
    expected: str = settings.TESTKIT_TOKEN
    if not expected or not provided:
        return False
    return hmac.compare_digest(provided, expected)


class RequestContextMiddleware:
    """Attach X-Request-ID, handle testkit request headers, and log JSON access records."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        req_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        req_token = request_id_var.set(req_id)
        clock_token = None
        start = time.monotonic()

        try:
            if is_testkit_authorized(request):
                test_now_header = request.headers.get("X-Test-Now")
                if test_now_header:
                    try:
                        parsed = clock.parse_iso_datetime(test_now_header.strip())
                    except ValueError:
                        response: HttpResponse = JsonResponse(
                            {
                                "code": "invalid_test_now",
                                "message": "Invalid X-Test-Now ISO-8601 timestamp.",
                                "request_id": req_id,
                            },
                            status=400,
                        )
                        response["X-Request-ID"] = req_id
                        return response
                    clock_token = clock.set_override(parsed)

                chaos_response = self._apply_chaos(request, req_id)
                if chaos_response is not None:
                    chaos_response["X-Request-ID"] = req_id
                    return chaos_response

            response = self.get_response(request)
            response["X-Request-ID"] = req_id
            return response
        finally:
            duration_ms = round((time.monotonic() - start) * 1000, 2)
            user = getattr(request, "user", None)
            is_auth = getattr(user, "is_authenticated", False)
            user_id = getattr(user, "pk", None) if is_auth else None
            resp_obj = locals().get("response")
            status_code = resp_obj.status_code if isinstance(resp_obj, HttpResponse) else 500
            logger.info(
                "http_request",
                extra={
                    "user_id": user_id,
                    "method": request.method,
                    "route": request.path,
                    "status": status_code,
                    "duration_ms": duration_ms,
                },
            )
            if clock_token is not None:
                clock.reset_override(clock_token)
            request_id_var.reset(req_token)

    def _apply_chaos(self, request: HttpRequest, req_id: str) -> HttpResponse | None:
        chaos_header = request.headers.get("X-Test-Chaos", "").strip()
        if not chaos_header:
            return None
        for directive in chaos_header.split(","):
            part = directive.strip()
            if part.startswith("latency="):
                try:
                    delay_ms = max(0, min(int(part.split("=", 1)[1]), 30_000))
                except ValueError:
                    continue
                time.sleep(delay_ms / 1000.0)
            elif part.startswith("status="):
                try:
                    code = int(part.split("=", 1)[1])
                except ValueError:
                    continue
                if 400 <= code <= 599:
                    return JsonResponse(
                        {
                            "code": "test_chaos",
                            "message": f"Injected chaos HTTP {code}.",
                            "request_id": req_id,
                        },
                        status=code,
                    )
        return None
