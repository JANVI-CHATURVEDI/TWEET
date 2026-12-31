from datetime import timedelta

from django.contrib.auth.decorators import login_required
from django.db.models import Count, F
from django.shortcuts import render
from django.utils import timezone
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .models import Comment, Follow, Impression, Like, Tag, Tweet
from .selectors import timeline, visible


@login_required
def analytics(request):
    days = 30 if request.GET.get("days") == "30" else 7
    today = timezone.localdate()
    start = today - timedelta(days=days - 1)
    user = request.user
    posts = visible(user).filter(user=user)
    if request.GET.get("period") == "year":
        annual = posts.filter(publish_at__year=today.year).exclude(kind="repost")
        tags = Tag.objects.filter(tweets_tag_set__in=annual).annotate(
            n=Count("tweets_tag_set")).order_by("-n", "name")[:5]
        best = timeline(user).filter(pk__in=annual).annotate(
            score=F("hearts")+2*F("responses")+3*F("shares")).order_by("-score", "-pk")[:3]
        return render(request, "social/analytics.html", {
            "year": today.year, "topics": tags, "tweets": best,
            "stats": {"Posts": annual.count(), "Active days": annual.dates("publish_at", "day").count(),
                      "Readers": Impression.objects.filter(tweet__in=annual, day__year=today.year)
                      .values("user_id").distinct().count()},
        })
    likes = Like.objects.filter(tweet__in=posts, created_at__date__gte=start).count()
    replies = Comment.objects.filter(tweet__in=posts, created_at__date__gte=start, hidden=False).count()
    shares = Tweet.objects.filter(kind="repost", removed=False, hidden=False,
                                  reposted_from__in=posts, created_at__date__gte=start).count()
    views = Impression.objects.filter(tweet__in=posts, day__gte=start)
    count = views.count()
    gained = Follow.objects.filter(target=user, accepted=True, created_at__date__gte=start).count()
    stats = {"Total posts": posts.count(), "New followers": gained, "Daily views": count,
             "Likes": likes, "Replies": replies, "Reposts": shares,
             "Engagement": f"{100 * (likes+replies+shares) / count:.1f}%" if count else "—"}
    series = dict(views.values_list("day").annotate(n=Count("pk")))
    chart = [(start+timedelta(days=i), series.get(start+timedelta(days=i), 0)) for i in range(days)]
    best = timeline(user).filter(user=user).annotate(
        score=F("hearts")+F("shares")+F("responses")).order_by("-score", "-pk")[:3]
    return render(request, "social/analytics.html", {
        "stats": stats, "chart": chart, "peak": max(series.values(), default=1), "tweets": best, "days": days,
    })


@api_view(["GET"])
def api_feed(request):
    posts = timeline(request.user, feed=True).order_by("-pk")
    before = request.GET.get("before")
    if before and before.isdecimal() and len(before) < 19:
        posts = posts.filter(pk__lt=int(before))
    rows = list(posts[:26])
    return Response({
        "results": [{"id": p.pk, "author": p.user.username, "text": p.text if p.kind != "repost" else "",
                     "kind": p.kind, "original": p.reposted_from_id, "published": p.publish_at,
                     "likes": p.hearts, "replies": p.responses, "reposts": p.shares} for p in rows[:25]],
        "before": rows[24].pk if len(rows) > 25 else None,
    })
