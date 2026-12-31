from smtplib import SMTPException

from allauth.account.decorators import reauthentication_required
from allauth.account.adapter import get_adapter
from allauth.account.internal.flows import email_verification
from allauth.account.stages import EmailVerificationStage, LoginStageController
from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .forms import PreferencesForm, ProfileForm
from .models import Comment, Report, Tweet
from .images import store_image


@require_POST
def resend_verification(request):
    # Bind the recipient to the pending login and reuse allauth's send limits.
    stage = LoginStageController.enter(request, EmailVerificationStage.key)
    user = stage.login.user if stage else None
    if request.user.is_authenticated or not user or not user.is_active:
        messages.info(request, "Log in again to request a new verification link.")
        return redirect("account_login")
    address = email_verification.get_address_for_login(stage.login)
    if not address or address.verified:
        return redirect("account_login")
    try:
        if not email_verification.send_verification_email_to_address(request, address):
            messages.info(request, "Please wait a few minutes before requesting another link.")
    except (SMTPException, OSError):
        messages.error(request, "We couldn't send the email. Please try again in a few minutes.")
    return redirect("account_email_verification_sent")


def available(request):
    name = request.GET.get("name", "").strip()
    try:
        handle = get_adapter().clean_username(name)
    except ValidationError as error:
        return JsonResponse({"available": False, "taken": error.code == "username_taken"})
    return JsonResponse({"available": True, "handle": handle})


@login_required
def edit_profile(request):
    form = ProfileForm(request.POST if request.method == "POST" else None, request.FILES or None, instance=request.user.profile)
    if form.is_valid():
        for field in ("avatar", "cover"):
            if field in request.FILES:
                try:
                    setattr(form.instance, field, store_image(form.cleaned_data[field]))
                except ValidationError as error:
                    form.add_error(field, error)
                    return render(request, "edit_profile.html", {"form": form})
        form.save()
        messages.success(request, "Profile updated.")
        return redirect("profile", request.user.username)
    return render(request, "edit_profile.html", {"form": form})


@login_required
def preferences(request):
    form = PreferencesForm(request.POST if request.method == "POST" else None, instance=request.user.profile)
    if form.is_valid():
        form.save()
        messages.success(request, "Preferences saved.")
        return redirect("settings")
    profile = request.user.profile
    lists = [
        {"label": "Your circle", "action": "uncircle", "members": profile.circle.all()},
        {"label": "Muted accounts", "action": "unmute", "members": profile.muted.all()},
        {"label": "Blocked accounts", "action": "unblock", "members": profile.blocked.all()},
        {"label": "Followers", "action": "remove", "members": User.objects.filter(following__target=request.user, following__accepted=True)},
    ]
    return render(request, "social/settings.html", {
        "form": form, "privacy_lists": lists,
        "hidden_posts": Tweet.objects.filter(user=request.user, hidden=True, kind="post").order_by("-pk")[:30],
        "hidden_comments": Comment.objects.filter(user=request.user, hidden=True).order_by("-pk")[:30],
    })


@login_required
@require_POST
def appeal(request, kind, pk):
    if kind not in ("post", "comment"):
        return redirect("settings")
    model = Tweet if kind == "post" else Comment
    item = get_object_or_404(model, user=request.user, hidden=True, pk=pk)
    reason = request.POST.get("reason", "").strip()
    if 1 <= len(reason) <= 500:
        Report.objects.get_or_create(
            user=request.user, target=request.user, status="appeal", defaults={"reason": reason},
            **({"tweet": item} if model == Tweet else {"comment": item}),
        )
        messages.success(request, "Your appeal is in the review queue.")
    return redirect("settings")


@login_required
@require_POST
@reauthentication_required
def close_account(request):
    user = request.user
    if request.POST.get("confirm") != user.username or user.is_staff:
        messages.error(request, "Enter your username exactly. Staff accounts require administrator review.")
        return redirect("settings")
    deleting = request.POST.get("mode") == "delete"
    if deleting:
        user.delete()
    else:
        user.is_active = False
        user.save(update_fields=["is_active"])
    logout(request)
    if deleting:
        messages.success(request, "Your account has been permanently deleted.")
    return redirect("landing")
