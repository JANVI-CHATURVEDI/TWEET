"""Visibility rules shared by timelines, details, notifications and the API."""
from allauth.account.models import EmailAddress
from django.contrib.auth.models import User
from django.db.models import Count, Exists, F, IntegerField, OuterRef, Prefetch, Q, Subquery, Value
from django.db.models.functions import Coalesce
from django.utils import timezone

from .models import Bookmark, Choice, Comment, Follow, Like, PostWatch, Profile, Revision, Tweet, Vote


def excluded_ids(user, *, muted=False):
    if not user.is_authenticated:
        return User.objects.none().values("id")
    hidden = Q(profile__blocked=user) | Q(blocked_by__user=user)
    if muted:
        hidden |= Q(muted_by__user=user)
    return User.objects.filter(hidden).values("id")


def people(user):
    # New signups stay out of profiles, suggestions and messages until verified.
    # Existing accounts without allauth email records retain access.
    addresses = EmailAddress.objects.filter(user_id=OuterRef("pk"))
    return (User.objects.filter(is_active=True)
            .filter(~Exists(addresses) | Exists(addresses.filter(verified=True)))
            .exclude(pk__in=excluded_ids(user)).select_related("profile"))


def following(user):
    return Follow.objects.filter(user_id=user.pk, accepted=True).values("target_id")


def published(user, *, feed=False):
    now = timezone.now()
    posts = Tweet.objects.filter(user__is_active=True, hidden=False, removed=False, publish_at__lte=now).filter(
        Q(expires_at__isnull=True) | Q(expires_at__gt=now)
    )
    if not user.is_authenticated:
        return posts.filter(audience="public", user__profile__private=False)
    posts = posts.exclude(user_id__in=excluded_ids(user, muted=feed))
    public = Q(user__profile__private=False, audience="public")
    followers = Q(user_id__in=following(user), audience__in=["public", "followers"])
    circle = Q(audience="circle", user_id__in=Profile.objects.filter(circle=user).values("user_id"))
    posts = posts.filter(Q(user=user) | public | followers | circle)
    if feed:
        for word in user.profile.muted_words.split(","):
            if word.strip():
                posts = posts.exclude(text__icontains=word.strip())
    return posts


def visible(user, *, feed=False):
    # References point to a root post. Orphaned and inaccessible originals stay hidden.
    posts = published(user, feed=feed)
    return posts.filter(Q(kind="post") | Q(reposted_from_id__in=posts.filter(kind="post").values("pk")))


def replies(user):
    return Comment.objects.filter(hidden=False, user__is_active=True).exclude(user_id__in=excluded_ids(user))


def unread_updates(user):
    return visible(user, feed=True).filter(
        kind="update", reposted_from__watchers__user=user,
        publish_at__gt=F("reposted_from__watchers__seen_at"),
    )


def total(rows):
    counts = rows.filter(tweet_id=OuterRef("pk")).order_by().values("tweet_id").annotate(n=Count("pk"))
    return Coalesce(Subquery(counts.values("n"), output_field=IntegerField()), 0)


def timeline(user, *, feed=False):
    posts = visible(user, feed=feed)
    reposts = published(user, feed=feed).filter(kind="repost")
    counts = reposts.filter(reposted_from_id=OuterRef("pk")).values("reposted_from_id").annotate(n=Count("pk"))
    responses = published(user, feed=feed).filter(kind="inspired", reposted_from_id=OuterRef("pk"))
    posts = posts.select_related("showcase", "article", "resource", "user__profile", "reposted_from__user__profile").defer(
        "article__body", "resource__data"
    ).annotate(
        hearts=total(Like.objects.filter(user__in=people(user))), responses=total(replies(user)),
        has_inspired=Exists(responses),
        shares=Coalesce(Subquery(counts.values("n")), 0),
        edited=Exists(Revision.objects.filter(tweet_id=OuterRef("pk"))),
    )
    if user.is_authenticated:
        posts = posts.annotate(
            watching=Exists(PostWatch.objects.filter(user=user, tweet_id=OuterRef("pk"))),
            liked=Exists(Like.objects.filter(user=user, tweet_id=OuterRef("pk"))),
            saved=Exists(Bookmark.objects.filter(user=user, tweet_id=OuterRef("pk"))),
            shared=Exists(reposts.filter(user=user, reposted_from_id=OuterRef("pk"))),
            voted=Exists(Vote.objects.filter(user=user, tweet_id=OuterRef("pk"))),
        )
    choices = Choice.objects.annotate(score=Count("votes")).order_by("pk")
    return posts.prefetch_related("attachments", Prefetch("choices", queryset=choices)).order_by("-publish_at", "-pk")
