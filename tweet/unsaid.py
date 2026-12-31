from datetime import timedelta
from io import BytesIO

from cloudinary.utils import private_download_url
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Exists, OuterRef, Prefetch, Q, Subquery
from django.db.models.functions import Coalesce
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from PIL import Image, ImageOps

from .forms import Picture
from .images import local_image, local_response, store_image
from .models import Echo, Whisper, WhisperChoice, WhisperReply
from .selectors import excluded_ids, unread_updates
from .services import object_id


def visible_notes(user):
    return Whisper.objects.filter(author__is_active=True, hidden=False).exclude(
        author__in=excluded_ids(user, muted=True)
    )


def render_notes(notes, echoes, replies, user):
    total_replies = replies.filter(note_id=OuterRef("pk")).order_by().values("note_id").annotate(
        count=Count("pk")
    ).values("count")
    choices = WhisperChoice.objects.annotate(score=Count("votes", filter=Q(votes__in=echoes))).order_by("pk")
    return notes.annotate(
        reply_count=Coalesce(Subquery(total_replies), 0),
        like_count=Count("echoes", filter=Q(echoes__in=echoes.filter(liked=True))),
    ).select_related("author").prefetch_related(
        Prefetch("choices", queryset=choices),
        Prefetch("echoes", queryset=echoes.filter(
            Q(reader=user) | Q(note__author=user, offered=True)
        ).select_related("reader"), to_attr="personal"),
    ).order_by("-pk")


def annotate_note(note, user):
    note.own = note.author_id == user.pk
    note.mine = next((echo for echo in note.personal if echo.reader_id == user.pk), None)
    note.connections = [echo for echo in note.personal if echo.offered] if note.own else []
    note.connection = note.author if note.mine and note.mine.accepted and not note.own else None


def upload_note_photo(upload):
    photo = Picture().clean(upload)
    if not photo:
        return None
    if getattr(photo.image, "is_animated", False):
        raise ValidationError("Choose a still photo for your anonymous note.")
    try:
        photo.seek(0)
        with Image.open(photo) as original:
            original.thumbnail((1600, 1600))
            pixels = ImageOps.exif_transpose(original).convert("RGBA")
            # A new pixel-only image drops EXIF, GPS, comments and file names.
            clean = Image.new("RGBA", pixels.size)
            clean.paste(pixels)
            output = BytesIO()
            clean.save(output, format="WEBP", quality=86)
        if output.tell() > 5 * 1024 * 1024:
            raise ValidationError("Choose a smaller photo.")
        upload = SimpleUploadedFile("note.webp", output.getvalue(), content_type="image/webp")
        clean.format = "WEBP"
        upload.image = clean
        return store_image(upload, private=True)
    except (OSError, ValueError) as exc:
        raise ValidationError("We couldn’t read that photo.") from exc


def write_note(request, notes):
    text = request.POST.get("text", "").strip()
    labels = [label.strip() for label in request.POST.getlist("choice") if label.strip()]
    alt = request.POST.get("alt", "").strip()
    if not 1 <= len(text) <= 280:
        return "Write between 1 and 280 characters."
    if labels and (not 2 <= len(labels) <= 4 or len({label.casefold() for label in labels}) != len(labels)
                   or any(len(label) > 80 for label in labels)):
        return "Use two to four different options, up to 80 characters each."
    if len(alt) > 240:
        return "Keep the photo description to 240 characters."
    if notes.filter(author=request.user, created_at__gt=timezone.now()-timedelta(days=1)).count() >= 5:
        return "You can post five anonymous notes in 24 hours."
    try:
        photo = upload_note_photo(request.FILES.get("photo"))
    except ValidationError as exc:
        return exc.messages[0]
    note = Whisper.objects.create(author=request.user, text=text, photo=photo, alt=alt if photo else "")
    WhisperChoice.objects.bulk_create([WhisperChoice(note=note, label=label) for label in labels])
    return ""


def change_note(request, note, echoes, action):
    user = request.user
    if action in ("like", "unlike", "save", "unsave"):
        field = "liked" if action in ("like", "unlike") else "saved"
        if action in ("like", "save"):
            echo, _ = Echo.objects.get_or_create(note=note, reader=user, defaults={"liked": False})
            setattr(echo, field, True)
            echo.save(update_fields=[field])
        else:
            Echo.objects.filter(note=note, reader=user).update(**{field: False})
    elif action == "vote":
        choice = get_object_or_404(note.choices, pk=object_id(request.POST.get("choice")))
        echo, _ = Echo.objects.get_or_create(note=note, reader=user, defaults={"liked": False})
        if not echo.choice_id:
            echo.choice = choice
            echo.save(update_fields=["choice"])
    elif note.author_id == user.pk:
        if action == "delete":
            note.delete()
        elif action == "edit":
            text = request.POST.get("text", "").strip()
            if not 1 <= len(text) <= 280:
                return "Write between 1 and 280 characters."
            if text != note.text:
                note.text, note.edited_at = text, timezone.now()
                note.save(update_fields=["text", "edited_at"])
        elif action in ("accept", "dismiss"):
            echo = get_object_or_404(echoes, pk=object_id(request.GET.get("echo")), note=note, offered=True)
            echo.accepted = action == "accept"
            echo.offered = echo.accepted
            echo.save(update_fields=["accepted", "offered"])
        else:
            raise Http404
    elif action == "report":
        note.flagged = True
        note.save(update_fields=["flagged"])
        messages.success(request, "Sent for review")
    elif action == "undo":
        # Keep independent saves and votes when removing the previous reaction and connection.
        echoes.filter(note=note, reader=user).update(liked=False, offered=False, accepted=False)
    elif action in ("relate", "offer", "disconnect"):
        echo, _ = Echo.objects.get_or_create(note=note, reader=user, defaults={"liked": False})
        if action == "relate":
            echo.liked = True
            echo.save(update_fields=["liked"])
        elif action == "offer":
            echo.offered = True
            echo.save(update_fields=["offered"])
        else:
            echo.offered = echo.accepted = False
            echo.save(update_fields=["offered", "accepted"])
    else:
        raise Http404
    return ""


def change_reply(request, note, replies, action):
    user = request.user
    if action == "reply":
        text = request.POST.get("reply_text", "").strip()
        if not 1 <= len(text) <= 200:
            return "Write a reply between 1 and 200 characters."
        if WhisperReply.objects.filter(author=user, created_at__gte=timezone.now()-timedelta(minutes=1)).count() >= 8:
            return "Give it a moment before posting another reply."
        parent = request.POST.get("parent")
        if parent:
            parent = get_object_or_404(replies, pk=object_id(parent))
        WhisperReply.objects.create(note=note, author=user, parent=parent or None, text=text)
        return ""
    reply = get_object_or_404(replies, pk=object_id(request.POST.get("reply")))
    if action == "like_reply":
        reply.likes.add(user)
    elif action == "unlike_reply":
        reply.likes.remove(user)
    elif action == "report_reply" and reply.author_id != user.pk:
        reply.flagged = True
        reply.save(update_fields=["flagged"])
        messages.success(request, "Sent for review")
    elif action == "delete_reply" and reply.author_id == user.pk:
        reply.delete()
    elif action == "edit_reply" and reply.author_id == user.pk:
        text = request.POST.get("reply_text", "").strip()
        if not 1 <= len(text) <= 200:
            return "Write a reply between 1 and 200 characters."
        if text != reply.text:
            reply.text, reply.edited_at = text, timezone.now()
            reply.save(update_fields=["text", "edited_at"])
    else:
        raise Http404
    return ""


def reply_page(request, replies, hidden):
    viewer_likes = WhisperReply.likes.through.objects.filter(whisperreply_id=OuterRef("pk"), user=request.user)
    visible_parent = replies.filter(pk=OuterRef("parent_id"))
    items = replies.select_related("author__profile").annotate(
        liked=Exists(viewer_likes), parent_visible=Exists(visible_parent),
        hearts=Count("likes", filter=Q(likes__is_active=True) & ~Q(likes__in=hidden)),
    ).order_by("-pk")
    return Paginator(items, 20).get_page(request.GET.get("page"))


def notes_redirect(home):
    if home:
        return redirect(reverse("tweet_list", query={"feed": "anonymous"}))
    return redirect("unsaid")


@never_cache
@login_required
@transaction.atomic
def unsaid(request, pk=None, *, home=False):
    user = request.user
    hidden = excluded_ids(user, muted=True)
    notes = visible_notes(user)
    replies = WhisperReply.objects.filter(author__is_active=True, hidden=False).exclude(author__in=hidden)
    echoes = Echo.objects.filter(reader__is_active=True).exclude(reader__in=hidden)
    error = ""
    action = request.POST.get("action")
    if request.method == "POST":
        if not pk and action == "write":
            error = write_note(request, notes)
            if not error:
                return notes_redirect(home)
        else:
            target = pk if pk is not None else object_id(request.POST.get("note"))
            note = get_object_or_404(notes.select_for_update(), pk=target)
            if action in ("reply", "like_reply", "unlike_reply", "report_reply", "edit_reply", "delete_reply"):
                if pk is None:
                    raise Http404
                error = change_reply(request, note, replies.filter(note=note), action)
            else:
                error = change_note(request, note, echoes, action)
            if not error:
                if pk is not None and action == "delete":
                    return notes_redirect(request.GET.get("from") == "home")
                if pk is not None and action == "edit":
                    query = {"from": "home"} if request.GET.get("from") == "home" else None
                    return redirect(reverse("unsaid_detail", args=[pk], query=query))
                target = request.get_full_path()
                if pk and action and (action == "reply" or action.endswith("_reply")):
                    target += "#anonymous-replies"
                elif pk is None and action in ("like", "unlike", "save", "unsave", "vote", "offer", "disconnect"):
                    target += f"#note-{note.pk}"
                return redirect(target)

    if pk is not None:
        note = get_object_or_404(render_notes(notes, echoes, replies, user), pk=pk)
        annotate_note(note, user)
        return render(request, "community/unsaid_detail.html", {
            "note": note, "error": error, "action": action,
            "replies": reply_page(request, replies.filter(note=note), hidden),
            "from_home": request.GET.get("from") == "home",
        })
    tab = request.GET.get("tab", "recent")
    if tab == "mine":
        notes = notes.filter(author=user)
    elif tab in ("related", "saved"):
        state = {"liked": True} if tab == "related" else {"saved": True}
        notes = notes.filter(pk__in=echoes.filter(reader=user, **state).values("note_id"))
    page = Paginator(render_notes(notes, echoes, replies, user), 16).get_page(request.GET.get("page"))
    for note in page:
        annotate_note(note, user)
    context = {"notes": page, "tab": tab, "error": error}
    if home:
        context.update(home=True, mode="anonymous", new_updates=unread_updates(user).exists())
    return render(request, "community/unsaid.html", context)


@never_cache
@login_required
def unsaid_photo(request, pk):
    photo = get_object_or_404(visible_notes(request.user), pk=pk).photo
    if not photo:
        raise Http404
    if local_image(photo):
        return local_response(photo)
    return redirect(private_download_url(
        photo.public_id, photo.format, type="authenticated", attachment=False,
        expires_at=int(timezone.now().timestamp()) + 60,
    ))
