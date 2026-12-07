"""Layout diagrams of the composition prototypes.

A prototype fixes layout only: how many layers, which regions lie on each, what lies on what. Regions carry letters
(A, B, C: different things; C1, C2, C3: one thing that appears several times) and nothing about what they are made
of, so a diagram is drawn in greys that only tell the regions apart; an upper layer casts a shadow on the lower one.

A diagram spec is {"layers": [{"items": [item, ...]}, ...]}, bottom layer first, positions as fractions of the picture:
  {"kind": "rect", "box": [x0, y0, x1, y1], "tone": "a", "radius": 0.05, "holes": [[x, y, r], ...]}
  {"kind": "circle", "at": [x, y], "r": 0.1, "tone": "d"}          ("ring": true draws only its edge)
  {"kind": "line", "points": [[x, y], ...], "dashed": true, "width": 1}
  {"kind": "dot", "at": [x, y]}                                     where the accent sits
  {"kind": "grid", "box": [x0, y0, x1, y1], "pitch": 0.07}          a layer of grid lines (a layer of its own, never a
                                                                    region's material)
  any rect or circle may carry "per": [[ground box, tone, outlined], ...]: its look on each ground it lies on;
  a line may carry "per": [[ground box, width, dashed], ...]; any item may carry "labels": {"A": [x, y]}.
"""
from PIL import Image, ImageDraw, ImageFilter, ImageFont

TONES = {"a": "#DAD5C9", "b": "#AAB0B6", "c": "#77818C", "d": "#3E4855", "e": "#C4B9A6", "f": "#8E8779", "w": "#F4F1EA"}
INK = "#1B1B1A"


def _font(size):
    try:
        return ImageFont.load_default(size)
    except TypeError:                                    # older Pillow
        return ImageFont.load_default()


def _mask(size, it, grow=0.0):
    W, H = size
    u = min(W, H)
    m = Image.new("L", size, 0)
    dr = ImageDraw.Draw(m)
    if it["kind"] == "rect":
        x0, y0, x1, y1 = it["box"]
        dr.rounded_rectangle([x0 * W - grow * u, y0 * H - grow * u, x1 * W + grow * u, y1 * H + grow * u],
                             radius=max(0, it.get("radius", 0) * u + grow * u), fill=255)
        for hx, hy, hr in it.get("holes") or []:
            dr.ellipse([hx * W - hr * u, hy * H - hr * u, hx * W + hr * u, hy * H + hr * u], fill=0)
    elif it["kind"] == "circle":
        (x, y), r = it["at"], (it["r"] + grow) * u
        dr.ellipse([x * W - r, y * H - r, x * W + r, y * H + r], fill=255)
        if it.get("ring"):
            r2 = r - max(3, 0.022 * u)
            dr.ellipse([x * W - r2, y * H - r2, x * W + r2, y * H + r2], fill=0)
    return m


def _paint(im, m, tone):
    return Image.composite(Image.new("RGB", im.size, TONES.get(tone, tone)), im, m)


def _line(im, it):
    W, H = im.size
    dr = ImageDraw.Draw(im)
    pts = [(x * W, y * H) for x, y in it["points"]]
    segs = list(zip(pts, pts[1:]))
    base = max(2, W // 220)
    for k, (a, b) in enumerate(segs):
        width, dashed = it.get("width", 1), it.get("dashed", False)
        mx, my = (a[0] + b[0]) / 2 / W, (a[1] + b[1]) / 2 / H
        for (x0, y0, x1, y1), w_, d_ in it.get("per") or []:
            if x0 <= mx <= x1 and y0 <= my <= y1:
                width, dashed = w_, d_
        if dashed and k % 2:
            continue
        dr.line([a, b], fill=INK, width=max(1, round(base * width)))


def diagram(spec, size=(520, 520), only=None, labels=True, shadows=True, frame=True):
    """the layers drawn on top of each other (or one layer alone, `only` = its index)."""
    W, H = size
    im = Image.new("RGB", size, "#FFFFFF")
    for li, layer in enumerate(spec["layers"]):
        if only is not None and li != only:
            continue
        for it in layer["items"]:
            if it["kind"] == "line":
                _line(im, it)
                continue
            if it["kind"] == "grid":
                x0, y0, x1, y1 = it["box"]
                p, dr = it.get("pitch", 0.07) * min(W, H), ImageDraw.Draw(im)
                xs = [x0 * W + k * p for k in range(int((x1 - x0) * W / p + 0.7))] + [x1 * W - 1]
                ys = [y0 * H + k * p for k in range(int((y1 - y0) * H / p + 0.7))] + [y1 * H - 1]
                for x in xs:
                    dr.line([(x, y0 * H), (x, y1 * H - 1)], fill=INK, width=max(1, W // 400))
                for y in ys:
                    dr.line([(x0 * W, y), (x1 * W - 1, y)], fill=INK, width=max(1, W // 400))
                continue
            if it["kind"] == "dot":
                x, y = it["at"]
                r = 0.022 * min(W, H)
                dr = ImageDraw.Draw(im)
                dr.ellipse([x * W - r, y * H - r, x * W + r, y * H + r], fill=INK, outline="#FFFFFF", width=max(1, W // 260))
                continue
            m = _mask(size, it)
            if li > 0 and only is None and shadows:              # an upper layer casts a soft shadow on what is under it
                sh = m.filter(ImageFilter.GaussianBlur(W / 60)).point(lambda v: v * 0.45)
                off = Image.new("L", size, 0)
                off.paste(sh, (W // 110, W // 80))
                im = Image.composite(Image.new("RGB", size, "#000000"), im, off)
            if it.get("per"):                                    # one thing, a different look on each ground it lies on
                for ground, tone, outlined in it["per"]:
                    g = _mask(size, {"kind": "rect", "box": ground})
                    part = Image.composite(m, Image.new("L", size, 0), g)
                    if outlined:
                        inner = Image.composite(_mask(size, it, grow=-0.012), Image.new("L", size, 0), g)
                        im = _paint(_paint(im, part, INK), inner, tone)
                    else:
                        im = _paint(im, part, tone)
            else:
                im = _paint(im, m, it.get("tone", "a"))
    if labels and only is None:                              # letters last, so no upper layer hides one
        dr = ImageDraw.Draw(im)
        f = _font(max(15, W // 24))
        for layer in spec["layers"]:
            for it in layer["items"]:
                for lab, (x, y) in (it.get("labels") or {}).items():
                    tw = dr.textlength(lab, font=f)
                    dr.rounded_rectangle([x * W - tw / 2 - 6, y * H - W / 38, x * W + tw / 2 + 6, y * H + W / 38], radius=5, fill="#FFFFFF", outline=INK)
                    dr.text((x * W - tw / 2, y * H - W / 44), lab, fill=INK, font=f)
    if frame:
        ImageDraw.Draw(im).rectangle([0, 0, W - 1, H - 1], outline="#B9B4A8")
    return im


def sheet(spec, big=520, small=168, gap=12):
    """one picture per prototype: the layers together on the left, each layer alone on the right, numbered from the
    bottom (1) up."""
    n = len(spec["layers"])
    rows = -(-n // 2)
    im = Image.new("RGB", (big + gap + 2 * small + gap, max(big, rows * (small + gap))), "#FFFFFF")
    im.paste(diagram(spec, (big, big)), (0, 0))
    dr = ImageDraw.Draw(im)
    for i in range(n):
        x, y = big + gap + (i % 2) * (small + gap), (i // 2) * (small + gap)
        im.paste(diagram(spec, (small, small), only=i), (x, y))
        dr.rounded_rectangle([x + 5, y + 5, x + 27, y + 27], radius=4, fill="#FFFFFF", outline=INK)
        dr.text((x + 11, y + 6), str(i + 1), fill=INK, font=_font(17))
    return im
