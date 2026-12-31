from django.db import migrations
from django.db.models import Count, F, Min


def backfill(apps, schema_editor):
    Profile = apps.get_model("tweet", "Profile")
    User = apps.get_model("auth", "User")
    Tweet = apps.get_model("tweet", "Tweet")
    Like = apps.get_model("tweet", "Like")
    Profile.objects.bulk_create(
        [Profile(user_id=pk) for pk in User.objects.filter(profile__isnull=True).values_list("pk", flat=True)],
        batch_size=500, ignore_conflicts=True,
    )
    Tweet.objects.update(publish_at=F("created_at"))
    copies = Tweet.objects.exclude(reposted_from=None)
    copies.update(kind="repost")
    for model, field in [(Like, "tweet_id"), (Tweet, "reposted_from_id")]:
        rows = model.objects.all() if model == Like else copies
        duplicates = rows.values("user_id", field).annotate(total=Count("id"), keep=Min("id")).filter(total__gt=1)
        for row in list(duplicates):
            extra = rows.filter(user_id=row["user_id"], **{field: row[field]}).exclude(pk=row["keep"])
            if model == Like:
                extra.delete()
            else:
                extra.update(kind="quote", hidden=True)


class Migration(migrations.Migration):
    dependencies = [("tweet", "0008_social")]
    operations = [migrations.RunPython(backfill)]
