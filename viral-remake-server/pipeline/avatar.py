#!/usr/bin/env python3
"""Digital-human (数字人) hook for viral-remake — original MIT implementation.

This is a *placeholder* talking head, not a photoreal avatar: a PIL-drawn
animated presenter (face, hair, blinking eyes, mouth driven by the audio
RMS envelope, name plate) rendered to an overlay-ready clip, so the full
pipeline (TTS -> avatar -> composite) can be wired and timed today.

Modes (``mode=`` or inferred from the output extension):
    pip         corner picture-in-picture card (dark rounded panel) -> mp4
    greenscreen flat chroma-green background for keying in ffmpeg -> mp4
    alpha       transparent background -> webm (VP9 alpha); chosen
                automatically when ``out_path`` ends in ``.webm``

API:
    render_avatar(audio_path, out_path, name="Muse", title="",
                  duration=None, size=(480, 480), fps=30, mode=None,
                  with_audio=True)
        -> {"path", "mode", "duration", "fps", "size", "frames"}
    Audio is decoded with ffmpeg to raw PCM; per-frame RMS (smoothed,
    percentile-normalized) drives mouth opening, head bob and brow lift.
    Blinking is periodic (~every 3.4s, 140ms). ``duration`` defaults to
    the audio length; pass a shorter value for samples/previews.

Composite examples (see AVATAR.md for the full upgrade path):
    # PiP bottom-right over the main render
    ffmpeg -i final.mp4 -i avatar.mp4 -filter_complex \
      "[1:v]scale=270:270[pip];[0:v][pip]overlay=W-w-24:H-h-24" out.mp4
    # greenscreen key
    ffmpeg -i final.mp4 -i avatar-gs.mp4 -filter_complex \
      "[1:v]chromakey=0x00B140:0.18:0.08[fg];[0:v][fg]overlay=W-w-24:H-h-24" out.mp4

Upgrade path to a real digital human (documented, not wired — see
AVATAR.md): IndexTTS-2 voice cloning + a lip-sync model (MuseTalk /
LatentSync / EchoMimic) on Kaggle T4 (team quota 30h/week, verified
2026-12-12: IndexTTS 2.5 single-T4 fp16 trial ran ~8GB/15GB VRAM).
The seam is this module's signature: same audio in, same overlay clip
out, so swapping the renderer needs no pipeline changes.

CLI:
    python3 pipeline/avatar.py --audio output/tts-test/zh.mp3 \
        --out output/avatar-test.mp4 --name Muse --duration 3
"""
import argparse, json, math, struct, subprocess
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

SANS_B = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
SANS_R = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
GREEN = (0, 177, 64)
SKIN = (255, 214, 178)
SKIN_SHADOW = (240, 188, 148)
HAIR = (38, 32, 48)
SHIRT = (124, 58, 237)
ACCENT = (251, 191, 36)


def _font(path, size):
    return ImageFont.truetype(path, size)


def _rms_envelope(audio_path, fps, duration):
    """Per-frame RMS in [0,1] via ffmpeg decode to 16kHz mono s16le."""
    sr = 16000
    cmd = ["ffmpeg", "-v", "error"]
    if duration:
        cmd += ["-t", f"{duration:.3f}"]
    cmd += ["-i", str(audio_path), "-ac", "1", "-ar", str(sr),
            "-f", "s16le", "-"]
    raw = subprocess.run(cmd, capture_output=True).stdout
    n = len(raw) // 2
    samples = struct.unpack(f"<{n}h", raw[:n * 2]) if n else ()
    frames = max(1, int(round((duration or (n / sr)) * fps)))
    per = sr / fps
    env = []
    for i in range(frames):
        lo, hi = int(i * per), min(n, int((i + 1) * per))
        if hi <= lo:
            env.append(0.0)
        else:
            env.append(math.sqrt(sum(s * s for s in samples[lo:hi])
                                 / (hi - lo)) / 32768.0)
    # normalize by 90th percentile so quiet TTS still moves the mouth
    ref = sorted(env)[int(0.9 * (len(env) - 1))] if env else 0.0
    if ref > 1e-4:
        env = [min(1.0, e / ref) for e in env]
    # attack/release smoothing (fast open, slower close)
    out, cur = [], 0.0
    for e in env:
        cur += (e - cur) * (0.65 if e > cur else 0.30)
        out.append(cur)
    return out


def _draw_frame(size, mode, name, title, t, mouth):
    W, H = size
    if mode == "alpha":
        img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    elif mode == "greenscreen":
        img = Image.new("RGBA", (W, H), GREEN + (255,))
    else:  # pip card
        img = Image.new("RGBA", (W, H), (16, 14, 36, 255))
        d0 = ImageDraw.Draw(img)
        d0.ellipse([-W * 0.4, H * 0.55, W * 0.5, H * 1.3], fill=(124, 58, 237, 90))
        d0.ellipse([W * 0.55, -H * 0.35, W * 1.35, H * 0.4], fill=(8, 145, 178, 70))
    d = ImageDraw.Draw(img)
    s = W / 480.0  # design at 480, scale to requested size
    bob = math.sin(t * 2.1) * 3 * s + mouth * 2.5 * s
    sway = math.sin(t * 0.9) * 4 * s
    cx, cy = W / 2 + sway, H * 0.44 + bob
    fw, fh = 190 * s, 225 * s  # face w/h

    # shoulders / shirt
    d.ellipse([cx - 175 * s, cy + 118 * s, cx + 175 * s, cy + 330 * s],
              fill=SHIRT + (255,))
    d.polygon([(cx - 42 * s, cy + 128 * s), (cx + 42 * s, cy + 128 * s),
               (cx, cy + 190 * s)], fill=(255, 255, 255, 255))
    # neck + face
    d.rounded_rectangle([cx - 34 * s, cy + 78 * s, cx + 34 * s, cy + 150 * s],
                        radius=16 * s, fill=SKIN_SHADOW + (255,))
    d.ellipse([cx - fw / 2, cy - fh / 2, cx + fw / 2, cy + fh / 2],
              fill=SKIN + (255,))
    # ears
    for ex in (cx - fw / 2, cx + fw / 2):
        d.ellipse([ex - 13 * s, cy - 2 * s, ex + 13 * s, cy + 34 * s],
                  fill=SKIN_SHADOW + (255,))
    # hair cap + scalloped fringe (breaks the straight forehead edge)
    d.pieslice([cx - fw / 2 - 6 * s, cy - fh / 2 - 22 * s,
                cx + fw / 2 + 6 * s, cy + fh * 0.28],
               start=180, end=360, fill=HAIR + (255,))
    d.ellipse([cx - fw / 2 - 4 * s, cy - fh / 2 - 26 * s,
               cx + fw * 0.30, cy - fh * 0.16], fill=HAIR + (255,))
    for fx, fr in ((-0.34, 34), (-0.10, 40), (0.16, 36), (0.38, 28)):
        d.ellipse([cx + fx * fw - fr * s, cy - fh * 0.30,
                   cx + fx * fw + fr * s, cy - fh * 0.30 + fr * 1.15 * s],
                  fill=HAIR + (255,))

    # blink: closed for 140ms every ~3.4s (offset so frame 0 is open)
    phase = (t + 1.1) % 3.4
    blink = 1.0 if phase < 0.14 else 0.0
    if 0.14 <= phase < 0.22:
        blink = 1.0 - (phase - 0.14) / 0.08
    eye_y = cy - 6 * s
    brow_lift = mouth * 5 * s
    for ex in (cx - 44 * s, cx + 44 * s):
        # brow
        d.line([ex - 26 * s, eye_y - 34 * s - brow_lift,
                ex + 26 * s, eye_y - 38 * s - brow_lift],
               fill=HAIR + (255,), width=max(2, int(7 * s)))
        eh = max(2.0, 17 * s * (1 - blink))
        d.ellipse([ex - 17 * s, eye_y - eh / 2, ex + 17 * s, eye_y + eh / 2],
                  fill=(255, 255, 255, 255))
        if blink < 0.6:
            px = ex + math.sin(t * 0.7) * 3 * s
            d.ellipse([px - 8 * s, eye_y - 8 * s, px + 8 * s, eye_y + 8 * s],
                      fill=(30, 26, 40, 255))
            d.ellipse([px + 1 * s, eye_y - 6 * s, px + 6 * s, eye_y - 1 * s],
                      fill=(255, 255, 255, 255))
    # nose + cheeks
    d.line([cx, cy + 14 * s, cx - 6 * s, cy + 38 * s],
           fill=SKIN_SHADOW + (255,), width=max(2, int(5 * s)))
    for ex in (cx - 62 * s, cx + 62 * s):
        d.ellipse([ex - 22 * s, cy + 34 * s, ex + 22 * s, cy + 58 * s],
                  fill=(255, 150, 140, 110))
    # mouth: height/width from RMS envelope; teeth + tongue when open
    mw = (30 + 14 * mouth) * s
    mh = (4 + 34 * mouth) * s
    my = cy + 66 * s
    d.ellipse([cx - mw, my - mh / 2, cx + mw, my + mh / 2],
              fill=(120, 40, 48, 255))
    if mouth > 0.25:
        d.rounded_rectangle([cx - mw * 0.8, my - mh / 2,
                             cx + mw * 0.8, my - mh / 2 + 9 * s],
                            radius=4 * s, fill=(255, 255, 255, 255))
        d.ellipse([cx - mw * 0.55, my + mh * 0.08,
                   cx + mw * 0.55, my + mh / 2], fill=(214, 96, 110, 255))
    else:  # closed smile line
        d.arc([cx - mw, my - 16 * s, cx + mw, my + 14 * s],
              start=15, end=165, fill=(150, 70, 70, 255),
              width=max(2, int(5 * s)))

    # name plate
    label = name or "Muse"
    nf = _font(SANS_B, int(34 * s))
    tw = d.textlength(label, font=nf)
    plate_w = tw + 56 * s + (d.textlength(title, font=_font(SANS_R, int(24 * s)))
                             + 18 * s if title else 0)
    px, py = (W - plate_w) / 2, H - 74 * s
    d.rounded_rectangle([px, py, px + plate_w, py + 52 * s], radius=26 * s,
                        fill=(10, 8, 28, 235), outline=ACCENT + (255,),
                        width=max(2, int(3 * s)))
    d.ellipse([px + 16 * s, py + 16 * s, px + 36 * s, py + 36 * s],
              fill=(34, 197, 94, 255))  # "live" dot
    d.text((px + 46 * s, py + 7 * s), label, font=nf, fill=(255, 255, 255, 255))
    if title:
        d.text((px + 46 * s + tw + 14 * s, py + 14 * s), title,
               font=_font(SANS_R, int(24 * s)), fill=(226, 232, 255, 255))
    if mode == "pip":
        d.rounded_rectangle([3, 3, W - 4, H - 4], radius=int(28 * s),
                            outline=ACCENT + (255,), width=max(2, int(4 * s)))
    return img


def render_avatar(audio_path, out_path, name="Muse", title="",
                  duration=None, size=(480, 480), fps=30, mode=None,
                  with_audio=True):
    """Render the talking-head placeholder. See module docstring."""
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if mode is None:
        mode = "alpha" if out_path.suffix.lower() == ".webm" else "pip"
    if mode not in ("pip", "greenscreen", "alpha"):
        raise ValueError(f"unknown mode: {mode!r} (pip|greenscreen|alpha)")
    if mode == "alpha" and out_path.suffix.lower() != ".webm":
        raise ValueError("alpha mode needs a .webm output (VP9 alpha)")
    env = _rms_envelope(audio_path, fps, duration)
    frames = len(env)
    dur = frames / fps
    W, H = size
    pix = "rgba" if mode == "alpha" else "rgb24"
    cmd = ["ffmpeg", "-y", "-v", "error",
           "-f", "rawvideo", "-pix_fmt", pix, "-s", f"{W}x{H}",
           "-r", str(fps), "-i", "-"]
    if with_audio:
        cmd += ["-i", str(audio_path)]
    if mode == "alpha":
        # VP9 alpha rides as an auxiliary stream: ffprobe reports yuv420p,
        # decode with `-c:v libvpx-vp9` to see the alpha channel.
        cmd += ["-vf", "format=yuva420p", "-c:v", "libvpx-vp9",
                "-b:v", "0", "-crf", "32", "-auto-alt-ref", "0"]
    else:
        cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20",
                "-preset", "veryfast"]
    if with_audio:
        cmd += ["-c:a", "aac" if mode != "alpha" else "libopus",
                "-shortest"]
    cmd += ["-t", f"{dur:.3f}", str(out_path)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE,
                            stderr=subprocess.PIPE)
    try:
        for i in range(frames):
            img = _draw_frame(size, mode, name, title, i / fps, env[i])
            proc.stdin.write(img.tobytes() if mode == "alpha"
                             else img.convert("RGB").tobytes())
        proc.stdin.close()
    except BrokenPipeError:
        pass
    err = proc.stderr.read().decode("utf-8", "ignore")
    if proc.wait() != 0 or not out_path.exists():
        raise RuntimeError("avatar ffmpeg failed: " + err[-400:])
    return {"path": str(out_path), "mode": mode, "duration": round(dur, 3),
            "fps": fps, "size": [W, H], "frames": frames,
            "placeholder": True}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="viral-remake avatar placeholder")
    ap.add_argument("--audio", required=True)
    ap.add_argument("--out", default="output/avatar.mp4")
    ap.add_argument("--name", default="Muse")
    ap.add_argument("--title", default="")
    ap.add_argument("--duration", type=float)
    ap.add_argument("--size", type=int, default=480)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--mode", choices=["pip", "greenscreen", "alpha"])
    ap.add_argument("--no-audio", action="store_true")
    a = ap.parse_args()
    print(json.dumps(render_avatar(a.audio, a.out, a.name, a.title,
                                   a.duration, (a.size, a.size), a.fps,
                                   a.mode, not a.no_audio),
                     ensure_ascii=False))
