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
    "What’s something you made from scratch?", "What skill would you trade for a day?",
    "What’s a shortcut you wish you knew sooner?", "What would you build with a free weekend?",
    "Who deserves a little more credit?", "What did you change your mind about?",
    "What’s one thing worth slowing down for?",
    "What’s your favorite part of your morning?", "What’s something you learned by failing?",
    "What would you put in a time capsule?", "Which small habit stuck with you?",
    "What are you excited to try next?", "What’s one thing that feels like home?",
    "Which moment from this week would you keep?",
    "What’s a project you want to finish?", "What’s the last thing you fixed?",
    "What’s one question you wish people asked you?", "What’s a hidden gem in your city?",
    "What advice actually worked for you?", "Which photo tells a story from your week?",
    "What do you want to remember a year from now?",
)


def spark_for(day):
    return PROMPTS[(day.toordinal() - 1) % len(PROMPTS)]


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
        "spark": spark_for(timezone.localdate()),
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
