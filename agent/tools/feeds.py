"""fetch_feeds: stories from RSS / Atom feeds and official APIs (no scraping).

Reddit, YouTube channels, Substack newsletters and most blogs publish RSS/Atom:
  Reddit:   official OAuth API when configured, else https://www.reddit.com/r/<sub>/.rss
  YouTube:  https://www.youtube.com/feeds/videos.xml?channel_id=<id>
            + optional official YouTube Data API v3 captions/transcripts (YOUTUBE_API_KEY /
              YOUTUBE_BEARER_TOKEN) or local .vtt/.srt/.txt files in data/transcripts/
  Substack: https://<name>.substack.com/feed
Feeds are listed in data/profile.json. With offline=True (or when every feed fails)
the demo uses data/sample/news.json so it always runs.
"""

import hashlib
import html
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime

from agent import store

# Reddit asks for a descriptive User-Agent "<platform>:<app id>:<version> (by /u/<name>)";
# generic ones get 429/404. Put your Reddit username in .env as REDDIT_USERNAME.
UA = (f"python:sc6117-personal-agent:0.1 "
      f"(by /u/{os.environ.get('REDDIT_USERNAME', 'sc6117_student')})")
CACHE = store.STATE / "feed_cache.json"
CACHE_MINUTES = 30          # don't refetch on every Refresh click - that is what triggers 429
ATOM = "{http://www.w3.org/2005/Atom}"
MEDIA = "{http://search.yahoo.com/mrss/}"
YT = "{http://www.youtube.com/xml/schemas/2015}"


def _clean(text: str | None, limit: int = 450) -> str:
    text = re.sub(r"<[^>]+>", " ", html.unescape(text or ""))
    return re.sub(r"\s+", " ", text).strip()[:limit]


def _clean_vtt_or_srt(raw: str, limit: int = 600) -> str:
    """Strip WebVTT / SRT cue headers and timestamps into plain transcript text."""
    lines = []
    for ln in raw.splitlines():
        s = ln.strip()
        if (not s or s.startswith(("WEBVTT", "Kind:", "Language:", "NOTE"))
                or "-->" in s or s.isdigit()):
            continue
        s = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", s)).strip()
        if s and (not lines or lines[-1] != s):
            lines.append(s)
    return _clean(" ".join(lines), limit=limit)


def _youtube_transcript(video_id: str, timeout: int = 8) -> tuple[str, str] | None:
    """Fetch transcript or richer metadata via official/local sources only (never scrapes HTML).

    Returns (label, text) where label is:
      - "Transcript"        from local data/transcripts/<id>.(txt|vtt|srt) or official YouTube
                            Data API v3 captions.download (YOUTUBE_BEARER_TOKEN; YouTube API
                            restricts caption downloads to channels owned by the OAuth account)
      - "Video description" from official YouTube Data API v3 videos.list snippet (YOUTUBE_API_KEY)
    """
    if not video_id:
        return None
    tdir = store.DATA / "transcripts"
    for ext in (".txt", ".vtt", ".srt"):
        p = tdir / f"{video_id}{ext}"
        if p.exists():
            raw = p.read_text(encoding="utf-8", errors="replace")
            text = _clean_vtt_or_srt(raw) if ext in (".vtt", ".srt") else _clean(raw, 600)
            return ("Transcript", text) if text else None

    bearer = os.environ.get("YOUTUBE_BEARER_TOKEN", "").strip()
    api_key = os.environ.get("YOUTUBE_API_KEY", "").strip()
    if bearer:
        try:
            list_url = ("https://www.googleapis.com/youtube/v3/captions?"
                        + urllib.parse.urlencode({"part": "snippet", "videoId": video_id}))
            req = urllib.request.Request(list_url, headers={"Authorization": f"Bearer {bearer}"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                tracks = json.loads(r.read()).get("items", [])
            en = [t for t in tracks if t.get("snippet", {}).get("language", "").startswith("en")]
            chosen = (en or tracks)[0] if tracks else None
            if chosen:
                dl_url = f"https://www.googleapis.com/youtube/v3/captions/{chosen['id']}?tfmt=vtt"
                req2 = urllib.request.Request(dl_url, headers={"Authorization": f"Bearer {bearer}"})
                with urllib.request.urlopen(req2, timeout=timeout) as r2:
                    text = _clean_vtt_or_srt(r2.read().decode("utf-8", "replace"))
                    if text:
                        return ("Transcript", text)
        except Exception:
            pass
    if api_key:
        try:
            v_url = ("https://www.googleapis.com/youtube/v3/videos?"
                     + urllib.parse.urlencode({"part": "snippet", "id": video_id, "key": api_key}))
            with urllib.request.urlopen(v_url, timeout=timeout) as r:
                vitems = json.loads(r.read()).get("items", [])
            if vitems:
                desc = vitems[0].get("snippet", {}).get("description", "")
                if desc:
                    return ("Video description", _clean(desc, 600))
        except Exception:
            pass
    return None


def _to_local(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        dt = parsedate_to_datetime(value)            # RSS: RFC 822
    except (TypeError, ValueError):
        try:
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))  # Atom: ISO 8601
        except ValueError:
            return None
    if dt.tzinfo is None:
        return dt
    return dt.astimezone(store.tz()).replace(tzinfo=None)


def _item(source: str, title: str, link: str, published, summary: str) -> dict:
    return {"id": hashlib.sha1((link or title).encode()).hexdigest()[:12],
            "title": _clean(title, 200), "link": link, "source": source,
            "published": published, "summary": _clean(summary)}


def parse_feed(xml_text: str, source: str, enrich_youtube: bool = True) -> list[dict]:
    root = ET.fromstring(xml_text)
    items = []
    for it in root.iter("item"):                                   # RSS 2.0
        items.append(_item(source, it.findtext("title", ""), it.findtext("link", ""),
                           _to_local(it.findtext("pubDate")),
                           it.findtext("description", "")))
    for e in root.iter(f"{ATOM}entry"):                            # Atom (incl. YouTube XML)
        link_el = e.find(f"{ATOM}link[@rel='alternate']")
        if link_el is None:
            link_el = e.find(f"{ATOM}link")
        link = link_el.get("href", "") if link_el is not None else ""
        summary = e.findtext(f"{ATOM}summary") or e.findtext(f"{ATOM}content") or ""
        mg = e.find(f"{MEDIA}group")
        if not summary and mg is not None:
            summary = mg.findtext(f"{MEDIA}description") or ""
        vid = e.findtext(f"{YT}videoId", "")
        if vid and enrich_youtube and len(items) < 5:
            tr = _youtube_transcript(vid)
            if tr:
                label, text = tr
                summary = f"[{label}] {text}"
        items.append(_item(source, e.findtext(f"{ATOM}title", ""), link,
                           _to_local(e.findtext(f"{ATOM}published")
                                     or e.findtext(f"{ATOM}updated")),
                           summary))
    return items


def sample_items() -> list[dict]:
    now = store.now()
    out = []
    for r in store.load_json(store.SAMPLE / "news.json", {"items": []})["items"]:
        out.append(_item(r["source"], r["title"], r["link"],
                         now - timedelta(hours=r["hours_ago"]), r.get("summary", "")))
    return out


def _download(url: str, timeout: int) -> str:
    """GET with one polite retry on 429 (waits Retry-After, at most 10 s)."""
    for attempt in range(2):
        req = urllib.request.Request(url, headers={"User-Agent": UA,
                                                   "Accept": "application/rss+xml, application/atom+xml, */*"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt == 0:
                wait = e.headers.get("Retry-After", "5")
                time.sleep(min(10, int(wait) if wait.isdigit() else 5))
                continue
            raise
    raise RuntimeError("unreachable")


def fetch_feeds(feeds: list[dict] | None = None, offline: bool = False,
                timeout: int = 8, max_age_hours: int = 48, force: bool = False) -> dict:
    """Returns {"items": [...], "source": "live" | "sample", "errors": [...]}.

    Each feed is cached for CACHE_MINUTES. If a feed fails, its last good copy is used
    (and the warning says how old it is) before falling back to sample data."""
    if offline:
        return {"items": sample_items(), "source": "sample", "errors": [], "skipped_reddit": []}
    feeds = feeds if feeds is not None else store.profile().get("feeds", [])
    cache = store.load_json(CACHE, {})
    now = time.time()
    items, errors, skipped_reddit = [], [], []
    from agent.tools import reddit
    for f in feeds:
        sub = reddit.subreddit_of(f["url"])
        if sub:
            if not reddit.available():
                skipped_reddit.append(f["name"])
                continue
            key = f"api:{sub}"
            hit = cache.get(key)
            if hit and not force and now - hit["at"] < CACHE_MINUTES * 60:
                items.extend({**i, "published": datetime.fromisoformat(i["published"])
                              if i.get("published") else None}
                             for i in hit["items"])
                continue
            try:
                got = reddit.fetch_subreddit(sub, f["name"], timeout=timeout)
                cache[key] = {"at": now, "items": got}
                items.extend(got)
            except Exception as e:
                errors.append(f"{f['name']} (Reddit API): {type(e).__name__}: {e}")
                if hit:
                    items.extend({**i, "published": datetime.fromisoformat(i["published"])
                                  if i.get("published") else None}
                                 for i in hit["items"])
            continue
        feed_url = f["url"]
        hit = cache.get(feed_url)
        if hit and not force and now - hit["at"] < CACHE_MINUTES * 60:
            xml_text = hit["xml"]
        else:
            try:
                xml_text = _download(feed_url, f.get("timeout", timeout))
                cache[feed_url] = {"at": now, "xml": xml_text}
            except Exception as e:
                msg = f"{f['name']}: {type(e).__name__}: {e}"
                if hit:
                    xml_text = hit["xml"]
                    msg += f" - using copy from {int((now - hit['at']) / 60)} min ago"
                else:
                    errors.append(msg)
                    continue
                errors.append(msg)
        try:
            items.extend(parse_feed(xml_text, f["name"]))
        except Exception as e:  # HTML error page instead of XML, etc.
            errors.append(f"{f['name']}: could not parse feed ({e})")
            cache.pop(feed_url, None)
    store.save_json(CACHE, cache)
    if not items:
        return {"items": sample_items(), "source": "sample",
                "errors": errors + ["No live items; using sample data."],
                "skipped_reddit": skipped_reddit}
    cutoff = store.now() - timedelta(hours=max_age_hours)
    recent = [i for i in items if i["published"] is None or i["published"] >= cutoff]
    return {"items": recent or items[:30], "source": "live", "errors": errors,
            "skipped_reddit": skipped_reddit}
