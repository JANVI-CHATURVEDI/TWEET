import dj_database_url
from django.core.management.utils import get_random_secret_key
from .base import *

DEBUG = True
if not EMAIL_HOST:
    EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
LOCAL_IMAGE_UPLOADS = config('LOCAL_IMAGE_UPLOADS', default=True, cast=bool)
INSTALLED_APPS = ["daphne", *INSTALLED_APPS]
SECRET_KEY = config("DJANGO_SECRET_KEY", default="") or get_random_secret_key()
ALLOWED_HOSTS = ["localhost", "127.0.0.1", "[::1]"]
DATABASES = {"default": dj_database_url.parse(
    config("DATABASE_URL", default="") or f"sqlite:///{BASE_DIR / 'local.sqlite3'}"
)}
if DATABASES["default"]["ENGINE"].endswith("postgresql"):
    DATABASES["default"]["DISABLE_SERVER_SIDE_CURSORS"] = True
    if DATABASES["default"]["HOST"].endswith(".pooler.supabase.com"):
        options = DATABASES["default"].setdefault("OPTIONS", {})
        options.setdefault("sslmode", "require")
        options.setdefault("connect_timeout", 10)
