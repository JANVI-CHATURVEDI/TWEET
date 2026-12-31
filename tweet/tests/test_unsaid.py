from django.contrib.auth.models import User
from django.test import TestCase

from tweet.models import Echo, Whisper


class UnsaidTests(TestCase):
    path = "/tweet/unsaid/"

    def setUp(self):
        self.a, self.b, self.c = [User.objects.create_user(n) for n in ("author123", "reader456", "stranger789")]
        self.client.force_login(self.a)
        self.client.post(self.path, {"text": "I quit today", "action": "write"})
        self.note = Whisper.objects.get()

    def act(self, user, action, params=""):
        self.client.force_login(user)
        return self.client.post(self.path + params, {"action": action, "note": self.note.pk})

    def test_private_handshake(self):
        self.act(self.b, "offer")
        key = f"?echo={Echo.objects.get().pk}"
        self.assertNotContains(self.client.get(self.path), self.a.username)
        self.assertEqual(self.act(self.c, "accept", key).status_code, 404)
        self.client.force_login(self.a)
        self.assertNotContains(self.client.get(self.path), self.b.username)
        self.act(self.a, "accept", key)
        self.assertContains(self.client.get(self.path), self.b.username)
        self.client.force_login(self.c)
        page = self.client.get(self.path)
        for person in (self.a, self.b):
            self.assertNotContains(page, person.username)
        self.client.force_login(self.b)
        self.assertContains(self.client.get(self.path), self.a.username)
        self.act(self.b, "undo")
        self.assertNotContains(self.client.get(self.path), self.a.username)

    def test_report_flags_for_staff_without_revealing_identity(self):
        self.act(self.c, "report")
        self.note.refresh_from_db()
        self.assertTrue(self.note.flagged)
        self.assertNotContains(self.client.get(self.path), self.a.username)

    def test_consent_and_block(self):
        self.act(self.b, "relate")
        self.assertEqual(self.act(self.a, "accept", f"?echo={Echo.objects.get().pk}").status_code, 404)
        self.a.profile.blocked.add(self.b)
        self.assertEqual(self.act(self.b, "offer").status_code, 404)
        self.assertNotContains(self.client.get(self.path), "I quit today")
        self.act(self.a, "delete")
        self.assertFalse(Echo.objects.exists())
