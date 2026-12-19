#!/usr/bin/env python3
"""Popost TTS adapter (POPOST_TTS_CMD) on the free pool: edge-tts chain.

Called as: popost_tts.py <text.txt> <out.wav> [voice] [speed]
Writes a mono 24 kHz PCM16 WAV at out.wav. Zero Popost credits.

Backend: tts.synth() (edge-tts neural voices -> Groq Orpheus for
English -> labeled formant placeholder offline). Voice accepts an
edge voice name (zh-CN-XiaoxiaoNeural), a tts.VOICES alias
(xiaoxiao/yunxi/xiaoyi/yunjian/yunyang/xiaobei), or anything else
(e.g. a numeric Kokoro speaker id from Popost templates), which maps
to the default zh-CN-XiaoxiaoNeural. speed != 1.0 is applied with
ffmpeg atempo (chained when outside one filter's 0.5-100 range).
No <out.wav>.words.json is written: timings would be estimates;
run POPOST_ASR_CMD on the wav for real word times.
"""
import subprocess, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tts  # noqa: E402


def _atempo_chain(speed):
    parts = []
    while speed < 0.5:
        parts.append("atempo=0.5"); speed /= 0.5
    while speed > 100.0:
        parts.append("atempo=100.0"); speed /= 100.0
    parts.append(f"atempo={speed:.4f}")
    return ",".join(parts)


def main():
    if len(sys.argv) < 3:
        print("usage: popost_tts.py <text.txt> <out.wav> [voice] [speed]",
              file=sys.stderr)
        return 2
    text = Path(sys.argv[1]).read_text(encoding="utf-8").strip()
    if not text:
        print("popost_tts: empty text", file=sys.stderr)
        return 2
    out = Path(sys.argv[2])
    voice_arg = sys.argv[3] if len(sys.argv) > 3 else ""
    voice = (voice_arg if voice_arg.lower() in tts.VOICES
             or "Neural" in voice_arg else tts.DEFAULT_VOICE)
    try:
        speed = float(sys.argv[4]) if len(sys.argv) > 4 and sys.argv[4] else 1.0
    except ValueError:
        speed = 1.0
    if speed <= 0:
        print("popost_tts: speed must be > 0", file=sys.stderr)
        return 2
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".popost-tts.mp3")
    try:
        res = tts.synth(text, tmp, voice=voice)
        cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(tmp)]
        if abs(speed - 1.0) > 1e-3:
            cmd += ["-af", _atempo_chain(speed)]
        cmd += ["-ac", "1", "-ar", "24000", "-codec:a", "pcm_s16le", str(out)]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            print("popost_tts: ffmpeg failed: " + r.stderr[-300:],
                  file=sys.stderr)
            return 1
    finally:
        tmp.unlink(missing_ok=True)
    print(f"popost_tts: engine={res['engine']} voice={res['voice']} "
          f"placeholder={res['placeholder']} speed={speed} "
          f"duration={tts.probe_duration(out)}s -> {out}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
