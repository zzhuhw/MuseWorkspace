#!/usr/bin/env python3
"""Viral Remake v2 (professional grade): reference -> 5-scene storyboard ->
HyperFrames/GSAP HTML composition (editable) -> animated MP4.

Render engine: HyperFrames 0.10.51 is installed (node_modules) and the HTML
project follows its composition spec (data-composition-id/start/duration,
GSAP paused timeline). On this VM its Chrome cannot start (sandbox binary
exit 13, cache-dir permission policy, /tmp 512MB), so frames are rendered by
the equivalent built-in engine: per-frame kinetic typography / transitions /
karaoke captions composited in PIL and piped to FFmpeg, plus synthesized BGM.
Same storyboard + composition drive both paths; on a host with working
Chrome, `hyperframes render` consumes project.html directly.

Hooks: --url (yt-dlp -> Groq Whisper), --rewrite (TeleAI free pool).
Templates: neon | editorial | bold. No cloud billing, no copied assets.
"""
import argparse, html, json, math, random, re, subprocess, sys, wave
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H, FPS = 720, 1280, 30
SANS_B = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
SANS_R = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
SERIF_B = "/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc"
ROLES = [("HOOK", "钩子 · 3秒留人"), ("PAIN", "痛点 · 说中他"), ("TURN", "转折 · 新解法"),
         ("PROOF", "证据 · 可验证"), ("CTA", "行动 · 一步到位")]
try:
    from templates import TEMPLATES as _REG
except Exception:
    _REG = {}
TEMPLATES = {
    "neon":      dict(bg=[(10, 8, 36), (16, 10, 52), (8, 26, 48), (12, 34, 30), (36, 10, 30)],
                      glow=[(124, 58, 237), (236, 72, 153), (8, 145, 178), (34, 197, 94), (245, 158, 11)],
                      accent=(251, 191, 36), ink=(255, 255, 255), sub=(226, 232, 255),
                      font=SANS_B, dark=True),
    "editorial": dict(bg=[(246, 241, 231)] * 5, glow=[(220, 38, 38), (37, 99, 235), (217, 119, 6),
                      (22, 163, 74), (190, 24, 93)], accent=(220, 38, 38), ink=(24, 20, 16),
                      sub=(80, 72, 60), font=SERIF_B, dark=False),
    "bold":      dict(bg=[(12, 12, 12)] * 5, glow=[(250, 204, 21)] * 5, accent=(250, 204, 21),
                      ink=(255, 255, 255), sub=(212, 212, 212), font=SANS_B, dark=True),
}
TEMPLATES.update(_REG)
_fonts = {}
def font(path, size):
    if (path, size) not in _fonts: _fonts[(path, size)] = ImageFont.truetype(path, size)
    return _fonts[(path, size)]
def ease(t): return 1 - (1 - max(0.0, min(1.0, t))) ** 3          # easeOutCubic
def ease_back(t):
    t = max(0.0, min(1.0, t)); c = 1.70158
    return 1 + (c + 1) * (t - 1) ** 3 + c * (t - 1) ** 2

# ---------- storyboard ----------
def split_lines(text, topic):
    parts = [p.strip(" 。.!！?？\n") for p in re.split(r"[。！？!?；;\n]", text or "") if len(p.strip()) > 3]
    if len(parts) < 5:
        parts = [f"{topic}，别再用老办法了", "手动重复、效果还不稳定，时间全耗在执行上",
                 "把流程拆成结构：钩子、分镜、工程、成片", "每一步都有文件和成片证据，可改可复用",
                 "贴一条参考链接，开始复刻你的版本"]
    return parts[:5]

def analyze(topic, reference, template="neon", lines=None):
    lines = lines or split_lines(reference, topic)
    scenes, t = [], 0.0
    for i, line in enumerate(lines[:5]):
        dur = 3.0 if i in (0, 4) else 3.4
        scenes.append({"idx": i + 1, "role": ROLES[i][0], "role_label": ROLES[i][1],
                       "start": round(t, 2), "duration": dur, "headline": line[:42],
                       "subtitle": line, "visual": f"{template} 模板 · 动效排版+转场+卡拉OK字幕"})
        t += dur
    return {"topic": topic, "template": template, "format": "720x1280", "fps": FPS,
            "total_duration": round(t, 2), "scenes": scenes,
            "structure_note": "钩子-痛点-转折-证据-行动；复刻结构与节奏，不复制原作素材/文案"}

# ---------- frame rendering ----------
def wrap(draw, text, fnt, max_w):
    out, cur = [], ""
    for ch in text:
        if draw.textlength(cur + ch, font=fnt) > max_w and cur: out.append(cur); cur = ch
        else: cur += ch
    if cur: out.append(cur)
    return out

_bg_cache = {}
def _base_img(tpl, scene_idx):
    key = (id(tpl), scene_idx % 5)
    if key not in _bg_cache:
        c = np.array(tpl["bg"][scene_idx % 5], np.float32)
        yy = np.linspace(0, 1, H)[:, None, None]
        base = np.broadcast_to(c * (1.06 - 0.28 * yy) if tpl["dark"] else c * (1.0 - 0.05 * yy), (H, W, 3))
        img = Image.fromarray(np.clip(base, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
        d = ImageDraw.Draw(img, "RGBA")
        dot = (255, 255, 255, 26) if tpl["dark"] else (0, 0, 0, 22)
        for gy in range(20, H, 44):
            for gx in range(28, W, 44): d.ellipse([gx, gy, gx + 3, gy + 3], fill=dot)
        _bg_cache[key] = img
    return _bg_cache[key].copy()

def background(tpl, scene_idx, t):
    img = _base_img(tpl, scene_idx)
    glow = Image.new("RGBA", (W // 2, H // 2), (0, 0, 0, 0)); gd = ImageDraw.Draw(glow)
    for k in range(3):
        col = tpl["glow"][(scene_idx + k) % 5]
        cx = (W * (0.82 - 0.55 * k) + 46 * math.sin(t * 0.7 + k * 2.1)) / 2
        cy = (H * (0.14 + 0.34 * k) + 40 * math.cos(t * 0.55 + k * 1.7)) / 2
        r = (300 - 55 * k) / 2
        gd.ellipse([cx - r, cy - r, cx + r, cy + r], fill=col + (86 if tpl["dark"] else 44,))
    img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(45)).resize((W, H)))
    d = ImageDraw.Draw(img, "RGBA")
    # diagonal sheen sweep
    sx = (t * 260) % (W + 700) - 350
    sheen = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(sheen).polygon([(sx, 0), (sx + 130, 0), (sx - 270, H), (sx - 400, H)],
              fill=(255, 255, 255, 16 if tpl["dark"] else 30))
    img.alpha_composite(sheen)
    return img

def draw_scene(board, scene, local_t, global_t):
    tpl = TEMPLATES[board["template"]]; idx = scene["idx"] - 1; dur = scene["duration"]
    img = background(tpl, idx, global_t)
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay, "RGBA")
    accent, ink, sub = tpl["accent"], tpl["ink"], tpl["sub"]
    enter = ease(local_t / 0.45)                      # scene entrance
    exit_t = ease((dur - local_t) / 0.3) if local_t > dur - 0.3 else 1.0
    slide = int((1 - enter) * 90)
    # watermark index
    wf = font(SANS_B, 300)
    d.text((W - 330 + slide, 120), f"{scene['idx']:02d}", font=wf,
           fill=accent + (34 if tpl["dark"] else 30,))
    # kicker pill (pop)
    pop = ease_back(local_t / 0.4)
    label = scene["role_label"]; kf = font(SANS_B, 27)
    kw = d.textlength(label, font=kf) + 76
    px, py = 52 + slide, 86
    d.rounded_rectangle([px, py, px + max(54, kw * pop), py + 54], 27,
                        fill=(0, 0, 0, 110) if tpl["dark"] else (24, 20, 16, 235))
    d.ellipse([px + 22, py + 19, px + 38, py + 35], fill=accent + (255,))
    if pop > 0.7: d.text((px + 50, py + 12), label, font=kf, fill=(255, 255, 255, 255))
    d.text((W - 150, 96), f"{scene['idx']:02d}/{len(board['scenes']):02d}",
           font=font(SANS_B, 30), fill=accent + (255,))
    # headline: kinetic char stagger
    size = 76 if board["template"] == "bold" else 68
    hf = font(tpl["font"], size)
    lines = wrap(d, scene["headline"], hf, W - 116)[:4]
    y0 = 400 - len(lines) * (size // 2 + 12)
    char_i = 0
    for li, line in enumerate(lines):
        x = 58 + slide
        for ch in line:
            ct = ease((local_t - 0.12 - char_i * 0.045) / 0.38)
            if ct > 0:
                rise = int((1 - ct) * 46)
                d.text((x, y0 + li * (size + 24) + rise), ch, font=hf,
                       fill=ink + (int(255 * ct * exit_t),),
                       stroke_width=2 if tpl["dark"] else 0, stroke_fill=(0, 0, 0, 110))
            x += d.textlength(ch, font=hf); char_i += 1
    # accent underline sweep
    uw = ease((local_t - 0.55) / 0.5) * 190
    uy = y0 + len(lines) * (size + 24) + 26
    if uw > 2: d.rounded_rectangle([60 + slide, uy, 60 + slide + uw, uy + 13], 6, fill=accent + (255,))
    # subtitle (static small) + karaoke caption bar
    sf = font(SANS_R, 31)
    for i, ln in enumerate(wrap(d, scene["subtitle"], sf, W - 140)[:2]):
        d.text((60 + slide, uy + 44 + i * 46), ln, font=sf, fill=sub + (int(235 * exit_t),))
    cap = scene["subtitle"]; cf = font(SANS_B, 38)
    cap_lines = wrap(d, cap, cf, W - 170)[:2]
    box_h = 56 + len(cap_lines) * 54
    by = H - 196 - box_h
    d.rounded_rectangle([44, by, W - 44, by + box_h], 22, fill=(0, 0, 0, 168))
    total_chars = max(1, sum(len(l) for l in cap_lines))
    spoken = int(total_chars * max(0.0, min(1.0, (local_t - 0.25) / (dur - 0.7))))
    seen = 0
    for li, line in enumerate(cap_lines):
        x = 72; ly = by + 26 + li * 54
        for ch in line:
            col = accent if seen < spoken else (255, 255, 255)
            d.text((x, ly), ch, font=cf, fill=col + (255,))
            x += d.textlength(ch, font=cf); seen += 1
    # global progress bar + scene ticks
    total = board["total_duration"]; prog = global_t / total
    d.rounded_rectangle([48, H - 74, W - 48, H - 60], 7,
                        fill=(255, 255, 255, 60) if tpl["dark"] else (0, 0, 0, 50))
    d.rounded_rectangle([48, H - 74, 48 + max(16,(W - 96) * prog), H - 60], 6, fill=accent + (255,))
    for s in board["scenes"][1:]:
        tx = 48 + (W - 96) * s["start"] / total
        d.rectangle([tx - 2, H - 80, tx + 2, H - 54], fill=ink + (200,))
    # transition flash/wipe at scene head
    if local_t < 0.22 and scene["idx"] > 1:
        a = int(120 * (1 - local_t / 0.22))
        d.rectangle([0, 0, W, H], fill=(255, 255, 255, a))
    img.alpha_composite(overlay)
    return img.convert("RGB")

# ---------- BGM synthesis ----------
def synth_bgm(path, duration):
    sr = 44100; n = int(sr * duration); t = np.arange(n) / sr
    chords = [[220.0, 261.63, 329.63], [174.61, 220.0, 261.63],
              [196.0, 246.94, 293.66], [164.81, 220.0, 261.63]]  # Am F G Am-ish pad
    audio = np.zeros(n, np.float32); bar = duration / 4
    for i, chord in enumerate(chords * 2):
        seg = (t >= i * bar / 2) & (t < (i + 1) * bar / 2)
        env = np.sin(np.pi * np.clip((t - i * bar / 2) / (bar / 2), 0, 1)) ** 1.5
        for f in chord:
            audio += seg * env * (0.10 * np.sin(2 * np.pi * f * t) +
                                  0.04 * np.sin(2 * np.pi * f * 2 * t))
    beat = 0.5  # 120bpm
    rng = np.random.default_rng(7)
    for b in np.arange(0, duration, beat):
        s0 = int(b * sr); ln = int(0.16 * sr)
        tt = np.arange(ln) / sr
        kick = 0.5 * np.sin(2 * np.pi * (120 - 60 * tt / 0.16) * tt) * np.exp(-tt * 22)
        audio[s0:s0 + ln] += kick[:max(0, n - s0)]
        h0 = int((b + beat / 2) * sr); hl = int(0.05 * sr)
        if h0 + hl < n:
            audio[h0:h0 + hl] += 0.08 * rng.standard_normal(hl) * np.exp(-np.arange(hl) / sr * 90)
    fade = np.minimum(1, np.minimum(t / 0.4, (duration - t) / 0.8))
    audio = np.clip(audio * fade, -0.95, 0.95)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(sr)
        wf.writeframes((audio * 32767).astype(np.int16).tobytes())
    return path

# ---------- render ----------
def render(board, outdir, bgm=True, voice_wav=None, avatar=False):
    outdir = Path(outdir); work = outdir / "_work"; work.mkdir(parents=True, exist_ok=True)
    total = board["total_duration"]; frames = int(total * FPS)
    silent = work / "silent.mp4"
    proc = subprocess.Popen(
        ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
         "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-an", "-c:v", "libx264",
         "-preset", "veryfast", "-crf", "18", "-threads", "2", "-pix_fmt", "yuv420p", str(silent)],
        stdin=subprocess.PIPE, stderr=open(work/"ffmpeg.log","wb"))
    scenes = board["scenes"]
    for fi in range(frames):
        gt = fi / FPS
        scene = next((s for s in scenes if s["start"] <= gt < s["start"] + s["duration"]), scenes[-1])
        frame = draw_scene(board, scene, gt - scene["start"], gt)
        proc.stdin.write(frame.tobytes())
    proc.stdin.close(); proc.wait()
    if proc.returncode or silent.stat().st_size < 10000: raise RuntimeError("ffmpeg render failed: "+(work/"ffmpeg.log").read_text(errors="ignore")[-400:])
    mp4 = outdir / "final.mp4"
    inputs=["-i",str(silent)]; filters=[]; amap=None
    if bgm:
        wav = synth_bgm(work / "bgm.wav", total); inputs+=["-i",str(wav)]
    if voice_wav: inputs+=["-i",str(voice_wav)]
    if bgm and voice_wav:
        filters=["-filter_complex","[1:a]volume=0.35[bg];[2:a]volume=1.0[vo];[bg][vo]amix=inputs=2:duration=first:dropout_transition=0[a]","-map","0:v","-map","[a]"]
    elif bgm or voice_wav:
        filters=["-map","0:v","-map","1:a"]
    if filters:
        subprocess.run(["ffmpeg","-y","-v","error",*inputs,*filters,"-c:v","copy","-c:a","aac","-b:a","160k","-shortest",str(mp4)],check=True)
    else:
        silent.replace(mp4)
    if avatar and voice_wav:
        sys.path.insert(0,str(Path(__file__).parent))
        from avatar import render_avatar
        av=render_avatar(voice_wav, work/"avatar.mp4", duration=total); av=av["path"] if isinstance(av,dict) else av
        tmp=work/"with-avatar.mp4"
        subprocess.run(["ffmpeg","-y","-v","error","-i",str(mp4),"-i",str(av),
          "-filter_complex","[1:v]scale=240:240[av];[0:v][av]overlay=W-w-36:H-h-210[v]",
          "-map","[v]","-map","0:a","-c:v","libx264","-preset","veryfast","-crf","18","-c:a","copy","-shortest",str(tmp)],check=True)
        tmp.replace(mp4)
    # contact sheet: mid-scene frames
    thumbs = []
    for s in scenes:
        thumbs.append(draw_scene(board, s, s["duration"] * 0.62, s["start"] + s["duration"] * 0.62)
                      .resize((288, 512)))
    sheet = Image.new("RGB", (288 * len(thumbs) + 16 * (len(thumbs) + 1), 544), (18, 18, 24))
    for i, th in enumerate(thumbs): sheet.paste(th, (16 + i * 304, 16))
    sheet.save(outdir / "contact-sheet.png")
    return mp4

# ---------- HyperFrames/GSAP composition ----------
def html_project(board, outdir):
    tpl = TEMPLATES[board["template"]]
    accent = "#%02x%02x%02x" % tpl["accent"]
    secs, tweens = [], []
    for s in board["scenes"]:
        secs.append(
            f'<section class="scene clip" id="scene{s["idx"]}" data-start="{s["start"]}" '
            f'data-duration="{s["duration"]}" data-track-index="0">'
            f'<p class="kicker">{html.escape(s["role_label"])}</p>'
            f'<h2>{html.escape(s["headline"])}</h2><p class="sub">{html.escape(s["subtitle"])}</p>'
            f'<div class="caption">{html.escape(s["subtitle"])}</div></section>')
        tweens.append(
            f'tl.fromTo("#scene{s["idx"]}",{{opacity:0,x:90}},{{opacity:1,x:0,duration:.45,ease:"power3.out"}},{s["start"]});'
            f'tl.fromTo("#scene{s["idx"]} h2",{{opacity:0,y:46}},{{opacity:1,y:0,duration:.5,ease:"power3.out"}},{s["start"]+0.12});'
            f'tl.to("#scene{s["idx"]}",{{opacity:0,duration:.3}},{s["start"]+s["duration"]-0.3});')
    doc = f"""<!doctype html><html lang="zh"><head><meta charset="utf-8">
<meta name="viewport" content="width={W}, height={H}">
<title>{html.escape(board['topic'])} · HyperFrames 工程</title>
<script src="https://cdn.jsdelivr.net/npm/gsap@3.15.0/dist/gsap.min.js"></script>
<style>*{{margin:0;box-sizing:border-box}}body{{background:#0b0b12;color:#fff;
font-family:"Noto Sans CJK SC",system-ui;width:{W}px;height:{H}px;overflow:hidden}}
#root{{position:relative;width:100%;height:100%}}
.scene{{position:absolute;inset:0;padding:96px 58px;background:linear-gradient(155deg,#141033,#3b1470 55%,#0b2a44);
display:flex;flex-direction:column;justify-content:center}}
.kicker{{color:{accent};font-weight:800;letter-spacing:.08em}}h2{{font-size:68px;line-height:1.32;margin:28px 0}}
.sub{{font-size:31px;opacity:.85;line-height:1.55}}
.caption{{position:absolute;left:44px;right:44px;bottom:120px;background:rgba(0,0,0,.66);
border-radius:22px;padding:24px 28px;font-size:38px;font-weight:700}}
#progress{{position:absolute;left:48px;right:48px;bottom:60px;height:14px;border-radius:7px;background:rgba(255,255,255,.25)}}
#bar{{height:100%;width:0;border-radius:7px;background:{accent}}}</style></head><body>
<div id="root" data-composition-id="main" data-start="0" data-duration="{board['total_duration']}"
 data-width="{W}" data-height="{H}" data-fps="{FPS}">
{''.join(secs)}<div id="progress"><div id="bar"></div></div></div>
<script>const tl=gsap.timeline({{paused:true}});
{''.join(tweens)}
tl.fromTo("#bar",{{width:"0%"}},{{width:"100%",duration:{board['total_duration']},ease:"none"}},0);
window.__timelines=window.__timelines||{{}};window.__timelines["main"]=tl;tl.seek(0);</script>
</body></html>"""
    p = Path(outdir) / "project.html"; p.write_text(doc, encoding="utf-8"); return p

def run(topic, reference, outdir, template="neon", lines=None, bgm=True, tts=False, voice="zh-CN-XiaoxiaoNeural", avatar=False, carousel=False, scenes_override=None):
    outdir = Path(outdir).resolve(); outdir.mkdir(parents=True, exist_ok=True)
    board = analyze(topic, reference, template, lines)
    if scenes_override:
        board["scenes"]=scenes_override; t=0
        for sc in board["scenes"]: sc["start"]=round(t,2); t+=sc["duration"]
        board["total_duration"]=round(t,2)
    voice_wav=None; tts_info=None
    if tts:
        sys.path.insert(0,str(Path(__file__).parent))
        from tts import synth_scenes
        # first pass to measure, stretch scenes to fit voice (cap 9s)
        tts_info=synth_scenes(board["scenes"], outdir/"_work"/"tts", voice=voice)
        stretched=False
        for sc,info in zip(board["scenes"], tts_info.get("scenes",[])):
            need=info.get("speech_duration") or 0
            if need and need+0.3>sc["duration"] and sc["duration"]<9:
                sc["duration"]=round(min(9,need+0.3),2); stretched=True
        if stretched:
            t=0
            for sc in board["scenes"]: sc["start"]=round(t,2); t+=sc["duration"]
            board["total_duration"]=round(t,2)
            tts_info=synth_scenes(board["scenes"], outdir/"_work"/"tts", voice=voice)
        voice_wav=tts_info.get("timeline") or tts_info.get("timeline_wav")
    (outdir / "storyboard.json").write_text(json.dumps(board, ensure_ascii=False, indent=2), encoding="utf-8")
    proj = html_project(board, outdir); mp4 = render(board, outdir, bgm, voice_wav, avatar)
    return {"storyboard": str(outdir / "storyboard.json"), "project_html": str(proj),
            "mp4": str(mp4), "contact_sheet": str(outdir / "contact-sheet.png"),
            "duration": board["total_duration"], "scenes": len(board["scenes"]),
            "template": template, "tts": tts_info, "avatar": avatar,
            "carousel": __import__("carousel").render(board, outdir/"carousel") if carousel else None,
            "engine": "builtin-kinetic (HyperFrames composition compatible)"}

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--topic", required=True)
    ap.add_argument("--reference-text", default=""); ap.add_argument("--reference-text-file")
    ap.add_argument("--url", help="reference video URL: yt-dlp fetch + Groq Whisper")
    ap.add_argument("--rewrite", action="store_true", help="free-model rewrite of structure")
    ap.add_argument("--template", default="neon", choices=list(TEMPLATES))
    ap.add_argument("--no-bgm", action="store_true"); ap.add_argument("--tts", action="store_true")
    ap.add_argument("--voice", default="zh-CN-XiaoxiaoNeural"); ap.add_argument("--avatar", action="store_true")
    ap.add_argument("--carousel", action="store_true")
    ap.add_argument("--out", required=True); a = ap.parse_args()
    ref = Path(a.reference_text_file).read_text(encoding="utf-8") if a.reference_text_file else a.reference_text
    lines = None
    if a.url:
        sys.path.insert(0, str(Path(__file__).parent))
        from fetch import fetch_audio, transcribe
        audio = fetch_audio(a.url, Path(a.out) / "_work" / "fetch")
        ref = transcribe(audio)
        Path(a.out).mkdir(parents=True, exist_ok=True)
        (Path(a.out) / "transcript.txt").write_text(ref, encoding="utf-8")
    if a.rewrite:
        sys.path.insert(0, str(Path(__file__).parent))
        from fetch import rewrite
        lines = rewrite(a.topic, ref)
        print("rewrite:", "ok" if lines else "fallback-rule", file=sys.stderr)
    print(json.dumps(run(a.topic, ref, Path(a.out), a.template, lines, not a.no_bgm, a.tts, a.voice, a.avatar, a.carousel), default=str,
                     ensure_ascii=False))
