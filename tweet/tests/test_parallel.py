from datetime import timedelta

from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone

from tweet.models import Tweet


class ParallelTests(TestCase):
    def test_pair_today_history_and_privacy(self):
        me, peer = [User.objects.create_user(n) for n in ("mine", "other")]
        self.client.force_login(me)
        for who in (me, peer):
            for days in (0, 2, 8):
                Tweet.objects.create(user=who, text=f"{who.username} {days} #DailySpark",
                                     publish_at=timezone.now()-timedelta(days=days))
        Tweet.objects.create(user=peer, text="Secret #DailySpark", audience="circle")
        url = f"/tweet/parallel/?with={peer.pk}"
        res = self.client.get(url)
        self.assertContains(res, "other 0")
        self.assertContains(res, "mine 2")
        self.assertNotContains(res, "other 8")
        self.assertNotContains(res, "Secret")
        me.profile.blocked.add(peer)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertContains(self.client.get("/tweet/parallel/"), "No other answers")
