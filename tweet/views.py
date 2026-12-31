import re
from django.core.exceptions import ValidationError
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Exists, OuterRef
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.urls import reverse
from django.views.decorators.http import require_POST
from cloudinary.utils import private_download_url

from .publishing import ArticleForm, POST_TEMPLATES, PublishOptions
from .studio import ShowcaseForm
from .discovery import page_context
from .images import local_image, local_response, sample_url, store_image
from .forms import CommentForm, Picture, TweetForm
from .models import Attachment, Choice, Comment, Draft, Follow, Impression, PostWatch, Revision, Tag, Tweet
from .selectors import people, replies, timeline, visible
from .services import mentions, notify, object_id


def profile_view(request, username):
    viewer = request.user
    owner = get_object_or_404(people(viewer), username__iexact=username)
    profile = owner.profile
    link = Follow.objects.filter(user_id=viewer.pk, target=owner).first()
    allowed = owner == viewer or not profile.private or (link and link.accepted)
    tab = request.GET.get("tab", "posts")
    posts = timeline(viewer)
    pinned = posts.filter(pk=profile.pinned_id, user=owner).first() if profile.pinned_id and tab == "posts" else None
    if tab == "likes":
        posts = posts.filter(likes__user=owner) if owner == viewer else posts.none()
    elif tab == "replies":
        posts = posts.filter(pk__in=replies(viewer).filter(user=owner).values("tweet_id"))
    else:
        posts = posts.filter(user=owner)
        if tab == "media":
            posts = posts.exclude(photo__isnull=True).exclude(photo="")
        elif tab == "projects":
            posts = posts.filter(showcase__isnull=False)
        elif tab == "series":
            updates = visible(viewer).filter(kind="update", reposted_from_id=OuterRef("pk"))
            posts = posts.filter(kind="post").filter(Exists(updates))
        if pinned:
            posts = posts.exclude(pk=pinned.pk)
    return render(request, "profile.html", {
        "profile_user": owner, "p": profile, "allowed": allowed, "relation": link,
        "tab": tab, "pinned": pinned, "followers": owner.followers.filter(accepted=True).count(),
        "following": owner.following.filter(accepted=True).count(),
        "muted": viewer.is_authenticated and viewer.profile.muted.filter(pk=owner.pk).exists(),
        "in_circle": viewer.is_authenticated and viewer.profile.circle.filter(pk=owner.pk).exists(),
        **page_context(request, posts if allowed else posts.none()),
    })


def tagged_tweets(request, tag_name):
    tag = get_object_or_404(Tag.objects.filter(tweets_tag_set__in=visible(request.user)).distinct(), name=tag_name.lower())
    subscribed = request.user.is_authenticated and request.user.profile.topics.filter(pk=tag.pk).exists()
    return render(request, "tagged_tweets.html", {
        "tag": tag, "subscribed": subscribed, **page_context(request, timeline(request.user).filter(tags=tag)),
    })


@login_required
@require_POST
def topic(request, pk):
    tag = get_object_or_404(Tag, pk=pk)
    if request.POST.get("enabled") == "1":
        if not visible(request.user).filter(tags=tag).exists():
            raise Http404
        request.user.profile.topics.add(tag)
        return redirect("tagged_tweets", tag.name)
    request.user.profile.topics.remove(tag)
    return redirect("explore")


@never_cache
def post_image(request, pk, attachment=None):
    post = get_object_or_404(visible(request.user), pk=pk)
    photo = get_object_or_404(post.attachments, pk=attachment).photo if attachment else post.photo
    if not photo or post.kind == "repost":
        raise Http404
    if sample := sample_url(photo):
        return redirect(sample)
    if local_image(photo):
        return local_response(photo)
    if photo.type == "authenticated":
        url = private_download_url(photo.public_id, photo.format, type="authenticated",
                                   attachment=False, expires_at=int(timezone.now().timestamp()) + 60)
    else:
        url = photo.url
    return redirect(url)


@login_required
def compose(request, tweet_id=None):
    user = request.user
    instance = None
    root = None
    draft = None
    initial = {}
    if tweet_id:
        instance = get_object_or_404(Tweet, pk=tweet_id, user=user, hidden=False, removed=False)
        if instance.kind == "repost":
            raise Http404
    elif "inspired" in request.GET:
        root = get_object_or_404(visible(user).exclude(user=user), pk=object_id(request.GET["inspired"]), kind="post")
    elif "quote" in request.GET:
        root = get_object_or_404(visible(user), pk=object_id(request.GET["quote"]), kind="post")
    elif "draft" in request.GET:
        draft = get_object_or_404(Draft, user=user, pk=object_id(request.GET["draft"]))
        initial["text"] = draft.text
    elif request.GET.get("spark"):
        from .context import navigation
        initial["text"] = navigation(request)["spark"] + "\n\n#DailySpark"
    fresh = not (instance or root or draft)
    preset = POST_TEMPLATES.get(request.GET.get("template")) if fresh else None
    if preset:
        initial["text"] = preset[1]
    previous = instance.text if instance else None
    published = instance.publish_at if instance else None
    if instance:
        initial["photo"] = instance.photo
    form = TweetForm(request.POST if request.method == "POST" else None, request.FILES or None, instance=instance, initial=initial)
    work = getattr(instance, "showcase", None)
    kind = work.kind if work else (request.GET.get("studio") if not (instance or root or draft) else None)
    studio_form = None
    if kind in ("project", "code"):
        studio_form = ShowcaseForm(request.POST if request.method == "POST" else None, instance=work, kind=kind)
    existing_article = getattr(instance, "article", None)
    article_form = None
    if existing_article or (fresh and not studio_form and request.GET.get("format") == "article"):
        article_form = ArticleForm(request.POST if request.method == "POST" else None, instance=existing_article)
        form.fields["text"].widget.attrs["placeholder"] = "Summarize your article in a sentence…"
    options = None
    if not root and (not instance or instance.kind == "post"):
        options = PublishOptions(
            request.POST if request.method == "POST" else None, request.FILES or None, post=instance,
        )
    context = {
        "form": form, "studio_form": studio_form, "article_form": article_form, "options": options,
        "original": root, "draft": draft, "inspired": root and "inspired" in request.GET,
        "post_templates": POST_TEMPLATES, "preset": preset, "fresh": fresh,
    }
    if request.method == "POST" and all([part.is_valid() for part in
                                         (form, studio_form, article_form, options) if part is not None]):
        files = request.FILES.getlist("photo")
        extras = []
        try:
            for file in files[:-1]:
                Picture().clean(file)
        except ValidationError as error:
            form.add_error("photo", error)
        choices = [s.strip() for s in request.POST.getlist("choice") if s.strip()]
        thread = [s.strip() for s in request.POST.getlist("thread") if s.strip()]
        if (instance and (choices or thread)) or (root and thread):
            form.add_error(None, "You can only add a thread to a new original post or a poll to a new post.")
        if choices and (not 2 <= len({s.casefold() for s in choices}) == len(choices) <= 4 or max(map(len, choices)) > 80):
            form.add_error(None, "Enter two to four different poll options.")
        if len(thread) > 8 or any(len(s) > 280 for s in thread):
            form.add_error(None, "Add up to eight replies of 280 characters each.")
        if any(any(len(tag.lower()) > 50 for tag in re.findall(r"#(\w+)", part)) for part in thread):
            form.add_error(None, "Keep hashtags under 51 characters.")
        if not form.errors and files:
            try:
                files = [store_image(file, private=True) for file in files]
            except ValidationError as error:
                form.add_error("photo", error)
        if not form.errors:
            with transaction.atomic():
                if options and options.cleaned_data.get("resource"):
                    User.objects.select_for_update().get(pk=user.pk)
                    options.check_quota(user)
                    if options.errors:
                        return render(request, "tweet_form.html", context)
                if draft:
                    draft = get_object_or_404(Draft.objects.select_for_update(), user=user, pk=draft.pk)
                post = form.save(commit=False)
                post.user = user
                now = timezone.now()
                post.publish_at = published or form.cleaned_data.get("publish_at") or now
                if options:
                    options.apply_expiration(post, now)
                if not instance:
                    post.alerts_pending = post.publish_at > timezone.now()
                if root:
                    post.kind = "inspired" if "inspired" in request.GET else "quote"
                    post.reposted_from = root
                if instance and previous != post.text:
                    Revision.objects.create(tweet=post, text=previous)
                if files:
                    post.photo = files[0]
                    extras = files[1:]
                post.save()
                if article_form:
                    article_form.instance.tweet = post
                    article_form.save()
                if options:
                    options.save_resource(post)
                if studio_form:
                    studio_form.instance.tweet = post
                    studio_form.save()
                if files:
                    post.attachments.all().delete()
                    for photo in extras:
                        Attachment.objects.create(tweet=post, photo=photo, alt=post.alt)
                if not instance:
                    for label in choices:
                        Choice.objects.create(tweet=post, label=label)
                    if not root:
                        for text in thread:
                            part = Tweet.objects.create(
                                user=user, text=text, kind="thread", reposted_from=post,
                                publish_at=post.publish_at, audience=post.audience, alerts_pending=post.alerts_pending,
                            )
                            if not part.alerts_pending:
                                mentions(part)
                    if not post.alerts_pending:
                        if root:
                            notify(user, root.user, "was inspired by your post" if post.kind == "inspired" else "quoted your post", post)
                        mentions(post)
                if draft:
                    draft.delete()
            if post.publish_at > timezone.now():
                return redirect("drafts")
            return redirect("tweet_list")
    return render(request, "tweet_form.html", context)


@login_required
def tweet_delete(request, tweet_id):
    tweet = get_object_or_404(Tweet, pk=tweet_id, user=request.user, removed=False)
    if request.method == "POST":
        tweet.delete()
        return redirect("tweet_list")
    return render(request, "tweet_confirm_delete.html", {"tweet": tweet})


@login_required
def tweet_detail(request, pk, update_form=None):
    user = request.user
    tweet = get_object_or_404(timeline(user), pk=pk)
    if tweet.user != user:
        Impression.objects.get_or_create(tweet=tweet, user=user, day=timezone.localdate())
    comments = replies(user).filter(tweet=tweet)
    form = CommentForm(request.POST if request.method == "POST" and update_form is None else None)
    if form.is_valid():
        parent = None
        if request.POST.get("parent"):
            parent = get_object_or_404(comments, pk=object_id(request.POST["parent"]))
        with transaction.atomic():
            comment = form.save(commit=False)
            comment.user, comment.tweet, comment.parent = user, tweet, parent
            comment.save()
            notify(user, parent.user if parent else tweet.user, "replied to you", tweet)
        return redirect(reverse("tweet_detail", args=[pk], fragment=f"comment-{comment.pk}"))
    comments = comments.select_related("user__profile").annotate(
        hearts=Count("likes"), liked=Exists(Comment.likes.through.objects.filter(comment_id=OuterRef("pk"), user=user))
    ).order_by("-pk")
    inspirations = None
    if tweet.has_inspired:
        works = visible(user).filter(kind="inspired", reposted_from=tweet).select_related("user__profile").order_by("-publish_at", "-pk")
        inspirations = Paginator(works, 8).get_page(request.GET.get("works"))
    updates = None
    if tweet.kind == "post":
        parts = visible(user).filter(reposted_from=tweet, kind="update").order_by("-publish_at", "-pk")
        updates = Paginator(parts, 12).get_page(request.GET.get("updates"))
        if tweet.watching and updates.number == 1 and updates.object_list:
            newest = updates.object_list[0].publish_at
            PostWatch.objects.filter(user=user, tweet=tweet, seen_at__lt=newest).update(seen_at=newest)
    return render(request, "tweet_detail.html", {
        "inspirations": inspirations, "updates": updates, "update_form": update_form,
        "tweet": tweet, "form": form, "comments": Paginator(comments, 30).get_page(request.GET.get("page")),
        "thread": timeline(user).filter(reposted_from=tweet, kind="thread").order_by("pk"),
        "likers": people(user).filter(like__tweet=tweet)[:50],
    })

@login_required
def drafts(request):
    drafts = Draft.objects.filter(user=request.user)
    if request.method == "POST":
        pk = request.POST.get("draft")
        draft = get_object_or_404(drafts, pk=object_id(pk)) if pk else Draft(user=request.user)
        if "delete" in request.POST and draft.pk:
            draft.delete()
        else:
            text = request.POST.get("text", "").strip()
            if not text or len(text) > 280:
                from django.http import HttpResponseBadRequest
                return HttpResponseBadRequest("Drafts need 1 to 280 characters.")
            draft.text = text
            draft.save()
        return redirect("drafts")
    scheduled = Tweet.objects.filter(user=request.user, publish_at__gt=timezone.now(), removed=False, hidden=False)
    expired = Tweet.objects.filter(user=request.user, kind="post", expires_at__lte=timezone.now(),
                                   removed=False, hidden=False).order_by("-expires_at")[:25]
    return render(request, "social/drafts.html", {
        "drafts": drafts.order_by("-updated_at"), "scheduled": scheduled.order_by("publish_at"),
        "expired": expired,
    })
