"""Personal Agent - morning brief with modules B (news digest), C (AI learning radar)
and D (time planner).   Run:  uv run streamlit run app.py
"""

import hashlib
import importlib.util
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

import pandas as pd
import streamlit as st

from agent import evallog, llm, memory, store, tasks
from agent.brief import build_brief, to_markdown
from agent.tools import calendar, digest, planner, radar
from agent.tools.checker import check_plan

KIND_BADGE = {
    "paper": "📄 paper",
    "model": "🧩 model",
    "tool": "🛠️ tool",
    "leaderboard": "🏆 SOTA leaderboard",
}

st.set_page_config(page_title="Personal Agent", page_icon="☀️", layout="wide")
profile = store.profile()
cfg = profile["planning"]


@st.cache_resource
def _brief_workers() -> ThreadPoolExecutor:
    return ThreadPoolExecutor(max_workers=2, thread_name_prefix="live-brief")


def _set_plan(plan: dict) -> None:
    st.session_state.plan = plan
    st.session_state.plan_revision = st.session_state.get("plan_revision", 0) + 1


def _set_brief(brief: dict, offline: bool) -> None:
    current_plan = st.session_state.get("plan")
    if current_plan is None:
        _set_plan(brief["plan"])
    else:
        _set_plan(planner.replan(tasks.load(), brief["calendar"]["events"], current_plan, [], [], cfg))
    st.session_state.brief = brief
    st.session_state.brief_is_offline = offline


@st.fragment(run_every=0.5)
def _live_brief_status() -> None:
    future = st.session_state.live_brief_future
    if not future.done():
        st.info("Fetching live sources. You can keep using the current brief.")
        return

    st.session_state.pop("live_brief_future")
    try:
        brief = future.result()
    except Exception:
        st.session_state.live_brief_failed = True
    else:
        _set_brief(brief, offline=False)
    st.rerun()


# ------------------------------------------------------------------ sidebar
with st.sidebar:
    st.title("☀️ Personal Agent")
    st.caption("Morning brief · News digest · AI learning radar · Week planner")
    offline = st.toggle("Offline demo data", value=True, key="offline",
                        help="Use the sample data in data/sample instead of live feeds.")
    refresh = st.button("🔄 Refresh brief", type="primary", use_container_width=True)
    st.divider()
    st.markdown(f"**User:** {profile.get('name')} · {profile.get('level')}")
    st.markdown(f"**LLM:** {'✅ ' + llm.MODEL if (llm.available() and not offline) else '⚪ off'}")
    st.caption("The LLM only writes short texts and runs the Ask tab. Ranking, "
               "scheduling and checking are done in code.")
    with st.expander("Reset demo state"):
        if st.button("Reset tasks to sample"):
            if pending := st.session_state.get("live_brief_future"):
                pending.cancel()
            tasks.reset()
            if importlib.util.find_spec("langchain") is not None:
                from agent import chat_agent
                chat_agent.PENDING.clear()
            st.session_state.clear()
            st.rerun()

if "brief" not in st.session_state or (
        offline and (refresh or not st.session_state.brief_is_offline)):
    _set_brief(build_brief(offline=True), offline=True)

if offline:
    if pending := st.session_state.pop("live_brief_future", None):
        pending.cancel()
    st.session_state.pop("live_brief_requested", None)
    st.session_state.pop("live_brief_failed", None)
elif refresh or not st.session_state.get("live_brief_requested"):
    if "live_brief_future" not in st.session_state:
        st.session_state.live_brief_future = _brief_workers().submit(build_brief, offline=False)
        st.session_state.live_brief_requested = True
        st.session_state.live_brief_failed = False

if "live_brief_future" in st.session_state:
    with st.sidebar:
        _live_brief_status()
elif st.session_state.get("live_brief_failed"):
    st.sidebar.warning("Live refresh failed. The current brief is still available. Try Refresh brief.")

B = st.session_state.brief
H = B["headline"]

if "opened_stories" not in st.session_state:
    st.session_state.opened_stories = set()

for msg in B["news"]["errors"][:3] + B["radar"]["errors"][:2] + (
        [B["calendar"]["error"]] if B["calendar"]["error"] else []):
    st.toast(msg, icon="⚠️")


def _rerank_news() -> None:
    ranked = digest.rank(B["digest"]["all"], profile)
    B["digest"]["all"] = ranked
    B["digest"]["top"] = ranked[:5]
    H["top_news"] = ranked[:3]


tab_brief, tab_news, tab_learn, tab_plan, tab_ask, tab_eval = st.tabs(
    ["☀️ Brief", "📰 News (B)", "🧠 Learn (C)", "📅 Week plan (D)", "💬 Ask", "📊 Evaluation"])


def fmt_block(b):
    return f"{b['start']:%H:%M}–{b['end']:%H:%M} {b['title']}"


# ------------------------------------------------------------------ brief
with tab_brief:
    cur_plan = st.session_state.plan
    cur_tasks = tasks.load()
    cur_events = B["calendar"]["events"]
    cur_check = check_plan(cur_plan["blocks"], cur_events + cur_plan.get("unavailable", []), cur_tasks, cfg,
                           cur_plan.get("done_hours"), cur_plan.get("exercise_done", 0),
                           cur_plan.get("done_deep_by_day"))
    cur_due_soon = calendar.deadlines_soon(cur_tasks, 3)
    today_blocks = [b for b in cur_plan["blocks"] if b["start"].date() == store.now().date()]

    st.header(H["greeting"])
    c1, c2, c3 = st.columns(3)
    with c1:
        st.subheader("📌 Today")
        for e in H["events_today"]:
            st.markdown(f"- {e['start']:%H:%M}–{e['end']:%H:%M} {e['title']}")
        if not H["events_today"]:
            st.markdown("- No events")
        if cur_due_soon:
            st.markdown("**Due in 3 days**")
            for t in cur_due_soon:
                left = t["deadline"] - store.now()
                st.markdown(f"- {t['name']} · {t['deadline']:%a %H:%M} "
                            f"(in {left.days}d {left.seconds // 3600}h)")
    with c2:
        st.subheader("🗓️ Plan for today")
        for b in today_blocks:
            st.markdown(f"- {fmt_block(b)}")
        if not today_blocks:
            st.markdown("- Nothing left today")
        if cur_check["hard"]:
            st.error(f"{cur_check['hard']} constraint problems - see Week plan")
        for w in cur_plan["warnings"][:2]:
            st.warning(w, icon="⚠️")
    with c3:
        st.subheader("🧠 Learn next")
        p = H["learn_next"]
        if p:
            badge = "✅ verified" if p["verify"]["status"] == "verified" else "⚪ not checked (offline)"
            kbadge = KIND_BADGE.get(p.get("kind", "paper"), p.get("kind", "paper"))
            st.markdown(f"**[{p['title']}]({p['link']})**  \n{kbadge} · {badge}")
            st.caption("; ".join(p["why"]))
    st.subheader("📰 What changed since yesterday")
    for s in H["top_news"]:
        tag = "🆕 new" if s["status"] == "new" else "↻ follow-up"
        st.markdown(f"**[{s['title']}]({s['link']})** · {tag} · {', '.join(s['sources'])}")
        st.caption(s.get("llm_why") or "; ".join(s["why"]))

    # Keep B["plan"] / H synced for markdown export
    B["plan"] = cur_plan
    H["plan_today"] = today_blocks
    H["due_soon"] = cur_due_soon
    H["plan_problems"] = cur_check["hard"]
    st.download_button("⬇️ Download brief (.md)", to_markdown(B),
                       file_name=f"brief_{store.now():%Y-%m-%d}.md")
    st.caption(f"Sources — news: {B['news']['source']} · AI: {B['radar']['source']} · "
               f"calendar: {B['calendar']['source']}")

# ------------------------------------------------------------------ news (B)
with tab_news:
    d = B["digest"]
    st.subheader("Your digest")
    st.caption(f"News source: {B['news']['source']}")
    st.caption(f"{d['stats']['items']} stories read · {d['stats']['duplicates_removed']} "
               f"duplicates merged · {d['stats']['new']} new since last run")
    if B["news"].get("skipped_reddit"):
        st.caption(f"ℹ️ Reddit ({', '.join(B['news']['skipped_reddit'])}) paused until "
                   "REDDIT_CLIENT_ID / REDDIT_CLIENT_SECRET are configured in .env.")
    for i, c in enumerate(d["all"][:10]):
        with st.container(border=True):
            a, b0, b1, b2, b3 = st.columns([7, 1, 1, 1, 1])
            tag = "🆕" if c["status"] == "new" else "↻"
            a.markdown(f"{tag} **[{c['title']}]({c['link']})**  \n"
                       f"<small>{', '.join(c['sources'])} · score {c['score']} · "
                       f"{'; '.join(c['why'])}</small>", unsafe_allow_html=True)
            if b0.button("📖", key=f"open{c['id']}_{i}", help="Open summary / transcript & record open"):
                st.session_state.opened_stories.add(c["id"])
                memory.record("open", c)
                _rerank_news()
                st.rerun()
            if b1.button("👍", key=f"like{c['id']}_{i}", help="More like this"):
                memory.record("like", c)
                _rerank_news()
                st.toast("Noted - more like this")
                st.rerun()
            if b2.button("⏭️", key=f"skip{c['id']}_{i}", help="Skip this story"):
                memory.record("skip", c)
                _rerank_news()
                st.toast("Skipped - downweighting similar stories")
                st.rerun()
            if b3.button("👎", key=f"dislike{c['id']}_{i}", help="Less like this"):
                memory.record("dislike", c)
                _rerank_news()
                st.toast("Noted - fewer like this")
                st.rerun()
            if c["id"] in st.session_state.opened_stories:
                st.info(f"{c['summary'] or 'No summary in feed.'}  \n🔗 [Open source link]({c['link']})")
    st.caption("📖 Open / 👍 Like / ⏭️ Skip / 👎 Dislike immediately update word weights and re-rank "
               "(see agent/memory.py).")

    st.divider()
    st.subheader("📝 Daily blind rating (evaluation for module B)")
    st.caption("Two digests of the same stories. One is ours, one is a generic 'newest 5' "
               "digest. Which is which stays hidden until you save. Do this every day "
               "for at least 5 days.")
    today_s = store.now().date().isoformat()
    ours = d["top"][:5]
    base = digest.baseline_digest(B["news"]["items"], 5)
    flip = int(hashlib.md5(today_s.encode()).hexdigest(), 16) % 2 == 1
    arms = [("ours", ours), ("baseline", base)]
    if flip:
        arms.reverse()
    with st.form("blind"):
        cols = st.columns(2)
        answers = []
        for (arm, items), col, label in zip(arms, cols, ["Digest X", "Digest Y"]):
            with col:
                st.markdown(f"**{label}**")
                useful = 0
                for j, it in enumerate(items):
                    if st.checkbox(it["title"], key=f"{label}{j}"):
                        useful += 1
                r = st.slider(f"Overall, {label} (1-5)", 1, 5, 3, key=f"r{label}")
                answers.append((arm, label, r, useful, len(items)))
        missed = st.text_input("Important stories that neither digest showed (optional)")
        if st.form_submit_button("Save today's rating"):
            for arm, label, r, useful, n in answers:
                evallog.log_digest_rating(today_s, arm, label, r, useful, n, missed)
            st.success(f"Saved. (Digest X was {'ours' if arms[0][0] == 'ours' else 'the baseline'}.)")

# ------------------------------------------------------------------ learn (C)
with tab_learn:
    R = B["radar"]
    st.subheader("What to learn next")
    st.caption(f"{R['considered']} papers, models, tools & leaderboards considered · "
               f"{len(R['dropped'])} dropped because they do not exist · source: {R['source']}")
    for i, p in enumerate(R["picks"]):
        with st.container(border=True):
            v = p["verify"]
            badge = {"verified": "✅ verified", "unchecked": "⚪ not checked (offline)"}.get(
                v["status"], v["status"])
            kbadge = KIND_BADGE.get(p.get("kind", "paper"), p.get("kind", "paper"))
            st.markdown(f"**[{p['title']}]({p['link']})** · {kbadge} · {p['source']} · {badge}")
            st.caption("; ".join(p["why"]) or "general pick")
            st.write(p["summary"][:300] + ("…" if len(p["summary"]) > 300 else ""))
            pid = hashlib.sha1((p.get("link") or p["title"]).encode()).hexdigest()[:10]
            key = f"path_{pid}"
            if st.button("🧭 Learning path", key=f"bp_{pid}_{i}"):
                with st.spinner("Writing a 3-step path…"):
                    st.session_state[key] = radar.learning_path(p, profile)
            if key in st.session_state:
                st.markdown(st.session_state[key])
            c1, c2, c3 = st.columns([1, 1, 2])
            rel = c1.checkbox("Relevant", key=f"rel_{pid}_{i}")
            new = c2.checkbox("New to me", key=f"new_{pid}_{i}")
            if c3.button("Save rating", key=f"sr_{pid}_{i}"):
                evallog.log_radar_rating(p["title"], p["link"], rel, new, v["status"])
                memory.record("like" if rel else "dislike", p, module="radar")
                st.toast("Saved")

# ------------------------------------------------------------------ plan (D)
with tab_plan:
    st.subheader("Tasks")
    rows = pd.DataFrame([{**t, "deadline": t["deadline"].strftime(tasks.FMT)}
                         for t in tasks.load()], columns=["id", "name", "kind", "hours", "deadline"])
    edited = st.data_editor(
        rows, num_rows="dynamic", use_container_width=True, key="task_editor",
        disabled=["id"],
        column_config={
            "id": None,
            "name": st.column_config.TextColumn("Task", required=True),
            "kind": st.column_config.SelectboxColumn("Kind", options=["study", "work"], required=True),
            "hours": st.column_config.NumberColumn("Hours", min_value=0.5, step=0.5, required=True),
            "deadline": st.column_config.TextColumn("Deadline (YYYY-MM-DD HH:MM)", required=True),
        })
    if st.button("💾 Save tasks and re-plan"):
        try:
            clean = [{**r, "hours": float(r["hours"]),
                      "deadline": datetime.strptime(str(r["deadline"]).strip(), tasks.FMT)}
                     for r in edited.to_dict("records")
                     if isinstance(r.get("name"), str) and r["name"].strip()
                     and pd.notna(r.get("hours")) and float(r["hours"]) > 0]
            tasks.save(clean)
            _set_plan(planner.replan(tasks.load(), B["calendar"]["events"], st.session_state.plan, [], [], cfg))
            st.success("Saved and re-planned.")
            st.rerun()
        except (ValueError, TypeError) as e:
            st.error(f"Check the deadline format: {e}")

    plan = st.session_state.plan
    todo = tasks.load()
    events = B["calendar"]["events"]
    chk = check_plan(plan["blocks"], events + plan.get("unavailable", []), todo, cfg,
                     plan.get("done_hours"), plan.get("exercise_done", 0),
                     plan.get("done_deep_by_day"))
    st.subheader("This week")
    st.caption(f"😴 Sleep protected: {cfg['day_end']}–{cfg['day_start']} · "
               f"Awake window: {cfg['day_start']}–{cfg['day_end']} · "
               f"Deep-work cap: ≤{cfg['max_deep_hours_per_day']}h/day")
    m1, m2, m3 = st.columns(3)
    m1.metric("Blocks planned", len(plan["blocks"]))
    m2.metric("Hard constraint problems", chk["hard"])
    m3.metric("Soft problems", chk["soft"])
    for w in plan["warnings"]:
        st.warning(w, icon="⚠️")
    with st.expander(f"Constraint check details ({len(chk['violations'])})"):
        for x in chk["violations"]:
            st.markdown(f"- `{x['severity']}` **{x['type']}** {x['day']} — {x['detail']}")
        st.caption(f"Rules: {cfg['day_start']}–{cfg['day_end']} awake · ≤{cfg['max_deep_hours_per_day']}h "
                   f"deep work/day · blocks ≤{cfg['max_block_hours']}h · "
                   f"{cfg['buffer_hours_before_deadline']}h buffer · "
                   f"{cfg['exercise_sessions_per_week']}× exercise in {'-'.join(cfg['exercise_window'])}")

    by_day = defaultdict(list)
    for e in events:
        if not e.get("all_day"):
            by_day[e["start"].date()].append(("event", e))
    for b in plan["blocks"]:
        by_day[b["start"].date()].append(("block", b))
    start_day = store.now().date()
    cols = st.columns(7)
    for i in range(7):
        day = start_day + timedelta(days=i)
        with cols[i]:
            st.markdown(f"**{day:%a %d}**")
            for kind, x in sorted(by_day.get(day, []), key=lambda k: k[1]["start"]):
                if kind == "event":
                    st.caption(f"{x['start']:%H:%M} {x['title']}")
                else:
                    st.markdown(f"<div style='font-size:0.85em;padding:2px 4px;margin:2px 0;"
                                f"border-left:3px solid {'#2e9e5b' if x['kind'] == 'exercise' else '#3b6fd8'}'>"
                                f"{x['start']:%H:%M}–{x['end']:%H:%M}<br>{x['title']}</div>",
                                unsafe_allow_html=True)

    st.subheader("Things slipped? Re-plan")
    labels = {f"{b['id']} · {b['start']:%a %H:%M} {b['title']}": b["id"] for b in plan["blocks"]}
    revision = st.session_state.plan_revision
    done = st.multiselect("Done", list(labels), key=f"done_{revision}")
    slipped_opts = [k for k in labels if k not in done]
    slipped = st.multiselect("Did not happen / that time is no longer free", slipped_opts,
                             key=f"slipped_{revision}")
    if st.button("🔁 Re-plan"):
        _set_plan(planner.replan(
            todo, events, plan, [labels[x] for x in done], [labels[x] for x in slipped], cfg))
        st.rerun()

    st.subheader("Add to my calendar")
    st.caption("The agent never writes to your calendar. Confirm, then import the file.")
    ok = st.checkbox("Yes, I want these blocks in my calendar")
    st.download_button("⬇️ Download plan as .ics", calendar.to_ics(plan["blocks"]),
                       file_name="week_plan.ics", mime="text/calendar", disabled=not ok)

# ------------------------------------------------------------------ ask
with tab_ask:
    if importlib.util.find_spec("langchain") is None or not llm.available():
        st.info("The chat needs OPENAI_API_KEY in .env (and `uv sync`). "
                "Everything else works without it.")
    else:
        from agent import chat_agent
        chat_agent.OFFLINE["value"] = offline
        if "agent" not in st.session_state:
            st.session_state.agent = chat_agent.build_agent()
            st.session_state.chat = []
        for m in st.session_state.chat:
            st.chat_message(m["role"]).markdown(m["content"])
        if q := st.chat_input("e.g. When can I fit 3 more hours for the quiz this week?"):
            st.session_state.chat.append({"role": "user", "content": q})
            st.chat_message("user").markdown(q)
            with st.chat_message("assistant"), st.spinner("Thinking…"):
                try:
                    ans, used = chat_agent.ask(st.session_state.agent, st.session_state.chat)
                except Exception as e:
                    ans, used = f"Sorry - the model call failed ({e}).", []
                st.markdown(ans)
                if used:
                    st.caption("Tools used: " + ", ".join(used))
            st.session_state.chat.append({"role": "assistant", "content": ans})
        for i, p in enumerate(list(chat_agent.PENDING)):
            with st.container(border=True):
                st.markdown(f"**Proposed task:** {p['name']} · {p['kind']} · {p['hours']:g}h · "
                            f"due {p['deadline']}")
                a, b = st.columns(2)
                if a.button("✅ Confirm", key=f"pc{i}"):
                    tasks.save(tasks.load() + [{**p, "deadline": datetime.strptime(p["deadline"], tasks.FMT)}])
                    chat_agent.PENDING.remove(p)
                    _set_plan(planner.replan(
                        tasks.load(), B["calendar"]["events"], st.session_state.plan, [], [], cfg))
                    st.rerun()
                if b.button("✖ Discard", key=f"pd{i}"):
                    chat_agent.PENDING.remove(p)
                    st.rerun()

# ------------------------------------------------------------------ evaluation
with tab_eval:
    st.subheader("Module B — blind daily ratings")
    rows = evallog.read(evallog.DIGEST)
    if rows:
        agg = defaultdict(list)
        for r in rows:
            agg[r["arm"]].append(int(r["rating_1to5"]))
        days = len({r["date"] for r in rows})
        st.write({arm: f"mean {sum(v) / len(v):.2f} over {len(v)} ratings" for arm, v in agg.items()})
        st.caption(f"{days} day(s) rated - the brief asks for at least 5.")
        st.dataframe(rows, use_container_width=True)
    else:
        st.caption("No ratings yet - use the form at the bottom of the News tab.")
    st.subheader("Module C — relevance / novelty")
    rows = evallog.read(evallog.RADAR)
    if rows:
        n = len(rows)
        rel = sum(int(r["relevant"]) for r in rows)
        both = sum(int(r["relevant"]) and int(r["new_to_me"]) for r in rows)
        st.write(f"{rel}/{n} relevant · {both}/{n} relevant **and** new")
        st.dataframe(rows, use_container_width=True)
    else:
        st.caption("No ratings yet - use 'Save rating' in the Learn tab.")
    st.subheader("Module D — constraint check")
    st.code("uv run python eval/eval_planner.py            # 30 scenarios, our planner\n"
            "uv run python eval/eval_planner.py --export   # prompts for the ChatGPT baseline\n"
            "uv run python eval/eval_planner.py --baseline eval/baseline_plans", language="bash")
