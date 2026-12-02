"""read_calendar: the user's events, read-only.

Source, in order:
  1. CALENDAR_ICS in .env - a local .ics file or an iCal URL (skipped when offline=True).
     In Google Calendar: Settings > your calendar > "Secret address in iCal format".
     Outlook has the same under Settings > Calendar > Shared calendars > Publish a calendar.
  2. data/sample/calendar.json - demo events, placed relative to today.

Known limitation (document it as a failure mode): recurring events (RRULE) are expanded
for WEEKLY rules (including INTERVAL, BYDAY, COUNT, UNTIL and EXDATE); monthly/yearly rules
are read as a single event.
"""

import os
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from agent import store

WEEKDAYS = {"MO": 0, "TU": 1, "WE": 2, "TH": 3, "FR": 4, "SA": 5, "SU": 6}


def _unfold(text: str) -> list[str]:
    lines: list[str] = []
    for raw in text.splitlines():
        if raw.startswith((" ", "\t")) and lines:
            lines[-1] += raw[1:]
        else:
            lines.append(raw)
    return lines


def _parse_dt(key: str, value: str, local: ZoneInfo) -> tuple[datetime, bool]:
    """Returns (naive local datetime, is_all_day)."""
    value = value.strip()
    params = dict(p.split("=", 1) for p in key.split(";")[1:] if "=" in p)
    if params.get("VALUE") == "DATE" or (len(value) == 8 and value.isdigit()):
        return datetime.strptime(value[:8], "%Y%m%d"), True
    if value.endswith("Z"):
        dt = datetime.strptime(value, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
    else:
        dt = datetime.strptime(value[:15], "%Y%m%dT%H%M%S")
        src = params.get("TZID")
        try:
            dt = dt.replace(tzinfo=ZoneInfo(src) if src else local)
        except Exception:  # unknown TZID: assume local
            dt = dt.replace(tzinfo=local)
    return dt.astimezone(local).replace(tzinfo=None), False


def parse_ics(text: str, start: datetime, end: datetime) -> list[dict]:
    local = store.tz()
    events, cur = [], None
    sub_depth = 0
    for line in _unfold(text):
        if line == "BEGIN:VEVENT":
            cur = {"exdates": []}
            sub_depth = 0
        elif line == "END:VEVENT" and cur is not None:
            if "start" in cur and not cur.get("cancelled"):
                cur.setdefault("end", cur["start"] + (timedelta(days=1) if cur.get("all_day")
                                                       else timedelta(hours=1)))
                events.extend(_expand(cur, start, end))
            cur = None
            sub_depth = 0
        elif cur is not None:
            if line.startswith("BEGIN:"):
                sub_depth += 1
                continue
            if line.startswith("END:"):
                sub_depth = max(0, sub_depth - 1)
                continue
            if sub_depth > 0 or ":" not in line:
                continue  # ignore nested VALARM etc. so alarm SUMMARY does not overwrite event title
            key, value = line.split(":", 1)
            name = key.split(";")[0].upper()
            if name == "SUMMARY":
                cur["title"] = value.replace("\\,", ",").replace("\\n", " ").replace("\\;", ";")
            elif name == "DTSTART":
                cur["start"], cur["all_day"] = _parse_dt(key, value, local)
            elif name == "DTEND":
                cur["end"], _ = _parse_dt(key, value, local)
            elif name == "RRULE":
                cur["rrule"] = dict(p.split("=", 1) for p in value.split(";") if "=" in p)
            elif name == "EXDATE":
                for tok in value.split(","):
                    if tok.strip():
                        cur["exdates"].append(_parse_dt(key, tok, local))
            elif name == "STATUS" and value.strip().upper() == "CANCELLED":
                cur["cancelled"] = True
            elif name == "LOCATION":
                cur["location"] = value.replace("\\,", ",")
    return sorted(events, key=lambda e: e["start"])


def _is_excluded(d: datetime, exdates: list[tuple[datetime, bool]]) -> bool:
    for ex_dt, ex_all_day in exdates:
        if ex_all_day and d.date() == ex_dt.date():
            return True
        if not ex_all_day and abs((d - ex_dt).total_seconds()) < 60:
            return True
    return False


def _expand(ev: dict, start: datetime, end: datetime) -> list[dict]:
    base = {"title": ev.get("title", "(no title)"), "all_day": ev.get("all_day", False),
            "location": ev.get("location", "")}
    dur = ev["end"] - ev["start"]
    exdates = ev.get("exdates", [])
    rule = ev.get("rrule")
    if not rule or rule.get("FREQ") != "WEEKLY":
        if ev["end"] > start and ev["start"] < end and not _is_excluded(ev["start"], exdates):
            return [{**base, "start": ev["start"], "end": ev["end"]}]
        return []
    until = end
    if "UNTIL" in rule:
        u_dt, u_all_day = _parse_dt("UNTIL", rule["UNTIL"], store.tz())
        until = min(end, u_dt + (timedelta(days=1) if u_all_day else timedelta(seconds=1)))
    days = [WEEKDAYS[d[-2:]] for d in rule.get("BYDAY", "").split(",") if d[-2:] in WEEKDAYS]
    days = days or [ev["start"].weekday()]
    interval = max(1, int(rule.get("INTERVAL", 1)))
    week0 = ev["start"].date() - timedelta(days=ev["start"].weekday())
    out, d = [], ev["start"]
    count, limit = 0, int(rule.get("COUNT", 10_000))
    while d < until and count < limit:
        weeks = (d.date() - week0).days // 7
        if weeks % interval == 0 and d.weekday() in days:
            count += 1
            if d + dur > start and not _is_excluded(d, exdates):
                out.append({**base, "start": d, "end": d + dur})
        d += timedelta(days=1)
    return out


def _sample_events(start: datetime, end: datetime) -> list[dict]:
    rows = store.load_json(store.SAMPLE / "calendar.json", [])
    today = store.now().date()
    out = []
    for r in rows:
        d = today + timedelta(days=r["day_offset"])
        s = datetime.combine(d, datetime.strptime(r["start"], "%H:%M").time())
        e = datetime.combine(d, datetime.strptime(r["end"], "%H:%M").time())
        if e > start and s < end:
            out.append({"title": r["title"], "start": s, "end": e, "all_day": False,
                        "location": r.get("location", "")})
    return sorted(out, key=lambda e: e["start"])


def read_calendar(days: int = 7, start: datetime | None = None, offline: bool = False) -> dict:
    """Events from start (default: today 00:00) for `days` days.
    Returns {"events": [...], "source": str, "error": str | None}."""
    start = start or datetime.combine(store.now().date(), datetime.min.time())
    end = start + timedelta(days=days)
    if offline:
        return {"events": _sample_events(start, end), "source": "sample", "error": None}
    src = os.environ.get("CALENDAR_ICS", "").strip()
    if src:
        try:
            if src.startswith(("http://", "https://", "webcal://")):
                url = src.replace("webcal://", "https://")
                with urllib.request.urlopen(url, timeout=10) as r:
                    text = r.read().decode("utf-8", "replace")
            else:
                text = Path(src).expanduser().read_text(encoding="utf-8")
            return {"events": parse_ics(text, start, end), "source": "ics", "error": None}
        except Exception as e:  # fall back to sample, but say so
            return {"events": _sample_events(start, end), "source": "sample",
                    "error": f"Could not read CALENDAR_ICS ({e}); showing sample events."}
    return {"events": _sample_events(start, end), "source": "sample", "error": None}


def to_ics(blocks: list[dict]) -> str:
    """Planned blocks as an .ics file the user can import. Nothing is written to their
    calendar by the agent itself: importing the file is the user's confirmation."""
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    tzid = store.profile().get("timezone", "Asia/Singapore")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//personal-agent//EN"]
    for i, b in enumerate(blocks):
        lines += ["BEGIN:VEVENT", f"UID:pa-{stamp}-{i}@personal-agent", f"DTSTAMP:{stamp}",
                  f"DTSTART;TZID={tzid}:{b['start']:%Y%m%dT%H%M%S}",
                  f"DTEND;TZID={tzid}:{b['end']:%Y%m%dT%H%M%S}",
                  f"SUMMARY:{b['title']}", "END:VEVENT"]
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"


def deadlines_soon(tasks: list[dict], within_days: int = 3) -> list[dict]:
    now = store.now()
    soon = [t for t in tasks if now <= t["deadline"] <= now + timedelta(days=within_days)]
    return sorted(soon, key=lambda t: t["deadline"])


def today_events(events: list[dict], day: date | None = None) -> list[dict]:
    day = day or store.now().date()
    return [e for e in events
            if e["start"].date() == day or (e["start"].date() < day < e["end"].date())]
