import os
import dj_database_url
from django.core.exceptions import ImproperlyConfigured
from csp.constants import SELF, NONE, NONCE
from decouple import Csv

from .base import *

DEBUG = False
SECRET_KEY = config("DJANGO_SECRET_KEY")
ALLOWED_HOSTS = config("ALLOWED_HOSTS", default=os.getenv("RENDER_EXTERNAL_HOSTNAME", ""), cast=Csv())
if not ALLOWED_HOSTS or "*" in ALLOWED_HOSTS or len(SECRET_KEY) < 50:
    raise ImproperlyConfigured("Set explicit hosts and a random secret of at least 50 characters.")
CSRF_TRUSTED_ORIGINS = config("CSRF_TRUSTED_ORIGINS", default="", cast=Csv())
DATABASES = {"default": dj_database_url.parse(config("DATABASE_URL"), conn_max_age=0)}
if not DATABASES["default"]["ENGINE"].endswith("postgresql"):
    raise ImproperlyConfigured("Production requires PostgreSQL.")
DATABASES["default"]["DISABLE_SERVER_SIDE_CURSORS"] = True
options = DATABASES["default"].setdefault("OPTIONS", {})
options.setdefault("sslmode", "require")
options.setdefault("connect_timeout", 8)
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = SECURE_SSL_REDIRECT = True
SECURE_HSTS_SECONDS = config("HSTS_SECONDS", cast=int, default=3600)
SECURE_HSTS_INCLUDE_SUBDOMAINS = config("HSTS_INCLUDE_SUBDOMAINS", cast=bool, default=False)
SECURE_HSTS_PRELOAD = config("HSTS_PRELOAD", cast=bool, default=False)
if os.getenv("RENDER") or config("TRUST_HTTPS_PROXY", default=False, cast=bool):
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
MIDDLEWARE.insert(1, "csp.middleware.CSPMiddleware")
CONTENT_SECURITY_POLICY = {"DIRECTIVES": {
    "default-src": [SELF], "base-uri": [SELF], "object-src": [NONE], "frame-ancestors": [NONE],
    "img-src": [SELF, "https://res.cloudinary.com", "https://api.cloudinary.com", "blob:", "data:"],
    "script-src": [SELF, NONCE], "connect-src": [SELF], "style-src": [SELF],
}}
if config("SENTRY_DSN", default=""):
    import sentry_sdk
    sentry_sdk.init(dsn=config("SENTRY_DSN"), send_default_pii=False)
