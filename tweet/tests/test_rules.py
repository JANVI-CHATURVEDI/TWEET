from datetime import timedelta

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.utils import timezone

from tweet.models import Alert, Conversation, Like, Message, Report, Tweet
from tweet.selectors import timeline


@override_settings(CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache",
                                       "LOCATION": "rules-tests"}})
class SiteRulesTests(TestCase):
    def setUp(self):
        cache.clear()
        self.owner = User.objects.create_user("author")
        self.reader = User.objects.create_user("reader")
        self.client.force_login(self.reader)
        self.post = Tweet.objects.create(user=self.owner, text="First post")

    def test_guest_explore_is_public_and_personal_actions_require_login(self):
        self.client.logout()
        response = self.client.get("/tweet/?feed=following")
        self.assertTrue(response.context["explore"])
        self.assertEqual(response.context["mode"], "new")
        self.assertContains(response, "First post")
        self.assertNotContains(response, 'id="quick-post"')
        for action in ["messages/", "settings/", "bookmarks/", "tweet_create/"]:
            response = self.client.get("/tweet/" + action)
            self.assertTrue(response.url.startswith("/accounts/login/"))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_handle_lookup_matches_signup_and_profile(self):
        self.client.logout()
        for name in ["Admin", "SUPPORT", "AUTHOR", "no", "...", "x" * 31, "bad..dots", "a@b"]:
            result = self.client.get("/tweet/available/", {"name": name}).json()
            self.assertFalse(result["available"])
            self.assertEqual(result["taken"], name == "AUTHOR")
        self.assertEqual(self.client.get("/tweet/available/", {"name": "Bird.123"}).json()["handle"], "bird.123")
        self.assertContains(self.client.get("/tweet/profile/AUTHOR/"), "First post")
        self.client.post("/tweet/register/", {"username": "Bird.123", "email": "bird@example.org",
                                             "password1": "snow-and-rain-2147"})
        self.assertTrue(User.objects.filter(username="bird.123").exists())
        self.assertEqual(self.client.get("/tweet/suggest/?q=bird").json()["items"], [])

    def test_message_request_requires_explicit_acceptance_and_can_be_withdrawn(self):
        self.client.post(f"/tweet/messages/{self.owner.pk}/", {"text": "Hey"})
        message = Message.objects.get()
        self.client.force_login(self.owner)
        url = f"/tweet/messages/{self.reader.pk}/"
        for data in [{}, {"text": "Hey"}, {"accept": "1", "decline": "1"}]:
            self.assertEqual(self.client.post(url, data).status_code, 400)
        self.assertFalse(Conversation.objects.get().accepted)
        self.client.force_login(self.reader)
        self.client.post(f"/tweet/messages/{message.pk}/delete/")
        self.assertFalse(Conversation.objects.exists())

    def test_invalid_schedules_polls_and_drafts_do_not_publish(self):
        url = "/tweet/tweet_create/"
        for data in [{"choice": ["Tea", " tea "]},
                     {"publish_at": (timezone.now() - timedelta(hours=2)).isoformat()}]:
            response = self.client.post(url, {"text": "Unpublished", **data})
            self.assertTrue(response.context["form"].errors)
        for query in ["?draft=oops", "?quote="]:
            self.assertEqual(self.client.post(url + query, {"text": "Unpublished"}).status_code, 404)
        self.assertFalse(Tweet.objects.filter(user=self.reader).exists())

    def test_case_insensitive_thread_mentions_are_deduplicated(self):
        self.client.post("/tweet/tweet_create/", {"text": "First", "thread": ["Hello @Author and @AUTHOR."]})
        alert = Alert.objects.get(user=self.owner)
        self.assertEqual(alert.tweet.kind, "thread")

    def test_counts_exclude_private_reposts_and_blocked_likes(self):
        other = User.objects.create_user("third")
        Tweet.objects.create(user=other, kind="repost", reposted_from=self.post, audience="followers")
        Like.objects.create(user=other, tweet=self.post)
        self.reader.profile.blocked.add(other)
        post = timeline(self.reader).get(pk=self.post.pk)
        self.assertEqual((post.hearts, post.shares), (0, 0))
        self.reader.profile.blocked.remove(other)
        post = timeline(self.reader).get(pk=self.post.pk)
        self.assertEqual((post.hearts, post.shares), (1, 0))

    def test_report_must_target_another_user_and_only_one_open_report(self):
        url = f"/tweet/report/post/{self.post.pk}/"
        self.client.post(url, {"reason": "Spam"})
        self.client.post(url, {"reason": "Spam again"})
        self.assertEqual(Report.objects.get().reason, "Spam")
        self.client.force_login(self.owner)
        self.assertEqual(self.client.post(url, {"reason": "Test"}).status_code, 404)
