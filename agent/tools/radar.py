"""Module C: AI learning radar.

search_ai_updates() pulls:
  1. New papers from the arXiv API and Hugging Face daily papers (deduplicated by arXiv ID)
  2. New SOTA / leaderboard updates (LMArena Chatbot Arena & Open LLM Leaderboard on HF Spaces)
  3. New open models (Hugging Face Hub trending API) and AI tools (official GitHub release feeds)
recommend() scores them for this user (interests, level, what they already know, what
they rated before), verifies every pick with verify_resource, and drops anything that
does not exist. learning_path() turns one pick into 3 short steps.
"""

import html
import json
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

from agent import llm, store
from agent.memory import history, learned_weights
from agent.tools.digest import tokens
from agent.tools.verify import ARXIV_ID, verify_resource

ATOM = "{http://www.w3.org/2005/Atom}"
UA = "personal-agent-demo/0.1 (SC6117 course project)"
LEADERBOARD_SNAP = store.STATE / "leaderboard_snapshot.json"
LEVEL_HINTS = {
    "beginner": ["survey", "tutorial", "introduction", "overview", "guide", "quickstart"],
    "intermediate": ["benchmark", "evaluation", "framework", "practical", "agent", "tool", "leaderboard"],
    "advanced": ["theory", "scaling", "optimal", "proof", "mechanism", "kernel"],
}
GITHUB_TOOL_REPOS = [
    ("langchain-ai/langgraph", "LangGraph agent orchestration framework"),
    ("huggingface/smolagents", "Hugging Face smolagents lightweight tool-calling agents"),
    ("pydantic/pydantic-ai", "PydanticAI typed agent framework for Python"),
]
LEADERBOARD_SPACES = [
    ("lmarena-ai/chatbot-arena-leaderboard", "LMArena (Chatbot Arena) SOTA Leaderboard",
     "Live human-preference Elo rankings across frontier and open-weights LLMs for chat, coding and reasoning."),
    ("open-llm-leaderboard/open_llm_leaderboard", "Hugging Face Open LLM Leaderboard",
     "Standardised SOTA evaluation results (IFEval, BBH, MATH, GPQA, MUSR, MMLU-Pro) for open-weights models."),
]


def _fetch(url: str, timeout: int = 10) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def fetch_arxiv(categories: list[str], n: int = 35) -> list[dict]:
    q = " OR ".join(f"cat:{c}" for c in categories)
    url = ("https://export.arxiv.org/api/query?" + urllib.parse.urlencode(
        {"search_query": q, "sortBy": "submittedDate", "sortOrder": "descending",
         "max_results": n}))
    root = ET.fromstring(_fetch(url))
    out = []
    for e in root.iter(f"{ATOM}entry"):
        link = e.findtext(f"{ATOM}id", "")
        out.append({"kind": "paper", "source": "arXiv",
                    "title": re.sub(r"\s+", " ", e.findtext(f"{ATOM}title", "")).strip(),
                    "summary": re.sub(r"\s+", " ", e.findtext(f"{ATOM}summary", "")).strip()[:600],
                    "ref": link, "link": link.replace("http://", "https://"), "popularity": 0})
    return out


def fetch_hf_papers() -> list[dict]:
    data = json.loads(_fetch("https://huggingface.co/api/daily_papers"))
    out = []
    for d in data:
        p = d.get("paper", d)
        pid = p.get("id", "")
        out.append({"kind": "paper", "source": "HF Papers", "title": p.get("title", ""),
                    "summary": (p.get("summary") or "")[:600], "ref": f"arxiv.org/abs/{pid}",
                    "link": f"https://huggingface.co/papers/{pid}",
                    "popularity": p.get("upvotes", 0)})
    return out


def fetch_hf_models(limit: int = 10) -> list[dict]:
    url = f"https://huggingface.co/api/models?sort=trendingScore&direction=-1&limit={limit}"
    data = json.loads(_fetch(url))
    out = []
    for m in data:
        mid = m.get("id", "")
        if not mid:
            continue
        tag = m.get("pipeline_tag") or "foundation-model"
        tags = ", ".join(t for t in m.get("tags", [])[:6] if not t.startswith(("arxiv:", "region:", "license:")))
        likes = m.get("likes", 0)
        out.append({
            "kind": "model",
            "source": "HF Hub (Models)",
            "title": f"{mid} ({tag})",
            "summary": f"Trending open-weights {tag} model on Hugging Face Hub ({likes} likes). Keywords: {tags}.",
            "ref": mid,
            "link": f"https://huggingface.co/{mid}",
            "popularity": likes,
        })
    return out


def fetch_github_tools() -> list[dict]:
    cfg_repos = store.profile().get("github_tool_repos")
    repos = ([(r["repo"], r.get("desc", r["repo"])) for r in cfg_repos if r.get("repo")]
             if cfg_repos else GITHUB_TOOL_REPOS)
    out = []
    for repo, desc in repos:
        try:
            xml_text = _fetch(f"https://github.com/{repo}/releases.atom", timeout=8)
            root = ET.fromstring(xml_text)
        except Exception:
            continue
        entry = root.find(f"{ATOM}entry")
        if entry is None:
            continue
        ver = re.sub(r"\s+", " ", entry.findtext(f"{ATOM}title", "")).strip()
        body = re.sub(r"<[^>]+>", " ", html.unescape(entry.findtext(f"{ATOM}content", "") or ""))
        body = re.sub(r"\s+", " ", body).strip()[:450]
        link_el = entry.find(f"{ATOM}link")
        rel_link = link_el.get("href", f"https://github.com/{repo}") if link_el is not None else f"https://github.com/{repo}"
        out.append({
            "kind": "tool",
            "source": "GitHub Releases",
            "title": f"{repo} — {ver}",
            "summary": f"{desc}. Release notes: {body}"[:600],
            "ref": f"https://github.com/{repo}",
            "link": rel_link,
            "popularity": 25,
        })
    return out


def _lmarena_top_models(config: str = "text", top_k: int = 5) -> tuple[str, list[str]]:
    """Read latest official LMArena SOTA rankings from lmarena-ai/leaderboard-dataset via HF API."""
    url = ("https://datasets-server.huggingface.co/rows?"
           + urllib.parse.urlencode({"dataset": "lmarena-ai/leaderboard-dataset",
                                     "config": config, "split": "latest",
                                     "offset": 0, "length": 30}))
    data = json.loads(_fetch(url, timeout=10))
    rows = [x.get("row", {}) for x in data.get("rows", [])]
    overall = [r for r in rows if (r.get("category") or "overall") == "overall"] or rows
    overall.sort(key=lambda r: float(r.get("rank") or 9999))
    pub_date = str(overall[0].get("leaderboard_publish_date") or "")[:10] if overall else ""
    out = []
    for r in overall[:top_k]:
        name = (r.get("model_name") or "").strip()
        if not name:
            continue
        if r.get("rating") is not None:
            out.append(f"{name} (Elo {float(r['rating']):.0f})")
        elif r.get("score") is not None:
            sc = float(r["score"])
            out.append(f"{name} ({sc * 100:.1f}%)" if sc <= 1.0 else f"{name} ({sc:.1f})")
        else:
            out.append(name)
    return pub_date, out


def _open_llm_top_models(top_k: int = 5) -> list[str]:
    """Read top open-weights SOTA models via the official HF Datasets Server REST API."""
    url = ("https://datasets-server.huggingface.co/rows?"
           + urllib.parse.urlencode({"dataset": "open-llm-leaderboard/contents",
                                     "config": "default", "split": "train",
                                     "offset": 0, "length": 100}))
    data = json.loads(_fetch(url, timeout=10))
    parsed: list[tuple[float, str]] = []
    for item in data.get("rows", []):
        row = item.get("row", {})
        if row.get("Flagged"):
            continue
        name = (row.get("fullname") or row.get("eval_name") or row.get("Model") or "").strip()
        avg_key = next((k for k in row if k.lower().startswith("average")), None)
        if not name or not avg_key or row.get(avg_key) is None:
            continue
        try:
            parsed.append((float(row[avg_key]), name))
        except (TypeError, ValueError):
            continue
    parsed.sort(key=lambda x: x[0], reverse=True)
    return [f"{name} ({score:.1f})" for score, name in parsed[:top_k]]


def fetch_leaderboards() -> list[dict]:
    out = []
    snap = store.load_json(LEADERBOARD_SNAP, {})
    snap_changed = False

    # 1) Official LMArena live leaderboard dataset (Text Elo & Agent SOTA)
    lmarena_tracks = [
        ("text", "LMArena Text Arena SOTA Leaderboard",
         "Live crowdsourced human-preference Elo rankings across frontier and open-weights LLMs."),
        ("agent", "LMArena Agent Arena SOTA Leaderboard",
         "Live agentic benchmark evaluation rankings measuring end-to-end tool-use & task completion."),
    ]
    ds_ref = "https://huggingface.co/datasets/lmarena-ai/leaderboard-dataset"
    for cfg_name, title, desc in lmarena_tracks:
        try:
            pub_date, top_models = _lmarena_top_models(cfg_name, top_k=5)
        except Exception:
            continue
        if not top_models:
            continue
        key = f"lmarena:{cfg_name}"
        prev_top = snap.get(key)
        change_note = f" New #1 since last check (previously {prev_top})." if prev_top and prev_top != top_models[0] else ""
        if prev_top != top_models[0]:
            snap[key] = top_models[0]
            snap_changed = True
        ranking_txt = "Top SOTA: " + ", ".join(f"#{i + 1} {m}" for i, m in enumerate(top_models)) + "."
        out.append({
            "kind": "leaderboard",
            "source": "LMArena (HF Dataset)",
            "title": f"{title} ({pub_date})" if pub_date else title,
            "summary": f"{ranking_txt}{change_note} {desc}"[:600],
            "ref": ds_ref,
            "link": ds_ref,
            "popularity": 120,
        })

    # 2) Hugging Face Open LLM Leaderboard
    for space_id, title, desc in LEADERBOARD_SPACES:
        if "lmarena" in space_id and out:
            continue  # already got richer live Elo + Agent rankings from lmarena-ai/leaderboard-dataset
        try:
            data = json.loads(_fetch(f"https://huggingface.co/api/spaces/{space_id}", timeout=8))
        except Exception:
            continue
        mod = (data.get("lastModified") or "")[:10]
        likes = data.get("likes", 0)
        top_models = []
        try:
            if "open-llm-leaderboard" in space_id:
                top_models = _open_llm_top_models(top_k=5)
        except Exception:
            top_models = []
        change_note = ""
        if top_models:
            prev_top = snap.get(space_id)
            if prev_top and prev_top != top_models[0]:
                change_note = f" New #1 since last check (previously {prev_top})."
            if prev_top != top_models[0]:
                snap[space_id] = top_models[0]
                snap_changed = True
            ranking_txt = "Sampled top open models: " + ", ".join(f"#{i + 1} {m}" for i, m in enumerate(top_models)) + "."
            summary = f"{ranking_txt}{change_note} {desc}"[:600]
        else:
            summary = f"{desc} Benchmark evaluation & SOTA model comparison ({likes} likes on HF)."
        out.append({
            "kind": "leaderboard",
            "source": "LMArena / HF SOTA",
            "title": f"{title} (updated {mod})" if mod else title,
            "summary": summary,
            "ref": f"https://huggingface.co/spaces/{space_id}",
            "link": f"https://huggingface.co/spaces/{space_id}",
            "popularity": likes,
        })
    if snap_changed:
        store.save_json(LEADERBOARD_SNAP, snap)
    return out


def _dedupe_updates(items: list[dict]) -> list[dict]:
    """Merge duplicate papers across HF Papers and arXiv by arXiv ID or normalised title."""
    seen: dict[str, dict] = {}
    order: list[str] = []
    for it in items:
        m = ARXIV_ID.search(it.get("ref", "") + " " + it.get("link", ""))
        key = f"arxiv:{m.group(1)}" if m else f"title:{re.sub(r'[^a-z0-9]+', '', it.get('title', '').lower())}"
        if key in seen:
            prev = seen[key]
            if it.get("source") and it["source"] not in prev["source"]:
                prev["source"] = f"{prev['source']} + {it['source']}"
            prev["popularity"] = max(prev.get("popularity", 0), it.get("popularity", 0))
            if len(it.get("summary", "")) > len(prev.get("summary", "")):
                prev["summary"] = it["summary"]
        else:
            seen[key] = dict(it)
            order.append(key)
    return [seen[k] for k in order]


def search_ai_updates(offline: bool = False) -> dict:
    """Returns {"items": [...], "source": "live" | "sample", "errors": [...]}."""
    if not offline:
        items, errors = [], []
        cats = store.profile().get("arxiv_categories", ["cs.CL"])
        for fn, args in ((fetch_hf_papers, ()),
                         (fetch_arxiv, (cats,)),
                         (fetch_hf_models, ()),
                         (fetch_github_tools, ()),
                         (fetch_leaderboards, ())):
            try:
                items.extend(fn(*args))
            except Exception as e:
                errors.append(f"{fn.__name__}: {type(e).__name__}: {e}")
        if items:
            return {"items": _dedupe_updates(items), "source": "live", "errors": errors}
    else:
        errors = []
    sample = store.load_json(store.SAMPLE / "ai_updates.json", {"items": []})["items"]
    return {"items": _dedupe_updates(sample), "source": "sample",
            "errors": errors + ([] if offline else ["Using sample AI updates."])}


def score(item: dict, profile: dict, rated: dict[str, dict],
          learned: dict[str, float] | None = None) -> tuple[float, list[str]]:
    text = (item["title"] + " " + item["summary"]).lower()
    why, s = [], 0.0
    interests = profile.get("interests", {})
    hits = [k for k in interests if re.search(rf"\b{re.escape(k.lower())}s?\b", text)]
    if hits:
        s += sum(interests[k] for k in hits)
        why.append(f"on your interests: {', '.join(hits[:3])}")
    known = [k for k in profile.get("known_topics", [])
             if re.search(rf"\b{re.escape(k.lower())}s?\b", text)]
    if known and len(hits) <= 1:
        s -= 1.5
        why.append(f"you already know {known[0]}")
    lvl = [h for h in LEVEL_HINTS.get(profile.get("level", "intermediate"), [])
           if re.search(rf"\b{re.escape(h)}\b", text)]
    if lvl:
        s += 0.5
        why.append(f"fits your level ({profile.get('level')})")
    if item.get("popularity", 0) >= 20:
        s += 0.5
        why.append(f"popular ({item['popularity']} likes/upvotes)")
    if learned:
        lw = sum(learned.get(t, 0.0) for t in tokens(item["title"]))
        if abs(lw) >= 0.2:
            s += lw
            why.append(("similar to picks you found relevant" if lw > 0
                        else "similar to picks you skipped"))
    if item["title"] in rated:
        s -= 5  # already shown and rated: don't repeat it
    return s, why


def recommend(n: int = 3, offline: bool = False) -> dict:
    profile = store.profile()
    found = search_ai_updates(offline)
    rated = {r["title"]: r for r in history("radar")}
    learned = learned_weights(module="radar")
    scored = []
    for it in found["items"]:
        s, why = score(it, profile, rated, learned)
        scored.append({**it, "score": round(s, 2), "why": why})
    scored.sort(key=lambda x: x["score"], reverse=True)

    # Ensure variety when n >= 2: include both top paper(s) AND top model/tool/leaderboard if relevant
    ordered = list(scored)
    if n >= 2:
        non_papers = [x for x in scored if x.get("kind") != "paper" and x["score"] > 0]
        papers = [x for x in scored if x.get("kind") == "paper" and x["score"] > 0]
        if non_papers and papers:
            if all(x.get("kind") == "paper" for x in ordered[:n]):
                ordered.remove(non_papers[0])
                ordered.insert(min(n - 1, 1), non_papers[0])
            elif all(x.get("kind") != "paper" for x in ordered[:n]):
                ordered.remove(papers[0])
                ordered.insert(0, papers[0])

    picks, dropped = [], []
    for it in ordered:
        if len(picks) >= n:
            break
        v = verify_resource(it["ref"], offline=offline or found["source"] == "sample")
        it["verify"] = v
        if v["status"] == "not_found":
            dropped.append(it)        # never recommend something that does not exist
            continue
        picks.append(it)
    return {"picks": picks, "dropped": dropped, "source": found["source"],
            "errors": found["errors"], "considered": len(scored)}


def learning_path(item: dict, profile: dict | None = None) -> str:
    profile = profile or store.profile()
    kind = item.get("kind", "paper")
    prompt = (f"The learner is {profile.get('level')} level, goal: "
              f"{profile.get('learning_goal')}. Already knows: {', '.join(profile.get('known_topics', []))}.\n"
              f"Resource ({kind}): {item['title']}\nSummary: {item['summary']}\n\n"
              "Write a learning path of exactly 3 numbered steps, each under 25 words: "
              "(1) the prerequisite concept to refresh, (2) what to inspect in this resource, "
              "(3) a 1-hour hands-on exercise. Do not invent links, repos or numbers.")
    text = llm.complete(prompt)
    if text:
        return text
    if kind in ("tool", "model"):
        return (f"1. Refresh the background concept behind “{item['title'][:55]}”.\n"
                "2. Skim the README / model card, quickstart example and API limits (25 min).\n"
                "3. Hands-on (1 h): run the minimal quickstart locally on one small agent task.\n"
                "_(Template path - set OPENAI_API_KEY for a tailored one.)_")
    if kind == "leaderboard":
        return (f"1. Review how Elo / benchmark Contamination affects LLM evaluation.\n"
                f"2. Inspect the top 5 open vs proprietary models on “{item['title'][:50]}” (20 min).\n"
                "3. Hands-on (1 h): test 2 top-ranked models on 5 prompts from your own project.\n"
                "_(Template path - set OPENAI_API_KEY for a tailored one.)_")
    return (f"1. Refresh the background: skim the related-work section of “{item['title'][:60]}”.\n"
            "2. Read the abstract, the method figure and the main results table (30 min).\n"
            "3. Hands-on (1 h): reproduce one small idea from the paper in a notebook "
            "on a toy example.\n_(Template path - set OPENAI_API_KEY for a tailored one.)_")
