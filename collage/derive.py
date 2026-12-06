"""Measurements of the chosen materials and the composite, for the agent to look at while it decides the style.

This module measures; it does not decide. An earlier version picked the colours by maximising contrast and hue
distance, and the results were worse than the hand choices (2026-12-05): a blue point on a gold coin read as a
map pin, while the hand-picked yellow rhymed with the gold and said "this one is the valuable one". Colour in
these pictures carries meaning, and only a judgment that looks at the picture and reads the text can weigh that.

So the agent looks at the picture, reads `measure(...)`, decides, and writes one sentence of reason in
plan.json `style`. The numbers are there to catch what the eye misses (a point that vanishes at phone size,
pieces whose grain differs a lot), never to overrule a reason that comes from the text.

  measure(img, materials, scales, at, lines)   everything below in one readable dict
  grade(materials)            do the materials share one colour register?
  ground(materials)           the materials' own paper tone (only matters when the ground shows)
  grain(materials, scales)    grain each piece brings, scaled by how much it is enlarged
  accent_candidates(img, at)  pigments that rhyme with the main hue and pigments opposite it, with contrast
  line_colour(img, pts)       how light or dark the ground under a line is, and how each neutral reads there
"""
import colorsys
import numpy as np
from PIL import Image, ImageFilter

INK, PAPER = (30, 29, 27), (241, 237, 228)     # the two neutrals lines can use; ground tone may replace PAPER


def _arr(im, w=600):
    im = im.convert("RGB")
    if im.width > w:
        im = im.resize((w, max(1, round(im.height * w / im.width))), Image.LANCZOS)
    return np.asarray(im).astype(np.float32) / 255


def _lum(rgb):
    """relative luminance (WCAG) of an array or tuple in 0..1"""
    c = np.asarray(rgb, np.float32)
    c = np.where(c <= 0.03928, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    return c[..., 0] * 0.2126 + c[..., 1] * 0.7152 + c[..., 2] * 0.0722


def contrast(l1, l2):
    hi, lo = np.maximum(l1, l2), np.minimum(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


def _hsv(a):
    hsv = np.asarray(Image.fromarray((a * 255).astype(np.uint8)).convert("HSV")).astype(np.float32) / 255
    return hsv[..., 0] * 360, hsv[..., 1], hsv[..., 2]


# ---------- per material set ----------

def _stats(a):
    h, s, v = _hsv(a)
    warm = float((a[..., 0] - a[..., 2]).mean())             # >0 warm, <0 cool
    return {"sat": float(s.mean()), "lum": float(_lum(a).mean()), "warm": warm}


def grade(materials):
    """original if the materials already share one colour register, warm if they clash.
    A clash is a mix of monochrome and colour material (mean saturation < 0.12 counts as monochrome),
    or colour casts far apart (warm–cool spread > 0.2). Brightness differences are not a clash."""
    st = [_stats(_arr(m)) for m in materials]
    mono = [x["sat"] < 0.12 for x in st]
    mixed = any(mono) and not all(mono)
    cast = float(np.ptp([x["warm"] for x in st])) if len(st) > 1 else 0.0
    v = "warm" if (mixed or cast > 0.2) else "original"
    kinds = "、".join(f"{'单色' if m else '彩色'}（饱和 {x['sat']:.2f}）" for m, x in zip(mono, st))
    why = (f"素材：{kinds}；冷暖差 {cast:.2f}。" + ("单色和彩色混在一起" if mixed else "") +
           ("冷暖差超过 0.2" if cast > 0.2 else "") + (" → 统一暖调" if v == "warm" else "同一种色彩质感 → 保留原色"))
    return {"value": v, "why": why, "mixed": mixed, "cast": cast}


def ground(materials, exposed=True):
    """the ground is taken from the materials: the paper tone of prints and engravings (bright, low-saturation
    pixels), or, if the materials are mostly dark, their darkest neutral."""
    if not exposed:
        return {"value": None, "rgb": None, "why": "画面铺满，不露底，不用算"}
    tones, lums = [], []
    for m in materials:
        a = _arr(m); h, s, v = _hsv(a)
        lums.append(float(a.mean()))
        neutral = s < 0.22
        bright = neutral & (v >= np.quantile(v, 0.9))
        if bright.sum() > 200:
            tones.append(a[bright].mean(0))
    mean_l = float(np.mean(lums))
    if mean_l < 0.35:
        darks = []
        for m in materials:
            a = _arr(m); h, s, v = _hsv(a)
            d = (s < 0.3) & (v <= np.quantile(v, 0.08)); darks.append(a[d].mean(0) if d.sum() else a.reshape(-1, 3).min(0))
        c = np.clip(np.mean(darks, 0) * 1.1 + 0.03, 0, 1)
        why = f"素材平均亮度 {mean_l:.2f}，整体偏暗 → 底子取素材里最暗的中性色"
    elif tones:
        c = np.mean(tones, 0)
        c = np.clip(c * 0.6 + np.array(PAPER) / 255 * 0.4, 0, 1)      # lean towards printable paper, keep the material's tint
        why = f"素材平均亮度 {mean_l:.2f} → 底子取素材自己的纸色（最亮的低饱和像素），向纸色靠 40%"
    else:
        c = np.array(PAPER) / 255
        why = "素材里没有可取的纸色或暗部 → 纸色"
    rgb = tuple(int(x * 255) for x in c)
    return {"value": "#%02X%02X%02X" % rgb, "rgb": rgb, "why": why, "mean_lum": mean_l}


def _box(x, r):
    c = np.pad(x, ((r + 1, r), (r + 1, r)), mode="edge").cumsum(0).cumsum(1)
    k = 2 * r + 1
    return (c[k:, k:] - c[:-k, k:] - c[k:, :-k] + c[:-k, :-k]) / k ** 2


def _noise(a):
    """grain already in a material (in 0..255 units, at 1200 px wide): the Laplacian in its flattest 15%,
    divided by sqrt(20) (what white noise of std 1 gives), so edges and engraved hatching are not counted."""
    g = a.mean(-1) * 255
    lap = g[1:-1, 1:-1] * 4 - g[:-2, 1:-1] - g[2:, 1:-1] - g[1:-1, :-2] - g[1:-1, 2:]
    loc = _box(np.abs(lap), 8)
    flat = loc <= np.quantile(loc, 0.15)
    return float(lap[flat].std() / np.sqrt(20))


def placement_scale(native_size, placed_size):
    """canvas px per native px when a material (or its crop) of native_size is fitted to cover placed_size."""
    return max(placed_size[0] / native_size[0], placed_size[1] / native_size[1])


def grain(materials, scales=None):
    """match the grain to the grainiest material as it ends up on the canvas, so cleaner pieces join it.
    Grain is measured at the material's own resolution; scales[i] = canvas px per native px. Enlarged k times,
    a material's grain keeps its strength but its clumps grow k px wide; shrunk, the grain averages away (× k).
    The added grain copies the strength and clump size of the grainiest piece (+2 so even clean photos share
    one faint grain)."""
    scales = scales or [1.0] * len(materials)
    n = [_noise(_arr(m, 4000)) for m in materials]
    eff = [x * min(1.0, k) for x, k in zip(n, scales)]
    i = int(np.argmax(eff))
    strength = int(round(np.clip(eff[i] + 2, 3, 10)))
    size = round(float(np.clip(scales[i], 1, 2.5)), 1)
    parts = ", ".join(f"{x:.1f}×{k:.2f}" for x, k in zip(n, scales))
    why = (f"各素材自带颗粒 × 放大倍数：{parts}；在画面上最粗的是第 {i + 1} 块（{eff[i]:.1f}，放大 {scales[i]:.2f} 倍）"
           f" → 全图统一到这一级（强度 {strength}，颗粒大小 {size}）")
    return {"strength": strength, "size": size, "why": why, "measured": n, "scales": scales}


# ---------- on the composite ----------

def pigments(path=None):
    """candidate accent colours (styles/pigments.json by default): a constraint on the space, not a default."""
    import json, pathlib
    path = path or pathlib.Path(__file__).resolve().parents[1] / "styles" / "pigments.json"
    return json.loads(pathlib.Path(path).read_text())["pigments"]


def _hex(h):
    h = h.lstrip("#"); return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def accent(img, at, r=120, palette=None):
    """the accent colour: among artist pigments, the one whose hue the picture lacks (gap in its
    saturation-weighted hue histogram), sits opposite the picture's main hue, and reads at the spot it sits on. A pigment may be lightened
    with white, as a painter would, when the spot is dark; less mixing is preferred."""
    a = _arr(img, 800)
    h, s, v = _hsv(a)
    wgt = s * v
    hist, _ = np.histogram(h, bins=72, range=(0, 360), weights=wgt)
    hist = hist / (hist.sum() + 1e-6)
    k = np.exp(-0.5 * (np.arange(-12, 13) / 4.0) ** 2)                # ±20° smoothing, circular
    sm = np.convolve(np.concatenate([hist[-12:], hist, hist[:12]]), k, "same")[12:-12]
    chroma = float(wgt.mean())
    sx, sy = img.width / a.shape[1], img.height / a.shape[0]
    cx, cy, rr = int(at[0] / sx), int(at[1] / sy), max(4, int(r / sx))
    patch = a[max(0, cy - rr):cy + rr, max(0, cx - rr):cx + rr]
    bg_l = float(np.median(_lum(patch)))
    dom = float(np.argmax(sm) * 5 + 2.5)                               # the picture's main hue
    def pick(whites):
      best = None
      for pg in (palette or pigments()):
        base = np.array(_hex(pg["rgb"]), np.float32) / 255
        hue = colorsys.rgb_to_hsv(*base)[0] * 360
        absent = 1 - sm[int(hue // 5) % 72] / (sm.max() + 1e-6)       # 1 = this hue is nowhere in the picture
        opp = (1 - np.cos(np.radians(hue - dom))) / 2                  # 1 = opposite the main hue (its complement)
        for white in whites:
            rgb = base * (1 - white) + white
            c = float(contrast(_lum(rgb), bg_l))
            score = absent * (0.4 + 0.6 * opp) * min(c, 3.0) / 3.0 * (1 - 0.3 * white)
            if c < 3.0:
                score *= 0.1                                         # must read at its spot (floor F4)
            if best is None or score > best[0]:
                best = (score, pg, white, rgb, c, absent, hue)
      return best
    best = pick((0.0, 0.2))
    ring = None
    if best[4] < 3.0:
        # mid-tone spot: no pigment reads on its own. Keep the colour and give the point a thin ring in
        # whichever neutral contrasts most with the spot (the ring carries F4), instead of washing it out with white.
        ink_c, pap_c = contrast(_lum(np.array(INK) / 255), bg_l), contrast(_lum(np.array(PAPER) / 255), bg_l)
        ring = INK if ink_c >= pap_c else PAPER
        old = contrast
        best = max(((absent_ * (0.4 + 0.6 * opp_) * (1 - 0.3 * w_), pg_, w_, rgb_, c_, absent_, hue_)
                    for pg_ in (palette or pigments())
                    for w_ in (0.0, 0.2)
                    for base_ in [np.array(_hex(pg_["rgb"]), np.float32) / 255]
                    for hue_ in [colorsys.rgb_to_hsv(*base_)[0] * 360]
                    for absent_ in [1 - sm[int(hue_ // 5) % 72] / (sm.max() + 1e-6)]
                    for opp_ in [(1 - np.cos(np.radians(hue_ - dom))) / 2]
                    for rgb_ in [base_ * (1 - w_) + w_]
                    for c_ in [float(old(_lum(rgb_), bg_l))]), key=lambda t: t[0])
    _, pg, white, rgb, c, absent, hue = best
    top = [int(j * 5 + 2.5) for j in np.argsort(sm)[::-1][:3]]
    rgb255 = tuple(int(round(x * 255)) for x in rgb)
    mix = "原色" if white == 0 else f"加 {int(white * 100)}% 白"
    ring_txt = ""
    if ring:
        rc = float(contrast(_lum(np.array(ring) / 255), bg_l))
        ring_txt = f"；落点是中间调，纯颜料都不够 3:1，所以保留颜色、加一圈{'墨色' if ring == INK else '纸色'}细描边（描边对比 {rc:.1f}:1）"
    why = (f"画面里最多的色相约 {top[0]}°、{top[1]}°、{top[2]}°（画面整体彩度 {chroma:.2f}）；"
           f"在颜料里选{pg['zh']}（{pg['name']}，色相 {hue:.0f}°，{mix}）：画面里几乎没有这个色相（空缺度 {absent:.2f}），"
           f"和主色相差 {abs((hue - dom + 180) % 360 - 180):.0f}°，落点处对比 {c:.1f}:1{ring_txt}")
    return {"value": "#%02X%02X%02X" % rgb255, "rgb": rgb255, "pigment": pg["name"], "pigment_zh": pg["zh"],
            "white": white, "hue": hue, "contrast": c, "ring": ring,
            "ring_value": ("#%02X%02X%02X" % ring) if ring else None, "why": why}


def line_colour(img, pts, ground_rgb=None, band=10):
    """annotation lines use a neutral: ink or the ground/paper tone, whichever contrasts more with what lies
    under the line. If the line crosses both light and dark (neither reaches 3:1 on 80% of it), add a halo."""
    a = np.asarray(img.convert("RGB")).astype(np.float32) / 255
    H, W = a.shape[:2]
    light = tuple(x / 255 for x in (ground_rgb or PAPER))
    samples = []
    for (x0, y0), (x1, y1) in zip(pts[:-1], pts[1:]):
        n = int(max(abs(x1 - x0), abs(y1 - y0)) / 8) + 1
        for t in np.linspace(0, 1, n):
            x, y = int(x0 + (x1 - x0) * t), int(y0 + (y1 - y0) * t)
            if 0 <= x < W and 0 <= y < H:
                samples.append(_lum(a[max(0, y - band):y + band, max(0, x - band):x + band]).mean())
    L = np.array(samples) if samples else np.array([0.5])
    ink_c, pap_c = contrast(_lum(np.array(INK) / 255), L), contrast(_lum(np.array(light)), L)
    ok_ink, ok_pap = float((ink_c >= 3).mean()), float((pap_c >= 3).mean())
    use = "ink" if ok_ink >= ok_pap else "light"
    rgb = INK if use == "ink" else tuple(int(x * 255) for x in light)
    halo = max(ok_ink, ok_pap) < 0.8
    halo_rgb = (tuple(int(x * 255) for x in light) if use == "ink" else INK) if halo else None
    why = (f"线下面的亮度中位 {float(np.median(L)):.2f}；墨色在 {ok_ink:.0%} 的线段上够 3:1，浅色在 {ok_pap:.0%} → "
           f"{'墨色' if use == 'ink' else '浅色'}" + ("，线跨过明暗两种底，加一圈反色描边" if halo else ""))
    return {"value": "#%02X%02X%02X" % rgb, "rgb": rgb, "halo": halo,
            "halo_value": ("#%02X%02X%02X" % halo_rgb) if halo_rgb else None, "why": why}


def line_width(canvas_w, base=6):
    """floor F1: at least `base` px per 2400 px of canvas width."""
    return max(2, round(base * canvas_w / 2400))


def accent_candidates(img, at, r=120, palette=None, n=4):
    """pigments for the accent, in two families, each with its contrast at the spot. Not a choice:
    'rhyme' = close to the picture's main hue (the accent belongs to the picture, e.g. yellow on gold);
    'oppose' = far from it (the accent stands apart). Which family fits is a question of meaning."""
    a = _arr(img, 800)
    h, s, v = _hsv(a)
    wgt = s * v
    hist, _ = np.histogram(h, bins=72, range=(0, 360), weights=wgt)
    dom = float(np.argmax(hist) * 5 + 2.5)
    sx, sy = img.width / a.shape[1], img.height / a.shape[0]
    cx, cy, rr = int(at[0] / sx), int(at[1] / sy), max(4, int(r / sx))
    bg_l = float(np.median(_lum(a[max(0, cy - rr):cy + rr, max(0, cx - rr):cx + rr])))
    out = []
    for pg in (palette or pigments()):
        rgb = np.array(_hex(pg["rgb"]), np.float32) / 255
        hue = colorsys.rgb_to_hsv(*rgb)[0] * 360
        dist = abs((hue - dom + 180) % 360 - 180)
        out.append({"pigment": pg["zh"], "rgb": pg["rgb"], "hue_distance": round(dist), "contrast": round(float(contrast(_lum(rgb), bg_l)), 1)})
    rhyme = sorted([x for x in out if x["hue_distance"] <= 40], key=lambda x: -x["contrast"])[:n]
    oppose = sorted([x for x in out if x["hue_distance"] >= 120], key=lambda x: -x["contrast"])[:n]
    return {"main_hue": dom, "spot_luminance": round(bg_l, 2), "rhyme": rhyme, "oppose": oppose}


def measure(img, materials, scales=None, at=None, lines=None):
    """one dict of facts for the agent: read it, look at the picture, then decide."""
    m = {"grade": grade(materials), "ground": ground(materials), "grain": grain(materials, scales)}
    if at:
        m["accent_candidates"] = accent_candidates(img, at)
    if lines:
        m["lines"] = [line_colour(img, pts) for pts in lines]
    m["note"] = "这些是测量，不是决定。看着图、对着原文选，在 plan.json style 里写一句理由。"
    return m
