import os

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "project1.settings")
from django.core.asgi import get_asgi_application

http_app = get_asgi_application()

from channels.auth import AuthMiddlewareStack
from channels.routing import ProtocolTypeRouter, URLRouter
from channels.security.websocket import AllowedHostsOriginValidator
from django.urls import path
from tweet.events import Activity

application = ProtocolTypeRouter({
    "http": http_app,
    "websocket": AllowedHostsOriginValidator(AuthMiddlewareStack(
        URLRouter([path("ws/activity/", Activity.as_asgi())])
    )),
})
