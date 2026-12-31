from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Exists, OuterRef
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render

from .models import CreatorTopic, Tag
from .selectors import people, visible
from .services import object_id


@login_required
def creator_interests(request, username):
    user = request.user
    creator = get_object_or_404(people(user), username__iexact=username)
    if creator == user:
        raise Http404
    posts = visible(user).filter(user=creator)
    subscriptions = CreatorTopic.objects.filter(user=user, creator=creator)
    tags = Tag.objects.filter(tweets_tag_set__in=posts).distinct()
    error = ""
    if request.method == "POST":
        pk = object_id(request.POST.get("tag"))
        if request.POST.get("enabled") == "0":
            subscriptions.filter(tag_id=pk).delete()
            return redirect("creator_interests", username=creator.username)
        tag = get_object_or_404(tags, pk=pk)
        with transaction.atomic():
            User.objects.select_for_update().get(pk=user.pk)
            if not subscriptions.filter(tag=tag).exists() and CreatorTopic.objects.filter(user=user).count() >= 100:
                error = "You can follow up to 100 creator topics."
            else:
                CreatorTopic.objects.get_or_create(user=user, creator=creator, tag=tag)
                return redirect("creator_interests", username=creator.username)
    tags = tags.annotate(subscribed=Exists(subscriptions.filter(tag_id=OuterRef("pk")))).order_by("name")
    return render(request, "publishing/interests.html", {
        "creator": creator, "tags": Paginator(tags, 32).get_page(request.GET.get("page")), "error": error,
    })
