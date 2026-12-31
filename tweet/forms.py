import re
from django.conf import settings
from django import forms
from allauth.account.forms import LoginForm, SignupForm
from allauth.socialaccount.forms import SignupForm as SocialSignupForm
from django.contrib import messages
from django.db import IntegrityError, transaction
from django.shortcuts import redirect
from django.utils import timezone
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError

from .images import PhotoUploadError, cloud_ready, store_image
from .models import Comment, Profile, Tweet


class Picture(forms.ImageField):
    """Validate Cloudinary uploads and locally stored message attachments."""
    def __init__(self, *, local=False, **kwargs):
        self.local = local
        super().__init__(required=False, **kwargs)

    def to_python(self, data):
        if data and data.size > 5 * 1024 * 1024:
            raise ValidationError("Choose an image smaller than 5 MB.")
        file = super().to_python(data)
        if file and (file.image.format not in {"JPEG", "PNG", "WEBP", "GIF"} or
                     file.image.width * file.image.height > 20000000):
            raise ValidationError("Use a JPG, PNG, GIF or WebP up to 20 megapixels.")
        if file and not self.local and not settings.LOCAL_IMAGE_UPLOADS and not cloud_ready():
            raise ValidationError("Photo uploads are unavailable. Please try again later or remove the image.")
        return file


class TweetForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["mood"].choices = [("", "No mood"), *Tweet.MOODS]
        if not self.instance.pk:
            self.initial["publish_at"] = None
        if self.is_bound and "audience" not in self.data:
            self.data = self.data.copy()
            self.data["audience"] = self.instance.audience

    photo = Picture()
    publish_at = forms.DateTimeField(required=False, widget=forms.DateTimeInput(attrs={"type": "datetime-local"}))

    class Meta:
        model = Tweet
        fields = ["text", "photo", "alt", "audience", "mood", "publish_at"]
        widgets = {"text": forms.Textarea(attrs={"rows": 4, "placeholder": "What’s on your mind?"})}

    def clean_publish_at(self):
        scheduled = self.cleaned_data["publish_at"]
        if self.instance.pk:
            return self.instance.publish_at
        if scheduled and scheduled <= timezone.now():
            raise ValidationError("Choose a future time in UTC or clear the schedule to post now.")
        return scheduled

    def clean_text(self):
        text = self.cleaned_data["text"]
        if any(len(tag.lower()) > 50 for tag in re.findall(r"#(\w+)", text)):
            raise forms.ValidationError("Keep each hashtag to 50 characters or less.")
        return text


class HandleLoginForm(LoginForm):
    def clean_login(self):
        value = super().clean_login()
        if value.startswith("@") and value.count("@") == 1:
            return value[1:]
        return value


class HandleMixin:
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].widget.attrs.update(
            maxlength=30, minlength=3, autocapitalize="none", spellcheck="false", placeholder="your_handle",
            **{"aria-describedby": "id_username_helptext"},
        )

    def try_save(self, request):
        try:
            return super().try_save(request)
        except IntegrityError:
            # A second signup can claim the same handle after form validation.
            if not User.objects.filter(username__iexact=self.cleaned_data["username"]).exists():
                raise
            messages.warning(request, "That handle was just taken. Please choose another one.")
            if isinstance(self, SocialSignupForm):
                from allauth.socialaccount.internal.flows.signup import redirect_to_signup
                return None, redirect_to_signup(request, self.sociallogin)
            return None, redirect("account_signup")


class GoogleSignupForm(HandleMixin, SocialSignupForm):
    signup_id = forms.CharField(widget=forms.HiddenInput)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.initial.update(username="", signup_id=self.sociallogin.state["signup_id"])
        self.fields["email"].disabled = True

    def clean(self):
        data = super().clean()
        if data.get("signup_id") != self.initial["signup_id"]:
            raise ValidationError("Google accounts changed. Refresh this page before continuing.")
        if self.account_already_exists:
            raise ValidationError("This email is already registered. Log in with your existing account.")
        return data

    @transaction.atomic
    def save(self, request):
        return super().save(request)


class UserRegistrationForm(HandleMixin, SignupForm):
    avatar = Picture()

    def try_save(self, request):
        try:
            return super().try_save(request)
        except PhotoUploadError as error:
            self.add_error("avatar", error)
            from django.template.response import TemplateResponse
            return None, TemplateResponse(request, "account/signup.html", {"form": self})

    @transaction.atomic
    def save(self, request):
        user = super().save(request)
        avatar = self.cleaned_data.get("avatar")
        if avatar:
            user.profile.avatar = store_image(avatar)
            user.profile.save(update_fields=["avatar"])
        return user


class CommentForm(forms.ModelForm):
    class Meta:
        model = Comment
        fields = ["text"]


class ProfileForm(forms.ModelForm):
    avatar = Picture()
    cover = Picture()
    bio = forms.CharField(required=False, max_length=500, widget=forms.Textarea)

    class Meta:
        model = Profile
        fields = ["avatar", "cover", "display_name", "bio", "location", "website"]


class PreferencesForm(forms.ModelForm):
    class Meta:
        model = Profile
        fields = ["private", "quiet", "email_alerts", "show_presence", "receipts", "allow_requests", "muted_words"]
        labels = {"private": "Private account", "quiet": "Quiet mode · hide counts and pause alerts",
                  "receipts": "Share read receipts", "allow_requests": "Allow message requests",
                  "show_presence": "Show online status", "muted_words": "Muted words, separated by commas"}
