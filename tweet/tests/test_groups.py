from django.contrib.auth.models import User
from django.test import TestCase

from tweet.models import Space


class GroupTests(TestCase):
    def setUp(self):
        self.a, self.b, self.c = [User.objects.create_user(n) for n in ("one", "two", "three")]
        self.client.force_login(self.a)
        self.client.post("/tweet/groups/", {"name": "Travel"})
        self.room = Space.objects.get()
        self.url = f"/tweet/spaces/{self.room.pk}/"

    def act(self, who, action, **kw):
        self.client.force_login(who)
        return self.client.post(self.url, {"action": action, **kw})

    def test_invitation_access_and_removal(self):
        self.act(self.a, "send", text="hello group")
        self.act(self.a, "invite", handle="@two")
        self.assertEqual(self.act(self.c, "join").status_code, 404)
        self.assertEqual(self.act(self.b, "send", text="no").status_code, 404)
        self.assertNotContains(self.client.get(self.url), "hello group")
        self.act(self.b, "join")
        self.assertContains(self.client.get(self.url, HTTP_X_TWEET="1"), "hello group")
        self.assertEqual(self.act(self.b, "delete").status_code, 404)
        self.act(self.b, "send", text="hi!")
        self.assertEqual(self.room.messages.count(), 2)
        self.client.force_login(self.a)
        self.assertContains(self.client.get("/tweet/groups/"), "Unread")
        self.act(self.a, "remove", member=self.room.members.get(user=self.b).pk)
        self.assertEqual(self.act(self.b, "send", text="no").status_code, 404)
        self.assertEqual(self.client.get(self.url).status_code, 404)

    def test_closed_requests_and_blocks(self):
        self.b.profile.allow_requests = False
        self.b.profile.save()
        self.act(self.a, "invite", handle="two")
        self.assertEqual(self.room.members.count(), 1)
        self.act(self.a, "invite", handle="three")
        self.act(self.c, "join")
        self.a.profile.blocked.add(self.c)
        self.assertEqual(self.client.get(self.url).status_code, 404)
