"""A rotating prompt and opt-in, read-time updates on individual posts."""
from datetime import date, datetime, time, timedelta

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import F, OuterRef, Subquery, Value
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from .context import spark_for
from .discovery import page_context
from .forms import TweetForm
from .models import PostWatch, Tweet
from .selectors import timeline, visible
from .services import back, mentions


@login_required
def parallel(request):
    """One visible answer per person per UTC day. No matching jobs or stored pairs."""
    from django.db.models import Max
    from django.db.models.functions import TruncDate
    from .services import object_id

    user = request.user
    today = timezone.localdate()
    start = timezone.make_aware(datetime.combine(today - timedelta(days=6), time.min))
    answers = visible(user, feed=True).filter(kind="post", tags__name="dailyspark", publish_at__gte=start)
    day = today
    try:
        selected = date.fromisoformat(request.GET.get("day", ""))
        if start.date() <= selected <= today:
            day = selected
    except ValueError:
        pass
    stamp = timezone.make_aware(datetime.combine(day, time.min))
    peers = answers.filter(publish_at__gte=stamp, publish_at__lt=stamp+timedelta(days=1)).exclude(user=user)
    candidates = peers.values("user_id").annotate(latest=Max("pk")).order_by("-latest")
    ids = [u["user_id"] for u in candidates[:40]]
    if request.GET.get("with"):
        peer_id = object_id(request.GET["with"])
        if not peers.filter(user_id=peer_id).exists():
            raise Http404
    else:
        peer_id = ids[0] if ids else None
    next_id = ids[(ids.index(peer_id)+1) % len(ids)] if peer_id in ids and len(ids)>1 else None
    paired = answers.filter(user_id__in=[user.pk, peer_id]).annotate(day=TruncDate("publish_at"))
    last = paired.values("day", "user_id").annotate(latest=Max("pk")).values("latest")
    rows = answers.filter(pk__in=last).select_related("user__profile")
    entries = {(post.publish_at.date(), post.user_id): post for post in rows}
    days = [today - timedelta(days=n) for n in range(7)]
    pairs = [(d, spark_for(d), entries.get((d, user.pk)), entries.get((d, peer_id))) for d in days
             if d == day or ((d, user.pk) in entries and (d, peer_id) in entries)]
    pairs.sort(key=lambda item: item[0] != day)
    return render(request, "community/parallel.html", {"pairs": pairs, "days": days, "day": day,
                  "today": today, "next_id": next_id})


class SparkAnswer(forms.Form):
    answer = forms.CharField(max_length=268, widget=forms.Textarea(attrs={
        "rows": 3, "placeholder": "Share your answer…", "aria-label": "Your answer",
    }))
    audience = forms.ChoiceField(choices=Tweet.AUDIENCES, widget=forms.Select(attrs={"aria-label": "Audience"}))


@login_required
def spark(request):
    user = request.user
    today = timezone.localdate()
    days = [today - timedelta(days=n) for n in reversed(range(7))]
    try:
        day = min(date.fromisoformat(request.GET.get("day", "")), today)
    except ValueError:
        day = today
    if day.year < 2000:
        day = today
    if day < days[0]:
        days = [day + timedelta(days=n) for n in range(7)]
    form = SparkAnswer(request.POST if request.method == "POST" else None)
    if request.method == "POST":
        if request.POST.get("day") != today.isoformat() or day != today:
            day = today
            form.add_error(None, "The prompt changed at midnight UTC. Check your answer before posting.")
        elif form.is_valid():
            post = TweetForm({"text": form.cleaned_data["answer"] + "\n#DailySpark",
                              "audience": form.cleaned_data["audience"]})
            if post.is_valid():
                with transaction.atomic():
                    answer = post.save(commit=False)
                    answer.user = user
                    answer.save()
                    mentions(answer)
                messages.success(request, "Answer shared")
                return redirect("spark")
            form.add_error("answer", post.errors.get("text", ["Check your answer."])[0])
    start = timezone.make_aware(datetime.combine(day, time.min))
    answers = timeline(user, feed=True).filter(
        kind="post", tags__name="dailyspark", publish_at__gte=start, publish_at__lt=start + timedelta(days=1))
    return render(request, "spark.html", {
        "form": form, "days": days, "day": day, "today": today, "prompt": spark_for(day),
        **page_context(request, answers),
    })


@login_required
@require_POST
def watch(request, pk):
    user = request.user
    if request.POST.get("enabled") == "1":
        post = get_object_or_404(visible(user).exclude(user=user), pk=pk, kind="post")
        PostWatch.objects.get_or_create(user=user, tweet=post)
        messages.success(request, "Following post")
    elif request.POST.get("enabled") == "0":
        PostWatch.objects.filter(user=user, tweet_id=pk).delete()
        messages.success(request, "Post unfollowed")
    else:
        raise Http404
    return back(request, fallback="updates")


@login_required
@require_POST
@transaction.atomic
def add_update(request, pk):
    root = get_object_or_404(Tweet.objects.select_for_update(), pk=pk, kind="post", user=request.user,
                             hidden=False, removed=False, publish_at__lte=timezone.now())
    form = TweetForm({"text": request.POST.get("text", ""), "audience": root.audience})
    if form.is_valid():
        update = form.save(commit=False)
        update.user = request.user
        update.kind = "update"
        update.reposted_from = root
        update.save()
        mentions(update)
        messages.success(request, "Update posted")
    else:
        from .views import tweet_detail
        return tweet_detail(request, pk, update_form=form)
    return redirect(reverse("tweet_detail", args=[pk]) + "#updates")


@login_required
def updates(request):
    user = request.user
    mine = request.GET.get("tab") == "mine"
    posts = visible(user, feed=not mine)
    parts = posts.filter(kind="update", reposted_from_id=OuterRef("pk")).order_by("-publish_at", "-pk")
    roots = posts.filter(kind="post").select_related("user__profile").annotate(
        latest=Subquery(parts.values("publish_at")[:1]),
        preview=Subquery(parts.values("text")[:1]),
    )
    if mine:
        roots = roots.filter(user=user, latest__isnull=False)
    else:
        roots = roots.filter(watchers__user=user).annotate(seen=F("watchers__seen_at"), watching=Value(True))
    roots = roots.order_by(F("latest").desc(nulls_last=True), "-pk")
    return render(request, "updates.html", {
        "mine": mine, "pages": Paginator(roots, 20).get_page(request.GET.get("page")),
    })
