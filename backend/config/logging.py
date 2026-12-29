"""Structured JSON logging and request-ID context management."""

import json
import logging
from contextvars import ContextVar
from typing import Any

from config import clock

request_id_var: ContextVar[str] = ContextVar("fjellbo_request_id", default="")

_EXTRA_KEYS = ("user_id", "route", "status", "duration_ms", "event", "method")


class JsonLogFormatter(logging.Formatter):
    """Emit structured JSON log records without leaking secrets."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": clock.now().isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": getattr(record, "request_id", "") or request_id_var.get(),
        }
        for key in _EXTRA_KEYS:
            value = getattr(record, key, None)
            if value is not None:
                payload[key] = value
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)
