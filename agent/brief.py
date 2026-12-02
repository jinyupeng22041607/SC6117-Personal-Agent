"""The morning brief: one call that runs modules B, C and D and puts the result together.

Short first: build_brief()["headline"] is what fits on one screen; the rest is detail.
Used by the Streamlit app and by scripts/run_brief.py (the scheduled run).
"""

from agent import llm, store, tasks
from agent.tools import calendar, digest, feeds, planner, radar
from agent.tools.checker import check_plan


def why_it_matters(story: dict, profile: dict) -> str | None:
    return llm.complete(
        f"In one sentence under 20 words, say why this story matters to someone whose goal "
        f"is: {profile.get('learning_goal')}. Use only the text given; no new facts.\n"
        f"Title: {story['title']}\nSummary: {story['summary']}")


def build_brief(offline: bool = False, remember: bool = True, use_llm: bool = True) -> dict:
    profile = store.profile()
    cfg = profile["planning"]
    now = store.now()

    cal = calendar.read_calendar(cfg.get("horizon_days", 7), offline=offline)
    todo = tasks.load()
    plan = planner.plan_week(todo, cal["events"], cfg)
    check = check_plan(plan["blocks"], cal["events"], todo, cfg)

    news = feeds.fetch_feeds(offline=offline)
    using_sample_news = news["source"] == "sample"
    dig = digest.build_digest(news["items"], top_n=5,
                              remember=remember, offline=offline or using_sample_news)
    if use_llm and not offline and llm.available():
        for s in dig["top"][:3]:
            s["llm_why"] = why_it_matters(s, profile)

    rad = radar.recommend(n=3, offline=offline)

    today_blocks = [b for b in plan["blocks"] if b["start"].date() == now.date()]
    headline = {
        "greeting": f"Good morning, {profile.get('name', 'there')} — {now:%A %d %B}",
        "events_today": calendar.today_events(cal["events"]),
        "due_soon": calendar.deadlines_soon(todo, 3),
        "top_news": dig["top"][:3],
        "learn_next": rad["picks"][0] if rad["picks"] else None,
        "plan_today": today_blocks,
        "plan_problems": check["hard"],
    }
    return {"headline": headline, "calendar": cal, "tasks": todo, "plan": plan,
            "check": check, "news": news, "digest": dig, "radar": rad,
            "generated_at": now}


def to_markdown(b: dict) -> str:
    h = b["headline"]
    L = [f"# ☀️ {h['greeting']}", ""]
    L.append("## Today")
    for e in h["events_today"] or []:
        L.append(f"- {e['start']:%H:%M}–{e['end']:%H:%M} {e['title']}")
    if not h["events_today"]:
        L.append("- No events")
    if h["due_soon"]:
        L.append("\n**Due in the next 3 days**")
        for t in h["due_soon"]:
            L.append(f"- {t['deadline']:%a %H:%M} — {t['name']}")
    L.append("\n## Plan for today")
    for x in h["plan_today"] or []:
        L.append(f"- {x['start']:%H:%M}–{x['end']:%H:%M} {x['title']}")
    if not h["plan_today"]:
        L.append("- Nothing planned (rest of day is free or past)")
    for w in b["plan"]["warnings"]:
        L.append(f"- ⚠️ {w}")
    L.append("\n## What changed since yesterday")
    for s in h["top_news"]:
        tag = "🆕" if s["status"] == "new" else "↻"
        L.append(f"- {tag} [{s['title']}]({s['link']}) — {', '.join(s['sources'])}")
        L.append(f"  - _{s.get('llm_why') or '; '.join(s['why'])}_")
    st = b["digest"]["stats"]
    L.append(f"\n_{st['items']} stories read, {st['duplicates_removed']} duplicates merged._")
    if h["learn_next"]:
        p = h["learn_next"]
        badge = {"verified": "✅ verified", "unchecked": "⚪ not checked (offline)"}.get(
            p["verify"]["status"], p["verify"]["status"])
        kind = p.get("kind", "paper")
        L += ["\n## Learn next", f"- [{kind}] [{p['title']}]({p['link']}) ({badge})",
              f"  - {'; '.join(p['why'])}"]
    src = f"news: {b['news']['source']}, AI: {b['radar']['source']}, calendar: {b['calendar']['source']}"
    L.append(f"\n---\n_Generated {b['generated_at']:%Y-%m-%d %H:%M} · sources — {src}_")
    return "\n".join(L)
