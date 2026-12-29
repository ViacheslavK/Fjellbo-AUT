"""Database connection hooks for SQLite safety (no WAL for PythonAnywhere)."""

from typing import Any

from django.db.backends.signals import connection_created


def _configure_sqlite(sender: Any, connection: Any, **kwargs: Any) -> None:
    if connection.vendor == "sqlite":
        with connection.cursor() as cursor:
            cursor.execute("PRAGMA busy_timeout = 20000;")
            cursor.execute("PRAGMA foreign_keys = ON;")


def register_db_signals() -> None:
    connection_created.connect(_configure_sqlite, dispatch_uid="fjellbo_sqlite_pragmas")
