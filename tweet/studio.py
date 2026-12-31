from urllib.parse import urlsplit

from django import forms
from django.contrib.auth.decorators import login_required
from django.shortcuts import render

from .discovery import page_context
from .models import Showcase
from .previews import repository_slug, website_origin
from .selectors import timeline


class ShowcaseForm(forms.ModelForm):
    class Meta:
        model = Showcase
        fields = ("title", "stack", "repository", "website", "language", "code")
        widgets = {"code": forms.Textarea(attrs={"rows": 7, "spellcheck": "false", "placeholder": "Paste your snippet…"})}

    def __init__(self, *args, kind, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance.kind = kind
        self.fields["language"].choices = [("", "Choose language"), *Showcase._meta.get_field("language").choices]
        if kind == "code":
            for key in ("stack", "website", "repository"):
                self.fields.pop(key)
            self.fields["code"].required = True

    def clean(self):
        data = super().clean()
        for key in ("website", "repository"):
            if not data.get(key):
                continue
            parts = urlsplit(data[key])
            if parts.scheme != "https" or parts.username is not None:
                self.add_error(key, "Use a public HTTPS link without credentials.")
            elif key == "repository" and not repository_slug(data[key]):
                self.add_error(key, "Use a link like https://github.com/owner/repository.")
            elif key == "website" and not website_origin(data[key]):
                self.add_error(key, "Enter a public HTTPS website.")
        if data.get("code") and not data.get("language"):
            self.add_error("language", "Choose a language for your snippet.")
        return data


@login_required
def studio(request):
    kind = "code" if request.GET.get("tab") == "code" else "project"
    posts = timeline(request.user, feed=True).filter(showcase__kind=kind)
    return render(request, "community/studio.html", {"kind": kind, **page_context(request, posts)})
