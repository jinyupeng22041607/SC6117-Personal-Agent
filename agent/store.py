"""Where things live on disk, and small JSON helpers.

data/profile.json   who the user is (interests, level, feeds, planning rules) - edit this
data/sample/        offline demo data, used when there is no network or no real source
data/state/         what the agent remembers between runs (feedback, seen stories, tasks)
output/             morning briefs written by the scheduled run
"""

import json
from datetime import datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
SAMPLE = DATA / "sample"
STATE = DATA / "state"
OUTPUT = ROOT / "output"
EVAL = ROOT / "eval"

for _p in (STATE, OUTPUT):
    _p.mkdir(parents=True, exist_ok=True)

try:  # load .env once, before any tool reads os.environ
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
except ImportError:
    pass


def load_json(path: Path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def save_json(path: Path, obj) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as file:
        temp = Path(file.name)
        try:
            json.dump(obj, file, indent=2, ensure_ascii=False, default=str)
            file.close()
            temp.replace(path)
        finally:
            file.close()
            temp.unlink(missing_ok=True)


def append_jsonl(path: Path, obj) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False, default=str) + "\n")


def read_jsonl(path: Path) -> list[dict]:
    try:
        with open(path, encoding="utf-8") as f:
            return [json.loads(line) for line in f if line.strip()]
    except FileNotFoundError:
        return []


def profile() -> dict:
    return load_json(DATA / "profile.json", {})


def tz() -> ZoneInfo:
    return ZoneInfo(profile().get("timezone", "Asia/Singapore"))


def now() -> datetime:
    """Local time as a naive datetime (everything in the app is in the user's timezone)."""
    return datetime.now(tz()).replace(tzinfo=None, second=0, microsecond=0)
