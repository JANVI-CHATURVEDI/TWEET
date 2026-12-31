import os
from decouple import config

if config("DJANGO_ENV", default="production" if os.getenv("RENDER") else "development") == "development":
    from .environments.development import *
else:
    from .environments.production import *
