"""Exercise the upgrade on synthetic data in a separate in-memory database."""
import os

os.environ.update(DJANGO_ENV="development", DATABASE_URL="sqlite:///:memory:", REDIS_URL="",
                  DJANGO_SETTINGS_MODULE="project1.settings")
import django

django.setup()
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

if connection.vendor != "sqlite" or connection.settings_dict["NAME"] != ":memory:":
    raise RuntimeError("Only run against an isolated memory database.")
executor = MigrationExecutor(connection)
before = [("tweet", "0007_profile_bio_profile_location_profile_website_and_more"),
          ("auth", "0012_alter_user_first_name_max_length")]
apps = executor.migrate(before).apps
user = apps.get_model("auth", "User").objects.create(username="legacy")
Tweet = apps.get_model("tweet", "Tweet")
Like = apps.get_model("tweet", "Like")
original = Tweet.objects.create(user=user, text="Fixture")
for _ in range(2):
    Like.objects.create(user=user, tweet=original)
    Tweet.objects.create(user=user, text="Copy", reposted_from=original)
executor = MigrationExecutor(connection)
apps = executor.migrate(executor.loader.graph.leaf_nodes()).apps
Tweet = apps.get_model("tweet", "Tweet")
assert apps.get_model("tweet", "Profile").objects.filter(user_id=user.pk).exists()
assert apps.get_model("tweet", "Like").objects.count() == 1
assert Tweet.objects.get(pk=original.pk).publish_at == original.created_at
assert Tweet.objects.filter(kind="repost", hidden=False).count() == 1
assert Tweet.objects.filter(hidden=True).count() == 1
print("Legacy upgrade passed.")
