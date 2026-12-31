from io import BytesIO
from tempfile import TemporaryDirectory

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from PIL import Image

from tweet.models import Echo, Whisper, WhisperChoice, WhisperReply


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

    def test_home_anonymous_tab_shares_notes_without_exposing_authors(self):
        home = "/tweet/"
        anonymous = home + "?feed=anonymous"
        self.client.force_login(self.b)
        regular = self.client.get(home)
        self.assertContains(regular, 'href="?feed=anonymous"')
        self.assertNotContains(regular, self.note.text)
        feed = self.client.get(anonymous)
        self.assertContains(feed, self.note.text)
        self.assertNotContains(feed, self.a.username)
        self.assertContains(feed, 'href="?feed=anonymous&amp;tab=mine"')
        self.assertNotContains(self.client.get(anonymous + "&tab=mine"), self.note.text)
        self.assertRedirects(self.client.post(anonymous, {"action": "write", "text": "From Home"}), anonymous)
        self.assertContains(self.client.get(self.path), "From Home")
        self.assertRedirects(
            self.client.post(anonymous, {"action": "relate", "note": self.note.pk}), anonymous
        )
        self.assertContains(self.client.get(anonymous + "&tab=related"), self.note.text)
        self.client.logout()
        self.assertEqual(self.client.get(anonymous).status_code, 302)

    def test_consent_and_block(self):
        self.act(self.b, "relate")
        self.assertEqual(self.act(self.a, "accept", f"?echo={Echo.objects.get().pk}").status_code, 404)
        self.a.profile.blocked.add(self.b)
        self.assertEqual(self.act(self.b, "offer").status_code, 404)
        self.assertNotContains(self.client.get(self.path), "I quit today")
        self.act(self.a, "delete")
        self.assertFalse(Echo.objects.exists())

    def test_replies_use_profiles_except_for_the_note_author(self):
        path = f"{self.path}{self.note.pk}/"
        self.client.force_login(self.b)
        self.client.post(path, {"action": "reply", "reply_text": "A regular profile replies."})
        comment = WhisperReply.objects.get()
        self.client.force_login(self.a)
        self.client.post(path, {"action": "reply", "parent": comment.pk, "reply_text": "The author answers."})
        self.client.force_login(self.c)
        response = self.client.get(path)
        self.assertContains(response, f"/tweet/profile/{self.b.username}/")
        self.assertContains(response, "Original poster")
        self.assertContains(response, "The author answers.")
        self.assertNotContains(response, self.a.username)
        self.client.post(path, {"action": "like_reply", "reply": comment.pk})
        self.assertTrue(comment.likes.filter(pk=self.c.pk).exists())
        self.assertEqual(self.client.post(path, {"action": "edit_reply", "reply": comment.pk,
                                                "reply_text": "No"}).status_code, 404)
        self.client.post(path, {"action": "report_reply", "reply": comment.pk})
        comment.refresh_from_db()
        self.assertTrue(comment.flagged)
        self.c.profile.blocked.add(self.b)
        self.assertNotContains(self.client.get(path), comment.text)
        self.assertEqual(self.client.post(path, {"action": "reply", "parent": comment.pk,
                                                "reply_text": "No"}).status_code, 404)

    def test_note_likes_saves_and_poll_votes_are_independent(self):
        path = f"{self.path}{self.note.pk}/"
        choices = [WhisperChoice.objects.create(note=self.note, label=name) for name in ("Morning", "Evening")]
        self.client.force_login(self.b)
        self.client.post(path, {"action": "save"})
        self.client.post(path, {"action": "like"})
        self.client.post(path, {"action": "vote", "choice": choices[0].pk})
        self.client.post(path, {"action": "vote", "choice": choices[1].pk})
        self.client.post(path, {"action": "unlike"})
        state = Echo.objects.get(note=self.note, reader=self.b)
        self.assertTrue(state.saved)
        self.assertFalse(state.liked)
        self.assertEqual(state.choice, choices[0])
        self.assertContains(self.client.get(self.path+"?tab=saved"), self.note.text)
        self.a.profile.blocked.add(self.b)
        self.assertNotContains(self.client.get(self.path+"?tab=saved"), self.note.text)
        self.assertEqual(self.client.get(path).status_code, 404)
        self.assertEqual(self.client.get(path+"photo/").status_code, 404)

    def test_post_with_photo_and_poll(self):
        pixels = BytesIO()
        image = Image.new("RGB", (24, 32), "pink")
        exif = Image.Exif()
        exif[305] = "Private camera name"
        image.save(pixels, format="JPEG", exif=exif)
        photo = SimpleUploadedFile("private-name.jpg", pixels.getvalue(), content_type="image/jpeg")
        with TemporaryDirectory() as directory, override_settings(MEDIA_ROOT=directory, LOCAL_IMAGE_UPLOADS=True):
            self.client.force_login(self.a)
            self.assertRedirects(self.client.post(self.path, {"action": "write", "text": "A new photo",
                "alt": "Pink square", "choice": ["Day", "Night"], "photo": photo}), self.path)
            note = Whisper.objects.get(text="A new photo")
            self.assertEqual(note.choices.count(), 2)
            path = f"{self.path}{note.pk}/photo/"
            self.client.force_login(self.b)
            response = self.client.get(path)
            self.assertEqual(response.status_code, 200)
            content = b"".join(response.streaming_content)
            self.assertNotIn(b"Private camera name", content)
            with Image.open(BytesIO(content)) as uploaded:
                self.assertNotIn(305, uploaded.getexif())
            self.a.profile.blocked.add(self.b)
            self.assertEqual(self.client.get(path).status_code, 404)
