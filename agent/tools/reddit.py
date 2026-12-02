"""Reddit through the official API (OAuth, read-only, app-only - no user login).

Reddit blocks most anonymous RSS requests (429 / 404), so with credentials in .env
fetch_feeds() reads Reddit feeds here instead:
  REDDIT_CLIENT_ID=...       from https://www.reddit.com/prefs/apps -> "create app" -> type "script"
  REDDIT_CLIENT_SECRET=...
  REDDIT_USERNAME=...        your username, used in the User-Agent as Reddit asks
Free tier limit is 100 requests/minute; we make 1 per subreddit (+1 token) per refresh.
"""

import base64
import json
import os
import re
import time
import urllib.parse
import urllib.request
from datetime import datetime

from agent import store

TOKEN = {"value": None, "expires": 0.0}


def available() -> bool:
    return bool(os.environ.get("REDDIT_CLIENT_ID") and os.environ.get("REDDIT_CLIENT_SECRET"))


def _ua() -> str:
    return f"python:sc6117-personal-agent:0.1 (by /u/{os.environ.get('REDDIT_USERNAME', 'unknown')})"


def _token(timeout: int) -> str:
    if TOKEN["value"] and time.time() < TOKEN["expires"] - 60:
        return TOKEN["value"]
    cid, secret = os.environ["REDDIT_CLIENT_ID"], os.environ["REDDIT_CLIENT_SECRET"]
    req = urllib.request.Request(
        "https://www.reddit.com/api/v1/access_token",
        data=urllib.parse.urlencode({"grant_type": "client_credentials"}).encode(),
        headers={"User-Agent": _ua(),
                 "Authorization": "Basic " + base64.b64encode(f"{cid}:{secret}".encode()).decode()})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = json.loads(r.read())
    if "access_token" not in data:
        raise RuntimeError(f"Reddit login failed: {data.get('error', data)}")
    TOKEN["value"], TOKEN["expires"] = data["access_token"], time.time() + data.get("expires_in", 3600)
    return TOKEN["value"]


def subreddit_of(url: str) -> str | None:
    m = re.search(r"reddit\.com/r/([A-Za-z0-9_]+)", url)
    return m.group(1) if m else None


def fetch_subreddit(sub: str, source: str, limit: int = 50, timeout: int = 10) -> list[dict]:
    from agent.tools.feeds import _item  # same item shape as RSS stories
    req = urllib.request.Request(
        f"https://oauth.reddit.com/r/{sub}/hot?limit={limit}&raw_json=1",
        headers={"User-Agent": _ua(), "Authorization": f"Bearer {_token(timeout)}"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = json.loads(r.read())
    out = []
    for child in data.get("data", {}).get("children", []):
        p = child.get("data", {})
        if p.get("stickied"):
            continue  # pinned mod posts are not news
        published = datetime.fromtimestamp(p.get("created_utc", 0), store.tz()).replace(tzinfo=None)
        it = _item(source, p.get("title", ""), "https://www.reddit.com" + p.get("permalink", ""),
                   published, p.get("selftext", "") or p.get("url", ""))
        it["engagement"] = p.get("score", 0) + 2 * p.get("num_comments", 0)
        out.append(it)
    return out
