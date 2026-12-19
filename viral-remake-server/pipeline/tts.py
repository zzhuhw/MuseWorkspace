#!/usr/bin/env python3
"""Voiceover (配音) for viral-remake — original MIT implementation.

Engine chain (first success wins, every attempt recorded in ``attempts``):

1. ``edge-tts`` — Microsoft Edge neural voices, free, no key.
   Chinese defaults: ``zh-CN-XiaoxiaoNeural`` (female) / ``zh-CN-YunxiNeural``
   (male) / ``zh-CN-XiaoyiNeural`` / ``zh-CN-YunjianNeural``.
   Installed into the project ``.venv`` (``.venv/bin/pip install edge-tts``).
   If the current interpreter cannot import it (system python3 has PIL/numpy
   but not edge-tts), the .venv interpreter is invoked as a subprocess
   (``python -m edge_tts``), so this module works from either interpreter.
   Needs network access to Microsoft's speech endpoint.
2. Groq Orpheus TTS via the custom.groq secure-connector surrogate (same
   pattern as ``fetch.transcribe``; the key never touches a file):
   ``POST https://api.groq.com/openai/v1/audio/speech``,
   model ``canopylabs/orpheus-v1-english``. **English only** — in ``auto``
   mode it is skipped for predominantly-CJK text (it would mangle it);
   pass ``engine="groq"`` to force it. Voices: autumn/diana/hannah/
   austin/daniel/troy.
3. Synthetic formant placeholder — offline, stdlib only. Per-character
   voiced blips (F0 contour + two formants + amplitude envelope) whose
   length tracks the text, so timing/alignment work can proceed without
   network. It is **not speech** and is labeled as such everywhere:
   engine name ``placeholder-formant``, ``placeholder: True`` in the
   result, and an ID3 title tag when written as mp3.

API:
    synth(text, out_path, voice="zh-CN-XiaoxiaoNeural", engine="auto")
        -> {"path", "engine", "duration", "voice", "placeholder",
            "attempts": [...]}
    synth_scenes(scenes, outdir, voice=...) -> manifest dict
        Per-scene ``scene-XX.mp3`` plus ``timeline.wav``: each scene's
        audio padded/trimmed (ffmpeg ``apad``/``atrim``; gentle ``atempo``
        speedup first when speech overflows its scene by <=35%, so words
        are not chopped) to exactly the scene duration, then concatenated.
        Scene text is taken from ``voiceover``/``subtitle``/``headline``/
        ``text`` (first present). Writes ``tts-manifest.json``.

CLI:
    python3 pipeline/tts.py --text "你好世界" --out output/tts-test.mp3
    python3 pipeline/tts.py --storyboard output/demo-v2/storyboard.json \
        --outdir output/demo-v2/tts
"""
import argparse, asyncio, json, math, os, re, struct, subprocess, sys
import urllib.request, wave
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, "/opt/muse/skills/custom-connector-setup/bin")

DEFAULT_VOICE = "zh-CN-XiaoxiaoNeural"
VOICES = {
    "xiaoxiao": "zh-CN-XiaoxiaoNeural", "yunxi": "zh-CN-YunxiNeural",
    "xiaoyi": "zh-CN-XiaoyiNeural", "yunjian": "zh-CN-YunjianNeural",
    "yunyang": "zh-CN-YunyangNeural", "xiaobei": "zh-CN-liaoning-XiaobeiNeural",
}
GROQ_VOICES = {"autumn", "diana", "hannah", "austin", "daniel", "troy"}
GROQ_MODEL = "canopylabs/orpheus-v1-english"
PLACEHOLDER_LABEL = "PLACEHOLDER formant tone - not speech (offline fallback)"


def _resolve_voice(voice):
    return VOICES.get((voice or DEFAULT_VOICE).lower(), voice or DEFAULT_VOICE)


def probe_duration(path):
    """Duration in seconds via ffprobe (float, 0.0 if unprobeable)."""
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(path)], capture_output=True, text=True)
    try:
        return round(float(r.stdout.strip()), 3)
    except (ValueError, AttributeError):
        return 0.0


def _cjk_ratio(text):
    chars = [c for c in text if not c.isspace()]
    if not chars:
        return 0.0
    return sum(1 for c in chars if "一" <= c <= "鿿") / len(chars)


# ---------- engine 1: edge-tts ----------
def _edge_chunks(text, limit=600):
    """Split long text at sentence punctuation for per-request limits."""
    parts, cur = [], ""
    for seg in re.split(r"(?<=[。！？.!?；;\n])", text):
        if len(cur) + len(seg) > limit and cur:
            parts.append(cur); cur = seg
        else:
            cur += seg
    if cur.strip():
        parts.append(cur)
    return parts or [text]


async def _edge_ws_synth(text, voice, out_path, proxy):
    """Edge neural TTS over the `websockets` transport.

    Why not edge_tts.Communicate (aiohttp)? On this VM egress goes through
    a TLS-intercepting CONNECT proxy: aiohttp ignores env proxies (TLS
    WRONG_VERSION_NUMBER direct), edge_tts hardcodes a certifi CA context
    (CERTIFICATE_VERIFY_FAILED through the proxy), and even with both
    fixed the proxy mangles the 101 response's Connection header, which
    aiohttp rejects ("101 Invalid connection header", verified
    2026-12-19). The websockets library's handshake parser tolerates it.
    We reuse edge_tts only for its token/header/SSML helpers; TLS
    verification stays ON against the system CA store (SSL_CERT_FILE).
    Requires: .venv/bin/pip install edge-tts websockets
    """
    import ssl
    import websockets
    from edge_tts.constants import SEC_MS_GEC_VERSION, WSS_HEADERS, WSS_URL
    from edge_tts.drm import DRM
    from edge_tts.communicate import (TTSConfig, connect_id, date_to_string,
                                      mkssml, ssml_headers_plus_data)
    cfg = TTSConfig(voice=voice, rate="+0%", volume="+0%", pitch="+0Hz",
                    boundary="SentenceBoundary")
    audio = bytearray()
    for chunk in _edge_chunks(text):
        url = (f"{WSS_URL}&ConnectionId={connect_id()}"
               f"&Sec-MS-GEC={DRM.generate_sec_ms_gec()}"
               f"&Sec-MS-GEC-Version={SEC_MS_GEC_VERSION}")
        headers = DRM.headers_with_muid(WSS_HEADERS)
        headers.pop("Sec-WebSocket-Version", None)  # websockets sets it
        async with websockets.connect(
                url, proxy=proxy, ssl=ssl.create_default_context(),
                additional_headers=headers, max_size=None,
                open_timeout=30) as ws:
            await ws.send(
                f"X-Timestamp:{date_to_string()}\r\n"
                "Content-Type:application/json; charset=utf-8\r\n"
                "Path:speech.config\r\n\r\n"
                '{"context":{"synthesis":{"audio":{"metadataoptions":{'
                '"sentenceBoundaryEnabled":"true","wordBoundaryEnabled":"false"},'
                '"outputFormat":"audio-24khz-48kbitrate-mono-mp3"}}}}\r\n')
            await ws.send(ssml_headers_plus_data(
                connect_id(), date_to_string(), mkssml(cfg, chunk.encode())))
            async for msg in ws:
                if isinstance(msg, bytes):
                    hl = int.from_bytes(msg[:2], "big")
                    if b"Path:audio" in msg[2:2 + hl]:
                        audio += msg[2 + hl:]
                elif "Path:turn.end" in msg:
                    break
    if len(audio) < 1000:
        raise RuntimeError(f"edge-tts returned only {len(audio)} audio bytes")
    Path(out_path).write_bytes(bytes(audio))  # CBR mp3: chunks concat cleanly


def _synth_edge(text, out_path, voice):
    """Returns engine tag; raises on failure (caller records + falls back)."""
    proxy = os.environ.get("https_proxy") or os.environ.get("HTTPS_PROXY")
    try:
        import edge_tts, websockets  # noqa: F401  (present under project .venv)
    except ImportError:
        venv_py = ROOT / ".venv/bin/python"
        if not venv_py.exists():
            raise RuntimeError("edge_tts/websockets not importable, no .venv")
        runner = (
            "import asyncio, json, sys\n"
            f"sys.path.insert(0, {str(Path(__file__).resolve().parent)!r})\n"
            "from tts import _edge_ws_synth\n"
            "a = json.load(sys.stdin)\n"
            "asyncio.run(_edge_ws_synth(a['text'], a['voice'], a['out'],"
            " a['proxy']))\n")
        r = subprocess.run(
            [str(venv_py), "-c", runner],
            input=json.dumps({"text": text, "voice": voice,
                              "out": str(out_path), "proxy": proxy}),
            capture_output=True, text=True, timeout=180)
        if r.returncode != 0:
            raise RuntimeError("edge-tts(.venv) failed: "
                               + (r.stderr or r.stdout)[-300:])
        return "edge-tts(.venv)"
    asyncio.run(_edge_ws_synth(text, voice, out_path, proxy))
    return "edge-tts"


# ---------- engine 2: Groq Orpheus (English only) ----------
def _synth_groq(text, out_path, voice):
    from dynamic_credentials import add_surrogate_to_request
    gvoice = voice.lower() if voice and voice.lower() in GROQ_VOICES else "hannah"
    body = json.dumps({"model": GROQ_MODEL, "voice": gvoice,
                       "input": text, "response_format": "wav"}).encode()
    req = urllib.request.Request(
        "https://api.groq.com/openai/v1/audio/speech", data=body, method="POST",
        headers={"Content-Type": "application/json",
                 "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                               "AppleWebKit/537.36 Chrome/131.0 Safari/537.36"})
    add_surrogate_to_request(req, "custom.groq", allowed_hosts=["api.groq.com"])
    tmp = Path(str(out_path) + ".groq.wav")
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            tmp.write_bytes(resp.read())
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "ignore")[:300]
        raise RuntimeError(f"groq TTS HTTP {e.code}: {detail}") from e
    if tmp.stat().st_size < 1000:
        tmp.unlink(missing_ok=True)
        raise RuntimeError("groq TTS returned suspiciously small payload")
    _to_mp3(tmp, out_path)
    tmp.unlink(missing_ok=True)
    return f"groq-orpheus:{gvoice}"


def _to_mp3(src, dst, title=None):
    cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(src),
           "-codec:a", "libmp3lame", "-q:a", "3"]
    if title:
        cmd += ["-metadata", f"title={title}"]
    cmd.append(str(dst))
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("ffmpeg mp3 encode failed: " + r.stderr[-300:])


# ---------- engine 3: formant placeholder (NOT speech) ----------
def _synth_placeholder(text, out_path, voice):
    """Per-character voiced blips: F0 declination + F1/F2 formants.

    Duration model ~0.21s/CJK char, ~0.09s/latin char, pauses at
    punctuation — close enough to real narration pacing for alignment.
    """
    sr = 24000
    samples = []
    units = [c for c in text.strip()]
    n = max(len(units), 1)
    for i, ch in enumerate(units):
        if ch in "，。！？；：、,.!?;:…":
            samples += [0.0] * int(sr * (0.32 if ch in "。！？.!?" else 0.16))
            continue
        if ch.isspace():
            samples += [0.0] * int(sr * 0.06)
            continue
        dur = 0.21 if "一" <= ch <= "鿿" else 0.09
        # deterministic pseudo-pitch per character + sentence declination
        seed = (ord(ch) * 2654435761) % 1000 / 1000.0
        f0 = (150 + 55 * seed) * (1.08 - 0.18 * i / n)
        f1, f2 = 500 + 350 * seed, 1200 + 700 * ((seed * 7) % 1.0)
        m = int(sr * dur)
        for j in range(m):
            t = j / sr
            env = math.sin(math.pi * j / m) ** 1.5
            vib = 1 + 0.006 * math.sin(2 * math.pi * 5.5 * t)
            v = (0.55 * math.sin(2 * math.pi * f0 * vib * t)
                 + 0.28 * math.sin(2 * math.pi * f1 * t)
                 + 0.14 * math.sin(2 * math.pi * f2 * t)
                 + 0.10 * math.sin(2 * math.pi * 2 * f0 * vib * t))
            samples.append(0.5 * env * v)
    if not samples:
        samples = [0.0] * sr
    tmp = Path(str(out_path) + ".placeholder.wav")
    with wave.open(str(tmp), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes(b"".join(
            struct.pack("<h", max(-32767, min(32767, int(s * 32767))))
            for s in samples))
    if str(out_path).lower().endswith(".wav"):
        tmp.replace(out_path)
    else:
        _to_mp3(tmp, out_path, title=PLACEHOLDER_LABEL)
        tmp.unlink(missing_ok=True)
    return "placeholder-formant"


# ---------- public API ----------
def synth(text, out_path, voice=DEFAULT_VOICE, engine="auto"):
    """Synthesize one utterance. See module docstring for the engine chain."""
    text = (text or "").strip()
    if not text:
        raise ValueError("synth: empty text")
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    voice = _resolve_voice(voice)
    attempts = []

    plan = []
    if engine in ("auto", "edge"):
        plan.append(("edge-tts", lambda: _synth_edge(text, out_path, voice)))
    if engine == "groq" or (engine == "auto" and _cjk_ratio(text) < 0.3):
        plan.append(("groq-orpheus", lambda: _synth_groq(text, out_path, voice)))
    elif engine == "auto":
        attempts.append({"engine": "groq-orpheus", "ok": None,
                         "error": "skipped: Orpheus is English-only, text is CJK"})
    if engine in ("auto", "placeholder"):
        plan.append(("placeholder-formant",
                     lambda: _synth_placeholder(text, out_path, voice)))
    if not plan:
        raise ValueError(f"unknown engine: {engine!r} (auto|edge|groq|placeholder)")

    last_err = None
    for name, fn in plan:
        try:
            used = fn()
            if not out_path.exists() or out_path.stat().st_size < 500:
                raise RuntimeError(f"{name} produced no/empty file")
            attempts.append({"engine": name, "ok": True})
            return {"path": str(out_path), "engine": used,
                    "duration": probe_duration(out_path), "voice": voice,
                    "placeholder": name == "placeholder-formant",
                    "attempts": attempts}
        except Exception as e:  # network, quota, missing module -> next engine
            last_err = e
            attempts.append({"engine": name, "ok": False,
                             "error": f"{type(e).__name__}: {e}"[:300]})
    raise RuntimeError(f"all TTS engines failed; attempts={attempts}") from last_err


def _scene_text(scene):
    for key in ("voiceover", "subtitle", "headline", "text"):
        if scene.get(key):
            return str(scene[key]).strip()
    return ""


def synth_scenes(scenes, outdir, voice=DEFAULT_VOICE, engine="auto"):
    """Per-scene mp3s + timeline.wav aligned to scene durations.

    Each scene segment is padded with silence or trimmed to exactly
    ``scene['duration']`` seconds (gentle atempo speedup first if the
    narration overflows by <=35%); segments are concatenated in order.
    Returns (and writes) the manifest dict.
    """
    outdir = Path(outdir); outdir.mkdir(parents=True, exist_ok=True)
    entries, segments = [], []
    for i, scene in enumerate(scenes, 1):
        text = _scene_text(scene)
        mp3 = outdir / f"scene-{i:02d}.mp3"
        if text:
            res = synth(text, mp3, voice=voice, engine=engine)
        else:  # silent scene: keep the timeline honest with real silence
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
                            "-i", "anullsrc=r=24000:cl=mono", "-t", "0.5",
                            "-codec:a", "libmp3lame", str(mp3)], check=True)
            res = {"path": str(mp3), "engine": "silence",
                   "duration": probe_duration(mp3), "placeholder": False}
        target = float(scene.get("duration") or res["duration"] or 3.0)
        seg = outdir / f".seg-{i:02d}.wav"
        filters = []
        overflow = res["duration"] > target + 0.05
        tempo = None
        if overflow and res["duration"] / target <= 1.35:
            tempo = round(res["duration"] / target, 3)
            filters.append(f"atempo={tempo}")
        filters += ["aresample=44100", "apad", f"atrim=0:{target:.3f}",
                    "asetpts=N/SR/TB"]
        r = subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", str(mp3), "-af",
             ",".join(filters), "-ac", "1", "-ar", "44100", str(seg)],
            capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError(f"scene {i} align failed: {r.stderr[-300:]}")
        segments.append(seg)
        entries.append({"idx": i, "text": text, "file": str(mp3),
                        "engine": res["engine"], "placeholder": res["placeholder"],
                        "speech_duration": res["duration"],
                        "scene_duration": target, "overflow": overflow,
                        "atempo": tempo})
    timeline = outdir / "timeline.wav"
    listfile = outdir / ".concat.txt"
    listfile.write_text("".join(f"file '{s.resolve()}'\n" for s in segments),
                        encoding="utf-8")
    r = subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat",
                        "-safe", "0", "-i", str(listfile), "-c", "copy",
                        str(timeline)], capture_output=True, text=True)
    listfile.unlink(missing_ok=True)
    for s in segments:
        s.unlink(missing_ok=True)
    if r.returncode != 0:
        raise RuntimeError("timeline concat failed: " + r.stderr[-300:])
    manifest = {"voice": _resolve_voice(voice), "scenes": entries,
                "timeline": str(timeline),
                "timeline_duration": probe_duration(timeline),
                "expected_duration": round(sum(e["scene_duration"]
                                               for e in entries), 3)}
    (outdir / "tts-manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="viral-remake voiceover")
    ap.add_argument("--text")
    ap.add_argument("--out", default="output/tts.mp3")
    ap.add_argument("--storyboard")
    ap.add_argument("--outdir", default="output/tts")
    ap.add_argument("--voice", default=DEFAULT_VOICE)
    ap.add_argument("--engine", default="auto",
                    choices=["auto", "edge", "groq", "placeholder"])
    a = ap.parse_args()
    if a.storyboard:
        board = json.loads(Path(a.storyboard).read_text(encoding="utf-8"))
        print(json.dumps(synth_scenes(board["scenes"], a.outdir,
                                      a.voice, a.engine), ensure_ascii=False))
    elif a.text:
        print(json.dumps(synth(a.text, a.out, a.voice, a.engine),
                         ensure_ascii=False))
    else:
        ap.error("need --text or --storyboard")
