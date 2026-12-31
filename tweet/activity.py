from django.core.exceptions import ValidationError
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Case, Exists, OuterRef, Q, Value, When
from django.http import Http404, HttpResponse, HttpResponseBadRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from .events import ping
from .forms import Picture
from .models import Alert, Conversation, Follow, Message
from .selectors import excluded_ids, people, unread_updates, visible
from .services import notify, object_id


def notifications(user):
    return user.alerts.exclude(actor_id__in=excluded_ids(user, muted=True)).filter(
        actor__is_active=True).filter(Q(tweet=None) | Q(tweet__in=visible(user)))


@login_required
def alerts(request):
    user = request.user
    rows = notifications(user)
    category = request.GET.get("type")
    ordering = ("-pk",)
    if category == "priority":
        rows = rows.filter(read=False).annotate(priority=Case(
            When(action="sent you a message", then=Value(0)),
            When(Q(action__startswith="mentioned") | Q(action="replied to you"), then=Value(1)),
            When(action__in=("requested to follow you", "accepted your follow request",
                             "was inspired by your post", "quoted your post"), then=Value(2)),
            default=Value(3),
        ))
        ordering = ("priority", "-pk")
    elif category == "unread":
        rows = rows.filter(read=False)
    elif category == "mentions":
        rows = rows.filter(action__startswith="mentioned")
    if request.method == "POST":
        if request.POST.get("alert"):
            rows = rows.filter(pk=object_id(request.POST["alert"]))
        rows.update(read=True)
        return redirect(f"{request.path}?type=priority" if category == "priority" else "alerts")
    return render(request, "social/alerts.html", {
        "new_updates": unread_updates(user).exists(),
        "alerts": Paginator(rows.select_related("actor__profile").order_by(*ordering), 30).get_page(request.GET.get("page")),
        "pending": Follow.objects.filter(target=user, accepted=False).select_related("user__profile"),
    })


def rooms(user):
    eligible = people(user)
    return Conversation.objects.filter(Q(first=user) | Q(second=user), first__in=eligible, second__in=eligible)


@never_cache
@login_required
def status(request):
    user = request.user
    if user.profile.show_presence:
        cache.set(f"online:{user.pk}", True, 65)
    unread = Message.objects.filter(room__in=rooms(user), read=False).exclude(sender=user).count()
    return JsonResponse({"alerts": notifications(user).filter(read=False).count(), "messages": unread})


@login_required
def inbox(request):
    query = request.GET.get("q", "").strip()[:100]
    unseen = Message.objects.filter(room_id=OuterRef("pk"), read=False).exclude(sender=request.user)
    threads = rooms(request.user).select_related("first__profile", "second__profile").annotate(
        unread=Exists(unseen)).order_by("-updated_at")
    if query:
        threads = threads.filter(Q(first__username__icontains=query) | Q(second__username__icontains=query))
    page = Paginator(threads, 40).get_page(request.GET.get("page"))
    for room in page:
        room.peer = room.second if room.first == request.user else room.first
    return render(request, "social/inbox.html", {"rooms": page, "query": query})


def pair(user, peer):
    if user == peer:
        raise Http404
    first, second = sorted([user.pk, peer.pk])
    return {"first_id": first, "second_id": second}


@login_required
@transaction.atomic
def chat(request, pk):
    user = request.user
    peer = get_object_or_404(people(user), pk=pk)
    keys = pair(user, peer)
    room = Conversation.objects.select_for_update().filter(**keys).first()
    friend = Follow.objects.filter(user=peer, target=user, accepted=True).exists()
    allowed = bool(room or friend or peer.profile.allow_requests)
    error = ""
    if request.method == "POST":
        if not allowed:
            raise Http404
        if room and not room.accepted:
            if room.initiator == user:
                raise Http404
            if ("accept" in request.POST) == ("decline" in request.POST):
                return HttpResponseBadRequest("Choose Accept or Decline for this message request.")
            if "decline" in request.POST:
                room.delete()
                return redirect("inbox")
            room.accepted = True
            room.save()
        else:
            if "accept" in request.POST or "decline" in request.POST:
                return redirect("chat", pk)
            text = request.POST.get("text", "").strip()
            try:
                photo = Picture(local=True).clean(request.FILES.get("photo"))
            except ValidationError as exc:
                error = exc.messages[0]
                photo = None
            if not error and (text or photo) and len(text) <= 2000:
                if not room:
                    room, created = Conversation.objects.get_or_create(**keys, defaults={"initiator": user, "accepted": friend})
                    if not created:
                        return redirect("chat", pk)
                msg = Message(room=room, sender=user, text=text)
                if photo:
                    msg.image = photo.read()
                    msg.image_type = photo.content_type
                msg.save()
                room.save(update_fields=["updated_at"])
                notify(user, peer, "sent you a message")
            else:
                error = error or "Write up to 2,000 characters or add a picture."
        if not error:
            transaction.on_commit(lambda: ping(pk), robust=True)
            return redirect("chat", pk)
    items = Message.objects.none()
    if room:
        items = room.messages.defer("image").order_by("-pk")
        if room.accepted:
            items.filter(sender=peer, read=False).update(read=True)
    page = Paginator(items, 40).get_page(request.GET.get("page"))
    return render(request, "social/conversation.html" if request.headers.get("X-Tweet") else "social/chat.html", {
        "items": page, "room": room, "peer": peer, "allowed": allowed, "error": error,
        "online": peer.profile.show_presence and cache.get(f"online:{peer.pk}"),
        "typing": room and room.accepted and cache.get(f"typing:{room.pk}:{pk}"),
    })


@login_required
@require_POST
def typing(request, pk):
    room = get_object_or_404(rooms(request.user), pk=pk, accepted=True)
    cache.set(f"typing:{pk}:{request.user.pk}", True, 4)
    return HttpResponse(status=204)


@login_required
@never_cache
def message_image(request, pk):
    message = get_object_or_404(Message, pk=pk, room__in=rooms(request.user), room__accepted=True)
    if not message.image:
        raise Http404
    return HttpResponse(bytes(message.image), content_type=message.image_type)


@login_required
@require_POST
@transaction.atomic
def delete_message(request, pk):
    room = get_object_or_404(rooms(request.user).select_for_update(), messages__pk=pk, messages__sender=request.user)
    item = get_object_or_404(Message, room=room, pk=pk, sender=request.user)
    peer = room.second_id if room.first_id == request.user.pk else room.first_id
    if room.accepted:
        item.delete()
    else:
        # Withdrawing the only request also clears its pending conversation.
        room.delete()
    return redirect("chat", peer)
