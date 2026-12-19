#!/usr/bin/env python3
"""Parameterized template registry for Viral Remake (own MIT code, self-use).

Generates 60+ templates from 18 hand-tuned palettes x 4 layout variants,
plus the 3 legacy templates (neon / editorial / bold) kept byte-compatible
with pipeline/viral_remake.py so the parent can swap its TEMPLATES dict for
this registry without touching render code.

Entry shape (superset of viral_remake.TEMPLATES entries):
    bg:     list[5] of (r, g, b) tuples   -- per-scene background
    glow:   list[5] of (r, g, b) tuples   -- per-scene glow colour
    accent: (r, g, b) tuple
    ink:    (r, g, b) tuple               -- headline colour
    sub:    (r, g, b) tuple               -- subtitle colour
    font:   str path to a font file that exists on this host (fallback chain)
    dark:   bool
    name / category: str metadata
    layout: dict(headline_size, align, kicker_style, progress_style, margin)
    + the layout keys flattened onto the entry for convenience
    font_name: logical font key (sans_b / serif_b / mono_b / ...)

Usage:
    from templates import TEMPLATES, list_templates, get_template
    tpl = TEMPLATES["neon-violet-poster"]          # drop-in for render code
    meta = list_templates(category="tech", dark=True)   # UI-friendly dicts
"""
from __future__ import annotations

import colorsys
import os

# ---------------------------------------------------------------- fonts ----
# Logical font -> candidate paths, first existing wins. CJK faces first so
# Chinese headlines never fall back to a Latin-only face when avoidable.
_FONT_CANDIDATES = {
    "sans_b": [
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ],
    "sans_r": [
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ],
    "serif_b": [
        "/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf",
    ],
    "serif_r": [
        "/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf",
    ],
    "mono_b": [
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationMono-Bold.ttf",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    ],
}


def resolve_font(logical: str) -> str:
    """Return the first existing path for a logical font key."""
    for path in _FONT_CANDIDATES.get(logical, _FONT_CANDIDATES["sans_b"]):
        if os.path.exists(path):
            return path
    # Nothing on disk (foreign host): return the preferred path anyway so
    # the failure is loud at render time, not silent here.
    return _FONT_CANDIDATES.get(logical, _FONT_CANDIDATES["sans_b"])[0]


FONTS = {key: resolve_font(key) for key in _FONT_CANDIDATES}
SANS_B, SANS_R = FONTS["sans_b"], FONTS["sans_r"]
SERIF_B, SERIF_R = FONTS["serif_b"], FONTS["serif_r"]

# ------------------------------------------------------------- colour math --
RGB = tuple  # (r, g, b), each 0-255


def _clamp(v: float) -> int:
    return max(0, min(255, round(v)))


def shade(rgb, factor: float):
    """Scale lightness in HLS space (factor >1 lighter, <1 darker)."""
    r, g, b = (c / 255 for c in rgb)
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    r, g, b = colorsys.hls_to_rgb(h, max(0.0, min(1.0, l * factor)), s)
    return (_clamp(r * 255), _clamp(g * 255), _clamp(b * 255))


def rotate_hue(rgb, degrees: float):
    r, g, b = (c / 255 for c in rgb)
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    r, g, b = colorsys.hls_to_rgb((h + degrees / 360.0) % 1.0, l, s)
    return (_clamp(r * 255), _clamp(g * 255), _clamp(b * 255))


def hex_of(rgb) -> str:
    return "#%02x%02x%02x" % tuple(rgb)


# ---------------------------------------------------------------- layouts ---
# headline_size is px at the 720x1280 canvas viral_remake renders.
LAYOUTS = {
    "classic": dict(headline_size=72, align="left", kicker_style="pill",
                    progress_style="bar", margin=60, font=None),
    "center": dict(headline_size=80, align="center", kicker_style="tag",
                   progress_style="dots", margin=72, font="sans_b"),
    "magazine": dict(headline_size=62, align="left", kicker_style="underline",
                     progress_style="thin", margin=64, font="serif_b"),
    "poster": dict(headline_size=94, align="left", kicker_style="outline",
                   progress_style="segments", margin=52, font="sans_b"),
}

# --------------------------------------------------------------- palettes ---
# slug, display name, category, dark, bg_base, accent, ink, sub, font pref.
# bg[5] is derived by shading bg_base per scene; glow[5] by rotating the
# accent hue, so every palette stays internally harmonious.
_PALETTES = [
    # ---- dark ----
    ("neon-violet", "霓虹紫", "tech", True, (12, 9, 38), (167, 139, 250),
     (255, 255, 255), (221, 214, 254), "sans_b"),
    ("midnight-blue", "午夜蓝", "tech", True, (7, 17, 40), (56, 189, 248),
     (255, 255, 255), (186, 230, 253), "sans_b"),
    ("cyber-cyan", "赛博青", "tech", True, (4, 26, 30), (45, 212, 191),
     (240, 253, 250), (153, 246, 228), "mono_b"),
    ("emerald-night", "翡翠夜", "nature", True, (6, 32, 24), (52, 211, 153),
     (236, 253, 245), (167, 243, 208), "sans_b"),
    ("forest-deep", "深林", "nature", True, (14, 28, 16), (163, 230, 53),
     (247, 254, 231), (217, 249, 157), "serif_b"),
    ("crimson-noir", "绯红黑", "bold", True, (26, 6, 10), (248, 113, 113),
     (255, 241, 242), (254, 205, 211), "sans_b"),
    ("magenta-pop", "品红派对", "beauty", True, (34, 7, 32), (244, 114, 182),
     (253, 242, 248), (251, 207, 232), "sans_b"),
    ("amber-black", "琥珀黑金", "finance", True, (16, 13, 6), (250, 204, 21),
     (255, 251, 235), (253, 230, 138), "sans_b"),
    ("royal-purple", "皇家紫", "luxury", True, (24, 10, 44), (216, 180, 254),
     (250, 245, 255), (233, 213, 255), "serif_b"),
    ("slate-tech", "石板灰蓝", "minimal", True, (15, 23, 42), (148, 163, 184),
     (248, 250, 252), (203, 213, 225), "mono_b"),
    # ---- light ----
    ("editorial-cream", "编辑奶油", "editorial", False, (246, 241, 231),
     (220, 38, 38), (24, 20, 16), (80, 72, 60), "serif_b"),
    ("minimal-white", "极简白", "minimal", False, (250, 250, 249),
     (17, 24, 39), (17, 24, 39), (107, 114, 128), "sans_b"),
    ("pastel-pink", "粉彩粉", "beauty", False, (253, 242, 248),
     (219, 39, 119), (80, 7, 36), (157, 23, 77), "sans_b"),
    ("mint-fresh", "薄荷清新", "food", False, (236, 253, 245),
     (5, 150, 105), (6, 47, 36), (52, 94, 78), "sans_b"),
    ("sky-paper", "天蓝纸", "education", False, (239, 246, 255),
     (37, 99, 235), (23, 37, 84), (71, 85, 105), "sans_b"),
    ("warm-sand", "暖沙", "travel", False, (250, 243, 227),
     (217, 119, 6), (69, 26, 3), (120, 83, 45), "serif_b"),
    ("lavender-mist", "薰衣草雾", "beauty", False, (245, 243, 255),
     (124, 58, 237), (46, 16, 101), (109, 40, 217), "serif_b"),
    ("peach-glow", "蜜桃光", "food", False, (255, 247, 237),
     (234, 88, 12), (67, 20, 7), (154, 52, 18), "sans_b"),
]

_BG_FACTORS_DARK = [1.0, 1.35, 0.8, 1.2, 0.65]
_BG_FACTORS_LIGHT = [1.0, 0.97, 1.02, 0.95, 0.99]
_GLOW_ROTATIONS = [0, 55, -55, 110, -110]


def _build_entry(palette, layout_key):
    slug, name, category, dark, bg_base, accent, ink, sub, font_pref = palette
    layout = dict(LAYOUTS[layout_key])
    font_name = layout.pop("font") or font_pref
    factors = _BG_FACTORS_DARK if dark else _BG_FACTORS_LIGHT
    entry = dict(
        bg=[shade(bg_base, f) for f in factors],
        glow=[rotate_hue(accent, d) for d in _GLOW_ROTATIONS],
        accent=tuple(accent), ink=tuple(ink), sub=tuple(sub),
        font=FONTS[font_name], font_name=font_name, dark=bool(dark),
        name=f"{name}·{layout_key}", category=category,
        palette=slug, layout_name=layout_key, layout=layout,
    )
    entry.update(layout)  # headline_size / align / kicker_style / ...
    return entry


# ------------------------------------------------- legacy (exact compat) ----
_LEGACY = {
    "neon": dict(
        bg=[(10, 8, 36), (16, 10, 52), (8, 26, 48), (12, 34, 30), (36, 10, 30)],
        glow=[(124, 58, 237), (236, 72, 153), (8, 145, 178), (34, 197, 94),
              (245, 158, 11)],
        accent=(251, 191, 36), ink=(255, 255, 255), sub=(226, 232, 255),
        font=SANS_B, font_name="sans_b", dark=True,
        name="霓虹（经典）", category="tech", palette="neon",
        layout_name="classic"),
    "editorial": dict(
        bg=[(246, 241, 231)] * 5,
        glow=[(220, 38, 38), (37, 99, 235), (217, 119, 6), (22, 163, 74),
              (190, 24, 93)],
        accent=(220, 38, 38), ink=(24, 20, 16), sub=(80, 72, 60),
        font=SERIF_B, font_name="serif_b", dark=False,
        name="编辑（经典）", category="editorial", palette="editorial",
        layout_name="magazine"),
    "bold": dict(
        bg=[(12, 12, 12)] * 5, glow=[(250, 204, 21)] * 5,
        accent=(250, 204, 21), ink=(255, 255, 255), sub=(212, 212, 212),
        font=SANS_B, font_name="sans_b", dark=True,
        name="粗体黑黄（经典）", category="bold", palette="bold",
        layout_name="poster"),
}
for _entry in _LEGACY.values():
    _layout = {k: v for k, v in LAYOUTS[_entry["layout_name"]].items()
               if k != "font"}
    _entry["layout"] = _layout
    _entry.update(_layout)


def _build_registry():
    registry = dict(_LEGACY)
    for palette in _PALETTES:
        for layout_key in LAYOUTS:
            tid = f"{palette[0]}-{layout_key}"
            if tid not in registry:
                registry[tid] = _build_entry(palette, layout_key)
    return registry


TEMPLATES = _build_registry()
TEMPLATE_REGISTRY = TEMPLATES  # alias


# ------------------------------------------------------------------- API ----
def get_template(template_id: str) -> dict:
    """Return one registry entry; raises KeyError with known ids hint."""
    try:
        return TEMPLATES[template_id]
    except KeyError:
        raise KeyError(
            f"unknown template {template_id!r}; "
            f"{len(TEMPLATES)} available, e.g. {sorted(TEMPLATES)[:5]}"
        ) from None


def categories() -> list:
    return sorted({e["category"] for e in TEMPLATES.values()})


def list_templates(category: str = None, dark: bool = None) -> list:
    """UI-friendly metadata for every template (JSON-serializable).

    Colours are hex strings here; use TEMPLATES[id] for render tuples.
    """
    out = []
    for tid, e in TEMPLATES.items():
        if category is not None and e["category"] != category:
            continue
        if dark is not None and e["dark"] != dark:
            continue
        out.append(dict(
            id=tid, name=e["name"], category=e["category"], dark=e["dark"],
            palette=e["palette"], layout=e["layout_name"],
            headline_size=e["headline_size"], align=e["align"],
            kicker_style=e["kicker_style"],
            progress_style=e["progress_style"], margin=e["margin"],
            font=e["font"], font_name=e["font_name"],
            accent=hex_of(e["accent"]), ink=hex_of(e["ink"]),
            sub=hex_of(e["sub"]),
            bg=[hex_of(c) for c in e["bg"]],
            glow=[hex_of(c) for c in e["glow"]],
        ))
    return out


if __name__ == "__main__":
    meta = list_templates()
    print(f"{len(meta)} templates "
          f"({sum(m['dark'] for m in meta)} dark / "
          f"{sum(not m['dark'] for m in meta)} light), "
          f"categories={categories()}")
    for m in meta[:6]:
        print(m["id"], m["name"], m["category"], m["accent"], m["align"],
              m["headline_size"], m["kicker_style"], m["progress_style"])
