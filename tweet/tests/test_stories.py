from datetime import timedelta

from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone

from tweet.context import spark_for
from tweet.models import Follow, PostWatch, Tweet
from tweet.selectors import unread_updates, visible


class StoryTests(TestCase):
    def setUp(self):
        self.author = User.objects.create_user("author")
        self.reader = User.objects.create_user("reader")
        self.root = Tweet.objects.create(user=self.author, text="First sketch")
        self.path = f"/tweet/{self.root.pk}/"
        self.client.force_login(self.reader)

    def test_watch_update_catch_up_and_unfollow(self):
        for _ in range(2):
            self.client.post(self.path + "watch/", {"enabled": "1"})
        self.assertEqual(PostWatch.objects.count(), 1)
        self.assertFalse(Follow.objects.exists())
        self.assertFalse(unread_updates(self.reader).exists())
        self.client.force_login(self.author)
        for text in ("First colors", "Final version"):
            response = self.client.post(self.path + "update/", {"text": text})
            self.assertRedirects(response, self.path + "#updates", fetch_redirect_response=False)
        self.assertContains(self.client.get("/tweet/updates/?tab=mine"), "Final version")
        self.client.force_login(self.reader)
        self.assertContains(self.client.get("/tweet/profile/author/?tab=series"), "First sketch")
        self.assertTrue(self.client.get("/tweet/alerts/").context["new_updates"])
        inbox = self.client.get("/tweet/updates/")
        self.assertContains(inbox, "Final version")
        self.assertEqual(len(inbox.context["pages"]), 1)
        self.assertContains(self.client.get(self.path), "First colors")
        self.assertFalse(unread_updates(self.reader).exists())
        self.client.post(self.path + "watch/", {"enabled": "0"})
        self.assertFalse(PostWatch.objects.exists())

    def test_only_owner_can_append_and_permissions_are_inherited(self):
        self.assertEqual(self.client.post(self.path + "update/", {"text": "fake"}).status_code, 404)
        self.root.audience = "circle"
        self.root.save()
        self.assertEqual(self.client.post(self.path + "watch/", {"enabled": "1"}).status_code, 404)
        self.client.force_login(self.author)
        self.assertEqual(self.client.post(self.path + "watch/", {"enabled": "1"}).status_code, 404)
        self.client.post(self.path + "update/", {"text": "A secret", "audience": "public"})
        update = Tweet.objects.get(kind="update")
        self.assertEqual(update.audience, "circle")
        self.assertFalse(visible(self.reader).exists())
        self.author.profile.circle.add(self.reader)
        self.assertTrue(visible(self.reader).filter(pk=update.pk).exists())
        self.root.hidden = True
        self.root.save()
        self.assertFalse(visible(self.reader).exists())

    def test_invalid_update_does_not_turn_into_reply(self):
        self.client.force_login(self.author)
        response = self.client.post(self.path + "update/", {"text": "#" + "a" * 51})
        self.assertContains(response, "Keep each hashtag")
        self.assertFalse(self.root.comments.exists())
        self.assertFalse(self.root.reposts.exists())

    def test_muting_and_blocking(self):
        self.client.post(self.path + "watch/", {"enabled": "1"})
        Tweet.objects.create(user=self.author, kind="update", reposted_from=self.root, text="Update")
        self.reader.profile.muted.add(self.author)
        self.assertFalse(unread_updates(self.reader).exists())
        self.assertNotContains(self.client.get("/tweet/updates/"), "First sketch")
        self.client.post(f"/tweet/people/{self.author.pk}/block/")
        self.assertFalse(PostWatch.objects.exists())

    def test_spark_today_and_history(self):
        today = timezone.localdate()
        yesterday = today - timedelta(days=1)
        old = Tweet.objects.create(user=self.reader, text="Yesterday #DailySpark", publish_at=timezone.now()-timedelta(days=1))
        path = "/tweet/spark/"
        data = {"day": today.isoformat(), "answer": "Small win", "audience": "followers"}
        self.assertRedirects(self.client.post(path, data), path)
        answer = Tweet.objects.get(text="Small win\n#DailySpark")
        self.assertFalse(visible(self.author).filter(pk=answer.pk).exists())
        self.assertNotContains(self.client.get(path), old.text)
        archive = self.client.get(path, {"day": yesterday.isoformat()})
        self.assertContains(archive, spark_for(yesterday))
        self.assertEqual(archive.context["tweets"], [old])
        data["day"] = yesterday.isoformat()
        self.assertContains(self.client.post(path, data), "prompt changed")
        self.assertEqual(Tweet.objects.filter(user=self.reader).count(), 2)
