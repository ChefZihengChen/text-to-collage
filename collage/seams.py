"""Seam materials (how two pieces meet) and layout structures (how the canvas is divided).

Seams take two same-size RGB images a and b and a mask (L, 255 = b shows) and return the joined RGB image.
Pick the seam by meaning (see docs/GRAMMARS.md): clean cut, reeded glass, halftone, warp, light flare.
"""
import math
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

PHI = (1 + 5 ** 0.5) / 2


def _f(im):
    return np.asarray(im).astype(np.float32) / 255


def _im(a):
    return Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8))


def _soft(mask, band):
    """0..1 ramp across the boundary, about `band` px wide."""
    return _f(mask.convert("L").filter(ImageFilter.GaussianBlur(band / 2.5)))


def _mix(a, b, m):
    m = m[..., None] if m.ndim == 2 else m
    return _f(a.convert("RGB")) * (1 - m) + _f(b.convert("RGB")) * m


# ---------- seams ----------

def _cast(mask, shadow, strength, contact, contact_strength):
    """how much b's paper darkens a around it: a soft spread (`shadow` px) times `strength`, plus an optional tight
    contact shadow (`contact` px) where the paper's thickness meets a. Real paper on paper shows both."""
    mk = mask.convert("L")
    dark = 0.0
    if shadow:
        dark = strength * _f(mk.filter(ImageFilter.GaussianBlur(float(shadow))))
    if contact:
        c = contact_strength * _f(mk.filter(ImageFilter.GaussianBlur(float(contact))))
        dark = 1 - (1 - dark) * (1 - c)
    return dark


def clean(a, b, mask, shadow=0, light_edge=0, strength=0.45, contact=0, contact_strength=0.5):
    """precise cut. shadow: px of soft shadow cast by b onto a (`strength` = its darkness at the edge × 2);
    contact: px of a tight darker shadow right at the edge (paper thickness); light_edge: px of thin bright edge on b."""
    m = _f(mask.convert("L").filter(ImageFilter.GaussianBlur(0.8)))
    out = _f(a.convert("RGB"))
    if shadow or contact:
        dark = _cast(mask, shadow, strength, contact, contact_strength)
        out = out * (1 - dark[..., None] * (1 - m[..., None]))
    out = out * (1 - m[..., None]) + _f(b.convert("RGB")) * m[..., None]
    if light_edge:
        e = mask.convert("L").filter(ImageFilter.FIND_EDGES).filter(ImageFilter.MaxFilter(light_edge | 1))
        e = _f(e.filter(ImageFilter.GaussianBlur(0.8)))[..., None]
        out = out * (1 - 0.6 * e) + 0.6 * e
    return _im(out)


def reeded(a, b, mask, band=260, pitch=46, power=0.55, vertical=True):
    """fluted glass over the seam: a turns into b through a strip of vertical (or horizontal) glass ribs."""
    t = _soft(mask, band)
    base = _mix(a, b, t)
    h, w = t.shape
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    pos = xx if vertical else yy
    ph = (pos % pitch) / pitch - 0.5                       # -0.5 .. 0.5 across each rib
    shift = ph * pitch * 2.2 * power                         # each rib magnifies and mirrors its patch
    sx, sy = (np.clip(xx - shift, 0, w - 1), yy) if vertical else (xx, np.clip(yy - shift, 0, h - 1))
    glass = base[sy.astype(np.int32), sx.astype(np.int32)]
    glass = glass * (0.9 + 0.22 * np.cos(ph * math.pi * 2)[..., None] * 0.5)   # rib highlights and shading
    glass = _f(_im(glass).filter(ImageFilter.GaussianBlur(1.6)))
    inside = np.clip(1 - np.abs(t - 0.5) * 2, 0, 1) ** 0.35   # 1 on the seam, 0 away from it
    return _im(base * (1 - inside[..., None]) + glass * inside[..., None])


def halftone(a, b, mask, band=420, cell=34, angle=45):
    """b arrives as a growing dot screen: dots small at the far edge of the band, merging into solid b."""
    t = _soft(mask, band)
    h, w = t.shape
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    r = math.radians(angle)
    u, v = xx * math.cos(r) + yy * math.sin(r), -xx * math.sin(r) + yy * math.cos(r)
    du, dv = (u % cell) - cell / 2, (v % cell) - cell / 2
    d = np.hypot(du, dv) / (cell / 2)                         # 0 at dot centre, ~1.41 at the corner
    m = (d < np.sqrt(np.clip(t, 0, 1)) * 1.42).astype(np.float32)
    m = _f(_im(m).filter(ImageFilter.GaussianBlur(0.7)))
    return _im(_mix(a, b, m))


def warp(a, b, mask, band=300, amp=90, scale=180, seed=3, center=None, radial=0.8, rays=9, reach=None):
    """liquid seam: both pictures and the boundary itself are smeared by a smooth flow near the seam.

    center=None: the flow is random. center=(x, y): the flow comes OUT of that point, for a seam where something
    lands or bursts (a strike, an impact): pictures and boundary are dragged outward along rays from it, in uneven
    tongues (`rays` per half turn, their lengths vary), strongest at the point and fading over `reach` px
    (default: half the picture). `radial` = share of the outward flow; the rest stays random so it is not a
    perfect sunburst."""
    rng = np.random.default_rng(seed)
    h, w = mask.size[1], mask.size[0]
    def field():
        n = Image.fromarray((rng.random((h // 8, w // 8)) * 255).astype(np.uint8)).resize((w, h), Image.BICUBIC)
        return (_f(n.filter(ImageFilter.GaussianBlur(scale / 8))) - 0.5) * 2
    fx, fy = field(), field()
    fx, fy = fx / (np.abs(fx).max() + 1e-6), fy / (np.abs(fy).max() + 1e-6)
    t = _soft(mask, band)
    near = np.clip(1 - np.abs(t - 0.5) * 2, 0, 1)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    if center is not None:
        cx, cy = center
        dx, dy = xx - cx, yy - cy
        r = np.hypot(dx, dy) + 1e-3
        ux, uy = dx / r, dy / r
        th = np.arctan2(dy, dx)
        ph = rng.uniform(0, 2 * math.pi, 3)
        tongues = 0.55 + 0.45 * (0.6 * np.sin(rays * th + ph[0]) + 0.3 * np.sin(2.3 * rays * th + ph[1])
                                 + 0.1 * np.sin(5.1 * rays * th + ph[2]))          # uneven tongue lengths by angle
        R = reach or 0.5 * max(w, h)
        fall = np.exp(-r / R) * np.clip(r / 180, 0, 1) ** 2   # zero at the point itself: no pinch where rays meet
        # sample from nearer the centre -> content and boundary are pushed outward; vertical part bends the seam
        rx, ry = -ux * tongues * fall, -uy * tongues * fall * 2.2
        fx, fy = radial * rx + (1 - radial) * fx, radial * ry + (1 - radial) * fy
        near = np.maximum(near, np.clip(1 - r / (0.6 * R), 0, 1) ** 2 * 0.6)   # the burst also reaches past the band
    sx = np.clip(xx + fx * amp * near, 0, w - 1).astype(np.int32)
    sy = np.clip(yy + fy * amp * near, 0, h - 1).astype(np.int32)
    A, B, M = _f(a.convert("RGB")), _f(b.convert("RGB")), _f(mask.convert("L").filter(ImageFilter.GaussianBlur(2)))
    m = M[sy, sx]
    return _im(A[sy, sx] * (1 - m[..., None]) + B[sy, sx] * m[..., None])


def flare(img, mask, width=60, color=(255, 214, 160), strength=0.85, bokeh=26, seed=5):
    """a light leak along the seam: a glowing line plus soft discs of light scattered on it. Apply after joining."""
    e = mask.convert("L").filter(ImageFilter.FIND_EDGES).filter(ImageFilter.MaxFilter(5))
    ea = np.asarray(e)
    glow = _f(e.filter(ImageFilter.GaussianBlur(width)))
    glow = glow / (glow.max() + 1e-6)
    layer = Image.new("L", mask.size, 0)
    d = ImageDraw.Draw(layer)
    ys, xs = np.nonzero(ea > 128)
    rng = np.random.default_rng(seed)
    for i in rng.choice(len(xs), size=min(bokeh, len(xs)), replace=False) if len(xs) else []:
        rad = rng.integers(14, 70)
        d.ellipse([xs[i] - rad, ys[i] - rad, xs[i] + rad, ys[i] + rad], fill=int(rng.integers(60, 150)))
    disc = _f(layer.filter(ImageFilter.GaussianBlur(6)))
    light = np.clip(glow * 1.0 + disc, 0, 1)[..., None] * (np.array(color, np.float32) / 255) * strength
    base = _f(img.convert("RGB"))
    return _im(1 - (1 - base) * (1 - light))


# ---------- structures ----------

def golden_squares(w, h, n=5, turn="cw"):
    """split a w x h golden rectangle (landscape) into n squares spiralling inward clockwise.
    returns [(box, arc)] where box = (x0, y0, x1, y1) and arc = (cx, cy, r, start_deg, end_deg) for the spiral."""
    out, x0, y0, x1, y1 = [], 0.0, 0.0, float(w), float(h)
    for i in range(n):
        k = i % 4
        if k == 0:   # square on the left
            s = y1 - y0; box = (x0, y0, x0 + s, y1); arc = (x0 + s, y1, s, 180, 270); x0 += s
        elif k == 1:  # top
            s = x1 - x0; box = (x0, y0, x1, y0 + s); arc = (x0, y0 + s, s, 270, 360); y0 += s
        elif k == 2:  # right
            s = y1 - y0; box = (x1 - s, y0, x1, y1); arc = (x1 - s, y0, s, 0, 90); x1 -= s
        else:        # bottom
            s = x1 - x0; box = (x0, y1 - s, x1, y1); arc = (x1, y1 - s, s, 90, 180); y1 -= s
        out.append((tuple(int(round(v)) for v in box), arc))
    return out, (int(x0), int(y0), int(x1), int(y1))       # the remaining eye


def spiral(draw, squares, color, width=3):
    for _, (cx, cy, r, a0, a1) in squares:
        draw.arc([cx - r, cy - r, cx + r, cy + r], a0, a1, fill=color, width=width)


def quadrants(w, h, origin=None):
    """four boxes around an origin (default: the golden point, 0.382 from the left and top)."""
    ox, oy = origin or (int(w / PHI ** 2), int(h / PHI ** 2))
    return {"tl": (0, 0, ox, oy), "tr": (ox, 0, w, oy), "bl": (0, oy, ox, h), "br": (ox, oy, w, h)}, (ox, oy)


def box_mask(size, box):
    m = Image.new("L", size, 0)
    ImageDraw.Draw(m).rectangle(box, fill=255)
    return m


def cover(im, box):
    """crop-to-fill an image into a box, returns an image of the box size."""
    bw, bh = box[2] - box[0], box[3] - box[1]
    s = max(bw / im.width, bh / im.height)
    r = im.resize((max(bw, int(im.width * s + 1)), max(bh, int(im.height * s + 1))), Image.LANCZOS)
    x, y = (r.width - bw) // 2, (r.height - bh) // 2
    return r.crop((x, y, x + bw, y + bh))


# ---------- torn paper (physical) ----------

def _fractal(h, w, rng, scales=(400, 120, 40, 12), weights=(1.0, 0.5, 0.25, 0.12)):
    """multi-scale smooth noise in -1..1: big waves plus small jaggies, like a real tear."""
    acc = np.zeros((h, w), np.float32)
    for sc, wt in zip(scales, weights):
        gh, gw = max(2, h // sc + 2), max(2, w // sc + 2)
        g = Image.fromarray((rng.random((gh, gw)) * 255).astype(np.uint8)).resize((w, h), Image.BICUBIC)
        acc += (np.asarray(g).astype(np.float32) / 255 - 0.5) * 2 * wt
    return acc / sum(weights)


def _smooth_interp(x, k, v):
    """cosine interpolation between knots: smooth, no corners."""
    i = np.clip(np.searchsorted(k, x) - 1, 0, len(k) - 2)
    t = (x - k[i]) / (k[i + 1] - k[i])
    t = (1 - np.cos(t * math.pi)) / 2
    return v[i] * (1 - t) + v[i + 1] * t


def rough_outline(points, amp=50, wavelength=340, seed=11, closed=True, step=6):
    """the broad path of a hand tear, for the mask that seams.torn then gives its jaggies and paper core.
    A real tear wanders: it bows in arcs and changes direction gradually, it does not run in straight lines between
    corners. points = a few anchors for the overall shape; the path is a smooth curve through them (Catmull-Rom),
    pushed sideways by a slow uneven wave (`amp` px, main `wavelength` px plus two shorter ones)."""
    rng = np.random.default_rng(seed)
    P = [np.array(p, np.float32) for p in points]
    n = len(P)
    segs = range(n) if closed else range(n - 1)
    out = []
    for i in segs:
        p0, p1, p2, p3 = P[(i - 1) % n], P[i], P[(i + 1) % n], P[(i + 2) % n]
        if not closed:
            p0 = P[max(i - 1, 0)]; p3 = P[min(i + 2, n - 1)]
        L = float(np.hypot(*(p2 - p1)))
        for t in np.linspace(0, 1, max(2, int(L / step)), endpoint=False):
            t2, t3 = t * t, t * t * t
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2 + (-p0 + 3 * p1 - 3 * p2 + p3) * t3))
    if not closed:
        out.append(P[-1])
    Q = np.array(out)
    d = np.diff(np.vstack([Q, Q[:1]]) if closed else np.vstack([Q, Q[-1:] + (Q[-1:] - Q[-2:-1])]), axis=0)
    seg = np.hypot(d[:, 0], d[:, 1]) + 1e-6
    s_ = np.concatenate([[0], np.cumsum(seg)[:-1]])
    nx, ny = -d[:, 1] / seg, d[:, 0] / seg
    def noise1(lam):                       # smooth random wave along the path, knots every lam/2 at uneven spacing
        total = float(s_[-1] + seg[-1])
        k = np.cumsum(rng.uniform(0.3, 0.8, int(total / lam * 3) + 4) * lam)
        k = np.concatenate([[-lam], k])
        v = rng.uniform(-1, 1, len(k))
        return np.interp(s_, k, v) if lam < 60 else _smooth_interp(s_, k, v)
    wav = (noise1(wavelength) + 0.4 * noise1(wavelength / 2.7) + 0.15 * noise1(wavelength / 7)) / 1.2
    Q = Q + np.stack([nx, ny], 1) * (amp * wav)[:, None]
    return [tuple(map(float, q)) for q in Q]


def torn(a, b, mask, amp=34, core=(5, 22), paper=(239, 234, 223), shadow=12, fibres=900, seed=7,
         strength=0.42, contact=0, contact_strength=0.5):
    """b torn and laid over a, with the physical signs of a real tear, not just a wavy line:
    - an irregular edge at several scales (waves + jaggies);
    - a band of exposed white paper core between the printed surface and the torn edge, varying in width
      (`core` px, min..max), with a fibrous texture and a translucent outer rim;
    - loose fibres sticking out past the edge;
    - a soft shadow cast by b's paper thickness onto a (`shadow`, `strength`; optional tight `contact` shadow),
      and a faint light on the edge.
    mask: L, 255 where b lies. b must extend a little past the mask (≈amp px) so the tear has content to show."""
    rng = np.random.default_rng(seed)
    w, h = mask.size
    base = _f(mask.convert("L").filter(ImageFilter.GaussianBlur(3)))           # 0..1 ramp around the boundary
    sd = (base - 0.5) * 2                                                       # rough signed distance, ±1 within ~3 px
    far = _f(mask.convert("L").filter(ImageFilter.GaussianBlur(amp))) - 0.5      # wider ramp to carry the displacement
    n_edge = _fractal(h, w, rng)
    n_core = (_fractal(h, w, rng, scales=(300, 60), weights=(1.0, 0.4)) + 1) / 2          # 0..1, band width
    n_fine = _fractal(h, w, rng, scales=(6, 3), weights=(1.0, 0.6))                        # paper-edge fuzz
    field = far * 2 + n_edge * 0.5                                                          # tear line where field = 0
    unit = 1.0 / max(1, amp)                                                                # field change per px, roughly
    band_px = core[0] + (core[1] - core[0]) * n_core
    printed = field > 0.0
    paper_m = field + n_fine * unit * 2.5 > -band_px * unit * 0.9                           # the paper reaches further than the print
    paper_m |= printed
    pa = _f(_im(paper_m.astype(np.float32)).filter(ImageFilter.GaussianBlur(0.6)))
    pr = _f(_im(printed.astype(np.float32)).filter(ImageFilter.GaussianBlur(0.8)))
    A, B = _f(a.convert("RGB")), _f(b.convert("RGB"))
    # shadow of the paper thickness: the torn edge lifts a little, so a soft shadow spreads onto a around it
    dark = _cast(Image.fromarray((pa * 255).astype(np.uint8)), shadow, strength, contact, contact_strength)
    out = A * (1 - (dark * (1 - pa))[..., None])
    # paper core: warm white with fibre streaks; outer rim translucent
    streak = rng.random((h // 2 + 1, w // 2 + 1)).astype(np.float32)
    streak = _f(_im(streak).resize((w, h), Image.BILINEAR).filter(ImageFilter.GaussianBlur(0.7)))
    tex = np.array(paper, np.float32) / 255 * (0.9 + 0.12 * streak[..., None])
    inner = _f(_im(printed.astype(np.float32)).filter(ImageFilter.GaussianBlur(float(band_px.mean()) * 0.6)))
    rim_alpha = np.clip(0.55 + inner * 1.2, 0, 1)                                           # thinner, see-through at the outer rim
    core_a = (pa * (1 - pr) * rim_alpha)[..., None]
    out = out * (1 - core_a) + tex * core_a
    # loose fibres past the edge
    edge = np.asarray(_im(paper_m.astype(np.float32)).filter(ImageFilter.FIND_EDGES)) > 100
    ys, xs = np.nonzero(edge)
    lay = Image.new("L", mask.size, 0); d = ImageDraw.Draw(lay)
    gy, gx = np.gradient(_f(_im(paper_m.astype(np.float32)).filter(ImageFilter.GaussianBlur(6))))
    for i in rng.choice(len(xs), size=min(fibres, len(xs)), replace=False) if len(xs) else []:
        x, y = xs[i], ys[i]
        nx, ny = -gx[y, x], -gy[y, x]; nn = math.hypot(nx, ny) or 1
        nx, ny = nx / nn, ny / nn
        L = rng.uniform(4, 18); bend = rng.uniform(-0.6, 0.6)
        pts = [(x + nx * L * t + ny * bend * L * t * t, y + ny * L * t - nx * bend * L * t * t) for t in np.linspace(0, 1, 5)]
        d.line(pts, fill=int(rng.integers(90, 190)), width=1)
    fib = _f(lay.filter(ImageFilter.GaussianBlur(0.4)))[..., None] * (1 - pa[..., None])
    out = out * (1 - fib) + tex * fib
    # printed surface of b on top, with a faint light along the tear
    out = out * (1 - pr[..., None]) + B * pr[..., None]
    lip = _f(_im(pa * (1 - pr)).filter(ImageFilter.GaussianBlur(1.5)))[..., None]
    out = out + 0.04 * lip
    return _im(out)
