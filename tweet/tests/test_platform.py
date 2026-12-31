from datetime import timedelta

from allauth.account.models import EmailAddress
from django.contrib.auth.models import User
from django.core import mail
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from tweet.models import Alert, Bookmark, Comment, Conversation, Follow, Like, Message, Tweet, Vote


class PlatformTests(TestCase):
    def setUp(self):
        cache.clear()
        self.author = User.objects.create_user("alice", email="alice@example.com")
        self.reader = User.objects.create_user("bob")
        self.post = Tweet.objects.create(user=self.author, text="Tea today #Chai")
        self.login(self.reader)
        self.url = f"/tweet/{self.post.pk}/"

    def login(self, user):
        self.client.force_login(user, backend="django.contrib.auth.backends.ModelBackend")

    def test_pages(self):
        for path in ("", "explore/", "settings/", "settings/profile/", "bookmarks/", "profile/alice/",
                     "tag/chai/", "messages/", "alerts/", "drafts/", "analytics/", "tweet_create/"):
            with self.subTest(path=path):
                self.assertEqual(self.client.get("/tweet/" + path).status_code, 200)
        self.assertEqual(self.client.get(self.url).status_code, 200)
        self.assertEqual(self.client.get("/health/").status_code, 200)

    def test_public_pages(self):
        self.client.logout()
        for path in ["/", "/tweet/", "/tweet/register/", "/accounts/login/", "/accounts/password/reset/"]:
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 200)

    def test_signup_and_email(self):
        password = "several-distinct-planets-234"
        result = self.client
        result.logout()
        response = result.post("/tweet/register/", dict(username="venus", email="v@example.org",
                                                        password1=password, password2=password))
        self.assertEqual(response.status_code, 302)
        self.assertTrue(EmailAddress.objects.filter(email="v@example.org", verified=False).exists())
        self.assertNotIn("_auth_user_id", result.session)
        self.assertTrue(mail.outbox)
        email = mail.outbox[0]
        self.assertEqual(email.subject, "Verify your email for Tweet")
        html, mimetype = email.alternatives[0]
        self.assertEqual(mimetype, "text/html")
        self.assertIn("Verify email address", html)
        self.assertIn("/accounts/confirm-email/", html)

    def test_activity_email_respects_notification_preferences(self):
        from tweet.tasks import email_alert

        profile = self.author.profile
        profile.email_alerts = True
        profile.quiet = True
        profile.save()
        EmailAddress.objects.create(user=self.author, email=self.author.email, primary=True, verified=True)
        alert = Alert.objects.create(user=self.author, actor=self.reader, action="liked your post")
        email_alert(alert.pk)
        self.assertEqual(len(mail.outbox), 0)

        profile.quiet = False
        profile.save()
        email_alert(alert.pk)
        email = mail.outbox[0]
        self.assertEqual(email.subject, "New activity on Tweet")
        self.assertEqual(email.to, [self.author.email])
        html, mimetype = email.alternatives[0]
        self.assertEqual(mimetype, "text/html")
        self.assertIn("notification preferences in Settings", html)
        self.assertNotIn(alert.action, html)

    def test_scheduling_threads_and_poll(self):
        response = self.client.post("/tweet/tweet_create/", {"text": "Choose", "choice": ["a", "b"], "thread": ["next"]})
        self.assertEqual(response.status_code, 302)
        post = Tweet.objects.get(text="Choose")
        self.assertEqual(post.reposts.count(), 1)
        self.assertEqual(post.choices.count(), 2)
        for option in post.choices.all():
            self.client.post(f"/tweet/{post.pk}/vote/", {"choice": option.pk})
        self.assertEqual(Vote.objects.count(), 1)
        future = timezone.now()+timedelta(days=1)
        self.client.post("/tweet/tweet_create/", {"text": "Scheduled", "publish_at": future.isoformat()})
        self.assertNotContains(self.client.get("/tweet/"), "Scheduled")
        self.assertContains(self.client.get("/tweet/drafts/"), "Scheduled")

    def test_scheduled_alerts(self):
        from tweet.tasks import publish_alerts
        future = timezone.now() + timedelta(days=2)
        self.client.post("/tweet/tweet_create/", {"text": "Hi @alice", "publish_at": future.isoformat()})
        publish_alerts()
        self.assertFalse(Alert.objects.exists())
        Tweet.objects.filter(alerts_pending=True).update(publish_at=timezone.now())
        publish_alerts()
        publish_alerts()
        self.assertEqual(Alert.objects.filter(user=self.author).count(), 1)

    def test_tags_and_history(self):
        self.login(self.author)
        edit = self.url+"edit/"
        self.assertEqual(self.client.post(edit, {"text": "New #tea"}).status_code, 302)
        self.assertEqual(self.post.tags.get().name, "tea")
        self.assertEqual(self.post.revisions.count(), 1)
        self.assertEqual(self.client.post(edit, {"text": "#" + "t"*55}).status_code, 200)
        self.assertContains(self.client.get(self.url), "New")

    def test_private_and_circle(self):
        self.author.profile.private = True
        self.author.profile.save()
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.assertEqual(self.client.get("/tweet/tag/chai/").status_code, 404)
        self.client.post(f"/tweet/people/{self.author.pk}/follow/")
        self.assertFalse(Follow.objects.get().accepted)
        self.login(self.author)
        self.client.post(f"/tweet/people/{self.reader.pk}/accept/")
        self.login(self.reader)
        self.assertEqual(self.client.get(self.url).status_code, 200)
        self.post.audience = "circle"
        self.post.save()
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.author.profile.circle.add(self.reader)
        self.assertEqual(self.client.get(self.url).status_code, 200)
        self.author.profile.blocked.add(self.reader)
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.assertEqual(self.client.get("/api/v1/feed/").json()["results"], [])

    def test_reactions_and_original_visibility(self):
        for action in ["like", "repost", "bookmark"]:
            for _ in range(2):
                response = self.client.post(self.url+action+"/", {"enabled": "1"}, HTTP_X_TWEET="1")
                self.assertTrue(response.json()["active"])
        self.assertEqual(Like.objects.count(), 1)
        self.assertEqual(Bookmark.objects.count(), 1)
        self.assertEqual(self.post.reposts.count(), 1)
        self.assertEqual(Alert.objects.count(), 2)
        self.post.hidden = True
        self.post.save()
        self.assertNotContains(self.client.get("/tweet/bookmarks/"), "Tea today")
        self.assertEqual(self.client.get("/api/v1/feed/").json()["results"], [])

    def test_messages(self):
        url = f"/tweet/messages/{self.author.pk}/"
        self.client.post(url, {"text": "Hey"})
        self.assertEqual(Message.objects.count(), 1)
        self.assertEqual(self.client.post(url, {"text": "Again"}).status_code, 404)
        self.login(self.author)
        peer = f"/tweet/messages/{self.reader.pk}/"
        self.assertContains(self.client.get(peer), "Hey")
        self.client.post(peer, {"accept": "1"})
        self.assertTrue(Conversation.objects.get().accepted)
        self.client.post(peer, {"text": "Thanks"})
        self.assertContains(self.client.get(peer), "Thanks")
        self.reader.profile.blocked.add(self.author)
        self.assertEqual(self.client.get(peer).status_code, 404)

    def test_reply_and_search(self):
        result = self.client.post(self.url, {"text": "First"})
        reply = Comment.objects.get()
        self.assertEqual(result.url, f"{self.url}#comment-{reply.pk}")
        self.client.post(self.url, {"text": "Second", "parent": reply.pk})
        self.assertEqual(reply.replies.count(), 1)
        self.assertContains(self.client.get(self.url), "Second")
        self.assertNotContains(self.client.get("/tweet/?q=missing"), "Tea today")
        self.assertContains(self.client.get("/tweet/?q=chai"), "Tea today")

    def test_post_upload_rejected(self):
        response = self.client.post("/tweet/tweet_create/", {
            "text": "Oops", "photo": SimpleUploadedFile("test.png", b"invalid", "image/png"),
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Tweet.objects.filter(text="Oops").exists())

    def test_feed_budget(self):
        Tweet.objects.bulk_create([Tweet(user=self.author, text="Testing") for i in range(50)])
        with CaptureQueriesContext(connection) as queries:
            response = self.client.get("/tweet/")
        self.assertContains(response, '<article class="post">', count=50)
        self.assertLessEqual(len(queries), 10)
        self.assertContains(self.client.get("/tweet/?feed=new"), "More posts")
