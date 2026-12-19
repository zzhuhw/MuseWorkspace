#!/usr/bin/env python3
"""Multi-platform link detection + yt-dlp metadata parsing (no download).

Platforms: douyin, tiktok, youtube, bilibili, xiaohongshu, kuaishou,
weibo, instagram, x, facebook, threads, reddit, vimeo.

API:
    detect_platform(url) -> str | None
    extract_url(text) -> str | None      # pull a URL out of share text
    extractor_args(platform, allow_cookies=False) -> list[str]
    fallback_chain(platform, allow_cookies=False) -> list[list[str]]
    parse_link(url, timeout=30, allow_cookies=False) -> dict
        {"ok": True, platform, id, title, uploader, duration, ...} or
        {"ok": False, platform, url, error, attempts: [...]} -- never
        raises for network / extractor / missing-binary failures.

parse_link runs `yt-dlp --dump-single-json --no-playlist` (metadata only,
nothing is downloaded) and walks the fallback chain until one attempt
succeeds: platform-tuned args -> browser impersonation -> (optional,
opt-in) cookies-from-browser -> generic extractor.

CLI:
    python3 platforms.py --detect <url-or-share-text>
    python3 platforms.py <url> [--timeout 30] [--cookies]
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent

_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
       "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

# platform -> (display name, host suffixes, extra yt-dlp args, note)
# Host matching is exact-or-subdomain, so evil-douyin.com never matches.
PLATFORMS = {
    "douyin": ("抖音", ["douyin.com", "iesdouyin.com"],
               ["--add-header", f"User-Agent:{_UA}",
                "--add-header", "Referer:https://www.douyin.com/"],
               "short links v.douyin.com; may need fresh cookies"),
    "tiktok": ("TikTok", ["tiktok.com"],
               ["--add-header", f"User-Agent:{_UA}"],
               "short links vm./vt.tiktok.com"),
    "youtube": ("YouTube", ["youtube.com", "youtu.be", "youtube-nocookie.com"],
                [], "Shorts/live URLs supported by the same extractor"),
    "bilibili": ("哔哩哔哩", ["bilibili.com", "b23.tv"],
                 ["--add-header", "Referer:https://www.bilibili.com/"],
                 "short links b23.tv; some content is region/login gated"),
    "xiaohongshu": ("小红书", ["xiaohongshu.com", "xhslink.com"],
                    ["--add-header", f"User-Agent:{_UA}",
                     "--add-header", "Referer:https://www.xiaohongshu.com/"],
                    "keep xsec_token query param -- often required"),
    "kuaishou": ("快手", ["kuaishou.com", "gifshow.com", "chenzhongtech.com"],
                 ["--add-header", f"User-Agent:{_UA}"],
                 "short links v.kuaishou.com"),
    "weibo": ("微博", ["weibo.com", "weibo.cn", "video.weibo.com"],
              ["--add-header", f"User-Agent:{_UA}",
               "--add-header", "Referer:https://weibo.com/"],
              "t.cn short links resolve to weibo only after redirect"),
    "instagram": ("Instagram", ["instagram.com", "instagr.am"],
                  [], "reels/posts usually need login cookies"),
    "x": ("X (Twitter)", ["x.com", "twitter.com"],
          [], "guest token flow; protected posts need cookies"),
    "facebook": ("Facebook", ["facebook.com", "fb.com", "fb.watch"],
                 [], "watch/reels; login wall is common"),
    "threads": ("Threads", ["threads.net", "threads.com"],
                [], "Meta login wall is common"),
    "reddit": ("Reddit", ["reddit.com", "redd.it", "old.reddit.com"],
               ["--add-header", f"User-Agent:{_UA}"],
               "v.redd.it media resolves via the post URL"),
    "vimeo": ("Vimeo", ["vimeo.com"],
              [], "private videos need the embed hash in the URL"),
}

_URL_RE = re.compile(r"https?://[^\s<>\"'，。；、）】]+")
_TRAILING = ".,;:!?，。；：！？、)）]】>\"'"


def extract_url(text: str):
    """First http(s) URL in share text (trailing punctuation stripped)."""
    if not text:
        return None
    m = _URL_RE.search(text)
    return m.group(0).rstrip(_TRAILING) if m else None


def _host_of(url: str):
    raw = (url or "").strip()
    if not raw:
        return None
    if "://" not in raw:  # schemeless: www.douyin.com/video/...
        raw = "https://" + raw
    try:
        host = urlparse(raw).hostname
    except ValueError:
        return None
    return host.lower() if host else None


def detect_platform(url: str):
    """Platform key for a URL (or share text containing one), else None."""
    if not url:
        return None
    candidate = url.strip()
    if " " in candidate or "\n" in candidate:  # share text, not a bare URL
        candidate = extract_url(candidate) or candidate
    host = _host_of(candidate)
    if not host:
        return None
    for platform, (_name, suffixes, _args, _note) in PLATFORMS.items():
        for suffix in suffixes:
            if host == suffix or host.endswith("." + suffix):
                return platform
    return None


def extractor_args(platform: str = None, allow_cookies: bool = False) -> list:
    """Primary yt-dlp args for metadata-only parsing of one platform."""
    args = ["--dump-single-json", "--no-playlist", "--no-warnings",
            "--socket-timeout", "20", "--retries", "2",
            "--extractor-retries", "2"]
    if platform in PLATFORMS:
        args += PLATFORMS[platform][2]
    if platform == "youtube":
        # Alternate player clients dodge some bot checks; kept in the
        # primary set because plain web is the most frequently blocked.
        args += ["--extractor-args",
                 "youtube:player_client=android,web_safari"]
    if allow_cookies:
        args += ["--cookies-from-browser", "chrome"]
    return args


def fallback_chain(platform: str = None, allow_cookies: bool = False) -> list:
    """Ordered arg lists to try; each step changes exactly one variable."""
    primary = extractor_args(platform)
    chain = [primary]
    # Browser TLS impersonation (needs curl_cffi; harmless failure if absent,
    # parse_link just moves on to the next attempt).
    chain.append(primary + ["--impersonate", "chrome"])
    if platform == "youtube":
        chain.append([a for a in primary
                      if "player_client" not in a
                      and a != "--extractor-args"])
    if allow_cookies:
        chain.append(extractor_args(platform, allow_cookies=True))
    generic = ["--dump-single-json", "--no-playlist", "--no-warnings",
               "--socket-timeout", "20", "--force-generic-extractor"]
    if allow_cookies:
        generic += ["--cookies-from-browser", "chrome"]
    chain.append(generic)
    # Dedupe while preserving order.
    seen, out = set(), []
    for args in chain:
        key = tuple(args)
        if key not in seen:
            seen.add(key)
            out.append(args)
    return out


def _ytdlp_cmd():
    """Project venv first (matches pipeline/fetch.py), then PATH, then -m."""
    venv = ROOT / ".venv" / "bin" / "yt-dlp"
    if venv.exists():
        return [str(venv)]
    found = shutil.which("yt-dlp")
    if found:
        return [found]
    return [sys.executable, "-m", "yt_dlp"]


def _normalize(info: dict, platform, url: str) -> dict:
    formats = info.get("formats") or []
    heights = [f.get("height") for f in formats
               if isinstance(f, dict) and f.get("height")]
    return dict(
        ok=True,
        platform=platform or detect_platform(info.get("webpage_url") or url),
        url=url,
        id=info.get("id"),
        title=info.get("title"),
        description=(info.get("description") or "")[:2000] or None,
        uploader=info.get("uploader") or info.get("channel"),
        uploader_id=info.get("uploader_id") or info.get("channel_id"),
        upload_date=info.get("upload_date"),
        timestamp=info.get("timestamp"),
        duration=info.get("duration"),
        view_count=info.get("view_count"),
        like_count=info.get("like_count"),
        comment_count=info.get("comment_count"),
        thumbnail=info.get("thumbnail"),
        webpage_url=info.get("webpage_url") or url,
        extractor=info.get("extractor_key") or info.get("extractor"),
        is_live=bool(info.get("is_live")),
        format_count=len(formats),
        max_height=max(heights) if heights else info.get("height"),
        width=info.get("width"),
        height=info.get("height"),
    )


def parse_link(url: str, timeout: int = 30, allow_cookies: bool = False) -> dict:
    """Metadata for one link via yt-dlp --dump-single-json (no download).

    Graceful by contract: any failure returns {"ok": False, ...} with the
    per-attempt errors, instead of raising.
    """
    raw = (url or "").strip()
    target = extract_url(raw) if (" " in raw or "\n" in raw) else raw
    if not target:
        return dict(ok=False, platform=None, url=url,
                    error="empty or unparseable URL", attempts=[])
    if "://" not in target:
        target = "https://" + target
    platform = detect_platform(target)
    attempts = []
    for args in fallback_chain(platform, allow_cookies=allow_cookies):
        cmd = _ytdlp_cmd() + args + ["--", target]
        try:
            r = subprocess.run(cmd, capture_output=True, text=True,
                               timeout=timeout)
        except subprocess.TimeoutExpired:
            attempts.append(dict(args=args, returncode=None,
                                 error=f"timeout after {timeout}s"))
            continue
        except OSError as exc:  # binary missing etc.
            attempts.append(dict(args=args, returncode=None, error=str(exc)))
            break
        if r.returncode == 0 and r.stdout.strip():
            try:
                info = json.loads(r.stdout)
            except json.JSONDecodeError as exc:
                attempts.append(dict(args=args, returncode=r.returncode,
                                     error=f"bad JSON from yt-dlp: {exc}"))
                continue
            if isinstance(info, dict) and info.get("entries"):
                entries = [e for e in info["entries"] if e]
                if entries:
                    info = entries[0]
            return _normalize(info, platform, target)
        tail = (r.stderr or r.stdout or "").strip().splitlines()
        attempts.append(dict(args=args, returncode=r.returncode,
                             error=tail[-1][:400] if tail else "yt-dlp failed"))
    return dict(ok=False, platform=platform, url=target,
                error=attempts[-1]["error"] if attempts else "no attempt made",
                attempts=attempts)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("url", help="URL or share text containing one")
    ap.add_argument("--detect", action="store_true",
                    help="only detect the platform, no network")
    ap.add_argument("--timeout", type=int, default=30)
    ap.add_argument("--cookies", action="store_true",
                    help="allow --cookies-from-browser chrome fallback")
    args = ap.parse_args()
    if args.detect:
        print(detect_platform(args.url))
    else:
        print(json.dumps(parse_link(args.url, timeout=args.timeout,
                                    allow_cookies=args.cookies),
                         ensure_ascii=False, indent=1))
