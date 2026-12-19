#!/usr/bin/env python3
"""Popost ASR adapter (POPOST_ASR_CMD) on the free pool: Groq Whisper.

Called as: popost_asr.py <audio.wav 16k mono> <out.json> [language]
Writes:    {"language": "zh", "words": [{"text","start","end","confidence"}]}

Backend: fetch.transcribe_words() — Groq whisper-large-v3-turbo
verbose_json with word timestamps, key via the custom.groq secure
surrogate (never in a file). Zero Popost credits.

Fallback: if Groq returns text/segments but no word timestamps, tokens
are spread evenly over each segment (or the whole duration) with
confidence 0.5, so downstream timing still works but is visibly
estimated. CJK text is tokenized per character, latin per word.
"""
import json, re, subprocess, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fetch import transcribe_words  # noqa: E402


def _tokens(text):
    return re.findall(r"[一-鿿]|[A-Za-z0-9']+|[^\s]", text or "")


def _spread(text, start, end):
    toks = _tokens(text)
    if not toks or end <= start:
        return []
    step = (end - start) / len(toks)
    return [{"text": t, "start": round(start + i * step, 3),
             "end": round(start + (i + 1) * step, 3), "confidence": 0.5}
            for i, t in enumerate(toks)]


def _duration(audio):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                        "format=duration", "-of", "csv=p=0", str(audio)],
                       capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return 0.0


def main():
    if len(sys.argv) not in (3, 4):
        print("usage: popost_asr.py <audio.wav> <out.json> [language]",
              file=sys.stderr)
        return 2
    audio, out = sys.argv[1], Path(sys.argv[2])
    language = sys.argv[3] if len(sys.argv) == 4 and sys.argv[3] else None
    res = transcribe_words(audio, language)
    words = res["words"]
    if not words:  # estimated timings, marked confidence 0.5
        for seg in res["segments"]:
            words += _spread(seg.get("text", ""), float(seg.get("start", 0)),
                             float(seg.get("end", 0)))
        if not words and res["text"]:
            dur = float(res["duration"] or _duration(audio) or 0)
            words = _spread(res["text"], 0.0, dur)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(
        {"language": res["language"], "words": words}, ensure_ascii=False),
        encoding="utf-8")
    print(f"popost_asr: {len(words)} words lang={res['language']} -> {out}",
          file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
