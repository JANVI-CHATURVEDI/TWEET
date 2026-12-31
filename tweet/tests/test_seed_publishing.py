from io import StringIO
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase
from django.urls import reverse

from tweet.models import Alert, Article, CreatorTopic, Resource, Showcase, Tweet


class PublishingDemoTests(TestCase):
    def test_requires_demo_accounts_and_dry_run_is_read_only(self):
        User.objects.create_user("mayaink", email="maya@example.com", password="an-account-password")
        call_command("seed_publishing", stdout=StringIO())
        self.assertFalse(Tweet.objects.exists())
        with self.assertRaises(CommandError):
            call_command("seed_publishing", "--apply", stdout=StringIO())
        self.assertFalse(Tweet.objects.exists())

    @patch("tweet.previews.fetch_github", return_value={"language": "JavaScript", "stars": 12})
    def test_seed_content_is_safe_repeatable_and_visible(self, fetch):
        reader = User.objects.create_user("reader")
        call_command("seed_studio", "--apply", stdout=StringIO())
        for _ in range(2):
            call_command("seed_publishing", "--apply", stdout=StringIO())
        self.assertEqual(Article.objects.count(), 3)
        self.assertEqual(Resource.objects.count(), 3)
        self.assertEqual(Showcase.objects.filter(kind="project").exclude(website="").count(), 2)
        self.assertEqual(Tweet.objects.filter(expires_at__isnull=False).count(), 1)
        self.assertEqual(Tweet.objects.count(), 29)
        self.assertFalse(Tweet.objects.filter(user=reader).exists())
        self.assertFalse(CreatorTopic.objects.filter(user=reader).exists())
        self.assertFalse(Alert.objects.exists())
        self.client.force_login(reader)
        page = self.client.get(reverse("explore") + "?feed=articles")
        self.assertContains(page, "The hour the sea changes colour")
        self.assertContains(page, "A two-colour print")
        story = Article.objects.get(title__startswith="The hour")
        resource = self.client.get(reverse("download_resource", args=[story.tweet_id]))
        self.assertIn(b"Shallow water", b"".join(resource.streaming_content))
        project = Showcase.objects.get(title="Field Notes Atlas")
        self.assertContains(self.client.get(reverse("repository_preview", args=[project.tweet_id])), "JavaScript")
        self.assertContains(self.client.get(reverse("website_preview", args=[project.tweet_id])), project.website)
        fetch.assert_called_once_with("Leaflet", "Leaflet")
