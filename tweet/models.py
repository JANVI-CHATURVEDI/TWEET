import re
from cloudinary.models import CloudinaryField
from django.contrib.auth.models import User
from django.db import models, transaction
from django.db.models import Q
from django.utils import timezone


class Profile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    avatar = CloudinaryField("avatar", blank=True, null=True)
    cover = CloudinaryField("cover", blank=True, null=True)
    display_name = models.CharField(max_length=60, blank=True)
    bio = models.TextField(blank=True)
    location = models.CharField(max_length=100, blank=True)
    website = models.URLField(blank=True)
    verified = models.BooleanField(default=False)
    private = models.BooleanField(default=False)
    quiet = models.BooleanField(default=False)
    email_alerts = models.BooleanField(default=False)
    show_presence = models.BooleanField(default=False)
    receipts = models.BooleanField(default=True)
    allow_requests = models.BooleanField(default=True)
    muted_words = models.CharField(max_length=300, blank=True)
    pinned = models.ForeignKey("Tweet", null=True, blank=True, on_delete=models.SET_NULL)
    blocked = models.ManyToManyField(User, related_name="blocked_by", blank=True)
    muted = models.ManyToManyField(User, related_name="muted_by", blank=True)
    topics = models.ManyToManyField("Tag", related_name="subscribers", blank=True)
    circle = models.ManyToManyField(User, related_name="circles", blank=True)

    def __str__(self):
        return self.user.username


class Follow(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="following")
    target = models.ForeignKey(User, on_delete=models.CASCADE, related_name="followers")
    accepted = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("user", "target")
        constraints = [models.CheckConstraint(condition=~Q(user=models.F("target")), name="no_self_follow")]


class Tag(models.Model):
    name = models.CharField(max_length=50, unique=True)

    def __str__(self):
        return f"#{self.name}"


class Tweet(models.Model):
    AUDIENCES = [("public", "Everyone"), ("followers", "Followers"), ("circle", "Circle")]
    MOODS = [("joy", "Happy"), ("calm", "Calm"), ("idea", "Inspired"), ("curious", "Curious")]
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    text = models.TextField(max_length=280)
    photo = CloudinaryField("photo", type="authenticated", blank=True, null=True)
    alt = models.CharField(blank=True, max_length=240)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    publish_at = models.DateTimeField(default=timezone.now, db_index=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    alerts_pending = models.BooleanField(default=False, db_index=True)
    audience = models.CharField(max_length=12, choices=AUDIENCES, default="public")
    mood = models.CharField(max_length=10, choices=MOODS, blank=True)
    hidden = models.BooleanField(default=False)
    removed = models.BooleanField(default=False)
    tags = models.ManyToManyField(Tag, blank=True, related_name="tweets_tag_set")
    reposted_from = models.ForeignKey("self", on_delete=models.SET_NULL, null=True, blank=True, related_name="reposts")
    kind = models.CharField(max_length=8, default="post", choices=[
        ("post", "Post"), ("repost", "Repost"), ("quote", "Quote"), ("thread", "Thread"), ("update", "Update"),
        ("inspired", "Inspired by")
    ])

    class Meta:
        indexes = [models.Index(fields=["user", "-publish_at", "-id"])]
        constraints = [models.UniqueConstraint(fields=["user", "reposted_from"],
                       condition=Q(kind="repost"), name="unique_repost")]

    @transaction.atomic
    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        if kwargs.get("update_fields") and "text" not in kwargs["update_fields"]:
            return
        names = {s.lower() for s in re.findall(r"#(\w+)", self.text) if len(s.lower()) <= 50}
        Tag.objects.bulk_create([Tag(name=n) for n in sorted(names)], ignore_conflicts=True)
        self.tags.set(Tag.objects.filter(name__in=names))

    def __str__(self):
        return f"{self.user.username}: {self.text[:20]}"


class PostWatch(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    tweet = models.ForeignKey(Tweet, related_name="watchers", on_delete=models.CASCADE)
    seen_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "tweet"], name="unique_post_watch")]


class Article(models.Model):
    tweet = models.OneToOneField(Tweet, related_name="article", on_delete=models.CASCADE)
    title = models.CharField(max_length=100)
    body = models.TextField(max_length=16000)


class Resource(models.Model):
    tweet = models.OneToOneField(Tweet, related_name="resource", on_delete=models.CASCADE)
    name = models.CharField(max_length=120)
    size = models.PositiveIntegerField()
    data = models.BinaryField()


class CreatorTopic(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="creator_topics")
    creator = models.ForeignKey(User, on_delete=models.CASCADE, related_name="+")
    tag = models.ForeignKey(Tag, on_delete=models.CASCADE)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "creator", "tag"], name="unique_creator_topic"),
            models.CheckConstraint(condition=~Q(user=models.F("creator")), name="no_self_creator_topic"),
        ]


class Comment(models.Model):
    tweet = models.ForeignKey(Tweet, on_delete=models.CASCADE, related_name="comments")
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    text = models.CharField(max_length=200)
    created_at = models.DateTimeField(auto_now_add=True)
    parent = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL, related_name="replies")
    likes = models.ManyToManyField(User, related_name="liked_comments", blank=True)
    hidden = models.BooleanField(default=False)


class Like(models.Model):
    tweet = models.ForeignKey(Tweet, on_delete=models.CASCADE, related_name="likes")
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("user", "tweet")


class Bookmark(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    tweet = models.ForeignKey(Tweet, on_delete=models.CASCADE, related_name="saves")
    collection = models.CharField(max_length=50, default="Saved")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("user", "tweet")


class Revision(models.Model):
    tweet = models.ForeignKey(Tweet, on_delete=models.CASCADE, related_name="revisions")
    text = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)


class Attachment(models.Model):
    tweet = models.ForeignKey(Tweet, on_delete=models.CASCADE, related_name="attachments")
    photo = CloudinaryField("photo", type="authenticated")
    alt = models.CharField(max_length=240, blank=True)


class Draft(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    text = models.TextField(max_length=280)
    updated_at = models.DateTimeField(auto_now=True)


class Choice(models.Model):
    tweet = models.ForeignKey(Tweet, on_delete=models.CASCADE, related_name="choices")
    label = models.CharField(max_length=80)


class Vote(models.Model):
    tweet = models.ForeignKey(Tweet, on_delete=models.CASCADE)
    choice = models.ForeignKey(Choice, on_delete=models.CASCADE, related_name="votes")
    user = models.ForeignKey(User, on_delete=models.CASCADE)

    class Meta:
        unique_together = ("user", "tweet")


class Impression(models.Model):
    tweet = models.ForeignKey(Tweet, on_delete=models.CASCADE, related_name="views")
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    day = models.DateField(default=timezone.localdate)

    class Meta:
        unique_together = ("user", "tweet", "day")


class Alert(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="alerts")
    actor = models.ForeignKey(User, on_delete=models.CASCADE)
    tweet = models.ForeignKey(Tweet, null=True, on_delete=models.CASCADE)
    action = models.CharField(max_length=60)
    read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["user", "read", "-id"])]


class Conversation(models.Model):
    first = models.ForeignKey(User, on_delete=models.CASCADE, related_name="+")
    second = models.ForeignKey(User, on_delete=models.CASCADE, related_name="+")
    initiator = models.ForeignKey(User, on_delete=models.CASCADE)
    accepted = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("first", "second")
        constraints = [models.CheckConstraint(condition=Q(first__lt=models.F("second")), name="ordered_pair")]


class Message(models.Model):
    room = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="messages")
    sender = models.ForeignKey(User, on_delete=models.CASCADE)
    text = models.CharField(max_length=2000, blank=True)
    image = models.BinaryField(null=True, blank=True)
    image_type = models.CharField(max_length=40, blank=True)
    read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)


class Report(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="reports")
    target = models.ForeignKey(User, on_delete=models.CASCADE)
    tweet = models.ForeignKey(Tweet, null=True, blank=True, on_delete=models.SET_NULL)
    comment = models.ForeignKey(Comment, null=True, blank=True, on_delete=models.SET_NULL)
    reason = models.CharField(max_length=500)
    status = models.CharField(max_length=16, default="open", choices=[
        ("open", "Open"), ("resolved", "Resolved"), ("dismissed", "Dismissed"), ("appeal", "Appeal")
    ])
    created_at = models.DateTimeField(auto_now_add=True)


class Whisper(models.Model):
    flagged = models.BooleanField(default=False)
    author = models.ForeignKey(User, on_delete=models.CASCADE)
    text = models.CharField(max_length=280)
    created_at = models.DateTimeField(auto_now_add=True)
    edited_at = models.DateTimeField(null=True, blank=True)
    photo = CloudinaryField("photo", type="authenticated", blank=True, null=True)
    alt = models.CharField(max_length=240, blank=True)
    hidden = models.BooleanField(default=False)


class WhisperChoice(models.Model):
    note = models.ForeignKey(Whisper, related_name="choices", on_delete=models.CASCADE)
    label = models.CharField(max_length=80)


class Echo(models.Model):
    note = models.ForeignKey(Whisper, related_name="echoes", on_delete=models.CASCADE)
    reader = models.ForeignKey(User, on_delete=models.CASCADE)
    offered = models.BooleanField(default=False)
    accepted = models.BooleanField(default=False)
    liked = models.BooleanField(default=True)
    saved = models.BooleanField(default=False)
    choice = models.ForeignKey(WhisperChoice, null=True, blank=True, on_delete=models.SET_NULL, related_name="votes")

    class Meta:
        unique_together = ("note", "reader")


class WhisperReply(models.Model):
    note = models.ForeignKey(Whisper, related_name="replies", on_delete=models.CASCADE)
    author = models.ForeignKey(User, on_delete=models.CASCADE)
    parent = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL)
    text = models.CharField(max_length=200)
    created_at = models.DateTimeField(auto_now_add=True)
    edited_at = models.DateTimeField(null=True, blank=True)
    hidden = models.BooleanField(default=False)
    flagged = models.BooleanField(default=False)
    likes = models.ManyToManyField(User, related_name="+", blank=True)

    class Meta:
        indexes = [models.Index(fields=["note", "-id"])]


class Showcase(models.Model):
    tweet = models.OneToOneField(Tweet, on_delete=models.CASCADE)
    kind = models.CharField(max_length=8, choices=[("project", "Project"), ("code", "Code")])
    title = models.CharField(max_length=70)
    stack = models.CharField(max_length=90, blank=True)
    repository = models.URLField(blank=True)
    website = models.URLField(blank=True)
    language = models.CharField(max_length=14, blank=True, choices=[
        (label, label) for label in ("Python", "JavaScript", "TypeScript", "CSS", "SQL", "Java", "C++", "Plain text")
    ])
    code = models.TextField(max_length=4000, blank=True)


class Space(models.Model):
    kind = models.CharField(max_length=6, choices=[("chat", "Group chat"), ("board", "Shared board")])
    name = models.CharField(max_length=55)
    owner = models.ForeignKey(User, on_delete=models.CASCADE)
    updated_at = models.DateTimeField(auto_now=True)


class Membership(models.Model):
    space = models.ForeignKey(Space, on_delete=models.CASCADE, related_name="members")
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    joined = models.BooleanField(default=False)
    last_read = models.PositiveBigIntegerField(default=0)

    class Meta:
        unique_together = ("space", "user")


class GroupMessage(models.Model):
    space = models.ForeignKey(Space, on_delete=models.CASCADE, related_name="messages")
    sender = models.ForeignKey(User, on_delete=models.CASCADE)
    text = models.CharField(max_length=1200)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["space", "-id"])]


class BoardItem(models.Model):
    space = models.ForeignKey(Space, on_delete=models.CASCADE, related_name="items")
    tweet = models.ForeignKey(Tweet, on_delete=models.CASCADE)
    saved_by = models.ForeignKey(User, on_delete=models.CASCADE)

    class Meta:
        unique_together = ("space", "tweet")
