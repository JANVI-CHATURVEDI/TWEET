from allauth.account.adapter import get_adapter
from project1.worker import app
from django.db import transaction
from django.utils import timezone

from .models import Alert, Tweet
from .selectors import visible
from .services import mentions, notify


@app.task
@transaction.atomic
def publish_alerts():
    posts = Tweet.objects.filter(alerts_pending=True, publish_at__lte=timezone.now()).order_by(
        "publish_at", "pk").select_for_update(skip_locked=True)[:100]
    for post in posts:
        if visible(post.user).filter(pk=post.pk).exists():
            if post.kind in ("quote", "inspired"):
                action = "was inspired by your post" if post.kind == "inspired" else "quoted your post"
                notify(post.user, post.reposted_from.user, action, post)
            mentions(post)
        post.alerts_pending = False
        post.save(update_fields=["alerts_pending"])


@app.task(autoretry_for=(OSError,), retry_backoff=True, max_retries=3)
def email_alert(pk):
    alert = Alert.objects.filter(pk=pk, read=False, user__profile__email_alerts=True,
                                 user__profile__quiet=False, user__is_active=True).select_related("user").first()
    if alert and alert.user.emailaddress_set.filter(verified=True, email=alert.user.email).exists():
        get_adapter().render_mail("tweet/email/activity", alert.user.email, {}).send()
