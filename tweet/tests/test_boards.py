from django.contrib.auth.models import User
from django.test import TestCase

from tweet.models import BoardItem, Bookmark, Space, Tweet


class BoardTests(TestCase):
    def setUp(self):
        self.a, self.b, self.c = [User.objects.create_user(n) for n in ("one", "two", "three")]
        self.post = Tweet.objects.create(user=self.a, text="A secret recipe")
        self.save = f"/tweet/boards/save/{self.post.pk}/"
        self.client.force_login(self.a)
        self.client.post(self.save, {"name": "Recipes"})
        self.room = Space.objects.get()
        self.url = f"/tweet/spaces/{self.room.pk}/"
        self.client.post(self.url, {"action": "invite", "handle": "two"})

    def test_audience_and_invitation(self):
        self.client.force_login(self.b)
        self.assertNotContains(self.client.get(self.url), self.post.text)
        self.assertEqual(self.client.post(self.save, {"board": self.room.pk}).status_code, 404)
        self.client.post(self.url, {"action": "join"})
        self.assertContains(self.client.get(self.url), self.post.text)
        self.post.audience = "circle"
        self.post.save()
        self.assertNotContains(self.client.get(self.url), self.post.text)
        self.assertEqual(self.client.post(self.save, {"board": self.room.pk}).status_code, 404)

    def test_idempotent_and_remove_permissions(self):
        self.client.force_login(self.b)
        self.client.post(self.url, {"action": "join"})
        self.client.post(self.save, {"board": self.room.pk})
        self.assertEqual(BoardItem.objects.count(), 1)
        self.assertFalse(Bookmark.objects.exists())
        other = Tweet.objects.create(user=self.c, text="Another recipe")
        self.client.post(f"/tweet/boards/save/{other.pk}/", {"board": self.room.pk})
        self.assertEqual(BoardItem.objects.count(), 2)
        data = {"action": "unpin", "item": BoardItem.objects.get(tweet=self.post).pk}
        self.assertEqual(self.client.post(self.url, data).status_code, 404)
        self.client.force_login(self.a)
        self.client.post(self.url, data)
        self.assertEqual(BoardItem.objects.count(), 1)
        self.assertTrue(Tweet.objects.filter(pk=self.post.pk).exists())
