import re
import time

from allauth.account import app_settings
from allauth.account.adapter import DefaultAccountAdapter
from allauth.core.exceptions import ImmediateHttpResponse
from allauth.socialaccount.adapter import DefaultSocialAccountAdapter
from allauth.socialaccount.internal.flows.signup import clear_pending_signup
from allauth.socialaccount.providers.base import AuthProcess
from django.contrib import messages
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.mail import EmailMultiAlternatives
from django.shortcuts import redirect
from django.template.loader import render_to_string
from django.utils.crypto import get_random_string
from django.utils.translation import gettext

from .context import verifying_account_deletion


class AccountAdapter(DefaultAccountAdapter):
    mismatch = "We couldn't log you in. Check your email or handle and password, or create an account."
    error_messages = {
        **DefaultAccountAdapter.error_messages,
        "email_password_mismatch": mismatch,
        "username_password_mismatch": mismatch,
    }

    def send_mail(self, template_prefix, email, context):
        if (
            template_prefix == "account/email/login_code"
            and context.get("reauthentication")
            and verifying_account_deletion(context["request"])
        ):
            template_prefix = "account/email/delete_account_code"
        super().send_mail(template_prefix, email, context)

    def render_mail(self, template_prefix, email, context, headers=None):
        message = super().render_mail(template_prefix, email, context, headers)
        if isinstance(message, EmailMultiAlternatives) and not message.alternatives:
            content = {"subject": message.subject, "body": message.body}
            if context.get("signup_url"):
                content.update(action_url=context["signup_url"], action_label=gettext("Create a Tweet account"))
            elif context.get("password_reset_url"):
                content.update(action_url=context["password_reset_url"], action_label=gettext("Reset password"))
            message.attach_alternative(render_to_string("email/notification.html", content), "text/html")
        return message

    def clean_username(self, username, shallow=False):
        # Match the handles the mention parser can link. Keep existing accounts intact.
        if not (3 <= len(username) <= 30 and re.search(r"[A-Za-z0-9]", username)
                and re.fullmatch(r"[A-Za-z0-9_+-]+(?:\.[A-Za-z0-9_+-]+)*", username)):
            raise ValidationError("Use 3–30 letters, numbers, underscores, + or - with optional dots between them.")
        return super().clean_username(username.lower(), shallow=shallow)


def stop_signup(request, reason):
    clear_pending_signup(request)
    messages.warning(request, reason)
    raise ImmediateHttpResponse(redirect("account_login"))


class SocialAdapter(DefaultSocialAccountAdapter):
    def pre_social_login(self, request, sociallogin):
        if sociallogin.account.provider != "google" or sociallogin.user.pk:
            return
        verified = next((a.email for a in sociallogin.email_addresses if a.verified and a.primary), None)
        if not verified:
            stop_signup(request, "Google didn't confirm an email address. Try another Google account or sign up with email.")
        connecting = sociallogin.state.get("process") == AuthProcess.CONNECT and request.user.is_authenticated
        owners = User.objects.exclude(pk=request.user.pk) if connecting else User.objects.all()
        if (owners.filter(email__iexact=verified).exists() or
                owners.filter(emailaddress__email__iexact=verified).exists()):
            stop_signup(request, "This email already has a Tweet account. Log in the original way, then connect Google in Settings.")
        if connecting:
            return
        sociallogin.user.email = verified.lower()
        sociallogin.state.update(started=time.time(), signup_id=get_random_string(32))

    def is_open_for_signup(self, request, sociallogin):
        if time.time() - sociallogin.state.get("started", 0) > app_settings.LOGIN_TIMEOUT:
            stop_signup(request, "Your Google signup expired. Continue with Google again.")
        return super().is_open_for_signup(request, sociallogin)
