from datetime import timedelta
from io import BytesIO
from pathlib import PurePath

from django import forms
from django.core.exceptions import SuspiciousFileOperation
from django.contrib.auth.decorators import login_required
from django.db.models import Sum
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from django.utils.text import get_valid_filename
from django.views.decorators.cache import never_cache

from .models import Article, Resource
from .selectors import visible


POST_TEMPLATES = {
    "question": ("Ask a question", "I'm trying to…\n\nWhat I've tried…\n\nWhat would you suggest?"),
    "progress": ("Share progress", "What I’m working on…\n\nWhat changed today…\n\nWhat’s next…"),
    "tip": ("Share a tip", "A small thing that helped me…\n\nHow to try it…"),
    "resource": ("Share a resource", "What it is…\n\nWho it might help…\n\nHow to use it…"),
}

EXPIRATIONS = {"hour": timedelta(hours=1), "day": timedelta(days=1),
               "week": timedelta(days=7), "month": timedelta(days=30)}
RESOURCE_LIMIT = 1024 * 1024
RESOURCE_QUOTA = 10 * RESOURCE_LIMIT
RESOURCE_SUFFIXES = {".pdf", ".zip", ".txt", ".md", ".csv", ".json"}


class ArticleForm(forms.ModelForm):
    class Meta:
        model = Article
        fields = ("title", "body")
        widgets = {"body": forms.Textarea(attrs={"rows": 12, "placeholder": "Write your article…"})}


class PublishOptions(forms.Form):
    expires = forms.ChoiceField(required=False, label="Post visibility duration", choices=[
        ("", "Keep current setting"), ("never", "No expiry"), ("hour", "1 hour"),
        ("day", "24 hours"), ("week", "7 days"), ("month", "30 days"),
    ])
    resource = forms.FileField(required=False, label="Resource file",
                               widget=forms.ClearableFileInput(attrs={"accept": ",".join(sorted(RESOURCE_SUFFIXES))}))
    remove_resource = forms.BooleanField(required=False, label="Remove the current file")

    def __init__(self, *args, post=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.post = post
        self.current_resource = Resource.objects.defer("data").filter(tweet=post).first() if post else None
        if not post or not post.expires_at:
            self.fields["expires"].choices = [("never", "No expiry"), *list(self.fields["expires"].choices)[2:]]
        if not self.current_resource:
            self.fields.pop("remove_resource")

    def clean_resource(self):
        upload = self.cleaned_data.get("resource")
        if upload and (upload.size > RESOURCE_LIMIT or PurePath(upload.name).suffix.lower() not in RESOURCE_SUFFIXES):
            raise forms.ValidationError("Choose a PDF, ZIP, TXT, Markdown, CSV or JSON file up to 1 MB.")
        return upload

    def clean(self):
        data = super().clean()
        if data.get("resource") and data.get("remove_resource"):
            self.add_error("remove_resource", "Choose either a replacement file or remove the current one.")
        return data

    def apply_expiration(self, post, now):
        choice = self.cleaned_data["expires"]
        if choice == "never":
            post.expires_at = None
        elif choice in EXPIRATIONS:
            post.expires_at = max(post.publish_at, now) + EXPIRATIONS[choice]

    def check_quota(self, user):
        upload = self.cleaned_data.get("resource")
        if upload:
            files = Resource.objects.filter(tweet__user=user)
            if self.post:
                files = files.exclude(tweet=self.post)
            used = files.aggregate(total=Sum("size", default=0))["total"]
            if used + upload.size > RESOURCE_QUOTA:
                self.add_error("resource", "You’ve reached the 10 MB resource limit. Remove a file before adding another.")

    def save_resource(self, post):
        upload = self.cleaned_data.get("resource")
        if upload:
            suffix = PurePath(upload.name).suffix.lower()
            try:
                stem = get_valid_filename(PurePath(upload.name).stem[:96])
            except SuspiciousFileOperation:
                stem = "download"
            Resource.objects.update_or_create(tweet=post, defaults={
                "name": stem + suffix, "size": upload.size, "data": upload.read(),
            })
        elif self.cleaned_data.get("remove_resource"):
            Resource.objects.filter(tweet=post).delete()


@never_cache
@login_required
def download_resource(request, pk):
    post = get_object_or_404(visible(request.user).only("pk"), pk=pk)
    resource = get_object_or_404(Resource, tweet=post)
    response = FileResponse(BytesIO(resource.data), as_attachment=True, filename=resource.name,
                            content_type="application/octet-stream")
    response["X-Content-Type-Options"] = "nosniff"
    return response
