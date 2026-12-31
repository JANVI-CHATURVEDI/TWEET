"""Opt-in, insert-only sample community. No account signals or outbound notifications."""
import re
from datetime import timedelta

from cloudinary import CloudinaryImage
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models.functions import Lower
from django.db.models import Q
from django.utils import timezone

from tweet.context import PROMPTS, spark_for
from tweet.models import (Attachment, Choice, Comment, Follow, Like, PostWatch,
                          Profile, Showcase, Tag, Tweet, Vote)

CREATORS = (
    ("mayaink", "Maya Iyer", "Kochi", "Illustrator. Currently drawing the same stretch of coast in every kind of light.", "dawn"),
    ("kabirfm", "Kabir Ali", "Pune", "Collecting field recordings, record sleeves and very specific playlists.", "night"),
    ("ninaprints", "Nina Roy", "Goa", "Screen prints, small editions and a soft spot for anything in orange.", "orange"),
    ("theotype", "Theo Park", "Seoul", "Letters, shapes and the spaces between them. One poster every Sunday.", "print"),
    ("zoyabakes", "Zoya Khan", "Jaipur", "I run a tiny weekend bakery. These are my kitchen notes.", "coffee"),
    ("arundraws", "Arun Das", "Bengaluru", "Creative coding and sketchbook experiments. Trying to grow a garden with maths.", "bloom"),
)
# In PROMPTS order. Resolve by prompt so every entry matches its actual UTC day.
ANSWERS = (
    "The bakery next door gave its first loaf a little paper crown.",
    "How to tell the time of day just by the colour of a shadow.",
    "Fort Kochi at six in the morning. I missed the ferry because I was drawing it.",
    "A thirty-second loop of rain on our tin roof. I recorded it by mistake.",
    "Sent the first draft without adding a disclaimer.",
    "Keep the sketchbooks. Even the ones with only three pages filled.",
    "A handwritten recipe with three generations of corrections in the margins.",
    "A stamp cut from a potato. The wrapping paper is better than the gift.",
    "Lettering on a moving bus. I want to know how sign painters get lines that clean.",
    "Photograph a drawing upside down. The wonky bits jump right out.",
    "A map of my city where you navigate by the smell of bread.",
    "The person who writes the tiny descriptions under museum objects.",
    "I used to hate cloudy mornings. Now I know they're the best time to photograph prints.",
    "Peeling an orange in one piece.",
    "The three minutes between the kettle clicking off and the first sip.",
    "Red ink takes twice as long to dry as my patience allows.",
    "A bus ticket, the corner shop's price list and ten seconds of street noise.",
    "A pencil next to the kettle. One drawing while the water boils.",
    "Printing with sunlight and a handful of fallen leaves.",
    "Two cups set out before anybody asks.",
    "Everyone at the bus stop turning to look at the same rainbow.",
    "A pocket guide to the hand-painted signs on my street.",
    "The squeak in my chair. A tiny bit of candle wax did it.",
    "Which part did you almost throw away?",
    "The shaded bench behind the old post office. Best people-watching spot in town.",
    "Make a tiny version first. I wasted far less paper this week.",
    "The blurry one of six hands reaching for the last bun.",
    "The names of all the people who showed up for the first market.",
)


def image(key, private=True):
    return CloudinaryImage("tweet-demo/" + key, format="svg", type="authenticated" if private else "upload")


def add_showcases():
    examples = (
        ("arundraws", "A small experiment in drawing with code.", {
            "kind": "project", "title": "Pocket Garden", "stack": "SVG · JavaScript · Print",
            "language": "JavaScript",
            "code": "const petals = Array.from({ length: 6 }, (_, i) => {\n  return 'rotate(' + (i * 60) + ')';\n});",
        }),
        ("mayaink", "Drawing the sea without any blue today.", {
            "kind": "code", "title": "A little sea-glass palette", "language": "Python",
            "code": 'coast = ["#164c42", "#459e74", "#d1e772"]\nfor shade in coast:\n    print(shade)',
        }),
    )
    added = 0
    for handle, prefix, fields in examples:
        post = Tweet.objects.select_related("user").filter(
            user__username=handle, user__email=handle+"@studio.tweet.invalid", text__startswith=prefix,
            kind="post", hidden=False, removed=False).first()
        if post and not post.user.has_usable_password():
            _, created = Showcase.objects.get_or_create(tweet=post, defaults=fields)
            added += int(created)
    return added


class Command(BaseCommand):
    help = "Add six labeled demo accounts and their artwork once. Preview unless --apply is supplied."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true")
        parser.add_argument("--showcases", action="store_true", help="Attach only the two Studio examples to existing demo posts.")

    @transaction.atomic
    def handle(self, *args, **options):
        if options["showcases"]:
            if options["apply"]:
                self.stdout.write(f"Added {add_showcases()} Studio examples.")
            else:
                self.stdout.write("Use --showcases --apply to add Studio examples to existing demo posts.")
            return
        handles = [row[0] for row in CREATORS]
        emails = [handle + "@studio.tweet.invalid" for handle in handles]
        existing = list(User.objects.annotate(handle=Lower("username"), address=Lower("email")).filter(
            Q(handle__in=handles) | Q(address__in=emails)))
        if existing:
            if (len(existing) == len(handles) and
                    {(u.username, u.email) for u in existing if not u.has_usable_password()} == set(zip(handles, emails))):
                self.stdout.write("Studio already exists. No changes.")
                return
            raise CommandError("Handle or email collision. No changes.")
        if not options["apply"]:
            self.stdout.write("Would add six fictional creators and their sample posts. Use --apply to insert.")
            return
        now = timezone.now()
        users = [User(username=h, email=e, date_joined=now - timedelta(days=10)) for h, e in zip(handles, emails)]
        for user in users:
            user.set_unusable_password()
        User.objects.bulk_create(users)
        posts = []

        def post(author, hours, text, art=None, alt="", *, source=None, kind="post", mood="", at=None):
            item = Tweet(user=users[author], text=text, publish_at=at or now - timedelta(hours=hours),
                         photo=image(art) if art else None, alt=alt, reposted_from=source, kind=kind, mood=mood)
            posts.append(item)
            return item

        coast = post(0, 2, "One lighthouse, two shifts. Which one would you hang up? #Illustration #Coast",
                     "dawn", "A red and white lighthouse overlooking a sunlit turquoise bay", mood="calm")
        fruit = post(2, 19, "A new label for the marmalade stall. I kept the little squares from my grandmother’s kitchen floor. #Printmaking #Design",
                     "orange", "Citrus Club lettering over oranges and a pink tiled background")
        radio = post(1, 32, "The hum of the last train home reminded me of a record spinning. First sleeve for my field recording series. #FieldNotes #Design",
                     "night", "A vinyl record like a ringed planet in a violet sky")
        garden = post(5, 73, "A small experiment in drawing with code. One petal, six rotations, fifteen flowers. Follow this post for the print test. #CreativeCoding #Process",
                      "bloom", "A grid of blue, coral, pink and green flowers on cream", mood="idea")
        poll = post(4, 7, "We have room for one more pastry on Saturday. What goes in the oven? #WeekendBakery", mood="curious")
        walk = post(1, 56, "Recording an entire street before it wakes up. So far the loudest thing at 5 am is the newspaper delivery bike. #FieldNotes")
        post(3, 24, "I cut the bottom half off a cardboard tube and made my own alphabet of arches. The S is giving me trouble. #Typography")
        post(4, 85, "If the dough springs straight back, give it another ten minutes. If it stays dented, bake it now. A very expensive lesson in patience. #WeekendBakery")
        post(2, 64, "Today's tiny victory was getting a second colour to land in exactly the right place on twelve prints in a row. #Printmaking")
        post(0, 44, "Drawing the sea without any blue today. The best green so far is hiding on the inside of a lime. #Coast")
        for offset in range(7):
            day = now - timedelta(days=offset)
            stamp = min(now, day.replace(hour=11, minute=15, second=0, microsecond=0))
            post((offset + 3) % 6, 0, ANSWERS[PROMPTS.index(spark_for(day.date()))] + "\n#DailySpark", at=stamp)
        Tweet.objects.bulk_create(posts)
        Attachment.objects.create(tweet=coast, photo=image("dusk"), alt="The same bay at night with the lighthouse beam on")
        start = len(posts)
        loop = post(3, 6, "Borrowed the colours from Nina’s kitchen tiles and gave them a little rhythm. Sunday poster, edition 08. #Typography #Design",
                    "print", "Soft Loops poster with nested multicolour arches", source=fruit, kind="inspired")
        cup = post(4, 11, "Nina’s label got me drawing the other half of breakfast. Might put this on the takeaway bags. #WeekendBakery #Illustration",
                   "coffee", "A smiling coffee cup on a pink saucer", source=fruit, kind="inspired")
        post(1, 0.5, "I took a recorder down to the jetty for Maya’s lighthouse. The boat ropes make a perfect metronome. #FieldNotes", source=coast, kind="inspired")
        post(5, 36, "First proof came back too dark. Swapped black for navy and moved the petals 2 mm apart.", source=garden, kind="update")
        post(5, 4, "The proof worked! Folding the sheet into little seed packets for the neighbourhood plant swap.", source=garden, kind="update")
        post(1, 17, "Caught the first kettle whistle at 5.28. The tea shop owner recognised it immediately.", source=walk, kind="update")
        Tweet.objects.bulk_create(posts[start:])
        tags = {p.pk: {s.lower() for s in re.findall(r"#(\w+)", p.text)} for p in posts}
        names = set().union(*tags.values())
        Tag.objects.bulk_create([Tag(name=n) for n in sorted(names)], ignore_conflicts=True)
        ids = dict(Tag.objects.filter(name__in=names).values_list("name", "pk"))
        Tweet.tags.through.objects.bulk_create([
            Tweet.tags.through(tweet_id=pk, tag_id=ids[name]) for pk, values in tags.items() for name in values
        ])
        pins = [coast, radio, fruit, loop, cup, garden]
        Profile.objects.bulk_create([
            Profile(user=users[i], display_name=name, location=city, bio=bio, pinned=pins[i],
                    avatar=image(f"face-{i}", False), cover=image(cover, False), quiet=True, allow_requests=False)
            for i, (_, name, city, bio, cover) in enumerate(CREATORS)
        ])
        Follow.objects.bulk_create([Follow(user=u, target=users[(i + j) % 6], accepted=True)
                                    for i, u in enumerate(users) for j in (1, 3)])
        PostWatch.objects.bulk_create([PostWatch(user=users[i], tweet=root, seen_at=root.publish_at)
                                       for i, root in ((0, garden), (2, garden), (3, walk))])
        choices = Choice.objects.bulk_create([Choice(tweet=poll, label=label) for label in
                                              ("Orange cardamom bun", "Brown butter cookie", "Mango tart")])
        Vote.objects.bulk_create([Vote(tweet=poll, choice=choices[j], user=users[i])
                                  for i, j in ((0, 2), (1, 0), (2, 0), (5, 1))])
        replies = [
            (coast, 3, "Night for the wall, morning for the lock screen."),
            (coast, 2, "That strip of light on the water would look so good in gold foil."),
            (fruit, 4, "I can practically smell the peel. Saving a jar for my next batch of buns."),
            (fruit, 3, "Those pink tiles! Can I borrow this palette for my Sunday poster?"),
            (garden, 2, "Leave a little more room between the petals if you print on rough paper."),
            (garden, 0, "The blue one looks like the flowers on my school lunchbox."),
            (radio, 5, "Please put the station announcement on the B side."),
            (loop, 2, "Oh this would make a beautiful fold-out sleeve."),
            (cup, 1, "I would walk across town for that bag."),
            (poll, 2, "Orange gets my vote. I can bring the marmalade."),
            (walk, 0, "Try the jetty next. The ropes are surprisingly musical."),
        ]
        comments = Comment.objects.bulk_create([Comment(tweet=t, user=users[i], text=s) for t, i, s in replies])
        Comment.objects.create(tweet=fruit, user=users[2], parent=comments[3], text="Absolutely. Send me a print!")
        Like.objects.bulk_create([Like(tweet=t, user=users[i]) for t, indices in (
            (coast, (1, 2, 3, 4, 5)), (fruit, (0, 3, 4)), (radio, (0, 5)), (loop, (2, 5)),
            (walk, (0, 3)), (cup, (0, 1, 2)), (garden, (0, 2, 3)), (poll, (2,)),
        ) for i in indices])
        add_showcases()
        self.stdout.write(f"Added {len(users)} demo profiles, {len(posts)} posts and {len(comments) + 1} comments.")
