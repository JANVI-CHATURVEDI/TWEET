from io import StringIO

from django.contrib.auth.models import User
from django.contrib.staticfiles import finders
from django.core.management import call_command, CommandError
from django.test import TestCase
from django.urls import reverse

from tweet.images import sample_url
from tweet.models import Alert, Attachment, Comment, Follow, Like, Showcase, Tweet
from tweet.selectors import timeline, visible


class CreativeTests(TestCase):
    def setUp(self):
        self.artist = User.objects.create_user("artist")
        self.reader = User.objects.create_user("reader")
        self.root = Tweet.objects.create(user=self.artist, text="Wind on the lake")
        self.url = reverse("tweet_create") + f"?inspired={self.root.pk}"
        self.client.force_login(self.reader)

    def test_inspired_link_and_notification_respect_visibility(self):
        result = self.client.post(self.url, {"text": "Lake study", "audience": "public"})
        self.assertRedirects(result, reverse("tweet_list"), fetch_redirect_response=False)
        work = Tweet.objects.get(kind="inspired", user=self.reader)
        self.assertEqual(work.reposted_from, self.root)
        self.assertTrue(Alert.objects.filter(user=self.artist, tweet=work, action__contains="inspired").exists())
        self.assertContains(self.client.get(reverse("tweet_detail", args=[self.root.pk])), "Lake study")
        self.root.audience = "followers"
        self.root.save(update_fields=["audience"])
        self.assertFalse(visible(self.reader).filter(pk=work.pk).exists())
        self.assertEqual(self.client.get(self.url).status_code, 404)

    def test_cannot_credit_self_or_leak_private_work(self):
        self.client.force_login(self.artist)
        self.assertEqual(self.client.post(self.url, {"text": "Self", "audience": "public"}).status_code, 404)
        Tweet.objects.create(user=self.reader, kind="inspired", text="Private sketch",
                             audience="circle", reposted_from=self.root)
        self.assertFalse(timeline(self.artist).get(pk=self.root.pk).has_inspired)
        self.assertNotContains(self.client.get(reverse("tweet_detail", args=[self.root.pk])), "Private sketch")


class StudioTests(TestCase):
    def seed(self, apply=True):
        call_command("seed_studio", apply=apply, stdout=StringIO())

    def test_seed_is_opt_in_repeatable_and_separate(self):
        real = User.objects.create_user("local")
        self.seed(False)
        self.assertEqual(User.objects.count(), 1)
        self.seed()
        self.seed()
        self.assertEqual(User.objects.count(), 7)
        self.assertFalse(any(u.has_usable_password() for u in User.objects.exclude(pk=real.pk)))
        call_command("seed_studio", apply=True, showcases=True, stdout=StringIO())
        self.assertEqual(Showcase.objects.count(), 2)
        self.assertEqual(Tweet.objects.count(), 23)
        self.assertEqual(Comment.objects.count(), 12)
        self.assertEqual(Tweet.objects.filter(tags__name="dailyspark").count(), 7)
        for model in (Tweet, Comment, Follow, Like):
            self.assertFalse(model.objects.filter(user=real).exists())
        self.assertFalse(Follow.objects.filter(target=real).exists())
        self.assertFalse(Alert.objects.exists())
        for photo in [p.photo for p in Tweet.objects.all() if p.photo] + [Attachment.objects.get().photo]:
            self.assertTrue(sample_url(photo))
            self.assertTrue(finders.find(f"tweet/samples/{photo.public_id.split('/')[-1]}.svg"))
        gallery = reverse("explore") + "?feed=gallery"
        self.assertContains(self.client.get(gallery), 'class="gallery-tile"', count=6)
        Tweet.objects.filter(user__username="mayaink").update(audience="followers")
        self.assertNotContains(self.client.get(gallery), "dawn.svg")

    def test_handle_collision_aborts_entire_import(self):
        User.objects.create_user("MayaInk")
        with self.assertRaises(CommandError):
            self.seed()
        self.assertEqual(User.objects.count(), 1)
        self.assertFalse(Tweet.objects.exists())
