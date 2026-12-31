from unittest.mock import patch

from allauth.account.models import EmailAddress
from django.contrib.auth.models import User
from django.core import mail
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse
from django.utils.http import urlencode


class AccountDeletionTests(TestCase):
    heading = "Verify to delete your account"
    success = "Your account has been permanently deleted."

    def setUp(self):
        cache.clear()
        self.close_url = reverse("close_account")
        self.next_query = urlencode({"next": self.close_url})

    def test_email_verification_deletes_account_then_returns_to_home(self):
        local_host = "127.0.0.1:8140"
        self.client.defaults["HTTP_HOST"] = local_host
        user = User.objects.create_user("robin", email="robin@example.org")
        EmailAddress.objects.create(user=user, email=user.email, primary=True, verified=True)
        self.client.force_login(user)
        settings_page = self.client.get(reverse("settings"))
        self.assertContains(settings_page, f'action="{self.close_url}"')
        self.assertContains(settings_page, "Delete permanently")
        response = self.client.post(self.close_url, {"confirm": user.username, "mode": "delete"}, follow=True)
        request_code_url = reverse("account_request_reauthentication_code")
        self.assertEqual(response.redirect_chain, [(f"{request_code_url}?{self.next_query}", 302)])
        self.assertContains(response, self.heading)
        self.assertTrue(User.objects.filter(pk=user.pk).exists())

        with patch("tweet.adapters.AccountAdapter.generate_login_code", return_value="123456"):
            response = self.client.post(request_code_url, {"recipient": user.email, "next": self.close_url}, follow=True)
        confirm_code_url = reverse("account_confirm_reauthentication_code")
        self.assertEqual(response.redirect_chain, [(f"{confirm_code_url}?{self.next_query}", 302)])
        self.assertContains(response, self.heading)
        self.assertContains(response, "A verification code for account deletion has been sent")
        self.assertNotContains(response, "sign-in code")
        email = mail.outbox[0]
        self.assertEqual(email.subject, self.heading)
        html, mimetype = email.alternatives[0]
        self.assertEqual(mimetype, "text/html")
        for body in (email.body, html):
            self.assertIn("123456", body)
            self.assertIn("permanently delete your Tweet account", body)
            self.assertIn("The Tweet team", body)
            self.assertNotIn(local_host, body)

        response = self.client.post(confirm_code_url, {"code": "999999", "next": self.close_url})
        self.assertContains(response, self.heading)
        self.assertTrue(User.objects.filter(pk=user.pk).exists())
        self.assertNotContains(response, self.success)

        response = self.client.post(confirm_code_url, {"code": "123456", "next": self.close_url}, follow=True)
        self.assertDeleted(response, user)

    def test_password_verification_uses_deletion_copy_only_for_deletion(self):
        user = User.objects.create_user("robin", password="password-for-test")
        self.client.force_login(user)
        response = self.client.post(self.close_url, {"confirm": user.username, "mode": "deactivate"}, follow=True)
        self.assertContains(response, "Confirm Access")
        self.assertNotContains(response, self.heading)

        response = self.client.post(self.close_url, {"confirm": user.username, "mode": "delete"}, follow=True)
        password_url = reverse("account_reauthenticate")
        self.assertEqual(response.redirect_chain, [(f"{password_url}?{self.next_query}", 302)])
        self.assertContains(response, self.heading)
        response = self.client.post(
            password_url, {"password": "password-for-test", "next": self.close_url}, follow=True,
        )
        self.assertDeleted(response, user)

    def assertDeleted(self, response, user):
        self.assertEqual(response.redirect_chain, [(reverse("landing"), 302)])
        self.assertContains(response, self.success)
        self.assertFalse(User.objects.filter(pk=user.pk).exists())
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertNotContains(self.client.get(reverse("landing")), self.success)
