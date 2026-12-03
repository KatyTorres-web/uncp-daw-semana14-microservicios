"""
catalog-service: catálogo de productos de la florería. Valida el JWT emitido por auth-service.

Toda la configuración sensible llega por variables de entorno
(docker-compose: .env | Kubernetes: ConfigMap + Secret).
"""
import os
from datetime import timedelta
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def env_bool(nombre, defecto=False):
    return os.environ.get(nombre, str(defecto)).lower() in ("1", "true", "yes")


def env_list(nombre, defecto=""):
    return [v.strip() for v in os.environ.get(nombre, defecto).split(",") if v.strip()]


SERVICE_NAME = "catalog-service"
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "dev-catalog-cambiar")
DEBUG = env_bool("DJANGO_DEBUG", False)
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "*")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "catalog",
]

MIDDLEWARE = [
    "catalog.middleware.RequestIDMiddleware",   # X-Request-ID + métricas (primero)
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "catalog.middleware.JWTValidationMiddleware",  # valida el JWT del header Authorization
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "catalog_service.urls"
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [],
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
    ]},
}]
WSGI_APPLICATION = "catalog_service.wsgi.application"

# ---------------------------------------------------------------------------
# Base de datos PROPIA (database-per-service): catalog_db
# ---------------------------------------------------------------------------
if os.environ.get("DB_ENGINE") == "postgresql":
    DATABASES = {"default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.environ.get("DB_NAME"),
        "USER": os.environ.get("DB_USER"),
        "PASSWORD": os.environ.get("DB_PASSWORD"),
        "HOST": os.environ.get("DB_HOST"),
        "PORT": os.environ.get("DB_PORT", "5432"),
        "CONN_MAX_AGE": 60,
        "OPTIONS": {"connect_timeout": 3},
    }}
else:  # solo desarrollo local
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "db.sqlite3"}}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
]

LANGUAGE_CODE = "es"
TIME_ZONE = "America/Lima"
USE_I18N = True
USE_TZ = True
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ---------------------------------------------------------------------------
# DRF: la autenticación la resuelve JWTValidationMiddleware (no consulta la BD de auth)
# ---------------------------------------------------------------------------
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["catalog.authentication.JWTDesdeMiddleware"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticatedOrReadOnly"],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 10,
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "anon": os.environ.get("ANON_RATE", "30/minute"),
        "user": os.environ.get("USER_RATE", "120/minute"),
    },
}

# JWT: misma clave, emisor y audiencia que auth-service (llegan por Secret/ConfigMap)
JWT_SIGNING_KEY = os.environ.get("JWT_SIGNING_KEY", "dev-jwt-cambiar")
JWT_ISSUER = os.environ.get("JWT_ISSUER", "auth-service")
JWT_AUDIENCE = os.environ.get("JWT_AUDIENCE", "floreria")

# Comunicación inter-servicio (cliente HTTP con retries + timeout)
AUTH_SERVICE_URL = os.environ.get("AUTH_SERVICE_URL", "http://localhost:8001")
AUTH_TIMEOUT_CONNECT = float(os.environ.get("AUTH_TIMEOUT_CONNECT", "2"))
AUTH_TIMEOUT_READ = float(os.environ.get("AUTH_TIMEOUT_READ", "3"))
AUTH_MAX_RETRIES = int(os.environ.get("AUTH_MAX_RETRIES", "3"))

# ---------------------------------------------------------------------------
# Logs estructurados (JSON) con el X-Request-ID de cada petición
# ---------------------------------------------------------------------------
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {"request_id": {"()": "catalog.middleware.RequestIDLogFilter"}},
    "formatters": {"json": {"format": '{"time": "%(asctime)s", "level": "%(levelname)s", '
                                      '"service": "catalog-service", "request_id": "%(request_id)s", '
                                      '"logger": "%(name)s", "message": "%(message)s"}'}},
    "handlers": {"consola": {"class": "logging.StreamHandler", "formatter": "json", "filters": ["request_id"]}},
    "root": {"handlers": ["consola"], "level": os.environ.get("LOG_LEVEL", "INFO")},
    "loggers": {"django.request": {"handlers": ["consola"], "level": "ERROR", "propagate": False}},
}
