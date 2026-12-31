from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.db import transaction
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from .forms import CommentForm
from .models import Bookmark, Choice, Comment, CreatorTopic, Follow, Like, PostWatch, Report, Tweet, Vote
from .selectors import following, people, replies, timeline, visible
from .services import back, notify, object_id


@login_required
@require_POST
@transaction.atomic
def relationship(request, pk, action):
    user = request.user
    if pk == user.pk:
        raise Http404
    # Lock in a consistent order for simultaneous follow/block requests.
    list(User.objects.select_for_update().filter(pk__in=[pk, user.pk]).order_by("pk"))
    candidates = User.objects if action in ("unblock", "unmute", "uncircle") else people(user)
    target = get_object_or_404(candidates, pk=pk)
    if action == "follow":
        link, new = Follow.objects.get_or_create(user=user, target=target, defaults={"accepted": not target.profile.private})
        if new:
            notify(user, target, "followed you" if link.accepted else "requested to follow you")
    elif action == "unfollow":
        Follow.objects.filter(user=user, target=target).delete()
    elif action in ["accept", "decline", "remove"]:
        link = get_object_or_404(Follow, user=target, target=user, accepted=action == "remove")
        if action == "accept":
            link.accepted = True
            link.save()
            notify(user, target, "accepted your follow request")
        else:
            link.delete()
    elif action in ["mute", "unmute", "block", "unblock", "circle", "uncircle"]:
        relation = {"mute": user.profile.muted, "block": user.profile.blocked,
                    "circle": user.profile.circle}[action.removeprefix("un")]
        if action.startswith("un"):
            relation.remove(target)
        else:
            relation.add(target)
        if action == "block":
            Follow.objects.filter(user__in=[user, target], target__in=[user, target]).delete()
            CreatorTopic.objects.filter(user__in=[user, target], creator__in=[user, target]).delete()
            PostWatch.objects.filter(user=user, tweet__user=target).delete()
            PostWatch.objects.filter(user=target, tweet__user=user).delete()
            user.profile.circle.remove(target)
            target.profile.circle.remove(user)
            return redirect("settings")
    else:
        raise Http404
    return back(request)


@login_required
@require_POST
@transaction.atomic
def react(request, pk, action):
    user = request.user
    post = get_object_or_404(visible(user).select_for_update(of=("self",)), pk=pk)
    enabled = request.POST.get("enabled")
    active = True
    if action in ("like", "bookmark"):
        model = Like if action == "like" else Bookmark
        records = model.objects.filter(user=user, tweet=post)
        active = enabled == "1" if enabled is not None else not records.exists()
        if active:
            record, created = model.objects.get_or_create(user=user, tweet=post)
            if action == "like" and created:
                notify(user, post.user, "liked your post", post)
            if action == "bookmark" and request.POST.get("collection"):
                record.collection = request.POST["collection"].strip()[:50] or "Saved"
                record.save()
        else:
            records.delete()
    elif action == "repost":
        if post.kind != "post":
            raise Http404
        copies = Tweet.objects.filter(user=user, reposted_from=post, kind="repost")
        active = enabled == "1" if enabled is not None else not copies.filter(removed=False).exists()
        if active:
            copy, created = Tweet.objects.get_or_create(user=user, reposted_from=post, kind="repost", defaults={"text": ""})
            if copy.removed:
                copy.removed = False
                copy.save(update_fields=["removed"])
            if created:
                notify(user, post.user, "reposted your post", post)
        else:
            copies.update(removed=True)
    elif action == "pin" and post.user == user:
        user.profile.pinned = None if user.profile.pinned_id == pk else post
        user.profile.save(update_fields=["pinned"])
    elif action == "vote":
        choice = get_object_or_404(Choice, tweet=post, pk=object_id(request.POST.get("choice")))
        Vote.objects.get_or_create(tweet=post, user=user, defaults={"choice": choice})
    else:
        raise Http404
    if request.headers.get("X-Tweet") and action in ("like", "repost", "bookmark"):
        current = timeline(user).get(pk=pk)
        return JsonResponse({"active": active, "hearts": current.hearts, "shares": current.shares})
    return back(request)


@login_required
@require_POST
@transaction.atomic
def comment_action(request, pk, action):
    comment = get_object_or_404(replies(request.user), pk=pk, tweet__in=visible(request.user))
    if action == "like":
        if request.POST.get("enabled") == "1":
            _, created = Comment.likes.through.objects.get_or_create(comment=comment, user=request.user)
            if created:
                notify(request.user, comment.user, "liked your reply", comment.tweet)
        else:
            comment.likes.remove(request.user)
    elif comment.user == request.user and action == "delete":
        comment.delete()
    elif comment.user == request.user and action == "edit":
        form = CommentForm(request.POST, instance=comment)
        if form.is_valid():
            form.save()
        else:
            messages.error(request, "Replies need 1–200 characters.")
    else:
        raise Http404
    page = request.GET.get("page", "1")
    query = {"page": page} if page != "1" and len(page) <= 9 and page.isdecimal() else None
    anchor = "comments" if action == "delete" else f"comment-{pk}"
    return redirect(reverse("tweet_detail", args=[comment.tweet_id], query=query, fragment=anchor))


@login_required
def report(request, kind, pk):
    post = comment = None
    if kind == "post":
        post = get_object_or_404(visible(request.user), pk=pk)
        target = post.user
    elif kind == "comment":
        comment = get_object_or_404(replies(request.user), pk=pk, tweet__in=visible(request.user))
        target = comment.user
    elif kind == "profile":
        target = get_object_or_404(people(request.user), pk=pk)
    else:
        raise Http404
    if request.user == target:
        raise Http404
    reason = request.POST.get("reason", "").strip()
    if 1 <= len(reason) <= 500:
        with transaction.atomic():
            User.objects.select_for_update().get(pk=request.user.pk)
            reports = Report.objects.filter(user=request.user, target=target, tweet=post, comment=comment, status="open")
            new = not reports.exists()
            if new:
                Report.objects.create(user=request.user, target=target, tweet=post, comment=comment, reason=reason)
        if new:
            messages.success(request, "Your report was sent to the moderation team.")
        else:
            messages.info(request, "Your report is already awaiting review.")
        return redirect("tweet_list")
    return render(request, "social/report.html", {"target": target, "reason": reason})


@login_required
def bookmarks(request):
    saved = Bookmark.objects.filter(user=request.user)
    collection = request.GET.get("collection", "")
    query = request.GET.get("q", "").strip()
    posts = timeline(request.user).filter(saves__in=saved.filter(collection=collection) if collection else saved)
    from .discovery import page_context
    return render(request, "social/bookmarks.html", {
        **page_context(request, posts.filter(text__icontains=query)),
        "collections": saved.values_list("collection", flat=True).distinct(),
        "collection": collection, "query": query,
    })
