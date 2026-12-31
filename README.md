# Tweet

Tweet is a Django social app. The public landing page lives at `/` and the app lives at `/tweet/`. Both share a white and dark theme. The interface uses Django templates, local fonts, CSS and JavaScript. The 21st sidebar, social card and inbox patterns informed the app layouts.

## What you can do

- Browse artwork in **Explore → Gallery** at `/tweet/explore/?feed=gallery`. For posts with two photos, select **Compare photos** and drag the divider or use the arrow keys.
- Choose **Inspired me** on someone else's original post to publish a linked response. **What this inspired** lists responses visible to you. Both the source and the response must be accessible.
- Open **Daily Spark** at `/tweet/spark/` to answer a rotating daily question and browse past answers. Each day runs on UTC. Answers are ordinary audience-controlled posts tagged `#DailySpark`.
- Use the **•••** menu on an original post to add a follow-up or follow another person's post. See the author's **Series** profile tab or visit `/tweet/updates/`. Follow-ups inherit the initial audience and require access to the original. Opening the latest series page marks that post caught up.
- Browse a post's photo gallery by swiping or using the arrow keys. Escape closes the viewer.
- Compose threads, polls, quotes and posts with images. Save text drafts, schedule a post in UTC or answer the Daily Spark.
- Browse For You, Following, Latest and Trending. Search people, tags and posts. Follow topics and save posts to collections.
- Use private profiles, follow requests, Circles, mute controls, blocks and Quiet Mode. Manage active sessions and enable an authenticator app with recovery codes.
- Receive notifications, manage message requests and chat with read receipts and typing indicators. Message attachments require an accepted conversation.
- Track engagement, view a year in review, report content and appeal moderation decisions. Staff handle reports, verification and moderation in `/admin/`.

## Community features

- **Unsaid** lives under **Home → Anonymous** and at `/tweet/unsaid/`. Members can publish five notes per rolling day, with a photo or a poll. Notes support replies, likes, saves and signed-in share links. Comments show each commenter’s profile. The note author appears as **Original poster** when replying to their own note. Notes stay out of regular profiles, search and Tweet APIs. People can privately exchange handles by mutual consent. Staff review flagged notes and replies in Django admin.
- **Parallel Lives** pairs your Daily Spark answers with another member’s visible answers from the same UTC days over the past week. Switch dates or choose another perspective. No matching jobs run.
- **Studio** supports project and code posts. Projects can include HTTPS demo and GitHub links. Snippets are limited to 4,000 characters and rendered as text with lightweight highlighting. Posts use the existing audience, scheduling and profile controls.
- **Messages → Group chats** and **Bookmarks → Shared boards** use owner invitations. Each supports 12 people including pending invites, with up to ten of each owned per account. Joining grants access to previous contributions. Leaving keeps past contributions in place. Blocking another member hides their contributions. Blocking a room owner prevents access while the block applies.
- Group messages are text only, up to 1,200 characters. New messages use the existing Channels connection with a periodic fallback. The standard single-process setup works for demos. Multiple server processes need the shared channel layer for live delivery.
- Use **••• → Add to board** on a post. Shared boards store references to existing posts. A member must independently have access to each post. Removing it from a board preserves the original.

Migrations 0016–0019 enable PostgreSQL row-level security on the seven new Django tables. Run migrations with the same table-owning role that runs the app. Access goes through Django.

## Optional sample community

After migrations, run `python manage.py seed_studio` to check for account conflicts. Use `python manage.py seed_studio --apply` to insert six public profiles labeled Demo, 23 posts and 12 comments into the configured database. These are fictional examples with unusable passwords and disabled message requests. The import creates interactions only between the sample accounts. All artwork is served from `project1/static/tweet/samples/`.

For existing demo accounts, `python manage.py seed_studio --showcases --apply` attaches two Studio examples to their original sample posts.

The command runs once in a transaction. It skips an existing complete set of demo accounts and refuses partial matches or handle collisions. It never refreshes timestamps, so Daily Spark examples and trends age normally.

## Local development

Use a virtual environment and Python 3.12 or 3.13. Activate it before installing dependencies.

```sh
python -m venv .venv
# Windows PowerShell
.\.venv\Scripts\Activate.ps1
# macOS or Linux
# source .venv/bin/activate
python -m pip install -r requirements.txt
```

Use [.env.example](.env.example) as a reference for your ignored `.env`. Preserve any existing values. Set `DJANGO_ENV=development`, use a stable random `DJANGO_SECRET_KEY` and leave `DATABASE_URL` empty for a fresh `local.sqlite3`. Without a key, sessions and signed links expire on restart. Confirm the database is local before running migrations.

```sh
python manage.py migrate
python manage.py runserver
```

With development settings and no Cloudinary credentials, uploads are saved under `media/tweet-local/`. The database stores a reference to each file. Use a local database for development so a shared database does not acquire references to files that only exist on your computer. Set `LOCAL_IMAGE_UPLOADS=False` to disable the fallback. The production settings always require Cloudinary for avatar, cover and post uploads. Files from a temporary demo disappear when the demo stops.

For Google sign-in, set `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` in the server environment. Register the exact callback URL for the frontend origin in Google Cloud, for example `http://127.0.0.1:8000/accounts/google/login/callback/` or `http://127.0.0.1:8140/accounts/google/login/callback/` for the demo. Restart Django after changing either value. Without credentials, development shows a setup note and production hides the provider.

Open [Tweet](http://127.0.0.1:8000/). With an empty `EMAIL_HOST`, development prints signup and password reset links in the terminal running Django. For real inbox delivery, set `EMAIL_HOST`, `EMAIL_PORT` (587 for STARTTLS), `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD` and a verified `DEFAULT_FROM_EMAIL`. Restart the server and log in again to request a new confirmation. A localhost link must be opened on the computer running Tweet. Use `python manage.py createsuperuser` for local moderation. Verify the administrator email before relying on admin login.

## How it fits together

| Area | Entry points |
| --- | --- |
| HTTP and WebSockets | `project1/asgi.py`, `project1/urls.py`, `tweet/urls.py` |
| Visibility rules and feed queries | `tweet/selectors.py`, `tweet/discovery.py` |
| Posts, profiles and social actions | `tweet/views.py`, `tweet/accounts.py`, `tweet/social.py` |
| Messages and notifications | `tweet/activity.py`, `tweet/events.py`, `tweet/tasks.py` |
| Analytics and JSON feed | `tweet/insights.py` |
| Layouts and assets | `templates/`, `tweet/templates/`, `project1/static/tweet/` |

The session-authenticated endpoint `GET /api/v1/feed/` returns up to 25 items. Pass the returned `before` value as a query parameter for the next page. A null cursor means the last page. WebSockets on `/ws/activity/` signal clients to refresh authorized HTTP views. Polling also runs while the page is visible.

## Checks

Use an isolated test environment with Redis disabled. Django creates a test database. The PostgreSQL test role needs permission to create databases. The legacy upgrade rehearsal always uses in-memory SQLite.

```sh
python manage.py check
python manage.py makemigrations --check --dry-run
python -m checks.legacy
python manage.py test tweet --noinput
```

The optional `python manage.py test checks.browser` suite uses Playwright and Chromium. Set `BROWSER_CHANNEL=chrome` to use an existing Chrome installation. [GitHub Actions](.github/workflows/ci.yml) provisions PostgreSQL and runs both suites, the migration rehearsal, JavaScript syntax checks, Django deployment checks and static asset collection. The feed regression test permits at most ten queries for fifty posts.

## Following posts

Migration `0014_post_updates` adds a private watch table, one row per subscription. The web role should own the table on PostgreSQL. Home and Notifications check for new updates on page load. No per-follower alert jobs or additional paid services are needed.

## Render and PostgreSQL

1. Create a separate staging environment. Use a dedicated PostgreSQL database, a unique random secret of at least 50 characters, `DJANGO_ENV=production`, and comma-separated hostnames in `ALLOWED_HOSTS`. Supply full HTTPS origins in `CSRF_TRUSTED_ORIGINS` if needed. Forwarded HTTPS is trusted on Render. Elsewhere enable `TRUST_HTTPS_PROXY` only behind a proxy that sets the header itself.
2. Supply the PostgreSQL URI as `DATABASE_URL`. Encode special characters in the password. The web configuration uses TLS by default, closes connections after each request and disables server-side cursors for transaction pooling. Prefer a direct or session connection for migrations and backups. Check that both URLs point to the same intended database.
3. Configure SMTP with STARTTLS using `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD` and a verified `DEFAULT_FROM_EMAIL`. Email verification is mandatory. Test signup and password reset on staging before inviting users. Review legacy accounts for absent or duplicate email addresses.
4. Set `CLOUDINARY_URL` or supply the three individual Cloudinary values for avatar, cover and post uploads. Profile images are public. New post photos use authenticated delivery with short-lived signed links. Confirm that authenticated image upload and download work in the target Cloudinary account. Audit old public URLs and migrate or revoke legacy assets separately. Deleting a database row does not purge the remote asset. Message images occupy database storage and are limited to 5 MB each.
5. Set a private `REDIS_URL` for shared rate limits, presence, channel delivery and the Celery broker. Without Redis, caching and events are process-local. For opt-in email alerts start a worker with `celery -A project1.worker:app worker -l INFO`. Run one scheduler with `celery -A project1.worker:app beat -l INFO` for scheduled alerts. Scheduled posts become visible by timestamp even without a worker.
6. For Google login provide both Google credentials and register `https://YOUR_HOST/accounts/google/login/callback/`. Configure `SENTRY_DSN` if using error reporting. Keep all credentials in the host secret store.
7. Build with `python -m pip install -r requirements.txt && python manage.py collectstatic --noinput`. Run `python manage.py check --deploy`. HSTS defaults to one hour. Enable subdomains only after verifying HTTPS across the domain. Keep preload off until an explicit domain-wide decision.
8. Follow the migration procedure below. Start with `daphne -b 0.0.0.0 -p $PORT project1.asgi:application`. Set the health path to `/health/`. A 200 confirms database connectivity. Check SMTP, Redis, workers and media separately.

## Release and recovery

- Before sharing or deploying this repository, rotate any credentials that have appeared in Git history. Review history for database files and personal uploads. Ignoring or untracking files leaves earlier commits intact.
- Snapshot PostgreSQL and back up media. Restore the snapshot to a separate database and rehearse `python manage.py migrate --plan` followed by `python manage.py migrate --noinput` there. Migration 0009 creates missing profiles, copies publication timestamps, removes duplicate likes and hides extra reposts. It is irreversible.
- Compare row counts and permissions. Test private posts and image URLs as a second account, sign-in, password reset, MFA, two simultaneous chat sessions, posting, scheduled notifications, moderation and errors on mobile. Test both themes and check the static asset manifest. Review response times under realistic traffic.
- After approval, pause writes and workers, take a final backup, run migrations once and start the matching web and worker release. Check health and smoke tests before reopening writes. Monitor 5xx rates, database connections, storage, email delivery and queue growth.
- For a failed upgrade keep writes paused. Restore the snapshot to a separate database, point the previous release at it and verify health and sample records before resuming. Preserve the failed database for investigation and reconcile any newer writes before switching.

## License

This project is licensed under the MIT License.
