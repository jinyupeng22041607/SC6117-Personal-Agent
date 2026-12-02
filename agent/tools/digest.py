"""Module B: dedupe stories, find what changed since yesterday, rank for this user.

Tools:
  dedupe(items)            -> clusters: the same story from several sources becomes one
  diff_since_last(clusters)-> tags each cluster "new" or "follow-up" (seen on an earlier day)
  rank(clusters)           -> score + the reasons behind it (shown to the user)
  baseline_digest(items)   -> the generic digest we compare against: newest 5, no dedupe,
                              no personalisation

Every number here is computed in code; the LLM (optional) only writes the one-line
"why it matters" text for the final top 5.
"""

import math
import re
from datetime import datetime

from agent import store
from agent.memory import learned_weights

SEEN = store.STATE / "seen_stories.json"
STOP = set("""a an the and or of to in on for with by from at is are was were be been this that
these those it its as into about how why what new over after we you your our their
can will just using use via vs not more most than up out""".split())
SIM_THRESHOLD = 0.5


def tokens(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9][a-z0-9\-\.]*[a-z0-9]|[a-z0-9]", text.lower())
    return {w for w in words if w not in STOP and len(w) > 1}


def jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def dedupe(items: list[dict]) -> list[dict]:
    """Greedy single-link clustering on title tokens."""
    clusters: list[dict] = []
    for it in sorted(items, key=lambda i: i["published"] or datetime.min, reverse=True):
        tk = tokens(it["title"])
        for c in clusters:
            if it["link"] and it["link"] in {m["link"] for m in c["items"]}:
                if it["source"] not in {m["source"] for m in c["items"]}:
                    c["items"].append(it)
                    c["tokens"] |= tk
                break
            if jaccard(tk, c["tokens"]) >= SIM_THRESHOLD:
                c["items"].append(it)
                c["tokens"] |= tk
                break
        else:
            clusters.append({"title": it["title"], "link": it["link"], "tokens": tk,
                             "items": [it], "summary": it["summary"]})
    for c in clusters:
        c["sources"] = sorted({m["source"] for m in c["items"]})
        times = [m["published"] for m in c["items"] if m["published"]]
        c["published"] = max(times) if times else None
        c["id"] = c["items"][0]["id"]
    return clusters


def diff_since_last(clusters: list[dict], today: str | None = None,
                    remember: bool = True, offline: bool = False) -> list[dict]:
    """Tag each cluster 'new' or 'follow-up'; remember today's live titles for tomorrow."""
    today = today or store.now().date().isoformat()
    if offline:
        seed = store.load_json(store.SAMPLE / "news.json", {}).get("seen_yesterday", [])
        earlier = [tokens(t) for t in seed]
    else:
        seen: dict[str, list[str]] = store.load_json(SEEN, {})
        if not seen:  # first run before any history exists: seed sample yesterday if needed
            seed = store.load_json(store.SAMPLE / "news.json", {}).get("seen_yesterday", [])
            if seed:
                seen = {"(sample) yesterday": seed}
        earlier = [tokens(t) for day, titles in seen.items() if day != today for t in titles]
    for c in clusters:
        best = max((jaccard(c["tokens"], t) for t in earlier), default=0.0)
        c["status"] = "follow-up" if best >= SIM_THRESHOLD else "new"
    if remember and not offline:
        seen = store.load_json(SEEN, {})
        merged = sorted(set(seen.get(today, [])) | {c["title"] for c in clusters})
        seen[today] = merged
        keep = sorted(k for k in seen if not k.startswith("(sample)"))[-7:]
        store.save_json(SEEN, {d: seen[d] for d in keep})
    return clusters


def rank(clusters: list[dict], profile: dict | None = None) -> list[dict]:
    profile = profile or store.profile()
    interests = {k.lower(): v for k, v in profile.get("interests", {}).items()}
    dislikes = [d.lower() for d in profile.get("dislikes", [])]
    learned = learned_weights(module="news")
    now = store.now()
    for c in clusters:
        text = (c["title"] + " " + c["summary"]).lower()
        why, score = [], 0.0
        hits = [k for k in interests if re.search(rf"\b{re.escape(k)}s?\b", text)]
        if hits:
            s = sum(interests[k] for k in hits)
            score += s
            why.append(f"matches your interests: {', '.join(hits[:3])}")
        lw = sum(learned.get(t, 0.0) for t in c["tokens"])
        if abs(lw) >= 0.2:
            score += lw
            why.append(("you usually open/like" if lw > 0 else "you usually skip")
                       + " stories like this")
        if len(c["sources"]) > 1:
            score += 1.0 * math.log2(len(c["sources"]))
            why.append(f"covered by {len(c['sources'])} sources")
        if c["published"]:
            hours = max(0.0, (now - c["published"]).total_seconds() / 3600)
            score += 1.0 * math.exp(-hours / 24)
        if c.get("status") == "follow-up":
            score -= 1.0
            why.append("follow-up of a story you saw before")
        if any(d in text for d in dislikes):
            score -= 3.0
            why.append("contains a topic you said you dislike")
        c["score"] = round(score, 2)
        c["why"] = why or ["recent"]
    return sorted(clusters, key=lambda c: c["score"], reverse=True)


def build_digest(items: list[dict], top_n: int = 5, remember: bool = True,
                 offline: bool = False) -> dict:
    clusters = rank(diff_since_last(dedupe(items), remember=remember, offline=offline))
    return {"top": clusters[:top_n], "all": clusters,
            "stats": {"items": len(items), "clusters": len(clusters),
                      "duplicates_removed": len(items) - len(clusters),
                      "new": sum(c["status"] == "new" for c in clusters)}}


def baseline_digest(items: list[dict], top_n: int = 5) -> list[dict]:
    """Generic digest for the evaluation: newest first, no dedupe, no personalisation."""
    newest = sorted(items, key=lambda i: i["published"] or datetime.min, reverse=True)
    return [{"title": i["title"], "link": i["link"], "sources": [i["source"]], "id": i["id"]}
            for i in newest[:top_n]]
