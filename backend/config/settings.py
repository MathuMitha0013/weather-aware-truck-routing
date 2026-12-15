"""Django settings for Weather-Aware Truck Routing backend."""

from __future__ import annotations

from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent
ROOT_DIR = BASE_DIR.parent

env = environ.Env(
    DJANGO_DEBUG=(bool, True),
    DJANGO_SECRET_KEY=(str, "dev-insecure-secret-key-change-in-production"),
    ALLOWED_HOSTS=(list, ["localhost", "127.0.0.1"]),
    CORS_ALLOWED_ORIGINS=(list, ["http://localhost:5173", "http://127.0.0.1:5173"]),
    MAPBOX_TOKEN=(str, ""),
    ORS_API_KEY=(str, ""),
    ORS_PROFILE=(str, "driving-hgv"),
    TRUCK_SPEED_FACTOR=(float, 1.0),
    REDIS_URL=(str, ""),
    OPENMETEO_FORECAST_DAYS=(int, 16),
    PROVIDER_CACHE_TTL_S=(int, 1800),
    PROVIDER_TIMEOUT_S=(float, 12.0),
)

# Read optional .env from repo root or backend directory
for candidate in (ROOT_DIR / ".env", BASE_DIR / ".env"):
    if candidate.exists():
        environ.Env.read_env(str(candidate))
        break

SECRET_KEY = env("DJANGO_SECRET_KEY")
DEBUG = env("DJANGO_DEBUG")
ALLOWED_HOSTS = env("ALLOWED_HOSTS")

INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.staticfiles",
    "corsheaders",
    "rest_framework",
    "apps.trips.apps.TripsConfig",
]

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.middleware.common.CommonMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

# No relational database required; keep minimal SQLite only if needed by Django internals
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }
}

REDIS_URL = env("REDIS_URL").strip()
if REDIS_URL:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": REDIS_URL,
            "TIMEOUT": env("PROVIDER_CACHE_TTL_S"),
        }
    }
else:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "weather-truck-routing",
            "TIMEOUT": env("PROVIDER_CACHE_TTL_S"),
        }
    }

CORS_ALLOWED_ORIGINS = env("CORS_ALLOWED_ORIGINS")
CORS_ALLOW_ALL_ORIGINS = DEBUG and not CORS_ALLOWED_ORIGINS

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_PERMISSION_CLASSES": [],
    "UNAUTHENTICATED_USER": None,
}

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = False
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

# App-specific configuration
MAPBOX_TOKEN = env("MAPBOX_TOKEN").strip()
ORS_API_KEY = env("ORS_API_KEY").strip()
ORS_PROFILE = env("ORS_PROFILE").strip() or "driving-hgv"
TRUCK_SPEED_FACTOR = env("TRUCK_SPEED_FACTOR")
OPENMETEO_FORECAST_DAYS = env("OPENMETEO_FORECAST_DAYS")
PROVIDER_CACHE_TTL_S = env("PROVIDER_CACHE_TTL_S")
PROVIDER_TIMEOUT_S = env("PROVIDER_TIMEOUT_S")
