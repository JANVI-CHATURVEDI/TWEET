import re

from django import template
from django.urls import reverse
from django.utils.html import format_html, format_html_join

from tweet.context import spark_for, verifying_account_deletion
from tweet.images import profile_url, sample_url

from tweet.previews import repository_slug, website_origin

register = template.Library()
register.filter("repository_slug", repository_slug)
register.filter("website_origin", website_origin)
register.filter("profile_url", profile_url)


@register.simple_tag
def post_photo(post, attachment=None):
    file = attachment or post
    return sample_url(file.photo) or reverse("post_image", args=[post.pk, attachment.pk] if attachment else [post.pk])


@register.filter
def demo_creator(person):
    return person.email.endswith("@studio.tweet.invalid") and not person.has_usable_password()


register.simple_tag(verifying_account_deletion)


@register.filter
def prompt_for_post(date):
    return spark_for(date.date())


@register.filter
def avatar_tone(user_id):
    """Keep the existing account palette, including when a photo fails to load."""
    if user_id % 4 == 0:
        return "mint"
    if user_id % 3 == 0:
        return "rose"
    if user_id % 2 == 0:
        return "gold"
    return "sky"


@register.simple_tag(takes_context=True)
def moderation_stats(context):
    request = context["request"]
    if request.user.is_staff and request.user.has_perm("tweet.view_report"):
        from tweet.admin import community_metrics
        return community_metrics(request)
    return {}


@register.filter
def render_hashtags(value):
    """Render escaped plain text, hashtags, mentions, and web links."""
    def parts():
        previous = 0
        for match in re.finditer(r"https?://[^\s<>]+|#\w+|(?<!\w)@[\w+-]+(?:\.[\w+-]+)*", value):
            yield (value[previous:match.start()],)
            token = match.group()
            if token.startswith("#"):
                url = reverse("tagged_tweets", args=[token[1:].lower()])
            elif token.startswith("@"):
                url = reverse("profile", args=[token[1:]])
            else:
                url = token
            yield (format_html('<a class="link" rel="nofollow noreferrer" href="{}">{}</a>', url, token),)
            previous = match.end()
        yield (value[previous:],)

    return format_html_join("", "{}", parts())
