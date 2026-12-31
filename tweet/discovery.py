from datetime import timedelta

from django.contrib.auth.decorators import login_required
from django.contrib.postgres.search import SearchQuery, SearchVector
from django.core import signing
from django.core.paginator import Paginator
from django.db import connection
from django.db.models import Case, Count, Exists, F, OuterRef, Q, Value, When
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .models import CreatorTopic, Follow, Impression, Tag, Tweet
from .selectors import excluded_ids, following, people, timeline, unread_updates, visible


def page_context(request, posts, *, ranked=False):
    params = request.GET.copy()
    if ranked:
        page = Paginator(posts, 50).get_page(request.GET.get("page"))
        return {"tweets": page, "pages": page}
    cursor = params.pop("cursor", [None])[-1]
    if cursor:
        try:
            date, pk = signing.loads(cursor, salt="tweets", max_age=86400)
            posts = posts.filter(Q(publish_at__lt=date) | Q(publish_at=date, pk__lt=pk))
        except signing.BadSignature:
            pass
    items = list(posts[:51])
    next_url = ""
    if len(items) > 50:
        last = items[49]
        params["cursor"] = signing.dumps([last.publish_at.isoformat(), last.pk], salt="tweets")
        next_url = "?" + params.urlencode()
    return {"tweets": items[:50], "next_url": next_url}


def discover(user):
    recent = visible(user, feed=True).filter(publish_at__gte=timezone.now()-timedelta(days=7))
    trends = list(Tag.objects.filter(tweets_tag_set__in=recent).annotate(
        n=Count("tweets_tag_set")).order_by("-n", "name")[:6])
    suggested = people(user).exclude(pk=user.pk).exclude(pk__in=Follow.objects.filter(user_id=user.pk).values('target_id')).exclude(
        pk__in=excluded_ids(user, muted=True)).filter(is_staff=False).order_by("-date_joined")[:4]
    return {"trends": trends, "suggestions": suggested}


def feed(request):
    user = request.user
    query = request.GET.get("q", "").strip()[:120]
    if request.resolver_match.url_name == "tweet_list" and request.GET.get("feed") == "anonymous" and not query:
        from .unsaid import unsaid

        return unsaid(request, home=True)
    explore = not user.is_authenticated or request.resolver_match.url_name == "explore" or bool(query)
    mode = request.GET.get("feed", "new" if explore else "for-you")
    if mode not in {"new", "trending", "for-you", "following", "gallery", "articles"} or (
            not user.is_authenticated and mode in {"for-you", "following"}):
        mode = "new"
    posts = timeline(user, feed=True)
    data = discover(user)
    if user.is_authenticated and not explore:
        data["new_updates"] = unread_updates(user).exists()
    if explore and user.is_authenticated:
        data["topics"] = user.profile.topics.order_by("name")
    if query:
        term = query.lstrip("@#")
        if not term:
            posts = posts.none()
        elif query.startswith("#"):
            posts = posts.filter(tags__name__iexact=term)
        elif query.startswith("@"):
            posts = posts.filter(user__username__icontains=term)
        elif connection.vendor == "postgresql":
            posts = posts.alias(document=SearchVector("text", "article__title", config="simple")).filter(
                Q(document=SearchQuery(term, config="simple")) | Q(user__username__icontains=term) | Q(text__icontains=term))
        else:
            posts = posts.filter(Q(text__icontains=term) | Q(user__username__icontains=term) |
                                 Q(article__title__icontains=term))
        data["matches"] = people(user).filter(username__icontains=term)[:5] if term else []
        if user.is_authenticated:
            past = request.session.get("recent", [])
            if not past or past[0] != query:
                request.session["recent"] = [query] + [s for s in past if s != query][:6]
        mode = "new"
    ranked = False
    if mode == "articles":
        posts = posts.filter(article__isnull=False)
    elif mode == "gallery":
        posts = posts.exclude(photo__isnull=True).exclude(photo="").exclude(kind="repost")
    elif mode == "following":
        creator_topics = CreatorTopic.objects.filter(user_id=user.pk, creator_id=OuterRef("user_id"),
                                                   tag__tweets_tag_set=OuterRef("pk"))
        posts = posts.filter(Q(user_id__in=following(user)) | Exists(creator_topics))
    elif mode in ["for-you", "trending"]:
        ranked = True
        today = timezone.now()
        freshness = Case(When(publish_at__gt=today-timedelta(hours=24), then=12),
                         When(publish_at__gt=today-timedelta(days=7), then=4), default=0)
        score = F("hearts") + 2*F("responses") + 3*F("shares") + freshness
        if mode == "trending":
            posts = posts.filter(publish_at__gte=today-timedelta(days=7))
        elif user.is_authenticated:
            interests = Tag.objects.filter(Q(tweets_tag_set__likes__user=user) | Q(subscribers__user=user))
            related = Tweet.tags.through.objects.filter(tweet_id=OuterRef("pk"), tag__in=interests)
            seen = Impression.objects.filter(tweet_id=OuterRef("pk"), user=user, day=timezone.localdate())
            score -= Case(When(Exists(seen), then=8), default=0)
            score += Case(When(user_id__in=following(user), then=6), default=0)
            score += Case(When(Exists(related), then=4), default=0)
        posts = posts.annotate(rank=score).order_by("-rank", "-publish_at", "-pk")
    return render(request, "tweet_list.html", {
        **data, **page_context(request, posts, ranked=ranked),
        "explore": explore, "mode": mode, "search_query": query,
        "recent": request.session.get("recent", []) if explore and not query else [],
    })


@require_POST
def clear_search(request):
    request.session.pop("recent", None)
    return redirect("explore")


def suggestions(request):
    term = request.GET.get("q", "")[:50].lstrip("#@")
    if not term:
        return JsonResponse({"items": []})
    tags = Tag.objects.filter(name__istartswith=term, tweets_tag_set__in=visible(request.user)).distinct()
    users = people(request.user).filter(username__istartswith=term)
    return JsonResponse({"items": ["@"+p.username for p in users[:5]] + ["#"+tag.name for tag in tags[:5]]})
