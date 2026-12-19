#!/usr/bin/env python3
"""Carousel (图文) remake export — original MIT implementation.
Equivalent-feature replacement for reference product's image-text mode:
storyboard.json -> cover slide + per-scene PNGs (3:4 / 1:1 / 9:16 / 16:9)
with page dots + contact sheet. No third-party code/assets. Palettes come
from the pipeline/templates.py registry (75 templates) when present; the
built-in PALETTES below are the fallback/extra set (sunset/mint/grape/
mono/ocean) and keep neon/editorial/bold working standalone.

    render(board, outdir, fmt="3:4", cover=True) -> [slide paths...]
    Cover is slide-00.png (topic title, scene count, swipe hint, dots);
    content slides are slide-01..NN.png. contact-sheet.png is written
    alongside but not included in the returned list.
"""
import argparse, json, math, sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    from templates import TEMPLATES as _REGISTRY
except Exception:  # registry absent/broken -> built-in palettes only
    _REGISTRY = {}

SIZES = {"3:4": (1080, 1440), "1:1": (1080, 1080),
         "9:16": (1080, 1920), "16:9": (1920, 1080)}
B = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
R = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
SERIF_B = "/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc"

# bg / glow(per-scene cycle) / accent / ink / sub / dark / headline font
PALETTES = {
    "neon":      dict(bg=(14, 10, 40), accent=(251, 191, 36),
                      ink=(255, 255, 255), sub=(226, 232, 255), dark=True,
                      font=B, glow=[(124, 58, 237), (236, 72, 153),
                                    (8, 145, 178), (34, 197, 94), (245, 158, 11)]),
    "editorial": dict(bg=(246, 241, 231), accent=(220, 38, 38),
                      ink=(24, 20, 16), sub=(80, 72, 60), dark=False,
                      font=SERIF_B, glow=[(220, 38, 38), (37, 99, 235),
                                          (217, 119, 6), (22, 163, 74), (190, 24, 93)]),
    "bold":      dict(bg=(12, 12, 12), accent=(250, 204, 21),
                      ink=(255, 255, 255), sub=(212, 212, 212), dark=True,
                      font=B, glow=[(250, 204, 21)] * 5),
    "sunset":    dict(bg=(43, 16, 54), accent=(255, 176, 66),
                      ink=(255, 244, 230), sub=(255, 205, 180), dark=True,
                      font=B, glow=[(249, 115, 22), (236, 72, 153),
                                    (168, 85, 247), (244, 63, 94), (245, 158, 11)]),
    "mint":      dict(bg=(232, 248, 240), accent=(5, 150, 105),
                      ink=(12, 40, 32), sub=(52, 92, 78), dark=False,
                      font=B, glow=[(16, 185, 129), (20, 184, 166),
                                    (132, 204, 22), (6, 182, 212), (34, 197, 94)]),
    "grape":     dict(bg=(250, 245, 255), accent=(124, 58, 237),
                      ink=(46, 16, 101), sub=(100, 80, 140), dark=False,
                      font=SERIF_B, glow=[(167, 139, 250), (196, 181, 253),
                                          (240, 171, 252), (147, 197, 253), (253, 186, 116)]),
    "mono":      dict(bg=(250, 250, 250), accent=(17, 17, 17),
                      ink=(17, 17, 17), sub=(90, 90, 90), dark=False,
                      font=B, glow=[(17, 17, 17)] * 5),
    "ocean":     dict(bg=(4, 32, 56), accent=(56, 189, 248),
                      ink=(240, 249, 255), sub=(186, 230, 253), dark=True,
                      font=B, glow=[(2, 132, 199), (8, 145, 178),
                                    (37, 99, 235), (13, 148, 136), (79, 70, 229)]),
}
ROLE_HINT = {"HOOK": "先用一句话留住人", "PAIN": "说中他的真实处境",
             "TURN": "给出新的解法", "PROOF": "拿得出可验证的证据",
             "CTA": "只留一个下一步动作"}


def wrap(d, text, f, mw):
    out, cur = [], ""
    for ch in text:
        if d.textlength(cur + ch, font=f) > mw and cur:
            out.append(cur); cur = ch
        else:
            cur += ch
    if cur:
        out.append(cur)
    return out


def _fit(d, text, font_path, max_w, start, max_lines):
    """Largest size <= start whose wrapped lines fit max_lines."""
    size = start
    while size > 34:
        f = ImageFont.truetype(font_path, size)
        lines = wrap(d, text, f, max_w)
        if len(lines) <= max_lines:
            return f, lines, size
        size -= 6
    f = ImageFont.truetype(font_path, size)
    return f, wrap(d, text, f, max_w)[:max_lines], size


def known_templates():
    return sorted(set(_REGISTRY) | set(PALETTES))


def _palette(name):
    """Registry first (bg may be a per-scene list), then built-ins."""
    pal = _REGISTRY.get(name) or PALETTES.get(name) or PALETTES["neon"]
    return pal


def _scene_bg(pal, idx):
    bg = pal["bg"]
    return bg[idx % len(bg)] if isinstance(bg, (list, tuple)) and \
        bg and isinstance(bg[0], (list, tuple)) else bg


def _bg(W, H, pal, idx):
    img = Image.new("RGB", (W, H), _scene_bg(pal, idx))
    d = ImageDraw.Draw(img, "RGBA")
    glow = pal["glow"][idx % len(pal["glow"])]
    a = 110 if pal["dark"] else 52
    d.ellipse([-W * 0.38, H * 0.58, W * 0.52, H * 1.28], fill=glow + (a,))
    d.ellipse([W * 0.62, -H * 0.30, W * 1.38, H * 0.34], fill=glow + (a - 28,))
    # faint dot grid, top-left
    dot = (255, 255, 255, 46) if pal["dark"] else (0, 0, 0, 34)
    step = max(34, W // 26)
    for gx in range(step, step * 6, step):
        for gy in range(step, step * 4, step):
            d.ellipse([gx, gy, gx + 7, gy + 7], fill=dot)
    return img, d


def _dots(d, W, H, total, active, pal, s):
    """Page dots centered near the bottom; active dot is an accent pill."""
    r, spacing = 9 * s, 26 * s
    widths = [(44 * s if i == active else 2 * r) for i in range(total)]
    x = (W - (sum(widths) + spacing * (total - 1))) / 2
    y = H - 64 * s
    idle = (255, 255, 255, 90) if pal["dark"] else (0, 0, 0, 70)
    for i, w in enumerate(widths):
        fill = pal["accent"] + (255,) if i == active else idle
        d.rounded_rectangle([x, y - r, x + w, y + r], radius=r, fill=fill)
        x += w + spacing


def _chip(d, x, y, text, pal, s, filled=False):
    f = ImageFont.truetype(B, int(36 * s))
    w = d.textlength(text, font=f) + 56 * s
    if filled:
        d.rounded_rectangle([x, y, x + w, y + 64 * s], radius=32 * s,
                            fill=pal["accent"] + (255,))
        ink = (20, 16, 8) if pal["dark"] else (255, 255, 255)
    else:
        d.rounded_rectangle([x, y, x + w, y + 64 * s], radius=32 * s,
                            outline=pal["accent"] + (255,), width=max(2, int(3 * s)))
        ink = pal["accent"]
    d.text((x + 28 * s, y + 10 * s), text, font=f, fill=ink + (255,))
    return w


def _cover(board, W, H, pal, total):
    s = min(W, H) / 1080.0
    img, d = _bg(W, H, pal, 0)
    topic = board.get("topic") or board["scenes"][0]["headline"]
    _chip(d, 72 * s, 84 * s, "爆款复刻 · 图文版", pal, s, filled=True)
    f, lines, size = _fit(d, topic, pal["font"], W - 160 * s,
                          int(118 * s), 3 if H >= W else 2)
    y = H * (0.30 if H >= W else 0.26)
    for line in lines:
        d.text((80 * s, y), line, font=f, fill=pal["ink"] + (255,))
        y += size * 1.28
    d.rounded_rectangle([84 * s, y + 26 * s, 84 * s + 150 * s, y + 40 * s],
                        radius=7 * s, fill=pal["accent"] + (255,))
    sub = board["scenes"][0]["headline"] if board.get("topic") else \
        "钩子 · 痛点 · 转折 · 证据 · 行动"
    sf = ImageFont.truetype(R, int(44 * s))
    y += 84 * s
    for line in wrap(d, sub, sf, W - 180 * s)[:2]:
        d.text((80 * s, y), line, font=sf, fill=pal["sub"] + (255,))
        y += 64 * s
    hint = f"共 {total} 页 · 左滑看全部 →"
    hf = ImageFont.truetype(B, int(38 * s))
    d.text((80 * s, H - 150 * s), hint, font=hf, fill=pal["accent"] + (255,))
    _dots(d, W, H, total, 0, pal, s)
    return img


def _slide(board, scene, i, total, W, H, pal):
    s = min(W, H) / 1080.0
    img, d = _bg(W, H, pal, i - 1)
    # ghost scene number
    gf = ImageFont.truetype(B, int(300 * s))
    # PIL text ignores alpha blending: pre-mix ink into bg for the ghost
    bgc = _scene_bg(pal, i - 1)
    ghost = tuple(int(bgc[k] + (pal["ink"][k] - bgc[k]) * 0.16)
                  for k in range(3)) + (255,)
    num = f"{i:02d}"
    d.text((W - d.textlength(num, font=gf) - 40 * s, 70 * s), num,
           font=gf, fill=ghost)
    _chip(d, 72 * s, 84 * s, scene.get("role_label", scene.get("role", "")),
          pal, s)
    idx_f = ImageFont.truetype(B, int(40 * s))
    idx = f"{i} / {total - 1}"
    d.text((W - d.textlength(idx, font=idx_f) - 72 * s, 96 * s), idx,
           font=idx_f, fill=pal["sub"] + (255,))
    f, lines, size = _fit(d, scene["headline"], pal["font"], W - 160 * s,
                          int(84 * s), 4 if H >= W else 3)
    y = H * (0.32 if H >= W else 0.30)
    for line in lines:
        d.text((80 * s, y), line, font=f, fill=pal["ink"] + (255,))
        y += size * 1.32
    d.rounded_rectangle([84 * s, y + 24 * s, 84 * s + 110 * s, y + 36 * s],
                        radius=6 * s, fill=pal["accent"] + (255,))
    sub = (scene.get("subtitle") or "").strip()
    if sub == scene["headline"].strip():  # storyboard often duplicates it
        sub = ROLE_HINT.get(scene.get("role", ""), "")
    if sub:
        sf = ImageFont.truetype(R, int(42 * s))
        y += 76 * s
        for line in wrap(d, sub, sf, W - 180 * s)[:3]:
            d.text((80 * s, y), line, font=sf, fill=pal["sub"] + (255,))
            y += 62 * s
    if board.get("topic"):
        tf = ImageFont.truetype(R, int(30 * s))
        d.text((80 * s, H - 118 * s), board["topic"], font=tf,
               fill=pal["sub"] + (200,))
    _dots(d, W, H, total, i, pal, s)
    return img


def render(board, outdir, fmt="3:4", cover=True):
    W, H = SIZES[fmt]
    pal = _palette(board.get("template", "neon"))
    outdir = Path(outdir); outdir.mkdir(parents=True, exist_ok=True)
    scenes = board["scenes"]
    total = len(scenes) + (1 if cover else 0)
    files, imgs = [], []
    if cover:
        img = _cover(board, W, H, pal, total)
        p = outdir / "slide-00.png"; img.save(p)
        files.append(str(p)); imgs.append(img)
    for i, scene in enumerate(scenes, 1):
        img = _slide(board, scene, i, total, W, H, pal)
        p = outdir / f"slide-{i:02d}.png"; img.save(p)
        files.append(str(p)); imgs.append(img)
    # contact sheet (not part of the returned slide list)
    cols = min(len(imgs), 3)
    rows = math.ceil(len(imgs) / cols)
    tw = 360; th = int(tw * H / W)
    sheet = Image.new("RGB", (cols * tw + (cols + 1) * 16,
                              rows * th + (rows + 1) * 16), (24, 24, 28))
    for k, img in enumerate(imgs):
        sheet.paste(img.resize((tw, th)),
                    (16 + (k % cols) * (tw + 16), 16 + (k // cols) * (th + 16)))
    sheet.save(outdir / "contact-sheet.png")
    return files


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--storyboard", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--format", default="3:4", choices=list(SIZES))
    ap.add_argument("--template",
                    help="override storyboard template (registry slug or "
                         "built-in: " + "/".join(sorted(PALETTES)) + ")")
    ap.add_argument("--no-cover", action="store_true")
    a = ap.parse_args()
    board = json.loads(Path(a.storyboard).read_text(encoding="utf-8"))
    if a.template:
        if a.template not in known_templates():
            ap.error(f"unknown template {a.template!r}; "
                     f"{len(known_templates())} known, e.g. "
                     + ", ".join(known_templates()[:6]))
        board["template"] = a.template
    print(json.dumps({"slides": render(board, a.out, a.format,
                                       cover=not a.no_cover),
                      "format": a.format, "template": board.get("template")},
                     ensure_ascii=False))
