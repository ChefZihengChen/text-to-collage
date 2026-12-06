"""Compositing kit: paper ground, toning, placement with shadow, motion echoes, technical marks, crops.

Style values come from a preset dict (see styles/), so nothing here is tied to one look.
"""
import json, pathlib
import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

ROOT = pathlib.Path(__file__).resolve().parent.parent
MASTER = 2400

CROPS = {  # name: (w, h) at master scale; centred on the focal point, clamped to the canvas
    "link_1.91x1": (2400, 1257), "x_16x9": (2400, 1350), "square_1x1": (2400, 2400),
    "portrait_4x5": (1920, 2400), "xhs_3x4": (1800, 2400), "wechat_2.35x1": (2400, 1021),
}


def style(name="tech_humanities_v0"):
    return json.loads((ROOT / "styles" / f"{name}.json").read_text())


def hexrgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def ground(st, seed=1):
    """the canvas ground: `ground` colour if the preset sets one (e.g. a dark field), else the paper colour."""
    c = Image.new("RGB", (MASTER, MASTER), hexrgb(st.get("ground", st["paper"])))
    return grain(c, st["paper_grain"], seed, size=st.get("grain_size", 1))


def grain(im, strength, seed=1, size=1.0):
    """film grain. size > 1 gives coarser clumps (noise made at lower resolution and scaled up)."""
    if strength <= 0:
        return im
    rng = np.random.default_rng(seed)
    a = np.asarray(im.convert("RGB")).astype(np.float32)
    h, w = a.shape[:2]
    if size > 1:
        sm = rng.normal(0, 1, (max(1, int(h / size)), max(1, int(w / size)))).astype(np.float32)
        sm = (sm - sm.min()) / (sm.max() - sm.min() + 1e-6)
        sm = np.asarray(Image.fromarray((sm * 255).astype(np.uint8)).resize((w, h), Image.BICUBIC)).astype(np.float32)
        n = ((sm - sm.mean()) / (sm.std() + 1e-6) * strength)[..., None]
    else:
        n = rng.normal(0, strength, a.shape[:2])[..., None]
    out = Image.fromarray(np.clip(a + n, 0, 255).astype(np.uint8))
    if im.mode == "RGBA":
        out.putalpha(im.getchannel("A"))
    return out


def tone(im, st, amount=None):
    """Map an image onto the preset's ink→paper ramp, mixed with the original by `amount` (1 = fully toned)."""
    amount = st["tone_amount"] if amount is None else amount
    alpha = im.getchannel("A") if im.mode == "RGBA" else None
    rgb = im.convert("RGB")
    lum = np.asarray(rgb.convert("L")).astype(np.float32)[..., None] / 255.0
    ink, paper = np.array(hexrgb(st["ink"]), np.float32), np.array(hexrgb(st["paper"]), np.float32)
    duo = ink + (paper - ink) * lum
    mixed = duo * amount + np.asarray(rgb).astype(np.float32) * (1 - amount)
    out = Image.fromarray(np.clip(mixed, 0, 255).astype(np.uint8))
    if alpha is not None:
        out.putalpha(alpha)
    return out


def transform(im, scale=1.0, rot=0.0):
    im = im.convert("RGBA")
    if scale != 1:
        im = im.resize((max(1, int(im.width * scale)), max(1, int(im.height * scale))), Image.LANCZOS)
    if rot:
        im = im.rotate(rot, resample=Image.BICUBIC, expand=True)
    return im


def place(canvas, im, center, scale=1.0, rot=0.0, opacity=1.0, shadow=None, blur=0):
    """Paste `im` centred at `center`. shadow = (dx, dy, blur, opacity) gives a lifted-paper drop shadow."""
    t = transform(im, scale, rot)
    if blur:
        t = t.filter(ImageFilter.GaussianBlur(blur))
    x, y = int(center[0] - t.width / 2), int(center[1] - t.height / 2)
    if shadow:
        dx, dy, sb, so = shadow
        a = t.getchannel("A").point(lambda v: int(v * so * opacity))
        sh = Image.new("RGBA", t.size, (20, 18, 16, 0))
        sh.putalpha(a)
        sh = sh.filter(ImageFilter.GaussianBlur(sb))
        canvas.alpha_composite(sh, (x + dx, y + dy)) if canvas.mode == "RGBA" else canvas.paste(sh, (x + dx, y + dy), sh)
    if opacity < 1:
        t.putalpha(t.getchannel("A").point(lambda v: int(v * opacity)))
    canvas.paste(t, (x, y), t)
    return (x, y, x + t.width, y + t.height)


def echoes(canvas, im, start, end, scale0, scale1, rot0, rot1, n=4, max_opacity=0.32, blur=2):
    """Faded copies along a path from start to end: the motion trail, drawn before the final element."""
    for i in range(1, n + 1):
        f = i / (n + 1)
        c = (start[0] + (end[0] - start[0]) * f, start[1] + (end[1] - start[1]) * f)
        place(canvas, im, c, scale0 + (scale1 - scale0) * f, rot0 + (rot1 - rot0) * f,
              opacity=max_opacity * (0.35 + 0.65 * f), blur=blur)


def hairline(canvas, pts, color, width=3, dash=None):
    d = ImageDraw.Draw(canvas)
    if not dash:
        d.line(pts, fill=color, width=width)
        return
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        L = ((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5
        on, off = dash
        s = 0.0
        while s < L:
            e = min(s + on, L)
            d.line([(x0 + (x1 - x0) * s / L, y0 + (y1 - y0) * s / L), (x0 + (x1 - x0) * e / L, y0 + (y1 - y0) * e / L)],
                   fill=color, width=width)
            s += on + off


def frame_ticks(canvas, color, every=200, length=22, width=2):
    d = ImageDraw.Draw(canvas)
    W, H = canvas.size
    for v in range(every, W, every):
        d.line([(v, 0), (v, length)], fill=color, width=width)
        d.line([(v, H - length), (v, H)], fill=color, width=width)
        d.line([(0, v), (length, v)], fill=color, width=width)
        d.line([(W - length, v), (W, v)], fill=color, width=width)


def crops(master, outdir, focal=(1200, 1200), small=300):
    outdir = pathlib.Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    paths = {}
    for name, (w, h) in CROPS.items():
        x0 = int(min(max(focal[0] - w / 2, 0), MASTER - w))
        y0 = int(min(max(focal[1] - h / 2, 0), MASTER - h))
        c = master.crop((x0, y0, x0 + w, y0 + h)).convert("RGB")
        p = outdir / f"{name}.jpg"
        c.save(p, quality=90)
        paths[name] = p
    # the WeChat share thumbnail is the centre square of the 2.35:1 crop; also a feed-size check
    wc = Image.open(paths["wechat_2.35x1"])
    s = wc.height
    wc.crop(((wc.width - s) // 2, 0, (wc.width + s) // 2, s)).resize((383, 383), Image.LANCZOS).save(outdir / "wechat_share_383.jpg", quality=90)
    sq = Image.open(paths["square_1x1"]).resize((small, small), Image.LANCZOS)
    sq.save(outdir / f"feed_{small}px.jpg", quality=90)
    return paths


def line(canvas, pts, rgb, width, alpha=255, halo=None):
    """an annotation line; halo = rgb of a wider, softer line drawn underneath so it reads over light and dark."""
    from PIL import ImageDraw, ImageFilter
    if halo:
        lay = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        ImageDraw.Draw(lay).line(pts, fill=(*halo, int(alpha * 0.75)), width=width + 2 * max(2, width // 2))
        canvas.alpha_composite(lay.filter(ImageFilter.GaussianBlur(1.2)))
    lay = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    ImageDraw.Draw(lay).line(pts, fill=(*rgb, alpha), width=width)
    canvas.alpha_composite(lay)


def point(canvas, center, r, rgb, ring=None):
    """the accent point; ring = rgb of a thin outline when the colour alone does not read on its spot."""
    from PIL import ImageDraw
    d = ImageDraw.Draw(canvas)
    x, y = center
    if ring:
        rw = max(3, r // 4)
        d.ellipse([x - r - rw, y - r - rw, x + r + rw, y + r + rw], fill=(*ring, 255))
    d.ellipse([x - r, y - r, x + r, y + r], fill=(*rgb, 255))
