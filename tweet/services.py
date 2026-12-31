import re
from django.contrib.auth.models import User
from django.db import transaction
from django.db.models.functions import Lower
from django.http import Http404
from django.shortcuts import redirect
from django.utils.http import url_has_allowed_host_and_scheme

from .models import Alert
from .selectors import people, visible


def object_id(value):
    if not value or len(value) > 19 or not value.isdecimal() or not 0 < int(value) < 2**63:
        raise Http404
    return int(value)


def back(request, fallback="tweet_list"):
    url = request.POST.get("next") or request.META.get("HTTP_REFERER", "")
    if url_has_allowed_host_and_scheme(url, {request.get_host()}, require_https=request.is_secure()):
        return redirect(url)
    return redirect(fallback)


def notify(actor, recipient, action, tweet=None):
    if actor == recipient or not recipient.is_active or recipient.profile.quiet:
        return
    if not people(recipient).filter(pk=actor.pk).exists() or recipient.profile.muted.filter(pk=actor.pk).exists():
        return
    if tweet and not visible(recipient).filter(pk=tweet.pk).exists():
        return
    alert = Alert.objects.create(actor=actor, user=recipient, action=action, tweet=tweet)
    from .events import dispatch
    transaction.on_commit(lambda: dispatch(alert.pk), robust=True)


def mentions(tweet):
    names = {name.lower() for name in re.findall(r"(?<!\w)@([\w+-]+(?:\.[\w+-]+)*)", tweet.text)}
    for recipient in people(tweet.user).alias(handle=Lower("username")).filter(handle__in=names):
        notify(tweet.user, recipient, "mentioned you", tweet)
