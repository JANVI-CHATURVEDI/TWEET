# Tweet

**Follow a person, a topic they write about, or one idea as it develops.**

Tweet is a social publishing app built with Django. As I built the timeline, I kept coming back to one question. **What happens to a good post after it leaves the feed?**

Take [Pocket Garden](project1/static/tweet/samples/bloom.svg), a project in Tweet’s sample community. Arun draws a flower by rotating one petal six times. His first print comes out too dark. He swaps black for navy, adjusts the spacing and folds the finished sheets into seed packets for a neighborhood plant swap.

If you only saw the first post, you’d know how to draw the flower. Follow the post on Tweet and you’ll find out what went wrong at the printer and how Arun fixed it. If his code sparks a project of your own, you can credit the original and give his readers a way to discover your work.

[Watch the demo](#demo) · [Try it locally](#run-tweet-locally) · [Explore the features](#what-you-can-do) · [Engineering decisions](#what-i-learned-building-tweet) · [Tech stack](#tech-stack) · [Tests](#testing)

## Demo

<table width="640">
<tr>
<td width="600">

https://github.com/user-attachments/assets/59524eea-08e3-4afc-8426-da8a74f0a7d6

</td>
</tr>
</table>

## What you can do

### Follow the work

- **Series** let authors add chapters to an original post. Choose **Follow post** to see new chapters in **Notifications → Updates**. Each update inherits the original audience.
- **Creator topics** let you follow just Maya’s `#Illustration` posts. You can also follow a person or a hashtag across the community.
- **Inspired me** credits the source of a new post. **See what this inspired** lets you follow those connections in the other direction.

### Publish in different formats

- **New post** starts with 280 characters. Add a thread, poll, mood, mention or hashtag. Use a template for a question, progress update, tip or resource. Save a draft, schedule in UTC or set a post to expire.
- **Articles** pair up to 16,000 characters with a short feed summary. Posts can carry a downloadable PDF, ZIP, text, Markdown, CSV or JSON file.
- **Studio** showcases projects and copyable, syntax-highlighted code. Preview GitHub repositories and try websites at phone or desktop widths. If a site blocks embedding, open it in a new tab.
- **Gallery** supports up to four images per post, alt text, swiping and keyboard navigation. **Compare photos** turns a pair of images into a before-and-after slider.

### Connect on your own terms

- **Daily Spark** offers a daily question and a seven-day archive. **Parallel Lives** puts your answer beside someone else’s response to the same prompt on the same UTC day.
- **Unsaid** lets you share an anonymous note with a photo or poll. Readers can react, save, reply and ask to connect. Exchanging handles requires mutual consent. The author replies as **Original poster**. Other replies show the commenter’s profile. Staff can identify authors for moderation.
- **Messages** support requests, typing indicators, optional presence, read receipts and images in accepted conversations. Invite friends to text-based group chats or collect posts together on **Shared boards**.

### Find your way around

| Open | What’s there |
| --- | --- |
| Home and Explore | For You, Following, Latest, Trending, Anonymous, Gallery and Articles. Search posts, people and tags, revisit recent searches and discover creators. |
| Post menu and replies | Likes, nested replies, reposts, quotes, edits and revision history, pinning, sharing, reporting and searchable bookmark collections. |
| Notifications | Priority, unread and mention filters, follow requests, series updates and optional activity emails. Priority puts unread messages first, then mentions and replies. |
| Profile and Analytics | Bio, avatar, cover, location, website, posts, projects, series, replies, media and your own likes. Review seven or 30 days of engagement and a yearly recap. |
| Settings | Private profiles, approved followers, Circles, muted words and accounts, blocking, Quiet Mode, active sessions, two-factor authentication, moderation appeals, deactivation and account deletion. |

Try six interactive previews on the public homepage before signing up. Tweet supports light and dark themes, keyboard navigation and reduced motion.

## What I learned building Tweet

### A hashtag became a lesson in data modeling

One of my first notes for this project was about making hashtags clickable. I learned how to connect posts and tags with a many-to-many relationship and turn plain text into links with a [template filter](tweet/templatetags/tweet_tags.py).

Then I wanted to follow Nina’s printmaking posts. A link between user and tag alone would show me every printmaker. I needed **a reader, a creator and a tag**. A database constraint keeps that combination unique, and the Following feed checks for it within the posts the reader already has permission to see.

[Models](tweet/models.py) · [Creator subscriptions](tweet/interests.py) · [Feed queries](tweet/discovery.py)

### A bookmark can outlive permission to read a post

Imagine saving a public recipe to a shared board. Tomorrow the author changes its audience to their Circle. Should everyone on the board still see it?

The board stores a reference. Each time someone opens it, Django checks their current access to the original. I learned to start with the posts a viewer can see and build boards, quotes, downloads and series from that shared query. The regression test changes the audience **after** a member joins and checks that the recipe disappears.

[Visibility rules](tweet/selectors.py) · [Board implementation](tweet/spaces.py) · [Regression test](tweet/tests/test_boards.py)

### Database limits shaped the product

I wanted to keep Tweet affordable to run. Two choices made that constraint concrete.

- **Store one timestamp per subscription.** A `PostWatch` records when a reader last caught up. The inbox compares that timestamp with visible updates at read time. That makes the inbox query more complex, but an author can publish a chapter without creating a notification row for every subscriber.
- **Give the feed a query budget.** Each card needs the author, counts, attachments and the reader’s reactions. I used joins, prefetching and annotated subqueries, then deferred article bodies and file bytes. A [regression test](tweet/tests/test_platform.py) renders **50 posts in at most 10 database queries** for its fixture. Measuring response time under load is a separate question.

I also kept ranking explainable. For You scores freshness and engagement, boosts followed authors and related topics, and discounts posts the reader has seen today.

[Series](tweet/stories.py) · [Ranking](tweet/discovery.py)

### Live updates still need permission checks

A WebSocket connection can stay open while a user blocks someone or leaves a group. I kept the event deliberately small. It sends `{"refresh": true}`. The browser fetches the current data through Django’s permission-checked HTTP views. This costs another request and keeps the access rules in one place. Visible pages also poll as a fallback.

[WebSocket consumer](tweet/events.py) · [Messaging](tweet/activity.py) · [Browser client](project1/static/tweet/app.js)

### A correct flow can still confuse people

When someone requested account deletion, the verification screen said “Confirm Access.” It looked like a sign-in prompt. I changed the screen and email to say **Verify to delete your account** and added a one-time confirmation after deletion. The [test](tweet/tests/test_account_deletion.py) checks both outcomes. A wrong code leaves the account intact. A correct code deletes the account, ends the session and shows the confirmation once.

### Testing what changes over time

An empty database can’t tell me whether an upgrade will preserve existing data. My [migration rehearsal](checks/legacy.py) starts on an older schema with a missing profile, duplicate likes and repeated reposts. It applies the migrations and checks the repaired records. I used the same idea to test [mutual consent](tweet/tests/test_unsaid.py) and [downloads after expiry](tweet/tests/test_publishing.py).

## Tech stack

| Layer | Tools and responsibilities |
| --- | --- |
| Application | Python, Django 5.2, Django ORM and Django REST Framework for the JSON feed |
| Interface | Django templates, vanilla JavaScript, CSS, SVG, locally hosted DM Sans and Instrument Serif |
| Data | SQLite for local development, PostgreSQL for production and full-text search |
| Identity | django-allauth for verified email, optional Google sign-in, authenticator apps, recovery codes and session management |
| Live activity and jobs | ASGI, Daphne, Django Channels, optional Redis and Celery |
| Media and delivery | Pillow, Cloudinary, WhiteNoise, django-csp and optional Sentry reporting |
| Verification | Django tests, Playwright, Chromium and GitHub Actions with PostgreSQL 16 |

[Dependencies](requirements.txt) · [URL routes](tweet/urls.py) · [ASGI entry point](project1/asgi.py) · [CI workflow](.github/workflows/ci.yml)

## Run Tweet locally

Use Python 3.12 or 3.13 from the repository root. The local demo needs no paid services.

```sh
python -m venv .venv
```

Before running migrations, check [`.env.example`](.env.example) and any existing environment variables. For a local run, set `DJANGO_ENV=development` and leave `DATABASE_URL`, `EMAIL_HOST`, `REDIS_URL` and Cloudinary credentials empty. Django will use `local.sqlite3` and save uploads under `media/tweet-local/`. Set a stable, random `DJANGO_SECRET_KEY` in your ignored `.env` to keep sessions and signed links valid across restarts.

Activate with `.\.venv\Scripts\Activate.ps1` in PowerShell or `source .venv/bin/activate` on macOS and Linux.

```sh
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

Open [Tweet on localhost](http://127.0.0.1:8000/) to browse public posts. To try the full experience, sign up and open the verification link printed in the server terminal. Sign in with your username or email to reach [your feed](http://127.0.0.1:8000/tweet/).

### Try the sample community

After migration, open a second terminal in the repository root and activate the same virtual environment. The first command previews the import. The two `--apply` commands write the sample data to your local database.

```sh
python manage.py seed_studio
python manage.py seed_studio --apply
python manage.py seed_publishing --apply
```

Sign in with your own account to open full conversations, follow posts and download files.

1. **Follow the experiment.** Open [Arun’s Series tab](http://127.0.0.1:8000/tweet/profile/arundraws/?tab=series) and select **Read updates** on **Pocket Garden**.
2. **Compare the artwork.** Open [Maya’s profile](http://127.0.0.1:8000/tweet/profile/mayaink/) and choose **Compare photos** on the lighthouse post. Find *The hour the sea changes colour* in [Articles](http://127.0.0.1:8000/tweet/explore/?feed=articles) and download the palette.
3. **Trace an idea.** Find the marmalade label on [Nina’s profile](http://127.0.0.1:8000/tweet/profile/ninaprints/) and select **See what this inspired**. The same design leads to a poster and a coffee cup.

The six fictional profiles have disabled logins. To test mutual reveals, message requests or invitations, create two accounts in separate browser profiles.

<details>
<summary>Sample data, limits and privacy</summary>

- [seed_studio](tweet/management/commands/seed_studio.py) creates six profiles, 23 posts and 12 comments using [bundled artwork](project1/static/tweet/samples/). It skips a complete existing set and refuses partial matches or account collisions. For older sample accounts, `python manage.py seed_studio --showcases --apply` adds the two original Studio examples.
- [seed_publishing](tweet/management/commands/seed_publishing.py) adds three illustrated articles with downloads, two projects and one expiring post. The sample dates age naturally. Posts can expire after one hour, 24 hours, seven days or 30 days. Authors can revisit expired posts in Drafts.
- Code snippets can contain 4,000 characters. Resource files are limited to 1 MB each and 10 MB per account. The database stores resource bytes and direct-message images, so both count toward storage usage.
- Unsaid accepts five notes in a rolling 24-hour period. Notes stay out of regular profiles, search and the feed API. The upload path rebuilds photos from pixels to discard metadata. A face, a location or a detail in the note can still identify the author.
- A group or board can include 12 people counting pending invitations. Each account can own ten of each. Group messages allow 1,200 characters. Joining gives access to earlier contributions, subject to blocks and post visibility. Leaving keeps prior contributions in place.

</details>

## Testing

Run with an isolated development database, Redis disabled and Cloudinary credentials unset. Configured Cloudinary credentials take precedence over the local image fallback. Django creates a test database. The legacy rehearsal uses in-memory SQLite.

```sh
python manage.py check
python manage.py makemigrations --check --dry-run
python -m checks.legacy
python manage.py test tweet --noinput
```

For the [desktop and mobile browser checks](checks/browser.py), install Playwright separately.

```sh
python -m pip install "playwright>=1.50,<2"
python -m playwright install chromium
python manage.py test checks.browser --noinput
```

Set `BROWSER_CHANNEL=chrome` to use an installed Chrome browser. [GitHub Actions](.github/workflows/ci.yml) also runs PostgreSQL tests, JavaScript syntax checks, Django deployment checks and static file collection.

## Architecture and deployment

<details>
<summary>Application entry points and API</summary>

| Area | Source |
| --- | --- |
| HTTP, WebSockets and feed API | [Routes](project1/urls.py), [ASGI](project1/asgi.py), [Analytics and API](tweet/insights.py) |
| Posts and relationships | [Views](tweet/views.py), [Publishing](tweet/publishing.py), [Social actions](tweet/social.py), [Project previews](tweet/previews.py) |
| Community | [Unsaid](tweet/unsaid.py), [Daily Spark and series](tweet/stories.py), [Groups and boards](tweet/spaces.py) |
| Accounts and moderation | [Accounts](tweet/accounts.py), [Authentication adapters](tweet/adapters.py), [Admin](tweet/admin.py) |
| Interface | [Shared templates](templates/), [App templates](tweet/templates/), [Styles and scripts](project1/static/tweet/) |

`GET /api/v1/feed/` uses session authentication. Each response contains up to 25 items in `results`. Send the returned `before` value as a query parameter to fetch the next page. A null value marks the end. The activity socket lives at `/ws/activity/`.

</details>

<details>
<summary>Production configuration for Render and PostgreSQL</summary>

1. **Environment.** Use separate staging and production databases. Set `DJANGO_ENV=production`, a unique random `DJANGO_SECRET_KEY` of at least 50 characters and explicit hostnames in `ALLOWED_HOSTS`. Supply full HTTPS origins in `CSRF_TRUSTED_ORIGINS` when needed. Outside Render, enable `TRUST_HTTPS_PROXY` only behind a proxy that sets the forwarded HTTPS header itself.
2. **Database.** Supply a PostgreSQL `DATABASE_URL` with special characters in the password URL-encoded. The web configuration defaults to TLS, closes connections after each request and disables server-side cursors for transaction pooling. Prefer a direct or session connection for migrations and backups. Several migrations enable row-level security on new tables. The intended Django role owns those tables. A separate PostgreSQL test role needs database creation privileges.
3. **Accounts.** Email verification is mandatory. Configure `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD` and a verified `DEFAULT_FROM_EMAIL` for STARTTLS. For Google sign-in, set `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` and register the exact callback, such as `https://YOUR_HOST/accounts/google/login/callback/`. Locally, use `http://127.0.0.1:8000/accounts/google/login/callback/`. Restart after changing settings. Create a moderator with `python manage.py createsuperuser`, verify the email and open `/admin/` to manage reports, appeals and verification.
4. **Media.** Supply `CLOUDINARY_URL` or the individual credentials in [the environment example](.env.example). Profile images are public. New post photos use authenticated delivery and short-lived signed links. Review legacy public assets separately. Deleting a database record does not purge its remote asset. Direct-message images have a 5 MB limit.
5. **Live delivery and jobs.** A single process can use the in-memory channel layer. Set a private `REDIS_URL` to share events, rate limits and presence across processes and provide the Celery broker. Run `celery -A project1.worker:app worker -l INFO` for background tasks and one `celery -A project1.worker:app beat -l INFO` scheduler for scheduled alerts. Scheduled posts become visible by timestamp even without a worker.
6. **Build and run.** Install [requirements](requirements.txt), run `python manage.py collectstatic --noinput` and `python manage.py check --deploy`, then follow the migration procedure below. The [Procfile](Procfile) starts Daphne with `daphne -b 0.0.0.0 -p $PORT project1.asgi:application`. The `/health/` endpoint checks database connectivity. Verify SMTP, media, Redis and workers separately. Configure `SENTRY_DSN` for optional error reporting.

</details>

<details>
<summary>Release and recovery checklist</summary>

- Before publishing or deploying, rotate credentials that have appeared in Git history. Review history for database files and personal uploads. Untracking a file leaves earlier revisions intact.
- Back up the database and media. Rehearse `python manage.py migrate --plan` and `python manage.py migrate --noinput` on a separate restore. [Migration 0009](tweet/migrations/0009_backfill.py) is irreversible. It creates missing profiles, backfills publication times, removes duplicate likes and hides extra reposts.
- Compare row counts and access rules. Test private media with a second account, signup, reset, MFA, chat, scheduled notifications, moderation and both themes. Check legacy accounts for missing or duplicate emails. Review the static asset manifest and response times. HSTS defaults to one hour. Verify HTTPS coverage before enabling subdomains or preload.
- Pause writes and workers, take a final backup, apply migrations once and start the matching web and worker release. Check health and key flows before reopening writes. Monitor errors, connections, storage, email and queues.
- If the upgrade fails, keep writes paused. Restore the snapshot to a separate database and point the previous release at it. Verify records and permissions before resuming. Preserve the failed database for investigation and reconcile newer writes.

</details>

## Credits and license

The sidebar, social cards and inbox draw on interface patterns from [21st](https://21st.dev/). Font licenses are included for [DM Sans](project1/static/tweet/DM-Sans-OFL.txt) and [Instrument Serif](project1/static/tweet/Instrument-Serif-OFL.txt).

Tweet is licensed under the MIT License.
