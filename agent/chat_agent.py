"""The "Ask" tab: a LangChain agent (create_agent, as in Session 2) over the same tools.

The agent can look things up and propose changes, but it cannot change anything:
propose_task only adds a proposal to PENDING; the app shows it with Confirm / Discard
buttons, and only the user's click writes it. (Core rule: nothing changes without a yes.)
"""

from datetime import datetime

from langchain.agents import create_agent
from langchain.tools import tool

from agent import llm, store, tasks
from agent.tools import calendar as cal_tool
from agent.tools import digest, feeds, planner, radar
from agent.tools.checker import check_plan
from agent.tools.verify import verify_resource

PENDING: list[dict] = []   # proposals waiting for the user's yes
OFFLINE = {"value": False}


@tool
def read_calendar(days: int = 7) -> str:
    """The user's calendar events for the next `days` days (read-only)."""
    ev = cal_tool.read_calendar(days, offline=OFFLINE["value"])["events"]
    return "\n".join(f"{e['start']:%a %d %b %H:%M}-{e['end']:%H:%M} {e['title']}" for e in ev) or "No events."


@tool
def list_tasks() -> str:
    """The user's tasks with deadlines and estimated hours."""
    return "\n".join(f"- {t['name']} ({t['kind']}, {t['hours']:g}h) due {t['deadline']:%a %d %b %H:%M}"
                     for t in tasks.load()) or "No tasks."


@tool
def plan_my_week() -> str:
    """Make this week's plan (exercise + study/work blocks) with the deterministic planner,
    and check it against the user's constraints. Use this for any scheduling question
    instead of doing date arithmetic yourself."""
    cfg = store.profile()["planning"]
    ev = cal_tool.read_calendar(cfg.get("horizon_days", 7), offline=OFFLINE["value"])["events"]
    todo = tasks.load()
    p = planner.plan_week(todo, ev, cfg)
    c = check_plan(p["blocks"], ev, todo, cfg)
    lines = [f"{b['start']:%a %d %H:%M}-{b['end']:%H:%M} {b['title']}" for b in p["blocks"]]
    lines += [f"WARNING: {w}" for w in p["warnings"]]
    lines.append(f"Constraint check: {c['hard']} hard, {c['soft']} soft violations {c['counts']}")
    return "\n".join(lines)


@tool
def news_digest(top_n: int = 5) -> str:
    """Today's deduplicated, personalised news digest with the reason for each pick."""
    items = feeds.fetch_feeds(offline=OFFLINE["value"])["items"]
    d = digest.build_digest(items, top_n=top_n, remember=False, offline=OFFLINE["value"])
    return "\n".join(f"[{c['status']}] {c['title']} ({', '.join(c['sources'])}) - {'; '.join(c['why'])} - {c['link']}"
                     for c in d["top"])


@tool
def ai_learning_picks(n: int = 3) -> str:
    """Recommended papers, models, tools and SOTA leaderboards to learn next, each checked to exist."""
    r = radar.recommend(n=n, offline=OFFLINE["value"])
    return "\n".join(f"[{p.get('kind', 'paper')}] {p['title']} - {p['link']} - verify: {p['verify']['status']} - {'; '.join(p['why'])}"
                     for p in r["picks"]) or "Nothing found."


@tool
def verify_link(ref: str) -> str:
    """Check that an arXiv id / Hugging Face model or space / URL really exists. Use before
    recommending anything that did not come from ai_learning_picks."""
    v = verify_resource(ref, offline=OFFLINE["value"])
    return f"{v['status']}: {v['detail']}"


@tool
def propose_task(name: str, deadline: str, hours: float, kind: str = "study") -> str:
    """Propose adding a task. deadline format 'YYYY-MM-DD HH:MM'; kind 'study' or 'work'.
    This does NOT add it: the user must confirm in the app."""
    kind = kind.strip().lower()
    if kind not in ("study", "work"):
        return "Invalid kind; use 'study' or 'work'."
    if hours <= 0:
        return "Hours must be positive."
    try:
        datetime.strptime(deadline, tasks.FMT)
    except ValueError:
        return "Invalid deadline format; use YYYY-MM-DD HH:MM."
    PENDING.append({"name": name.strip(), "deadline": deadline, "hours": float(hours), "kind": kind})
    return "Proposed. Tell the user to press Confirm in the app to add it."


TOOLS = [read_calendar, list_tasks, plan_my_week, news_digest, ai_learning_picks,
         verify_link, propose_task]


def build_agent():
    now = store.now()
    prompt = (f"You are {store.profile().get('name', 'the user')}'s personal assistant. "
              f"Now is {now:%A %Y-%m-%d %H:%M} ({store.profile().get('timezone')}).\n"
              "Rules: use the tools for every fact about the calendar, tasks, news or AI resources. "
              "Never compute schedules or dates yourself - call plan_my_week. Never invent "
              "papers, models, tools, links or numbers; verify links with verify_link. You cannot change "
              "anything: to add a task, call propose_task and tell the user to confirm. "
              "Answer in short Markdown.")
    return create_agent(llm.chat_model(), tools=TOOLS, system_prompt=prompt)


def ask(agent, history: list[dict]) -> tuple[str, list[str]]:
    """history: [{"role": "user"|"assistant", "content": str}]. Returns (answer, tools used)."""
    out = agent.invoke({"messages": history})
    msgs = out["messages"]
    used = [tc["name"] for m in msgs for tc in (getattr(m, "tool_calls", None) or [])]
    return msgs[-1].content, used
