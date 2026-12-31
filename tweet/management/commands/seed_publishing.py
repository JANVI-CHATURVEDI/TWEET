"""Add publishing examples using the existing fictional creator profiles."""
from dataclasses import dataclass
from datetime import timedelta

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from tweet.models import Article, Attachment, Comment, CreatorTopic, Like, Resource, Showcase, Tag, Tweet
from .seed_studio import image


@dataclass(frozen=True)
class Story:
    handle: str
    title: str
    summary: str
    body: str
    art: str
    alt: str
    filename: str
    resource: str


STORIES = (
    Story("mayaink", "The hour the sea changes colour",
          "A field guide to drawing the same shore twice. Compare the morning and evening sketches, then take the swatches on your own walk. #Illustration #Coast",
          """On the first morning I drew the lighthouse as if it were the subject. By the second evening I realised the subject was the water. The tower was just a patient little marker that let me see how much everything around it had changed.

I brought one small sketchbook, a pencil, and a rule. Before I was allowed to name any colour, I had to draw three shapes: the sky above the headland, the strip of water below it, and the darkest thing I could see. In the morning the dark shape was the edge of the forest. At dusk it was almost the whole foreground.

The first pass was deliberately flat. There are fewer colours in both versions than I remember seeing. I only kept the ones that explained what the light was doing. The turquoise near the morning shore made the far water feel still. At night a thin reflection did more than another blue could.

My favourite mistake happened when I used a pale yellow line where a white one was supposed to go. It turned the lighthouse into a lamp. I left it in and took out two nearby highlights so the line could do its job.

Try it somewhere ordinary. Pick a spot you can come back to, draw the same three shapes twice, and leave yourself one note for the return visit. Mine was: keep the water quiet until you find the light.

The two images below are the same viewpoint. Use Compare photos to move between them. The small download contains the six swatches I kept and a few places to look for each one.""",
          "dawn", "Daybreak over the lighthouse, with turquoise water and a gold sky",
          "shorelight-swatches.csv",
          "scene,swatch,hex,look_for\nMorning,Shallow water,#27AFC0,Water nearest the shore\nMorning,Pale sun,#FFF1B0,The warm outline of a cloud\nMorning,Forest edge,#183F62,The shape that anchors the drawing\nDusk,Blue hour,#2B2263,Sky above the horizon\nDusk,Lamp yellow,#FFDA84,The smallest bright shape\nDusk,Sheltered bay,#4C56A8,Water behind the point\n"),
    Story("ninaprints", "A two-colour print that finally felt right",
          "One crooked registration mark, twelve oranges, and the proof I nearly threw away. A practical print checklist is attached. #Printmaking #Design",
          """The first version of the Citrus Club print had four inks. The last had two. Between those two versions there was a sheet taped to my kitchen wall with a circle drawn around the very small bit I liked.

What I liked was the pale paper showing through the edge of the orange. In the first test that gap was accidental. Once I noticed it I stopped trying to cover every millimetre. The paper became the light in the picture. The pink tile pattern could stay soft because it no longer had to do all the work.

My next proof used the same drawing with the dark ink first. It made the registration marks easier to read, but I lost the warmth where the colours crossed. So I printed from light to dark again and shifted one guide at a time. Moving two guides at once made it impossible to tell what I had fixed.

The lowest-tech test was also the most useful. I propped the proof against the kettle and walked to the other end of the room. The fruit still looked like fruit. The lettering did not look like lettering. I made the lettering bigger and removed a leaf that pointed straight at the wrong word.

If you are making a small edition, put the date and the ink order on the back of every proof. Future you will remember more from those two details than from a folder called final-final. There’s a one-page checklist below if you’d like to use mine.""",
          "orange", "Citrus Club illustration with orange fruit and a pale pink tiled background",
          "two-ink-proof-checklist.md",
          "# Two-ink proof checklist\n\n- Write the paper, date, and ink order on the back.\n- Mark the paper edge that goes into the guides first.\n- Print one registration test before changing the artwork.\n- Change a single guide, then print a second proof.\n- Check the proof from across the room.\n- Keep one sheet from the final run as a reference.\n"),
    Story("arundraws", "Give a small garden a readable legend",
          "How I turned a grid of flower sketches into a tiny data story. Includes a starter dataset and questions for testing the design. #CreativeCoding #DataViz",
          """I started with a grid of fifteen flowers. Six petals each, just enough variation to make the grid interesting. Then I asked a friend which flowers belonged together. She picked the ones with the same pink centre. I had been grouping them by the colour of the petals.

That was the trouble with my first legend. It explained how I had made the artwork instead of showing what a reader needed to see. I changed it to mention only two attributes: the row describes the planting conditions, and the petal colour marks the planting group. The centres went back to being a decorative choice.

I keep the data separate from the drawing now. It means I can move a label or test a different colour without touching the values. It also keeps the code honest. If a design only works because a value is secretly hard-coded into the drawing, the next dataset will reveal the problem.

My other useful test was to remove colour. With the colours gone I should still be able to describe the pattern in the garden. For the print I added text and position so group membership had more than one cue. For a screen chart I would also expose the values with labels or a small table.

There’s a starter CSV below. Try sketching it as three rows before opening a chart library. Decide what a person should notice in five seconds. Only then choose a shape. If the legend is longer than the answer, simplify the page.""",
          "bloom", "A grid of flower sketches in coral, cobalt and green",
          "garden-observations.csv",
          "bed,light,plant_group,sprouts\nA,Morning,Marigold,8\nA,Morning,Nasturtium,4\nB,Partial,Marigold,5\nB,Partial,Zinnia,7\nC,Shade,Nasturtium,6\nC,Shade,Zinnia,2\n"),
)

PROJECTS = (
    ("kabirfm", "Field Notes Atlas",
     "I’m prototyping a map for field recordings. The preview opens Leaflet’s public example so you can drag, zoom, and tap a marker. #Maps #FieldNotes",
     "Leaflet · OpenStreetMap", "https://github.com/Leaflet/Leaflet",
     "https://leafletjs.com/examples/quick-start/example.html"),
    ("arundraws", "A Garden in Numbers",
     "I’m exploring how to chart a garden’s changes over time. The public Chart.js sample lets you randomize the data and see the line redraw. #DataViz #CreativeCoding",
     "Chart.js · Data visualization", "https://github.com/chartjs/Chart.js",
     "https://www.chartjs.org/docs/latest/samples/line/line.html"),
)
HANDLES = {story.handle for story in STORIES} | {row[0] for row in PROJECTS} | {"theotype"}


class Command(BaseCommand):
    help = "Preview or add article and interactive Studio examples to existing demo accounts."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true", help="Write the examples to the configured database.")

    @transaction.atomic
    def handle(self, *args, **options):
        if not options["apply"]:
            self.stdout.write("Would add three illustrated articles, two Studio projects and one expiring post.")
            return

        users = {
            user.username: user
            for user in User.objects.select_for_update().filter(username__in=HANDLES).order_by("pk")
            if user.email == user.username + "@studio.tweet.invalid" and not user.has_usable_password()
        }
        if set(users) != HANDLES:
            raise CommandError("Publishing demos require the fictional accounts created by seed_studio.")

        now = timezone.now()
        publication_ids = []
        for index, story in enumerate(STORIES):
            post, created = Tweet.objects.get_or_create(
                user=users[story.handle], text=story.summary, kind="post",
                defaults={"publish_at": now - timedelta(hours=index + 1), "photo": image(story.art), "alt": story.alt},
            )
            Article.objects.get_or_create(tweet=post, defaults={"title": story.title, "body": story.body})
            data = story.resource.encode("utf-8")
            Resource.objects.get_or_create(tweet=post, defaults={"name": story.filename, "size": len(data), "data": data})
            if created and story.art == "dawn":
                Attachment.objects.create(tweet=post, photo=image("dusk"), alt="The same lighthouse and bay at dusk")
            Like.objects.get_or_create(tweet=post, user=users["theotype"])
            publication_ids.append(post.pk)

        for index, (handle, title, summary, stack, repo, website) in enumerate(PROJECTS):
            post, _ = Tweet.objects.get_or_create(
                user=users[handle], text=summary, kind="post",
                defaults={"publish_at": now - timedelta(minutes=35 + index * 10), "mood": "idea"},
            )
            Showcase.objects.get_or_create(tweet=post, defaults={
                "kind": "project", "title": title, "stack": stack, "repository": repo, "website": website,
            })
            publication_ids.append(post.pk)

        expires, _ = Tweet.objects.get_or_create(
            user=users["theotype"], kind="post",
            text="What I’m working on: the last two Soft Loops proofs. What changed: I kept the orange circle. What’s next: one colour test. This studio note expires in three days. #Typography #Design",
            defaults={"publish_at": now - timedelta(minutes=20), "expires_at": now + timedelta(days=3)},
        )
        CreatorTopic.objects.get_or_create(user=users["theotype"], creator=users["ninaprints"],
                                           tag=Tag.objects.get(name="printmaking"))
        Comment.objects.get_or_create(
            tweet_id=publication_ids[0], user=users["ninaprints"],
            text="The warm swatch is the one I always forget to leave room for. Saving this for my next proof.",
        )
        self.stdout.write("Publishing demos are ready. Post IDs: " + ", ".join(map(str, publication_ids + [expires.pk])))
