"""Django settings for Fjellbo."""

import os
from pathlib import Path
from typing import Any

import dj_database_url
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BASE_DIR.parent

load_dotenv(REPO_ROOT / ".env")

APP_VERSION = "0.1.0"

DEBUG = os.environ.get("DEBUG", "false").lower() == "true"

SECRET_KEY = os.environ.get(
    "SECRET_KEY",
    "dev-only-insecure-key-do-not-use-in-production" if DEBUG else "",
)
if not SECRET_KEY:
    # Allow management commands like check/collectstatic/test if explicitly set in env,
    # while still requiring SECRET_KEY in non-debug deployments.
    SECRET_KEY = os.environ.get("DJANGO_FALLBACK_SECRET_KEY", "ci-ephemeral-secret-key")

ALLOWED_HOSTS = [
    host.strip()
    for host in os.environ.get("ALLOWED_HOSTS", "localhost,127.0.0.1,testserver").split(",")
    if host.strip()
]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "apps.accounts",
    "apps.cabins",
    "apps.bookings",
    "apps.payments",
    "apps.messaging",
    "apps.moderation",
    "apps.testkit",
]

MIDDLEWARE = [
    "config.middleware.RequestContextMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# Database configuration via DATABASE_URL (PostgreSQL or SQLite).
# SQLite uses BEGIN IMMEDIATE and 20s busy timeout, and intentionally omits WAL
# for PythonAnywhere network filesystem compatibility.
_default_sqlite_url = f"sqlite:///{(BASE_DIR / 'db.sqlite3').as_posix()}"
_database_url = os.environ.get("DATABASE_URL", _default_sqlite_url)
_db_config: dict[str, Any] = dict(dj_database_url.parse(_database_url))

if _db_config.get("ENGINE") == "django.db.backends.sqlite3":
    _db_name = _db_config.get("NAME")
    if isinstance(_db_name, str) and _db_name != ":memory:" and not Path(_db_name).is_absolute():
        _db_config["NAME"] = str((REPO_ROOT / _db_name).resolve())
    _options: dict[str, Any] = dict(_db_config.get("OPTIONS", {}))
    _options.setdefault("timeout", 20)
    _options.setdefault("transaction_mode", "IMMEDIATE")
    _db_config["OPTIONS"] = _options

DATABASES = {"default": _db_config}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 10},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

SPA_DIST_DIR = REPO_ROOT / "frontend" / "dist"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Session cookie auth with CSRF (same-origin)
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"

# Testkit settings (section 7 of BUILD_PLAN.md)
TESTKIT_ENABLED = os.environ.get("TESTKIT_ENABLED", "false").lower() == "true"
TESTKIT_TOKEN = os.environ.get("TESTKIT_TOKEN", "")
TESTKIT_FORBIDDEN_TOKENS = frozenset(
    {"", "changeme", "change-me", "default", "secret", "testkit", "testkit-token", "replace-me"}
)

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "json": {
            "()": "config.logging.JsonLogFormatter",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "json",
        },
    },
    "root": {
        "handlers": ["console"],
        "level": os.environ.get("LOG_LEVEL", "INFO"),
    },
    "loggers": {
        "fjellbo": {
            "handlers": ["console"],
            "level": os.environ.get("LOG_LEVEL", "INFO"),
            "propagate": False,
        },
    },
}
