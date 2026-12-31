"""Store validated images and serve local previews through authorized views."""
from uuid import uuid4
import re

import cloudinary
from cloudinary import uploader
from cloudinary.exceptions import Error
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import UploadedFile
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.templatetags.static import static
from django.views.decorators.cache import never_cache
from urllib3.exceptions import HTTPError

from .selectors import people

TYPES = {"jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp", "gif": "image/gif"}


class PhotoUploadError(ValidationError):
    pass


def cloud_ready():
    config = cloudinary.config()
    return bool(config.cloud_name and config.api_key and config.api_secret)


def local_image(photo):
    return photo and re.fullmatch(r"tweet-local/[a-f0-9]{32}", getattr(photo, "public_id", ""))


def store_image(photo, *, private=False):
    if not isinstance(photo, UploadedFile):
        return photo
    photo.seek(0)
    try:
        if cloud_ready():
            return uploader.upload_resource(photo, type="authenticated" if private else "upload",
                                            resource_type="image", timeout=20)
        if settings.LOCAL_IMAGE_UPLOADS:
            extension = photo.image.format.lower()
            name = default_storage.save(f"tweet-local/{uuid4().hex}.{extension}", photo)
            return cloudinary.CloudinaryImage(name.rsplit(".", 1)[0], format=extension, type="upload")
    except (Error, HTTPError, OSError, ValueError) as exc:
        raise PhotoUploadError("We couldn't save the photo. Choose another image or try again later.") from exc
    raise PhotoUploadError("Photo uploads are unavailable. Please try again later or remove the image.")


def local_response(photo):
    if not settings.LOCAL_IMAGE_UPLOADS or not local_image(photo) or photo.format not in TYPES:
        raise Http404
    try:
        stream = default_storage.open(f"{photo.public_id}.{photo.format}", "rb")
    except FileNotFoundError:
        raise Http404
    response = FileResponse(stream, content_type=TYPES[photo.format])
    response["X-Content-Type-Options"] = "nosniff"
    return response


def sample_url(photo):
    # Only bundled, intentionally public illustrations use this path.
    key = getattr(photo, "public_id", "") or ""
    if re.fullmatch(r"tweet-demo/[a-z0-9-]+", key):
        return static("tweet/samples/" + key.split("/")[1] + ".svg")
    return ""


def profile_url(photo):
    if not photo:
        return ""
    sample = sample_url(photo)
    if sample:
        return sample
    if local_image(photo):
        if settings.LOCAL_IMAGE_UPLOADS:
            return reverse("profile_image", args=[photo.public_id.split("/")[1]])
        return ""
    try:
        return getattr(photo, "url", "")
    except ValueError:
        return ""


@never_cache
def profile_image(request, key):
    if not settings.LOCAL_IMAGE_UPLOADS or not re.fullmatch(r"[a-f0-9]{32}", key):
        raise Http404
    from django.db.models import Q
    prefix = f"image/upload/tweet-local/{key}."
    user = get_object_or_404(people(request.user).filter(
        Q(profile__avatar__startswith=prefix) | Q(profile__cover__startswith=prefix)))
    for photo in (user.profile.avatar, user.profile.cover):
        if local_image(photo) and photo.public_id == f"tweet-local/{key}":
            return local_response(photo)
    raise Http404
