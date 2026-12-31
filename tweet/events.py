from asgiref.sync import async_to_sync
from channels.generic.websocket import AsyncJsonWebsocketConsumer
from channels.layers import get_channel_layer
from django.conf import settings

from .models import Alert


class Activity(AsyncJsonWebsocketConsumer):
    """Send invalidation signals only. Reads always go through authorized HTTP views."""
    async def connect(self):
        if not self.scope["user"].is_authenticated:
            await self.close()
            return
        self.group = f"activity.{self.scope['user'].pk}"
        await self.channel_layer.group_add(self.group, self.channel_name)
        await self.accept()

    async def disconnect(self, code):
        if hasattr(self, "group"):
            await self.channel_layer.group_discard(self.group, self.channel_name)

    async def refresh(self, event):
        await self.send_json({"refresh": True})


def ping(user_id):
    async_to_sync(get_channel_layer().group_send)(f"activity.{user_id}", {"type": "refresh"})


def dispatch(pk):
    alert = Alert.objects.select_related("user__profile").filter(pk=pk).first()
    if alert:
        ping(alert.user_id)
        if settings.REDIS_URL and alert.user.profile.email_alerts:
            from .tasks import email_alert
            email_alert.delay(pk)
