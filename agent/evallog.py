"""Evaluation logs written from the app (evidence for Evaluation.pdf).

eval/data/digest_ratings.csv  module B: blind daily rating, ours vs generic digest
eval/data/radar_ratings.csv   module C: is each pick relevant? new to you? does it exist?
"""

import csv
from datetime import datetime

from agent import store

DIR = store.EVAL / "data"
DIGEST = DIR / "digest_ratings.csv"
RADAR = DIR / "radar_ratings.csv"


def _append(path, row: dict) -> None:
    DIR.mkdir(parents=True, exist_ok=True)
    new = not path.exists()
    with open(path, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(row))
        if new:
            w.writeheader()
        w.writerow(row)


def log_digest_rating(date: str, arm: str, label: str, rating: int, useful: int,
                      shown: int, missed: str) -> None:
    _append(DIGEST, {"date": date, "arm": arm, "shown_as": label, "rating_1to5": rating,
                     "useful_items": useful, "items_shown": shown, "missed_stories": missed,
                     "logged_at": datetime.now().isoformat(timespec="seconds")})


def log_radar_rating(title: str, link: str, relevant: bool, new_to_me: bool,
                     verify_status: str) -> None:
    _append(RADAR, {"date": store.now().date().isoformat(), "title": title, "link": link,
                    "relevant": int(relevant), "new_to_me": int(new_to_me),
                    "verify_status": verify_status,
                    "logged_at": datetime.now().isoformat(timespec="seconds")})


def read(path) -> list[dict]:
    try:
        with open(path, encoding="utf-8") as f:
            return list(csv.DictReader(f))
    except FileNotFoundError:
        return []
