"""verify_resource: check that a paper / model / tool / leaderboard really exists before recommending it.

Status is one of:
  "verified"   - the source answered and the thing exists
  "not_found"  - the source answered and it does NOT exist -> never shown to the user
  "unchecked"  - we could not reach the source (offline, timeout); shown with a grey badge

Results are cached in data/state/verify_cache.json. The same tool is used in
eval/check_links.py to count how many of plain ChatGPT's suggestions are made up.
"""

import json
import re
import urllib.error
import urllib.parse
import urllib.request

from agent import store

CACHE = store.STATE / "verify_cache.json"
UA = "personal-agent-demo/0.1 (SC6117 course project)"
ARXIV_ID = re.compile(r"(\d{4}\.\d{4,5})(v\d+)?")
HF_REPO = re.compile(r"^[\w.\-]+/[\w.\-]+$")


def _get(url: str, timeout: int = 8) -> tuple[int, str]:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, ""


def classify(ref: str) -> tuple[str, str]:
    """Work out what kind of reference this is:
    ('arxiv', id) / ('hf_model', repo) / ('hf_space', repo) / ('hf_dataset', repo) / ('url', url)."""
    ref = ref.strip()
    if m := ARXIV_ID.search(ref):
        if "arxiv" in ref or "/papers/" in ref or ref == m.group(0) or ref.startswith(m.group(1)):
            return "arxiv", m.group(1)
    if ref.startswith("https://huggingface.co/") and "/papers/" not in ref:
        path = ref.removeprefix("https://huggingface.co/").strip("/")
        parts = path.split("/")
        if parts[0] == "spaces" and len(parts) >= 3:
            return "hf_space", f"{parts[1]}/{parts[2]}"
        if parts[0] == "datasets" and len(parts) >= 3:
            return "hf_dataset", f"{parts[1]}/{parts[2]}"
        if len(parts) >= 2:
            return "hf_model", f"{parts[0]}/{parts[1]}"
        return "url", ref
    if ref.startswith(("http://", "https://")):
        return "url", ref
    if HF_REPO.match(ref):
        return "hf_model", ref
    return "unknown", ref


def verify_resource(ref: str, offline: bool = False) -> dict:
    kind, key = classify(ref)
    cache = store.load_json(CACHE, {})
    if (hit := cache.get(f"{kind}:{key}")) and hit["status"] != "unchecked":
        return hit
    if offline or kind == "unknown":
        return {"ref": ref, "kind": kind, "status": "unchecked",
                "detail": "offline" if offline else "not a link, arXiv id or HF repo"}
    try:
        if kind == "arxiv":
            code, body = _get(f"https://export.arxiv.org/api/query?id_list={key}")
            exists = code == 200 and "<entry>" in body and "<title>Error</title>" not in body
            m = re.search(r"<entry>.*?<title>(.*?)</title>", body, re.S)
            detail = re.sub(r"\s+", " ", m.group(1)).strip() if (m and exists) else ""
        elif kind in ("hf_model", "hf_space", "hf_dataset"):
            endpoint = {"hf_model": "models", "hf_space": "spaces", "hf_dataset": "datasets"}[kind]
            code, body = _get(f"https://huggingface.co/api/{endpoint}/{urllib.parse.quote(key, safe='/')}")
            exists = code == 200
            detail = json.loads(body).get("id", key) if exists else ""
        else:
            code, _ = _get(key)
            exists = 200 <= code < 400
            detail = f"HTTP {code}"
        if code >= 500 or code == 429:
            raise RuntimeError(f"server said {code}")
        res = {"ref": ref, "kind": kind, "status": "verified" if exists else "not_found",
               "detail": detail or f"HTTP {code}"}
    except Exception as e:
        res = {"ref": ref, "kind": kind, "status": "unchecked", "detail": str(e)[:120]}
    if res["status"] != "unchecked":
        cache[f"{kind}:{key}"] = res
        store.save_json(CACHE, cache)
    return res
