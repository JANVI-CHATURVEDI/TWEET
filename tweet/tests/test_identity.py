from unittest.mock import patch

from allauth.account.models import EmailAddress
from allauth.socialaccount.adapter import get_adapter
from allauth.socialaccount.helpers import complete_social_login
from allauth.socialaccount.models import SocialAccount
from django.contrib.auth.models import User
from django.core import mail
from django.test import TestCase, override_settings
from django.urls import path, reverse

from project1.urls import urlpatterns as site_urls


def google_callback(request):
    # Only registered in this test URLconf. Exercise allauth after the provider exchange.
    provider = get_adapter().get_provider(request, "google")
    login = provider.sociallogin_from_response(request, {
        "sub": request.GET.get("sub", "google-1"),
        "email": "robin@example.org", "email_verified": "unverified" not in request.GET,
        "given_name": "Robin",
    })
    login.state = {"process": "login", "next": "/tweet/bookmarks/"}
    return complete_social_login(request, login)


urlpatterns = [path("test-google/", google_callback), *site_urls]


@override_settings(ROOT_URLCONF=__name__, GOOGLE_ENABLED=True, SOCIALACCOUNT_PROVIDERS={
    "google": {"APP": {"client_id": "example.apps.googleusercontent.com", "secret": "test-only"}}})
class IdentityTests(TestCase):
    def test_new_google_user_must_choose_handle_then_returning_user_skips_form(self):
        url = reverse("socialaccount_signup")
        self.assertRedirects(self.client.get("/test-google/"), url)
        response = self.client.get(url)
        self.assertContains(response, "Choose your")
        self.assertNotContains(response, "Continue with Google")
        self.assertNotContains(response, 'name="password1"')
        self.assertFalse(response.context["form"]["username"].value())
        self.assertFalse(User.objects.exists())
        self.assertNotIn("_auth_user_id", self.client.session)
        data = {"signup_id": response.context["form"]["signup_id"].value()}
        for name in ["", "admin", "@robin", "a..b", "bad name"]:
            self.assertEqual(self.client.post(url, {**data, "username": name}).status_code, 200)
            self.assertFalse(User.objects.exists())
        response = self.client.post(url, {**data, "username": "Red.Bird", "email": "other@example.org"})
        self.assertRedirects(response, "/tweet/bookmarks/", fetch_redirect_response=False)
        user = User.objects.get()
        self.assertEqual(user.username, "red.bird")
        self.assertEqual(user.email, "robin@example.org")
        self.assertTrue(EmailAddress.objects.get(user=user, email=user.email).verified)
        self.assertFalse(user.has_usable_password())
        self.assertEqual(SocialAccount.objects.get().user, user)
        self.assertEqual(str(user.pk), self.client.session["_auth_user_id"])
        self.client.logout()
        self.assertRedirects(self.client.get("/test-google/"), "/tweet/bookmarks/", fetch_redirect_response=False)
        self.assertEqual(str(user.pk), self.client.session["_auth_user_id"])
        self.assertEqual(User.objects.count(), 1)

    def test_stale_tab_cannot_submit_for_a_different_google_identity(self):
        url = reverse("socialaccount_signup")
        first = self.client.get("/test-google/", follow=True)
        old_id = first.context["form"]["signup_id"].value()
        self.client.get("/test-google/?sub=google-2")
        response = self.client.post(url, {"signup_id": old_id, "username": "sparrow"})
        self.assertContains(response, "Google accounts changed")
        self.assertFalse(User.objects.exists())
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_existing_email_cannot_be_linked_by_signup(self):
        User.objects.create_user("robin", email="Robin@example.org")
        response = self.client.get("/test-google/", follow=True)
        self.assertContains(response, "connect Google in Settings")
        self.assertFalse(SocialAccount.objects.exists())
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertEqual(User.objects.count(), 1)

    def test_unverified_and_expired_google_signup(self):
        self.assertRedirects(self.client.get("/test-google/?unverified"), reverse("account_login"))
        self.client.get("/test-google/")
        with patch("tweet.adapters.time") as clock:
            clock.time.return_value = 10**11
            response = self.client.get(reverse("socialaccount_signup"), follow=True)
        self.assertContains(response, "Google signup expired")
        self.assertNotIn("socialaccount_sociallogin", self.client.session)
        self.assertFalse(User.objects.exists())

    def test_login_rejects_unknown_and_wrong_password_without_creating_accounts(self):
        for login in ["nobody@example.org", "nobody"]:
            response = self.client.post("/accounts/login/", {"login": login, "password": "some-password"})
            self.assertContains(response, "Check your email or handle")
            self.assertNotIn("_auth_user_id", self.client.session)
        self.assertFalse(User.objects.exists())
        user = User.objects.create_user("robin", email="robin@example.org", password="example-password")
        EmailAddress.objects.create(user=user, email=user.email, primary=True, verified=True)
        self.client.post("/accounts/login/", {"login": "robin", "password": "wrong-password"})
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertEqual(len(mail.outbox), 0)
        self.client.post("/accounts/login/", {"login": "@Robin", "password": "example-password"})
        self.assertEqual(str(user.pk), self.client.session["_auth_user_id"])
