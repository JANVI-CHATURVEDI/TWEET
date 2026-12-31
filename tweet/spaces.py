from datetime import timedelta

from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Exists, OuterRef
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache

from .events import ping
from .models import BoardItem, Follow, GroupMessage, Membership, Space
from .selectors import excluded_ids, people, timeline, visible
from .services import object_id


def memberships(user, kind):
    return Membership.objects.filter(user=user, space__kind=kind, space__owner__is_active=True).exclude(
        space__owner__in=excluded_ids(user))


def wake(space, sender):
    ids = space.members.filter(joined=True).exclude(user=sender).exclude(
        user__in=excluded_ids(sender)).values_list("user_id", flat=True)
    for pk in ids:
        transaction.on_commit(lambda target=pk: ping(target), robust=True)


def invite(space, user, handle):
    peer = people(user).exclude(pk=user.pk).filter(username__iexact=handle.strip().lstrip("@")).first()
    if not peer or peer.email.endswith("@studio.tweet.invalid") or (
        not peer.profile.allow_requests and not Follow.objects.filter(user=peer, target=user, accepted=True).exists()
    ):
        return "Can't invite that handle. Check the spelling and their message settings."
    if space.members.count() >= 12:
        return "Up to 12 people can join, including pending invitations."
    _, new = space.members.get_or_create(user=peer)
    if not new:
        return "That person is already a member or has an invitation."
    return ""


@never_cache
@login_required
@transaction.atomic
def spaces(request, kind):
    user = request.user
    error = ""
    links = memberships(user, kind).select_related("space__owner").order_by("-space__updated_at")
    if request.method == "POST":
        name = request.POST.get("name", "").strip()
        if not 1 <= len(name) <= 55:
            error = "Choose a name up to 55 characters."
        elif Space.objects.filter(owner=user, kind=kind).count() >= 10:
            error = "You can own ten at a time."
        else:
            space = Space.objects.create(owner=user, kind=kind, name=name)
            Membership.objects.create(space=space, user=user, joined=True)
            return redirect("space", pk=space.pk)
    if kind == "chat":
        unread = GroupMessage.objects.filter(space_id=OuterRef("space_id"), pk__gt=OuterRef("last_read"),
                                              sender__is_active=True).exclude(sender=user).exclude(sender__in=excluded_ids(user))
        links = links.annotate(unread=Exists(unread))
    return render(request, "community/spaces.html", {"kind": kind, "error": error,
                  "links": Paginator(links, 25).get_page(request.GET.get("page"))})


@never_cache
@login_required
@transaction.atomic
def space_detail(request, pk):
    user = request.user
    rooms = Space.objects.filter(owner__is_active=True).exclude(owner__in=excluded_ids(user))
    if request.method == "POST":
        rooms = rooms.select_for_update()
    space = get_object_or_404(rooms, pk=pk)
    link = get_object_or_404(space.members, user=user)
    owner = space.owner_id == user.pk
    index = "groups" if space.kind == "chat" else "boards"
    error = ""
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "leave" and not owner:
            link.delete()
            return redirect(index)
        if not link.joined:
            if action != "join":
                raise Http404
            link.joined = True
            link.save(update_fields=["joined"])
            return redirect("space", pk=pk)
        if action == "delete" and owner:
            space.delete()
            return redirect(index)
        if action == "invite" and owner:
            error = invite(space, user, request.POST.get("handle", ""))
        elif action == "remove" and owner:
            get_object_or_404(space.members.exclude(user=user), pk=object_id(request.POST.get("member"))).delete()
        elif action == "unpin" and space.kind == "board":
            items = space.items if owner else space.items.filter(saved_by=user)
            get_object_or_404(items, pk=object_id(request.POST.get("item"))).delete()
        elif action == "send" and space.kind == "chat":
            text = request.POST.get("text", "").strip()
            if not 1 <= len(text) <= 1200:
                error = "Write a message of up to 1,200 characters."
            elif space.messages.filter(sender=user, created_at__gte=timezone.now()-timedelta(minutes=1)).count() >= 30:
                error = "Take a moment before sending more messages."
            else:
                space.messages.create(sender=user, text=text)
                space.save(update_fields=["updated_at"])
                wake(space, user)
        elif action == "unsend" and space.kind == "chat":
            get_object_or_404(space.messages, pk=object_id(request.POST.get("message")), sender=user).delete()
            wake(space, user)
        else:
            raise Http404
        if not error:
            return redirect("space", pk=pk)
    ctx = {"room": space, "owner": owner, "joined": link.joined, "index": index, "error": error}
    if link.joined:
        members = space.members.filter(user__is_active=True).exclude(user__in=excluded_ids(user))
        ctx["members"] = (members if owner else members.filter(joined=True)).select_related("user")
        if space.kind == "chat":
            rows = space.messages.filter(sender__is_active=True).exclude(sender__in=excluded_ids(user)).select_related(
                "sender__profile").order_by("-pk")
            page = Paginator(rows, 35).get_page(request.GET.get("page"))
            items = list(page)
            if page.number == 1 and items and items[0].pk > link.last_read:
                space.members.filter(pk=link.pk, last_read__lt=items[0].pk).update(last_read=items[0].pk)
            ctx.update(items=items[::-1], history=page)
            if request.headers.get("X-Tweet") == "1":
                response = render(request, "community/messages.html", ctx)
                response["X-Group-Log"] = "1"
                return response
        else:
            items = space.items.filter(tweet__in=visible(user, feed=True), saved_by__is_active=True).exclude(
                saved_by__in=excluded_ids(user)).select_related("saved_by").order_by("-pk")
            page = Paginator(items, 20).get_page(request.GET.get("page"))
            posts = timeline(user, feed=True).in_bulk([item.tweet_id for item in page])
            for item in page:
                item.visible_post = posts.get(item.tweet_id)
            page.object_list = [item for item in page if item.visible_post]
            ctx["items"] = page
    return render(request, "community/space.html", ctx)

@login_required
@never_cache
@transaction.atomic
def save_to_board(request, pk):
    user = request.user
    post = get_object_or_404(visible(user), pk=pk)
    boards = Space.objects.filter(kind="board", members__user=user, members__joined=True,
                                  owner__is_active=True).exclude(owner__in=excluded_ids(user))
    error = ""
    if request.method == "POST":
        if "board" in request.POST:
            room = get_object_or_404(boards.select_for_update(), pk=object_id(request.POST.get("board")))
        else:
            name = request.POST.get("name", "").strip()
            if not 1 <= len(name) <= 55 or boards.filter(owner=user).count() >= 10:
                error = "Use a name of 1–55 characters. You can own up to ten boards."
            else:
                room = Space.objects.create(owner=user, kind="board", name=name)
                Membership.objects.create(space=room, user=user, joined=True)
        if not error:
            _, created = BoardItem.objects.get_or_create(space=room, tweet=post, defaults={"saved_by": user})
            if created:
                room.save(update_fields=["updated_at"])
            return redirect("space", pk=room.pk)
    return render(request, "community/save.html", {"post": post, "error": error,
                  "boards": boards.order_by("-updated_at")})
