from datetime import timedelta
from django.contrib import admin
from django.contrib.auth.models import User
from django.utils import timezone
from .models import Comment, Follow, Like, Profile, Report, Tag, Tweet, Whisper, WhisperReply


@admin.register(Whisper)
class WhisperAdmin(admin.ModelAdmin):
    list_display = ("id", "author", "flagged", "hidden", "created_at")
    list_filter = ("flagged", "hidden")
    readonly_fields = ("author", "text")
    ordering = ("-flagged", "-pk")


@admin.register(WhisperReply)
class WhisperReplyAdmin(admin.ModelAdmin):
    list_display = ("id", "note_id", "author", "flagged", "hidden", "created_at")
    list_filter = ("flagged", "hidden")
    readonly_fields = ("note", "author", "parent", "text")
    ordering = ("-flagged", "-pk")


admin.site.site_header = "Tweet · Community operations"
admin.site.index_title = "Moderation & accounts"
admin.site.index_template = "admin/overview.html"


def community_metrics(request):
    since = timezone.now() - timedelta(days=7)
    stats = {
        "Active accounts": User.objects.filter(is_active=True).count(),
        "Signups this week": User.objects.filter(date_joined__gte=since).count(),
        "Posts this week": Tweet.objects.filter(hidden=False, removed=False, kind="post",
                                               publish_at__range=(since, timezone.now())).count(),
        "Open reports": Report.objects.filter(status="open").count(),
        "Pending appeals": Report.objects.filter(status="appeal").count(),
    }
    return stats


@admin.register(Report)
class ReportAdmin(admin.ModelAdmin):
    list_display = ("target", "status", "reason", "user", "created_at")
    list_filter = ("status", "created_at")
    search_fields = ("target__username", "user__username", "reason")
    readonly_fields = ("user", "target", "tweet", "comment", "reason", "created_at")
    list_editable = ("status",)


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "display_name", "private", "verified")
    list_editable = ("verified",)
    search_fields = ("user__username", "display_name")
    fields = ("user", "display_name", "verified", "bio", "website")
    readonly_fields = ("user",)


@admin.register(Tweet, Comment)
class ContentAdmin(admin.ModelAdmin):
    list_display = ("user", "text", "created_at", "hidden")
    search_fields = ("user__username", "text")
    list_filter = ("hidden", "created_at")
    list_editable = ("hidden",)
    fields = ("user", "text", "hidden")
    readonly_fields = ("user", "text")

    def has_add_permission(self, request):
        return False


admin.site.register([Tag, Like, Follow])
