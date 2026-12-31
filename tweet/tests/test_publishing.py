from datetime import timedelta
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from tweet.models import Alert, Article, CreatorTopic, Resource, Showcase, Tag, Tweet
from tweet.previews import repository_slug, website_origin
from tweet.publishing import RESOURCE_LIMIT, RESOURCE_QUOTA


class PublishingTests(TestCase):
    def setUp(self):
        self.author = User.objects.create_user("maker")
        self.reader = User.objects.create_user("reader")
        self.client.force_login(self.author)

    def test_article_template_download_and_expiry(self):
        compose = reverse("tweet_create")
        self.assertContains(self.client.get(compose + "?template=question"), "What would you suggest?")
        self.assertContains(self.client.get(compose + "?format=article"), 'name="body"')
        self.assertRedirects(self.client.post(compose + "?format=article", {
            "text": "A short introduction #Guides", "audience": "public",
            "title": "Making a field guide", "body": "The beginning.\n\n<script>literal text</script>",
            "expires": "day", "resource": SimpleUploadedFile("checklist.txt", b"pack a notebook"),
        }), reverse("tweet_list"))
        article = Article.objects.get()
        post = article.tweet
        self.assertEqual(post.expires_at - post.publish_at, timedelta(days=1))
        detail = reverse("tweet_detail", args=[post.pk])
        download = reverse("download_resource", args=[post.pk])
        self.client.force_login(self.reader)
        self.assertContains(self.client.get(detail), "&lt;script&gt;literal text&lt;/script&gt;")
        response = self.client.get(download)
        self.assertEqual(response.status_code, 200)
        self.assertIn('attachment; filename="checklist.txt"', response["Content-Disposition"])
        self.assertEqual(b"".join(response.streaming_content), b"pack a notebook")
        post.audience = "circle"
        post.save(update_fields=["audience"])
        self.assertEqual(self.client.get(download).status_code, 404)
        post.audience = "public"
        post.expires_at = timezone.now() - timedelta(seconds=1)
        post.save(update_fields=["audience", "expires_at"])
        self.assertEqual(self.client.get(detail).status_code, 404)
        self.assertEqual(self.client.get(download).status_code, 404)
        self.assertNotContains(self.client.get(reverse("tweet_list")), "Making a field guide")
        self.client.force_login(self.author)
        self.assertContains(self.client.get(reverse("drafts")), "Expired posts")
        self.client.post(reverse("tweet_edit", args=[post.pk]), {
            "text": post.text, "audience": "public", "title": article.title, "body": article.body,
            "expires": "never", "remove_resource": "on",
        })
        post.refresh_from_db()
        self.assertIsNone(post.expires_at)
        self.assertFalse(Resource.objects.exists())

    def test_resource_limit_and_quota(self):
        form = {"text": "Small file", "audience": "public"}
        compose = reverse("tweet_create")
        self.assertContains(self.client.post(compose, dict(form,
            resource=SimpleUploadedFile("large.zip", b"x" * (RESOURCE_LIMIT + 1)))), "up to 1 MB")
        self.assertFalse(Tweet.objects.exists())
        old = Tweet.objects.create(user=self.author, text="Already at the limit")
        Resource.objects.create(tweet=old, name="fixture.zip", size=RESOURCE_QUOTA, data=b"fixture")
        self.assertContains(self.client.post(compose, dict(form,
            resource=SimpleUploadedFile("small.txt", b"one more"))), "resource limit")
        self.assertEqual(Tweet.objects.count(), 1)

    def test_follow_one_topic_from_one_creator(self):
        selected = Tweet.objects.create(user=self.author, text="Paint a wall #Design")
        Tweet.objects.create(user=self.author, text="Baking #Food")
        other = User.objects.create_user("someone")
        Tweet.objects.create(user=other, text="Print idea #Design")
        tag = Tag.objects.get(name="design")
        url = reverse("creator_interests", args=[self.author.username])
        self.client.force_login(self.reader)
        self.assertContains(self.client.get(url), "#design")
        self.assertRedirects(self.client.post(url, {"tag": tag.pk, "enabled": "1"}), url)
        feed = reverse("tweet_list") + "?feed=following"
        self.assertContains(self.client.get(feed), "Paint a wall")
        self.assertNotContains(self.client.get(feed), "Print idea")
        self.assertNotContains(self.client.get(feed), "Baking")
        selected.audience = "circle"
        selected.save(update_fields=["audience"])
        self.assertNotContains(self.client.get(feed), "Paint a wall")
        self.client.post(url, {"tag": tag.pk, "enabled": "0"})
        self.assertFalse(CreatorTopic.objects.exists())

    def test_priority_orders_direct_activity_first(self):
        self.client.force_login(self.reader)
        mention = Alert.objects.create(user=self.reader, actor=self.author, action="mentioned you")
        like = Alert.objects.create(user=self.reader, actor=self.author, action="liked your post")
        Alert.objects.create(user=self.reader, actor=self.author, action="replied to you", read=True)
        priority = reverse("alerts") + "?type=priority"
        page = self.client.get(priority).context["alerts"]
        self.assertEqual(list(page), [mention, like])
        self.assertRedirects(self.client.post(priority, {"alert": mention.pk}), priority)
        self.assertEqual(list(self.client.get(priority).context["alerts"]), [like])


class ProjectPreviewTests(TestCase):
    def setUp(self):
        cache.clear()
        self.author = User.objects.create_user("builder")
        self.reader = User.objects.create_user("visitor")
        self.client.force_login(self.reader)
        self.post = Tweet.objects.create(user=self.author, text="A small project")
        self.project = Showcase.objects.create(tweet=self.post, kind="project", title="One Project",
                                               repository="https://github.com/owner/project",
                                               website="https://example.com/preview")

    @patch("tweet.previews.fetch_github", return_value={"stars": 10, "forks": 4, "language": "Python"})
    def test_repository_preview_cached_and_private(self, fetch):
        url = reverse("repository_preview", args=[self.post.pk])
        first = self.client.get(reverse("tweet_detail", args=[self.post.pk]))
        self.assertContains(first, "GitHub preview")
        fetch.assert_not_called()
        for _ in range(2):
            self.assertContains(self.client.get(url), "Python")
        fetch.assert_called_once_with("owner", "project")
        self.post.audience = "circle"
        self.post.save(update_fields=["audience"])
        self.assertEqual(self.client.get(url).status_code, 404)

    @override_settings(
        MIDDLEWARE=[*settings.MIDDLEWARE, "csp.middleware.CSPMiddleware"],
        CONTENT_SECURITY_POLICY={"DIRECTIVES": {"default-src": ["'self'"]}},
    )
    def test_website_preview_limits_frame(self):
        url = reverse("website_preview", args=[self.post.pk])
        page = self.client.get(url + "?view=phone")
        self.assertContains(page, "phone-preview")
        self.assertContains(page, 'sandbox="allow-scripts"')
        self.assertContains(page, 'referrerpolicy="no-referrer"')
        self.assertIn("frame-src https://example.com", page["Content-Security-Policy"])
        self.project.website = "https://localhost/preview"
        self.project.save()
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertIsNone(website_origin("https://127.0.0.1/"))
        self.assertIsNone(repository_slug("https://github.com.evil.example/owner/project"))
