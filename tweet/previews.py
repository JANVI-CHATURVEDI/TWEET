"""On-demand, bounded project previews. The server only contacts GitHub."""
import http.client
import json
import re
from time import time
from urllib.parse import urlsplit

from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.http import Http404
from django.shortcuts import get_object_or_404, render
from django.views.decorators.cache import never_cache
from csp.decorators import csp_replace

from .models import Showcase
from .selectors import visible


def repository_slug(url):
    try:
        parsed = urlsplit(url)
        if (parsed.scheme != "https" or parsed.netloc.lower() != "github.com"
                or not re.fullmatch(r"/[a-z0-9][a-z0-9-]{0,38}/[a-z0-9_.-]{1,100}/?", parsed.path, re.I)):
            return None
    except ValueError:
        return None
    owner, repo = parsed.path.strip("/").split("/")
    if repo.lower().endswith(".git"):
        repo = repo[:-4]
    if repo in ("", ".", ".."):
        return None
    return owner, repo


def website_origin(url):
    try:
        parsed = urlsplit(url)
        if parsed.scheme != "https" or not parsed.hostname or parsed.username is not None or parsed.port not in (None, 443):
            return None
        hostname = parsed.hostname.encode("idna").decode("ascii")
    except (ValueError, UnicodeError):
        return None
    if not re.fullmatch(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]{1,62}", hostname, re.I):
        return None
    if hostname.lower().endswith((".local", ".localhost", ".internal", ".test", ".invalid")):
        return None
    return f"https://{hostname}"


def fetch_github(owner, repo):
    # Slugs come from repository_slug, never from a request URL or redirect.
    client = http.client.HTTPSConnection("api.github.com", timeout=3)
    try:
        client.request("GET", f"/repos/{owner}/{repo}", headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "Tweet-Repository-Preview",
            "X-GitHub-Api-Version": "2022-11-28",
        })
        response = client.getresponse()
        if response.status != 200:
            return {}
        raw = response.read(65537)
        if len(raw) > 65536:
            return {}
        data = json.loads(raw)
        if not isinstance(data, dict) or data.get("private") is not False:
            return {}
        return {
            "description": str(data.get("description") or "")[:280],
            "language": str(data.get("language") or "")[:50],
            "stars": data["stargazers_count"] if isinstance(data.get("stargazers_count"), int) else 0,
            "forks": data["forks_count"] if isinstance(data.get("forks_count"), int) else 0,
            "topics": [name[:40] for name in (data.get("topics") or []) if isinstance(name, str)][:6],
            "archived": data.get("archived") is True,
        }
    except (OSError, http.client.HTTPException, ValueError, TypeError):
        return {}
    finally:
        client.close()


def repository_data(owner, repo, user):
    key = f"github-repo:{owner.casefold()}/{repo.casefold()}"
    cached = cache.get(key)
    if cached is not None:
        return cached
    # Pace new repository lookups per account. Cached views are always available.
    if not cache.add(f"github-preview-request:{user.pk}", True, timeout=4):
        return {}
    if not cache.add(key + ":fetching", True, timeout=8):
        return {}
    try:
        window = f"github-preview-hour:{int(time()) // 3600}"
        cache.add(window, 0, timeout=7200)
        try:
            request_count = cache.incr(window)
        except ValueError:
            return {}
        if request_count > 40:
            return {}
        metadata = fetch_github(owner, repo)
        cache.set(key, metadata, timeout=21600 if metadata else 300)
        return metadata
    finally:
        cache.delete(key + ":fetching")


def visible_project(request, pk):
    return get_object_or_404(Showcase, tweet_id=pk, tweet__in=visible(request.user), kind="project")


@never_cache
@login_required
def repository_preview(request, pk):
    project = visible_project(request, pk)
    slug = repository_slug(project.repository)
    if not slug:
        raise Http404
    return render(request, "publishing/repository.html", {
        "project": project, "slug": "/".join(slug), "repository_url": "https://github.com/" + "/".join(slug),
        "metadata": repository_data(*slug, request.user),
    })


@never_cache
@login_required
def website_preview(request, pk):
    project = visible_project(request, pk)
    origin = website_origin(project.website)
    if not origin or urlsplit(origin).hostname == request.get_host().split(":")[0].lower():
        raise Http404

    @csp_replace({"frame-src": [origin]})
    def preview(request):
        return render(request, "publishing/website.html", {
            "project": project, "origin": origin, "phone": request.GET.get("view") == "phone",
        })

    return preview(request)
