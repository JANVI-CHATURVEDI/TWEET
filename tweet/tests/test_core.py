from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from tweet.models import Tweet


class CoreTests(TestCase):
    def setUp(self):
        self.author = User.objects.create_user("author")
        self.reader = User.objects.create_user("reader")
        self.post = Tweet.objects.create(user=self.author, text="Tea & toast #Breakfast")
        self.client.force_login(self.reader)

    def test_landing_and_tags(self):
        self.assertContains(self.client.get("/"), "Small posts.")
        response = self.client.get("/tweet/")
        self.assertContains(response, "Tea &amp; toast")
        self.assertContains(response, "/tweet/tag/breakfast/")

    def test_ownership(self):
        for action in ["tweet_edit", "tweet_delete"]:
            url = reverse(action, args=[self.post.pk])
            self.assertEqual(self.client.post(url, {"text": "Changed"}).status_code, 404)
        self.post.refresh_from_db()
        self.assertEqual(self.post.text, "Tea & toast #Breakfast")

    def test_reactions_require_post(self):
        for name in ["like_tweet", "repost_tweet"]:
            self.assertEqual(self.client.get(reverse(name, args=[self.post.pk])).status_code, 405)
