"""Django settings for the One Piece Card Collection Tracker.

Configuration comes from environment variables, loaded from a local `.env`
file when one exists. `.env.example` lists every variable with placeholders.
"""

import os
import sys
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(BASE_DIR / ".env")


def env_bool(name, default):
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


# Local development defaults to DEBUG on. Set DJANGO_DEBUG=False elsewhere.
DEBUG = env_bool("DJANGO_DEBUG", True)

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    if not DEBUG:
        raise ImproperlyConfigured("Set DJANGO_SECRET_KEY when DJANGO_DEBUG is off.")
    # Development-only fallback. Never used when DEBUG is off.
    SECRET_KEY = "django-insecure-local-development-only"

ALLOWED_HOSTS = [
    host.strip()
    for host in os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")
    if host.strip()
]


# Application definition

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "accounts",
    "catalog",
    "collection",
    "trading",
]

MIDDLEWARE = [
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
        "DIRS": [BASE_DIR / "templates"],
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


# Database
# IMMEDIATE makes every atomic block take SQLite's write lock before it reads,
# so overlapping trade actions wait for each other instead of racing (PRD Q1).
# transaction_mode needs Django 5.1 or newer.

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
        "OPTIONS": {
            "transaction_mode": "IMMEDIATE",
            "timeout": 20,
        },
        # Tests use a file, not an in-memory database, so the overlapping-request
        # tests' separate connections really share and lock one SQLite database
        # (PRD "Testing"). The file is git-ignored and deleted after each run.
        "TEST": {"NAME": BASE_DIR / "test_db.sqlite3"},
    }
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"


# Authentication

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LOGIN_URL = "accounts:login"
LOGIN_REDIRECT_URL = "collection:index"
LOGOUT_REDIRECT_URL = "accounts:login"


# Internationalization

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True


# Static files

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]


# Uploads: scan photos stay in memory and are discarded after the scan. The only
# handler never writes a temporary file, whatever the upload's size (PRD scan flow).

FILE_UPLOAD_HANDLERS = ["catalog.uploads.InMemoryOnlyUploadHandler"]


# Email: printed to the console. Password reset by email is out of scope.

MAILERS = {
    "default": {
        "BACKEND": "django.core.mail.backends.console.EmailBackend",
    },
}


# Providers. Each role is chosen explicitly; demo needs no keys. A real
# provider without its key shows a setup message and never falls back to demo.

CATALOG_PROVIDER = os.environ.get("CATALOG_PROVIDER", "demo").strip().lower()
TCGAPI_KEY = os.environ.get("TCGAPI_KEY", "").strip()
# demo, tcgapi, or failing (a local stub that fails every refresh, for outage checks).
PRICING_PROVIDER = os.environ.get("PRICING_PROVIDER", "demo").strip().lower()
VISION_PROVIDER = os.environ.get("VISION_PROVIDER", "demo").strip().lower()
XAI_API_KEY = os.environ.get("XAI_API_KEY", "").strip()

# Optional live thumbnails (LC-07), off by default. When on, live search results
# and the confirm page load each printing's own image straight from the catalog's
# image host. Nothing is downloaded or stored. Display permission is unconfirmed
# (LC-06), so turn it on only for local review.
LIVE_CARD_THUMBNAILS = env_bool("LIVE_CARD_THUMBNAILS", False)

# Automated tests never use the local .env's providers or keys, so a live .env
# can't send test images or searches to a real service. A test that needs a
# provider or key sets it with override_settings and mocks the network.
TESTING = len(sys.argv) > 1 and sys.argv[1] == "test"
if TESTING:
    CATALOG_PROVIDER = PRICING_PROVIDER = VISION_PROVIDER = "demo"
    TCGAPI_KEY = XAI_API_KEY = ""
    LIVE_CARD_THUMBNAILS = False
