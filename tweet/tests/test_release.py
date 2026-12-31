from io import BytesIO
from unittest.mock import patch

from asgiref.sync import async_to_sync
from channels.testing import WebsocketCommunicator
from cloudinary import CloudinaryImage
from allauth.account.models import EmailAddress
from django.core import mail
from django.conf import settings
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, TransactionTestCase, override_settings
from PIL import Image

from project1.asgi import application
from tweet.models import Message, Report, Tweet


def photo():
    buf = BytesIO()
    Image.new("RGB", (2, 2)).save(buf, "PNG")
    return SimpleUploadedFile("test.png", buf.getvalue(), "image/png")


class ReleaseTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user("owner")
        self.reader = User.objects.create_user("reader")
        self.client.force_login(self.reader)
        self.post = Tweet.objects.create(user=self.owner, text="Hello #birds")

    def test_follow_topic_and_revisit(self):
        url = f"/tweet/topics/{self.post.tags.get().pk}/"
        self.client.post(url, {"enabled": "1"})
        self.assertContains(self.client.get("/tweet/explore/"), "Your topics")
        self.client.get(f"/tweet/{self.post.pk}/")
        self.assertContains(self.client.get("/tweet/"), "Hello")
        self.client.post(url, {"enabled": "0"})
        self.assertFalse(self.reader.profile.topics.exists())

    def test_owner_appeal_and_moderation(self):
        self.post.hidden = True
        self.post.save()
        url = f"/tweet/settings/appeal/post/{self.post.pk}/"
        self.assertEqual(self.client.post(url, {"reason": "Test"}).status_code, 404)
        self.client.force_login(self.owner)
        self.assertContains(self.client.get("/tweet/settings/"), "Request review")
        for _ in range(2):
            self.client.post(url, {"reason": "Test"})
        self.assertEqual(Report.objects.filter(status="appeal").count(), 1)
        self.client.force_login(User.objects.create_superuser("moderator", "mod@example.org"))
        self.assertContains(self.client.get("/admin/"), "Pending appeals")

    def test_recap_and_profile(self):
        self.client.force_login(self.owner)
        self.assertContains(self.client.get("/tweet/analytics/?period=year"), "Favorite topics")
        self.assertEqual(self.client.post("/tweet/settings/profile/", {"display_name": "Sky"}).status_code, 302)
        self.assertContains(self.client.get("/tweet/profile/owner/"), "Sky")

    @patch("tweet.images.cloudinary.config")
    @override_settings(LOCAL_IMAGE_UPLOADS=False)
    def test_missing_cloud_config(self, config):
        config.return_value.api_secret = ""
        response = self.client.post("/tweet/tweet_create/", {"text": "Photo", "photo": photo()})
        self.assertContains(response, "Photo uploads are unavailable")

    @patch("tweet.views.private_download_url", return_value="https://api.cloudinary.com/test")
    @patch("cloudinary.uploader.upload_resource")
    def test_post_photo_permissions(self, upload, url):
        upload.return_value = CloudinaryImage("sample", format="png", type="authenticated")
        with patch("tweet.images.cloudinary.config"):
            response = self.client.post("/tweet/tweet_create/", {
                "text": "Friends", "audience": "circle", "photo": [photo(), photo()]})
        self.assertEqual(response.status_code, 302)
        post = Tweet.objects.get(text="Friends")
        self.assertEqual(upload.call_count, 2)
        self.assertEqual(upload.call_args.kwargs["type"], "authenticated")
        for suffix in ("", f"{post.attachments.get().pk}/"):
            path = f"/tweet/media/{post.pk}/" + suffix
            self.assertEqual(self.client.get(path).status_code, 302)
            self.assertEqual(Client().get(path).status_code, 404)
        self.assertEqual(url.call_count, 2)

    def test_dm_image_access(self):
        self.client.post(f"/tweet/messages/{self.owner.pk}/", {"photo": photo()})
        message = Message.objects.get()
        path = f"/tweet/messages/{message.pk}/image/"
        self.assertEqual(self.client.get(path).status_code, 404)
        self.client.force_login(self.owner)
        self.client.post(f"/tweet/messages/{self.reader.pk}/", {"accept": "1"})
        response = self.client.get(path)
        self.assertEqual(response["Content-Type"], "image/png")
        self.assertTrue(response.content.startswith(b"\x89PNG"))
        self.client.force_login(User.objects.create_user("outsider"))
        self.assertEqual(self.client.get(path).status_code, 404)

    def test_recovery_for_verified_account(self):
        self.reader.email = "reader@example.org"
        self.reader.set_password("local-fixture-password-1234")
        self.reader.save()
        EmailAddress.objects.create(user=self.reader, email=self.reader.email, primary=True, verified=True)
        self.client.logout()
        response = self.client.post("/accounts/password/reset/", {"email": self.reader.email})
        self.assertEqual(response.status_code, 302)
        email = mail.outbox[0]
        self.assertEqual(email.subject, "Reset your Tweet password")
        self.assertIn("/accounts/password/reset/key/", email.body)
        html, mimetype = email.alternatives[0]
        self.assertEqual(mimetype, "text/html")
        self.assertIn("/accounts/password/reset/key/", html)
        self.assertIn("Reset password", html)

    def test_drafts_and_validation(self):
        response = self.client.post("/tweet/drafts/", {"text": "Keep this"})
        self.assertEqual(response.status_code, 302)
        self.assertContains(self.client.get("/tweet/drafts/"), "Keep this")
        self.client.force_login(self.owner)
        self.assertNotContains(self.client.get("/tweet/drafts/"), "Keep this")
        self.assertEqual(self.client.post("/tweet/drafts/", {"draft": "bad id"}).status_code, 404)
        self.assertEqual(self.client.post(f"/tweet/{self.post.pk}/vote/", {"choice": "x"}).status_code, 404)

    def test_csrf_and_auth(self):
        visitor = Client(enforce_csrf_checks=True)
        self.assertEqual(visitor.get("/api/v1/feed/").status_code, 403)
        visitor.force_login(self.reader)
        self.assertEqual(visitor.post("/tweet/tweet_create/", {"text": "No token"}).status_code, 403)
        self.assertEqual(visitor.get("/accounts/2fa/").status_code, 200)
        self.assertEqual(visitor.get("/accounts/sessions/").status_code, 200)


class SocketTests(TransactionTestCase):
    def test_private_websocket(self):
        self.client.force_login(User.objects.create_user("online"))
        cookie = self.client.cookies[settings.SESSION_COOKIE_NAME].OutputString(attrs=[]).encode()
        async_to_sync(self.connect)(cookie)

    async def connect(self, cookie):
        for value, success in [(b"", False), (cookie, True)]:
            socket = WebsocketCommunicator(application, "/ws/activity/", headers=[
                (b"origin", b"http://localhost"), (b"cookie", value)])
            connected, _ = await socket.connect()
            self.assertEqual(connected, success)
            await socket.disconnect()
