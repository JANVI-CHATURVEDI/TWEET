import json

from allauth.account.internal.flows.reauthentication import STATE_SESSION_KEY
from allauth.account.utils import get_next_redirect_url
from django.conf import settings
from django.http import QueryDict
from django.urls import reverse
from django.utils import timezone

PROMPTS = (
    "What made you smile today?", "What are you learning right now?",
    "Which place would you visit twice?", "What song is on repeat?",
    "What’s a tiny win you’re proud of?", "What would you tell your younger self?",
    "What’s the best thing you read this week?",
)
NAV = [
    ("tweet_list", "Home", "home", "/tweet/"),
    ("explore", "Explore", "compass", "/tweet/explore/"),
    ("inbox", "Messages", "mail", "/tweet/messages/"),
    ("alerts", "Notifications", "bell", "/tweet/alerts/"),
    ("bookmarks", "Bookmarks", "bookmark", "/tweet/bookmarks/"),
    ("drafts", "Drafts", "draft", "/tweet/drafts/"),
    ("analytics", "Analytics", "analytics", "/tweet/analytics/"),
    ("settings", "Settings", "settings", "/tweet/settings/"),
]


def navigation(request):
    return {
        "google_enabled": settings.GOOGLE_ENABLED,
        "auth_preview": settings.DEBUG,
        "smtp_delivery": settings.EMAIL_BACKEND == "django.core.mail.backends.smtp.EmailBackend",
        "app_navigation": NAV,
        "spark": PROMPTS[timezone.localdate().weekday()],
    }


def verifying_account_deletion(request):
    close_path = reverse("close_account")
    if get_next_redirect_url(request) != close_path:
        return False
    state = request.session.get(STATE_SESSION_KEY, {})
    suspended = json.loads(state.get("request", "{}"))
    if suspended.get("path") != close_path:
        return False
    return QueryDict(suspended["POST"]).get("mode") == "delete"
