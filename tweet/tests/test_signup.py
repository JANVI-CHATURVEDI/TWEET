import re
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from allauth.account.models import EmailAddress
from cloudinary.exceptions import Error
from django.contrib.auth.models import User
from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings

from tweet.images import profile_url
from tweet.models import Tweet
from .test_release import photo


class SignupTests(TestCase):
    def setUp(self):
        self.credentials = {"email": "robin@example.org", "username": "robin",
                            "password1": "purple-summer-trails-178"}
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        storage = override_settings(MEDIA_ROOT=directory.name, LOCAL_IMAGE_UPLOADS=True)
        storage.enable()
        self.addCleanup(storage.disable)

    @patch("tweet.images.cloud_ready", return_value=False)
    def test_signup_with_avatar(self, ready):
        response = self.client.post("/tweet/register/", {**self.credentials, "avatar": photo()})
        self.assertEqual(response.status_code, 302)
        user = User.objects.get(username="robin")
        self.assertFalse(EmailAddress.objects.get(user=user).verified)
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertEqual(len(mail.outbox), 1)
        url = profile_url(user.profile.avatar)
        self.assertEqual(self.client.get("/tweet/profile/robin/").status_code, 404)
        self.assertEqual(self.client.get(url).status_code, 404)
        path = re.search(r"/accounts/confirm-email/[^/\s]+/", mail.outbox[0].body)[0]
        self.client.post(path)
        self.assertContains(self.client.get("/tweet/profile/robin/"), url)
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "image/png")
        self.assertTrue(b"".join(response.streaming_content).startswith(b"\x89PNG"))

    @patch("tweet.images.cloud_ready", return_value=False)
    def test_private_uploads_and_profile_changes(self, ready):
        user = User.objects.create_user("robin")
        self.client.force_login(user)
        self.client.post("/tweet/settings/profile/", {"avatar": photo(), "cover": photo()})
        user.profile.refresh_from_db()
        cover = profile_url(user.profile.cover)
        self.assertTrue(cover.startswith("/tweet/profile-image/"))
        response = self.client.get(cover)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(b"".join(response.streaming_content).startswith(b"\x89PNG"))
        result = self.client.post("/tweet/tweet_create/", {
            "text": "My photos", "audience": "circle", "photo": [photo(), photo()]})
        self.assertEqual(result.status_code, 302)
        post = Tweet.objects.get(user=user)
        for suffix in ["", f"{post.attachments.get().pk}/"]:
            url = f"/tweet/media/{post.pk}/" + suffix
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200)
            self.assertTrue(b"".join(response.streaming_content).startswith(b"\x89PNG"))
            self.assertEqual(self.client_class().get(url).status_code, 404)

    @patch("tweet.images.cloud_ready", return_value=True)
    @patch("cloudinary.uploader.upload_resource", side_effect=Error("Unavailable"))
    def test_upload_error_does_not_create_account(self, upload, ready):
        response = self.client.post("/accounts/signup/", {**self.credentials, "avatar": photo()})
        self.assertContains(response, "save the photo")
        self.assertFalse(User.objects.filter(username="robin").exists())

    @override_settings(DEBUG=True, EMAIL_BACKEND="django.core.mail.backends.console.EmailBackend")
    def test_console_signup_does_not_claim_delivery(self):
        from contextlib import redirect_stdout
        from io import StringIO
        output = StringIO()
        with redirect_stdout(output):
            response = self.client.post("/tweet/register/", {**self.credentials,
                "email": "console-test@example.org", "username": "consolebird"}, follow=True)
        self.assertIn("/accounts/confirm-email/", output.getvalue())
        self.assertContains(response, "No email was sent")
        self.assertContains(response, "terminal running Tweet")
        self.assertNotContains(response, "Confirmation email sent to")

    @override_settings(DEBUG=True, EMAIL_BACKEND="django.core.mail.backends.smtp.EmailBackend")
    def test_smtp_instructions(self):
        response = self.client.get("/accounts/confirm-email/")
        self.assertContains(response, "Check your email")
        self.assertNotContains(response, "terminal running Tweet")
        self.assertNotContains(response, "Resend verification email")

    @override_settings(CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache",
                                           "LOCATION": "resend-test"}})
    def test_resend_and_confirm(self):
        data = {**self.credentials, "username": "sparrow", "email": "sparrow@example.org"}
        response = self.client.post("/accounts/signup/", data, follow=True)
        self.assertContains(response, "Resend verification email")
        self.assertEqual(len(mail.outbox), 1)
        endpoint = "/accounts/resend-verification/"
        self.assertEqual(self.client.get(endpoint).status_code, 405)
        self.assertRedirects(self.client_class().post(endpoint), "/accounts/login/")
        response = self.client.post(endpoint, follow=True)
        self.assertContains(response, "Please wait")
        self.assertEqual(len(mail.outbox), 1)
        cache.clear()  # Simulate expiry of allauth's resend cooldown.
        self.client.post(endpoint, {"email": "someone-else@example.org"})
        self.assertEqual(len(mail.outbox), 2)
        self.assertEqual(mail.outbox[-1].to, [data["email"]])
        path = re.search(r"/accounts/confirm-email/[^/\s]+/", mail.outbox[-1].body)[0]
        self.assertEqual(self.client.get(path).status_code, 200)
        self.assertFalse(EmailAddress.objects.get(email=data["email"]).verified)
        self.client.post(path)
        self.assertTrue(EmailAddress.objects.get(email=data["email"]).verified)
        self.client.post("/accounts/login/", {"login": data["email"], "password": data["password1"]})
        self.assertIn("_auth_user_id", self.client.session)

    @override_settings(GOOGLE_ENABLED=True, SOCIALACCOUNT_PROVIDERS={
        "google": {"APP": {"client_id": "example.apps.googleusercontent.com", "secret": "test-only"}}})
    def test_google_redirect_and_csrf(self):
        for url in ("/accounts/login/", "/accounts/signup/", "/tweet/register/"):
            response = self.client.get(url)
            self.assertContains(response, "Continue with Google")
            self.assertContains(response, "/accounts/google/login/")
        endpoint = "/accounts/google/login/"
        self.assertEqual(self.client_class(enforce_csrf_checks=True).post(endpoint).status_code, 403)
        response = self.client.post(endpoint)
        self.assertEqual(response.status_code, 302)
        destination = urlsplit(response.url)
        self.assertEqual(destination.hostname, "accounts.google.com")
        params = parse_qs(destination.query)
        self.assertIn("state", params)
        self.assertEqual(params["redirect_uri"], ["http://testserver/accounts/google/login/callback/"])

    @override_settings(GOOGLE_ENABLED=False, DEBUG=False)
    def test_unconfigured_provider_hidden_in_production(self):
        self.assertNotContains(self.client.get("/tweet/register/"), "Continue with Google")
