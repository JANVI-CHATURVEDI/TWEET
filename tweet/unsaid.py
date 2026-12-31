from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Prefetch, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache

from .models import Echo, Whisper
from .selectors import excluded_ids
from .services import object_id


@never_cache
@login_required
@transaction.atomic
def unsaid(request):
    user = request.user
    hidden = excluded_ids(user, muted=True)
    notes = Whisper.objects.filter(author__is_active=True, hidden=False).exclude(author__in=hidden)
    echoes = Echo.objects.filter(reader__is_active=True).exclude(reader__in=hidden)
    error = ""
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "write":
            text = request.POST.get("text", "").strip()
            if not 1 <= len(text) <= 280:
                error = "Write between 1 and 280 characters."
            elif notes.filter(author=user, created_at__gt=timezone.now()-timedelta(days=1)).count() >= 5:
                error = "You can post five anonymous notes in 24 hours."
            else:
                Whisper.objects.create(author=user, text=text)
                return redirect("unsaid")
        else:
            note = get_object_or_404(notes.select_for_update(), pk=object_id(request.POST.get("note")))
            if note.author_id == user.pk:
                if action == "delete":
                    note.delete()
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
            elif action in ("relate", "offer", "undo"):
                if action == "undo":
                    echoes.filter(note=note, reader=user).delete()
                else:
                    echo, _ = Echo.objects.get_or_create(note=note, reader=user)
                    if action == "offer":
                        echo.offered = True
                        echo.save(update_fields=["offered"])
            else:
                raise Http404
            return redirect(request.get_full_path())
    tab = request.GET.get("tab", "recent")
    if tab == "mine":
        notes = notes.filter(author=user)
    elif tab == "related":
        notes = notes.filter(pk__in=echoes.filter(reader=user).values("note_id"))
    # Only show a handle to the consenting pair. Never reuse Tweet serializers here.
    notes = notes.annotate(total=Count("echoes", filter=Q(echoes__reader__is_active=True) &
                                      ~Q(echoes__reader__in=hidden))).order_by("-pk")
    notes = notes.select_related("author").prefetch_related(Prefetch("echoes", queryset=echoes.filter(
        Q(reader=user) | Q(note__author=user, offered=True)).select_related("reader"), to_attr="personal"))
    page = Paginator(notes, 16).get_page(request.GET.get("page"))
    for note in page:
        note.own = note.author_id == user.pk
        if not note.own and note.personal and note.personal[0].accepted:
            note.connection = note.author
    return render(request, "community/unsaid.html", {"notes": page, "tab": tab, "error": error})
