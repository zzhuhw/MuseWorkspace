#!/usr/bin/env python3
"""Inspiration library: browse / search / add viral-structure seeds.

Data lives in ../data/inspiration.json (list of entries). Each entry:
    id:             str, unique (auto-generated on add when omitted)
    title:          str
    platform:       str (douyin / tiktok / youtube / bilibili / ...)
    category:       str
    hook_structure: list of exactly 5 generic, original structure lines
                    (hook / pain / turn / proof / CTA), may contain
                    {topic}-style placeholders -- never copied scripts
    tags:           list[str]
    template:       str, a template id from pipeline/templates.py

API:
    load_inspiration(path=None) -> list[dict]
    browse(category=None, platform=None, tag=None, limit=None, offset=0)
    search(query, category=None, platform=None, limit=None)  # ranked
    get(entry_id) -> dict | None
    add(entry, path=None, persist=True) -> dict   (validated, atomic write)
    categories() / platforms() / tags() -> list[str]

CLI:
    python3 inspiration.py list [--category X] [--platform Y]
    python3 inspiration.py search <words...>
    python3 inspiration.py add '<json entry>'
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PATH = ROOT / "data" / "inspiration.json"

REQUIRED = ("title", "platform", "category", "hook_structure", "tags",
            "template")


def _resolve(path=None) -> Path:
    return Path(path) if path else DEFAULT_PATH


def load_inspiration(path=None) -> list:
    """Load all entries; missing file -> [] (library not seeded yet)."""
    p = _resolve(path)
    if not p.exists():
        return []
    data = json.loads(p.read_text(encoding="utf-8"))
    if isinstance(data, dict):  # tolerate {"entries": [...]} wrappers
        data = data.get("entries", [])
    return list(data)


def _save(entries, path=None) -> Path:
    p = _resolve(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(p.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(entries, fh, ensure_ascii=False, indent=1)
            fh.write("\n")
        os.replace(tmp, p)  # atomic on same filesystem
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
    return p


def validate_entry(entry: dict) -> dict:
    """Normalize + validate one entry; raises ValueError with the reason."""
    if not isinstance(entry, dict):
        raise ValueError("entry must be a dict")
    e = dict(entry)
    for key in REQUIRED:
        if key not in e or e[key] is None or e[key] == "":
            raise ValueError(f"missing required field: {key}")
    for key in ("title", "platform", "category", "template"):
        e[key] = str(e[key]).strip()
    e["platform"] = e["platform"].lower()
    hook = e["hook_structure"]
    if not isinstance(hook, (list, tuple)) or len(hook) != 5:
        raise ValueError("hook_structure must be a list of exactly 5 lines")
    e["hook_structure"] = [str(x).strip() for x in hook]
    if any(not x for x in e["hook_structure"]):
        raise ValueError("hook_structure lines must be non-empty")
    tags = e["tags"]
    if isinstance(tags, str):
        tags = re.split(r"[,，\s]+", tags)
    e["tags"] = [str(t).strip() for t in tags if str(t).strip()]
    # Template suggestion must exist when the registry is importable;
    # stay permissive if templates.py is absent (standalone use).
    try:
        try:
            from templates import TEMPLATES
        except ImportError:  # imported as pipeline.inspiration
            from pipeline.templates import TEMPLATES  # type: ignore
        if e["template"] not in TEMPLATES:
            raise ValueError(
                f"unknown template {e['template']!r} "
                f"({len(TEMPLATES)} registered)")
    except ImportError:
        pass
    if not e.get("id"):
        digest = hashlib.sha1(
            (e["title"] + "|" + e["platform"]).encode("utf-8")).hexdigest()
        e["id"] = "insp-" + digest[:8]
    e["id"] = str(e["id"]).strip()
    return e


def browse(category=None, platform=None, tag=None, limit=None, offset=0,
           path=None) -> list:
    """Filter entries by category / platform / tag, in file order."""
    out = []
    for e in load_inspiration(path):
        if category and e.get("category") != category:
            continue
        if platform and e.get("platform") != platform.lower():
            continue
        if tag and tag not in e.get("tags", []):
            continue
        out.append(e)
    out = out[offset:]
    return out[:limit] if limit is not None else out


def search(query: str, category=None, platform=None, limit=None,
           path=None) -> list:
    """Substring search over title/tags/category/hook lines, ranked.

    Whitespace-separated terms are AND-matched; title/tag hits outrank
    hook-line hits. Empty query behaves like browse().
    """
    terms = [t.lower() for t in re.split(r"\s+", (query or "").strip()) if t]
    pool = browse(category=category, platform=platform, path=path)
    if not terms:
        return pool[:limit] if limit is not None else pool
    scored = []
    for e in pool:
        title = e.get("title", "").lower()
        tag_text = " ".join(e.get("tags", [])).lower()
        meta = f"{e.get('category', '')} {e.get('platform', '')}".lower()
        hook = " ".join(e.get("hook_structure", [])).lower()
        score, matched = 0, True
        for term in terms:
            if term in title:
                score += 5
            elif term in tag_text:
                score += 4
            elif term in meta:
                score += 2
            elif term in hook:
                score += 1
            else:
                matched = False
                break
        if matched:
            scored.append((score, e))
    scored.sort(key=lambda pair: -pair[0])  # stable: file order breaks ties
    out = [e for _, e in scored]
    return out[:limit] if limit is not None else out


def get(entry_id: str, path=None):
    for e in load_inspiration(path):
        if e.get("id") == entry_id:
            return e
    return None


def add(entry: dict, path=None, persist: bool = True) -> dict:
    """Validate and append one entry. Duplicate id/title+platform raises."""
    e = validate_entry(entry)
    entries = load_inspiration(path)
    for old in entries:
        if old.get("id") == e["id"]:
            raise ValueError(f"duplicate id: {e['id']}")
        if (old.get("title") == e["title"]
                and old.get("platform") == e["platform"]):
            raise ValueError(
                f"duplicate title+platform: {e['title']!r} on {e['platform']}")
    entries.append(e)
    if persist:
        _save(entries, path)
    return e


def categories(path=None) -> list:
    return sorted({e["category"] for e in load_inspiration(path)})


def platforms(path=None) -> list:
    return sorted({e["platform"] for e in load_inspiration(path)})


def tags(path=None) -> list:
    return sorted({t for e in load_inspiration(path) for t in e.get("tags", [])})


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_list = sub.add_parser("list")
    p_list.add_argument("--category")
    p_list.add_argument("--platform")
    p_list.add_argument("--tag")
    p_search = sub.add_parser("search")
    p_search.add_argument("query", nargs="+")
    p_add = sub.add_parser("add")
    p_add.add_argument("json_entry")
    args = ap.parse_args()
    if args.cmd == "list":
        rows = browse(category=args.category, platform=args.platform,
                      tag=args.tag)
    elif args.cmd == "search":
        rows = search(" ".join(args.query))
    else:
        rows = [add(json.loads(args.json_entry))]
    for e in rows:
        print(e["id"], e["platform"], e["category"], e["title"],
              "->", e["template"], e["tags"])
    print(f"({len(rows)} entries)")
