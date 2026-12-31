from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from tweet.models import Showcase, Tweet


class StudioTests(TestCase):
    def setUp(self):
        self.client.force_login(User.objects.create_user("dev"))
        self.url = reverse("tweet_create")
        self.data = {"title": "My app", "text": "Weekend build", "audience": "public"}

    def test_project_validation_edit_and_profile(self):
        url = self.url + "?studio=project"
        self.client.post(url, dict(self.data, repository="https://github.com.bad.example/dev/test"))
        self.assertFalse(Tweet.objects.exists())
        self.client.post(url, dict(self.data, repository="https://github.com/dev/test"))
        work = Showcase.objects.get()
        self.assertContains(self.client.get("/tweet/profile/dev/?tab=projects"), "My app")
        self.client.post(reverse("tweet_edit", args=[work.tweet_id]), dict(self.data, title="Next version"))
        self.assertContains(self.client.get("/tweet/studio/"), "Next version")

    def test_code_is_text_and_inherits_audience(self):
        url = self.url + "?studio=code"
        self.client.post(url, self.data)
        self.assertFalse(Tweet.objects.exists())
        self.client.post(url, dict(self.data, code="<script>evil()</script>", language="Python", audience="circle"))
        page = "/tweet/studio/?tab=code"
        self.assertContains(self.client.get(page), "&lt;script&gt;")
        self.client.force_login(User.objects.create_user("guest"))
        self.assertNotContains(self.client.get(page), "evil()")
