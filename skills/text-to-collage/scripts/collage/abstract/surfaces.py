"""Surfaces drawn by the program. Every function returns a float32 array (h, w, 3) in 0..1.

`u` is the size unit: 1.0 on a 2400 px canvas, so line weights and grain keep their look at every output size.
Nothing here is blurred as a finish: soft shapes always carry grain, so a surface is sharp at full size.
"""
import numpy as np
from PIL import Image, ImageFilter


def rgb(c):
    if isinstance(c, str):
        c = c.lstrip("#")
        return np.array([int(c[i:i + 2], 16) for i in (0, 2, 4)], np.float32) / 255
    return np.asarray(c, np.float32)


def _rng(seed):
    return np.random.default_rng(int(seed) % (2 ** 32))


def value_noise(h, w, scale, seed, sx=1.0, sy=1.0):
    """smooth noise in 0..1; features about `scale` px across (sx, sy stretch them)."""
    gw, gh = max(2, int(w / (scale * sx)) + 2), max(2, int(h / (scale * sy)) + 2)
    g = _rng(seed).random((gh + 2, gw + 2)).astype(np.float32)          # one spare cell all round: the resize
    cw, ch = -(-w // gw), -(-h // gh)                                     # holds its outer half cell flat
    big = np.asarray(Image.fromarray(g, "F").resize(((gw + 2) * cw, (gh + 2) * ch), Image.BICUBIC), np.float32)
    return np.clip(big[ch:ch + h, cw:cw + w], 0, 1)


def fbm(h, w, scale, seed, octaves=4, sx=1.0, sy=1.0, gain=0.5):
    out, amp, tot = np.zeros((h, w), np.float32), 1.0, 0.0
    for o in range(octaves):
        out += amp * value_noise(h, w, max(2.0, scale / 2 ** o), seed + 101 * o, sx, sy)
        tot += amp
        amp *= gain
    return out / tot


def grain(h, w, seed, amount=0.03, size=1.0):
    """film / paper grain, mean 0. size > 1 gives coarser grain."""
    r = _rng(seed)
    if size <= 1.2:
        return (r.standard_normal((h, w)).astype(np.float32)) * amount
    g = r.standard_normal((int(h / size) + 1, int(w / size) + 1)).astype(np.float32)
    g = np.asarray(Image.fromarray(g, "F").resize((w, h), Image.BILINEAR), np.float32)
    return g * amount * size ** 0.5


def _box(a, r, axis):
    if r < 1:
        return a
    pad = [(0, 0), (0, 0)]
    pad[axis] = (r + 1, r)
    c = np.cumsum(np.pad(a, pad, mode="edge"), axis=axis, dtype=np.float64)
    n = a.shape[axis]
    hi = np.take(c, np.arange(2 * r + 1, 2 * r + 1 + n), axis=axis)
    lo = np.take(c, np.arange(0, n), axis=axis)
    return ((hi - lo) / (2 * r + 1)).astype(np.float32)


def _blur(a, radius):
    """gaussian blur of a float array (three box passes; Pillow cannot filter float images)."""
    a = np.asarray(a, np.float32)
    if radius < 0.5:
        return a
    r = max(1, int(round(radius * 0.9)))
    for _ in range(3):
        a = _box(_box(a, r, 0), r, 1)
    return a


def _flat(h, w, col):
    return np.broadcast_to(rgb(col), (h, w, 3)).astype(np.float32).copy()


def _add(img, a):
    return np.clip(img + a[..., None], 0, 1)


def _ink(img, mask, col, alpha=1.0):
    m = np.clip(mask * alpha, 0, 1)[..., None]
    return img * (1 - m) + rgb(col) * m


def smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0 + 1e-9), 0, 1)
    return t * t * (3 - 2 * t)


# ---------- light ----------
# One light for the whole picture, up and to the left. Every drawn surface is a real sheet under it: its tooth
# catches the light on one side and holds shadow on the other, and the sheet is a little brighter and warmer
# toward the light, darker and cooler away from it. A surface that is evenly lit everywhere reads as plastic.

LIGHT = (-0.62, -0.78)        # unit vector toward the light (x to the right, y down)


def relief(height, strength):
    """shade a height map by the light: slopes that face it brighten, the others darken. Mean about 0."""
    gy, gx = np.gradient(np.asarray(height, np.float32))
    s = -(gx * LIGHT[0] + gy * LIGHT[1])
    return np.clip(s / (float(s.std()) + 1e-6), -3, 3) * strength


def lit(img, seed, amount=1.0):
    """the light falling across one sheet: brighter and warmer toward it, darker and cooler away, never quite even."""
    h, w = img.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    t = (xx / max(w, 1) - 0.5) * LIGHT[0] + (yy / max(h, 1) - 0.5) * LIGHT[1]
    t = np.clip(t * 1.3 + (fbm(h, w, 0.55 * max(h, w), seed + 41, 2) - 0.5) * 0.7, -1, 1) * amount
    out = img * (1 + 0.075 * t)[..., None]
    out[..., 0] += 0.012 * t
    out[..., 2] -= 0.016 * t
    return np.clip(out, 0, 1)


def worn(h, w, u, seed, amount=1.0):
    """what handling leaves on a sheet: a few rubbed streaks and soft patches. Returns ±, to add."""
    rub = smooth(0.80, 0.97, value_noise(h, w, 5 * u, seed + 61, sx=26)) * smooth(0.45, 0.7, fbm(h, w, 340 * u, seed + 62, 2))
    patch = fbm(h, w, 150 * u, seed + 63, 3) - 0.5
    return (rub * 0.05 + patch * 0.035) * amount


# ---------- grounds ----------

def paper(h, w, u, seed, color="#EFEBE1", tooth=1.0, **_):
    """uncoated paper: slow mottling, horizontal fibres, fine grain, a few flecks."""
    img = _flat(h, w, color)
    mott = fbm(h, w, 420 * u, seed, 3) - 0.5
    r = _rng(seed + 7)
    fib = r.standard_normal((h, w)).astype(np.float32)
    fib = np.asarray(Image.fromarray(fib, "F").resize((max(1, w // 6), h), Image.BILINEAR)
                     .resize((w, h), Image.BILINEAR), np.float32)
    pulp = fbm(h, w, max(2.0, 3.2 * u), seed + 11, 2, gain=0.7) + fib * 0.35          # the sheet's own height: pulp and fibres
    img = _add(img, mott * 0.05 * tooth + fib * 0.03 * tooth + relief(pulp, 0.02 * tooth) + worn(h, w, u, seed, 0.5 * tooth)
               + grain(h, w, seed + 3, 0.022 * tooth))
    flecks = (r.random((h, w)) > 1 - 0.00035 * tooth).astype(np.float32)
    flecks = _blur(flecks, max(0.6, 0.9 * u)) * 3
    return np.clip(img - np.clip(flecks, 0, 1)[..., None] * 0.25, 0, 1)


def card(h, w, u, seed, color="#1E2126", flat=False, **_):
    """dense coloured card: tight tooth, a few rubbed streaks; the light across it comes from make().
    flat: a plain field of colour, with only a trace of tooth. What a real picture can lie on."""
    img = _flat(h, w, color)
    k = 0.2 if flat else 1.0
    tooth = fbm(h, w, max(2.0, 2.6 * u), seed + 11, 2, gain=0.7)                       # pressed fibre: finer than paper
    return _add(img, (fbm(h, w, 260 * u, seed, 2) - 0.5) * 0.035 * k + relief(tooth, 0.016 * k) + worn(h, w, u, seed, k)
                + grain(h, w, seed + 1, 0.02 * k) + grain(h, w, seed + 2, 0.012 * k, 3))


def stone(h, w, u, seed, color="#B9B4A8", **_):
    """sawn stone: speckle at several sizes, faint curved saw marks."""
    img = _flat(h, w, color)
    sp = fbm(h, w, 26 * u, seed, 4, gain=0.7) - 0.5
    pits = smooth(0.62, 0.8, value_noise(h, w, 7 * u, seed + 5))
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    d = np.hypot(xx - w * 1.4, yy - h * 0.3) + (fbm(h, w, 300 * u, seed + 9, 2) - 0.5) * 60 * u
    saw = (np.sin(d / (9 * u)) * 0.5 + 0.5) ** 6
    return _add(img, sp * 0.15 - pits * 0.12 + saw * 0.035 + relief(sp - pits * 0.5 + saw * 0.1, 0.06)
                + grain(h, w, seed + 2, 0.03))


def linen(h, w, u, seed, color="#D9D2C2", **_):
    """woven cloth: two thread directions, uneven thread thickness."""
    img = _flat(h, w, color)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    p = 7 * u
    wob = (fbm(h, w, 90 * u, seed, 2) - 0.5) * 3 * u
    a = np.sin((xx + wob) * 2 * np.pi / p)
    b = np.sin((yy - wob) * 2 * np.pi / p)
    weave = np.where(np.sin(xx * np.pi / p) * np.sin(yy * np.pi / p) > 0, a, b)
    thick = value_noise(h, w, 4 * u, seed + 3, sx=30) - 0.5
    return _add(img, weave * 0.04 + thick * 0.06 + relief(weave + thick * 1.5, 0.04) + worn(h, w, u, seed, 0.6)
                + grain(h, w, seed + 1, 0.02))


def riso(h, w, u, seed, color="#EFEBE1", ink="#27408B", angle=90, start=0.0, end=1.0, **_):
    """two-colour print gradient made of grain: the tone is carried by speckle, never by blur."""
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    a = np.deg2rad(angle)
    t = (xx / w - 0.5) * np.cos(a) + (yy / h - 0.5) * np.sin(a) + 0.5
    tone = np.clip(start + (end - start) * t + (fbm(h, w, 500 * u, seed, 2) - 0.5) * 0.25, 0, 1)
    r = _rng(seed + 4)
    n = np.asarray(Image.fromarray((r.random((int(h / (1.6 * u)) + 1, int(w / (1.6 * u)) + 1)) * 255).astype(np.uint8))
                   .resize((w, h), Image.BILINEAR), np.float32) / 255
    dots = smooth(-0.08, 0.08, tone - n)
    return _ink(paper(h, w, u, seed + 1, color, tooth=0.7), dots, ink, 0.92)


def fog(h, w, u, seed, color="#1B1C1A", light="#D9D5C8", height=0.5, strength=0.55, **_):
    """a dark photographic plate with a drift of light across it, heavy film grain."""
    img = _flat(h, w, color)
    yy = np.mgrid[0:h, 0:w][0].astype(np.float32) / h
    band = np.exp(-((yy - height) / 0.16) ** 2)
    drift = fbm(h, w, 190 * u, seed, 4, sx=6.0, sy=0.8)
    m = np.clip(band * (0.35 + drift) * strength + (drift - 0.5) * 0.18, 0, 1)
    img = _ink(img, m, light, 1.0)
    return _add(img, grain(h, w, seed + 1, 0.045) + grain(h, w, seed + 2, 0.03, 2.5))


def static(h, w, u, seed, color="#2A2B29", **_):
    """television static: coarse noise torn into horizontal streaks."""
    img = _flat(h, w, color)
    r = _rng(seed)
    rows = _blur(r.standard_normal((h, 1)).astype(np.float32).repeat(8, 1), 2 * u)[:, :1]
    n = r.standard_normal((h, int(w / (2.2 * u)) + 1)).astype(np.float32)
    n = np.asarray(Image.fromarray(n, "F").resize((w, h), Image.NEAREST), np.float32)
    return _add(img, n * 0.16 + rows * 0.09 + grain(h, w, seed + 1, 0.05))


def stars(h, w, u, seed, color="#0E1016", dust="#8C7BA8", density=1.0, **_):
    """night sky: sharp stars of many sizes, one band of dust."""
    img = _flat(h, w, color)
    band = fbm(h, w, 420 * u, seed, 4, sx=2.5)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    lane = np.exp(-(((yy / h - 0.5) + (xx / w - 0.5) * 0.45) / 0.2) ** 2)
    img = _ink(img, np.clip((band - 0.42) * 1.6, 0, 1) * lane, dust, 0.55)
    r = _rng(seed + 3)
    pts = np.zeros((h, w), np.float32)
    n = int(2600 * density * (h * w) / (2400 * 2400) / max(u * u, 0.05) * u * u)
    ys, xs = r.integers(0, h, n), r.integers(0, w, n)
    pts[ys, xs] = r.random(n) ** 4 * 3 + 0.25
    big = np.zeros((h, w), np.float32)
    k = max(8, n // 60)
    big[r.integers(0, h, k), r.integers(0, w, k)] = 1
    pts = np.clip(_blur(pts, max(0.5, 0.75 * u)) * 2.2 + _blur(big, 1.8 * u) * 30 + _blur(big, 7 * u) * 60, 0, 1)
    return np.clip(_ink(img, pts, "#F4F1E8", 1.0) + grain(h, w, seed + 5, 0.018)[..., None], 0, 1)


# ---------- line work on a ground ----------

def _ground(h, w, u, seed, ground, color):
    g = dict(ground) if isinstance(ground, dict) else {"surface": ground or "paper"}
    if color and "color" not in g:
        g["color"] = color
    return make(g, h, w, u, seed + 17, light=False)


def _iso(f, levels, width, u, bold_every=0, bold=2.0):
    """antialiased isolines of field f (0..1): `levels` lines across its range, `width` px thick."""
    gy, gx = np.gradient(f)
    g = np.maximum(np.hypot(gx, gy) * levels, 0.0025)          # a floor: a flat top must not fill in as a blot
    t = f * levels
    d = np.abs(t - np.round(t)) / g
    line = np.clip(width / 2 + 0.5 - d, 0, 1)
    if bold_every:
        heavy = (np.round(t) % bold_every == 0)
        line = np.maximum(line, np.clip(width * bold / 2 + 0.5 - d, 0, 1) * heavy)
    return line


def grid(h, w, u, seed, color=None, ink="#1E1D1B", ground="paper", pitch=44, major=5, weight=1.0, alpha=0.38, **_):
    """fine squared paper (or squared card): thin lines, a heavier one every `major`."""
    img = _ground(h, w, u, seed, ground, color)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    p = pitch * u
    def lines(c, off):
        t = (c - off) / p
        d = np.abs(t - np.round(t)) * p
        thin = np.clip(weight * u * 0.75 + 0.5 - d, 0, 1)
        thick = np.clip(weight * u * 1.5 + 0.5 - d, 0, 1) * ((np.round(t) % major == 0) if major else 0)
        return np.maximum(thin * 0.6, thick)
    m = np.maximum(lines(xx, w / 2), lines(yy, h / 2))
    m *= 0.75 + 0.5 * value_noise(h, w, 60 * u, seed + 2)
    return _ink(img, m, ink, alpha * 1.6)


def contour(h, w, u, seed, color=None, ink="#151716", ground="paper", levels=16, scale=620, weight=2.6, bold_every=4, **_):
    """survey map: height lines of a smooth terrain, every few lines heavier."""
    img = _ground(h, w, u, seed, ground, color)
    f = fbm(h, w, scale * u, seed, 2, gain=0.35)
    f = _blur(f, 6 * u)
    return _ink(img, _iso(f, levels, weight * u, u, bold_every), ink, 0.92)


def rings(h, w, u, seed, color=None, ink="#3B2A1E", ground="paper", center=(0.3, 0.7), pitch=30, weight=2.2, wobble=1.0, **_):
    """growth rings / ripples: nearly concentric lines around a point, each a little off."""
    img = _ground(h, w, u, seed, ground, color)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    d = np.hypot(xx - center[0] * w, (yy - center[1] * h) * 1.25)
    d = d + (fbm(h, w, 380 * u, seed, 3) - 0.5) * 240 * u * wobble
    t = d / (pitch * u)
    gy, gx = np.gradient(t)
    dist = np.abs(t - np.round(t)) / (np.hypot(gx, gy) + 1e-6)
    wv = weight * u * (0.6 + 0.8 * value_noise(h, w, 200 * u, seed + 4))
    return _ink(img, np.clip(wv / 2 + 0.5 - dist, 0, 1), ink, 0.85)


def fieldlines(h, w, u, seed, color=None, ink="#1E1D1B", ground="paper", poles=((0.3, 0.5), (0.7, 0.5)), lines=28, weight=2.0, **_):
    """lines of force between two poles (iron filings on paper)."""
    img = _ground(h, w, u, seed, ground, color)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    (ax, ay), (bx, by) = poles
    psi = np.arctan2(yy - ay * h, xx - ax * w) - np.arctan2(yy - by * h, xx - bx * w)
    c, s = np.cos(psi), np.sin(psi)                      # isolines of the angle, without the wrap-around seam
    f = (np.arctan2(s, c) / np.pi + 1) / 2
    gy, gx = np.gradient(np.unwrap(np.unwrap(psi, axis=0), axis=1))
    g = np.hypot(gx, gy) / (2 * np.pi) * lines + 1e-6
    t = f * lines
    d = np.abs(t - np.round(t)) / g
    m = np.clip(weight * u / 2 + 0.5 - d, 0, 1)
    near = np.minimum(np.hypot(xx - ax * w, yy - ay * h), np.hypot(xx - bx * w, yy - by * h))
    m *= smooth(18 * u, 70 * u, near)
    m *= 0.55 + 0.6 * value_noise(h, w, 5 * u, seed + 2, sx=3)      # broken like filings
    return _ink(img, m, ink, 0.9)


def halftone(h, w, u, seed, color=None, ink="#151716", ground="paper", pitch=22, angle=28, tone=None, **_):
    """a dot screen whose dots swell and shrink across a slow field."""
    img = _ground(h, w, u, seed, ground, color)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    a = np.deg2rad(angle)
    p = pitch * u
    X, Y = (xx * np.cos(a) + yy * np.sin(a)) / p, (-xx * np.sin(a) + yy * np.cos(a)) / p
    d = np.hypot(X - np.round(X), Y - np.round(Y)) * p
    t = fbm(h, w, 700 * u, seed, 2) if tone is None else np.clip(
        tone[0] + (tone[1] - tone[0]) * (xx / w * np.cos(np.deg2rad(tone[2] if len(tone) > 2 else 0))
                                          + yy / h * np.sin(np.deg2rad(tone[2] if len(tone) > 2 else 0))), 0, 1)
    r = p * 0.72 * np.sqrt(np.clip((t - 0.25) * 1.6 if tone is None else t, 0, 1))
    return _ink(img, np.clip(r - d + 0.5, 0, 1), ink, 0.95)


def hatch(h, w, u, seed, color=None, ink="#1E1D1B", ground="paper", pitch=14, angle=45, weight=1.6, **_):
    """engraver's hatching: parallel lines that thin out and thicken."""
    img = _ground(h, w, u, seed, ground, color)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    a = np.deg2rad(angle)
    t = (xx * np.cos(a) + yy * np.sin(a)) / (pitch * u)
    d = np.abs(t - np.round(t)) * pitch * u
    wv = weight * u * (0.35 + 1.5 * fbm(h, w, 420 * u, seed + 1, 2))
    return _ink(img, np.clip(wv / 2 + 0.5 - d, 0, 1), ink, 0.9)


def marble(h, w, u, seed, colors=("#1B1D22", "#4A4E57", "#0F1013", "#E6E2D8"), vein="#F2EEDF", bands=22, flow=1.0,
           direction="v", pinch=None, **_):
    """combed marbling: bands of colour pulled into a flow, thin light veins between them."""
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    s = max(h, w)
    wx = (fbm(h, w, 900 * u, seed, 3) - 0.5) * 2
    wy = (fbm(h, w, 900 * u, seed + 31, 3) - 0.5) * 2
    X, Y = xx / s + wx * 0.16 * flow, yy / s + wy * 0.16 * flow
    if pinch:                                             # everything is drawn towards one point
        px, py = pinch[0] * w / s, pinch[1] * h / s
        r = np.hypot(X - px, Y - py)
        pull = np.exp(-(r / 0.35) ** 2) * 0.5
        X, Y = X + (px - X) * pull, Y + (py - Y) * pull * 0.3
    t = (X if direction == "v" else Y) * bands + (fbm(h, w, 260 * u, seed + 5, 2) - 0.5) * 2.2 * flow
    idx = np.floor(t).astype(np.int64)
    fr = t - idx
    r = _rng(seed + 9)
    order = r.integers(0, len(colors), 512)
    pal = np.stack([rgb(c) for c in colors])
    c0 = pal[order[idx % 512]]
    gy, gx = np.gradient(t)
    px_per = 1 / (np.hypot(gx, gy) + 1e-6)
    edge = np.minimum(fr, 1 - fr) * px_per
    shade = (0.9 + 0.2 * fr)[..., None]
    img = np.clip(c0 * shade, 0, 1)
    thin = (r.random(512) > 0.45)[idx % 512]
    v = np.clip(1.6 * u + 0.5 - edge, 0, 1) * thin
    img = _ink(img, v, vein, 0.9)
    return _add(img, grain(h, w, seed + 2, 0.018))


def cells(h, w, u, seed, color="#E3E1DA", ink="#2B2D31", fill="#CFCCC3", size=150, weight=3.0, **_):
    """under the microscope: cell walls, a darker nucleus in some cells."""
    cs = size * u
    gw, gh = int(w / cs) + 3, int(h / cs) + 3
    r = _rng(seed)
    jx, jy = r.random((gh, gw)).astype(np.float32), r.random((gh, gw)).astype(np.float32)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    cx, cy = xx / cs + 1, yy / cs + 1
    ix, iy = np.floor(cx).astype(np.int64), np.floor(cy).astype(np.int64)
    f1 = np.full((h, w), 9.0, np.float32); f2 = f1.copy(); who = np.zeros((h, w), np.int64)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            gx_, gy_ = np.clip(ix + dx, 0, gw - 1), np.clip(iy + dy, 0, gh - 1)
            d = np.hypot(gx_ + jx[gy_, gx_] - cx, gy_ + jy[gy_, gx_] - cy)
            closer = d < f1
            f2 = np.where(closer, f1, np.minimum(f2, d))
            who = np.where(closer, gy_ * gw + gx_, who)
            f1 = np.where(closer, d, f1)
    wall = np.clip(weight * u / 2 + 0.5 - (f2 - f1) * cs * 0.5, 0, 1)
    img = _flat(h, w, color)
    tint = (_rng(seed + 1).random(gw * gh)[who] > 0.6).astype(np.float32)
    img = _ink(img, tint, fill, 0.8)
    nuc = np.clip((0.16 - f1) * cs / (2 * u) , 0, 1) * (_rng(seed + 2).random(gw * gh)[who] > 0.45)
    img = _ink(img, nuc, ink, 0.55)
    img = _ink(img, wall, ink, 0.9)
    return _add(img, (fbm(h, w, 300 * u, seed + 3, 2) - 0.5) * 0.05 + grain(h, w, seed + 4, 0.02))


def spots(h, w, u, seed, color="#141518", light="#E9D9B0", count=26, size=(0.03, 0.12), **_):
    """discs of light with hard rims on a dark plate (lights seen through a lens)."""
    from PIL import ImageDraw
    img = _flat(h, w, color)
    r = _rng(seed)
    S = min(h, w)
    acc = np.zeros((h, w), np.float32)
    for _i in range(count):
        rad = r.uniform(*size) * S
        x, y = r.uniform(0, w), r.uniform(0, h)
        m = Image.new("L", (w, h), 0)
        d = ImageDraw.Draw(m)
        d.ellipse([x - rad, y - rad, x + rad, y + rad], fill=int(r.uniform(40, 120)), outline=255, width=max(1, int(2.2 * u)))
        acc = np.maximum(acc, np.asarray(m, np.float32) / 255 * r.uniform(0.35, 1.0))
    img = _ink(img, acc, light, 0.9)
    return _add(img, grain(h, w, seed + 1, 0.035) + grain(h, w, seed + 2, 0.02, 2.5))


def photo(h, w, u, seed, file=None, focus=(0.5, 0.5), mono=0.0, tint=None, contrast=1.0, grain_amount=0.018, _root=None, **_):
    """a real picture (from an open collection) filling the field, cropped around `focus`.
    mono 0..1 takes the colour out; tint prints it in one ink (a duotone: dark = the ink, light = paper white);
    contrast >1 deepens it. These bring pictures from different places into one print."""
    import pathlib
    p = pathlib.Path(file)
    if not p.is_absolute() and _root is not None:
        p = pathlib.Path(_root) / p
    im = Image.open(p).convert("RGB")
    f = max(w / im.width, h / im.height)
    nw, nh = max(w, round(im.width * f)), max(h, round(im.height * f))
    im = im.resize((nw, nh), Image.LANCZOS)
    x0 = int(np.clip(focus[0] * nw - w / 2, 0, nw - w)); y0 = int(np.clip(focus[1] * nh - h / 2, 0, nh - h))
    a = np.asarray(im.crop((x0, y0, x0 + w, y0 + h)), np.float32) / 255
    L = (a[..., 0] * 0.299 + a[..., 1] * 0.587 + a[..., 2] * 0.114)[..., None]
    if contrast != 1.0:
        a = np.clip((a - 0.5) * contrast + 0.5, 0, 1); L = np.clip((L - 0.5) * contrast + 0.5, 0, 1)
    if tint:
        ink = rgb(tint)
        a = ink + (np.array([0.96, 0.95, 0.92], np.float32) - ink) * L
    elif mono:
        a = a * (1 - mono) + L * mono
    return _add(a, grain(h, w, seed + 1, grain_amount)) if grain_amount else a


SURFACES = {"paper": paper, "card": card, "stone": stone, "linen": linen, "riso": riso, "fog": fog, "static": static,
            "stars": stars, "grid": grid, "contour": contour, "rings": rings, "fieldlines": fieldlines,
            "halftone": halftone, "hatch": hatch, "marble": marble, "cells": cells, "spots": spots, "photo": photo}


UNLIT = ("photo", "fog", "static", "stars", "spots")       # these carry their own light


def make(spec, h, w, u, seed, root=None, light=True):
    spec = dict(spec)
    name = spec.pop("surface")
    if name not in SURFACES:
        raise ValueError(f"不认识的表面 {name!r}，可用：{sorted(SURFACES)}")
    seed = spec.pop("seed", seed)
    if name == "photo":
        return SURFACES[name](h, w, u, seed, _root=root, **spec)
    img = SURFACES[name](h, w, u, seed, **spec)
    return lit(img, seed) if light and name not in UNLIT else img
