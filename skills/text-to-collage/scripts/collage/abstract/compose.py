"""Compose one picture from a design (docs/ABSTRACT.md): fields laid like sheets of paper, each a surface;
forms crossing the fields and changing state in each; one accent; optional light effects.

All positions in a design are fractions of the picture (x of its width, y of its height); sizes of shapes are
fractions of its shorter side; line weights are px on a 2400 px canvas. So one design renders at any size and
any aspect ratio without cutting anything: every platform size is rendered on its own, not cropped.
"""
import cmath, math
import numpy as np
from PIL import Image, ImageDraw
from . import surfaces as S
from .. import seams, fx

SS = 2                       # supersampling of shape masks
PALETTE = {"paper": "#EFEBE1", "ink": "#161715", "deep": "#1F2A44", "mid": "#8A93A6", "light": "#F4F1E8", "accent": "#E4572E"}
SIZES = {"square_1x1": (2400, 2400), "link_1.91x1": (2400, 1257), "x_16x9": (2400, 1350), "portrait_4x5": (1920, 2400),
         "xhs_3x4": (1800, 2400), "wechat_2.35x1": (2400, 1021)}
FIELD_KEYS = ("box", "edge", "shape", "rotate", "glass", "name", "points", "query", "sources", "pick", "says", "from", "_cand")
COLOR_KEYS = ("color", "ink", "light", "dust", "vein", "fill", "tint")


def _im(a):
    return Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8))


def _f(im):
    return np.asarray(im.convert("RGB"), np.float32) / 255


def _col(c, pal):
    return S.rgb(pal.get(c, c) if isinstance(c, str) else c)


def _resolve(spec, pal):
    """palette names -> hex, everywhere a surface takes a colour."""
    out = {}
    for k, v in spec.items():
        if k in COLOR_KEYS and isinstance(v, str):
            out[k] = pal.get(v, v)
        elif k == "colors":
            out[k] = [pal.get(c, c) for c in v]
        elif isinstance(v, dict):
            out[k] = _resolve(v, pal)
        else:
            out[k] = v
    return out


# ---------- layout ----------

def boxes(design):
    """each field's box [x0, y0, x1, y1] in fractions. A field's own "box" wins; otherwise the layout places it."""
    lay = design.get("layout") or {"type": "full"}
    n = len(design["fields"])
    t = lay.get("type", "full")
    at = lay.get("at") or []
    if t == "strips":
        xs = [0] + list(at) + [1]
        auto = [[xs[i], 0, xs[i + 1], 1] for i in range(len(xs) - 1)]
    elif t == "bands":
        ys = [0] + list(at) + [1]
        auto = [[0, ys[i], 1, ys[i + 1]] for i in range(len(ys) - 1)]
    elif t == "quadrants":
        cx, cy = (at + [0.5, 0.5])[:2]
        auto = [[0, 0, cx, cy], [cx, 0, 1, cy], [0, cy, cx, 1], [cx, cy, 1, 1]]
    elif t == "sheet":                                   # a ground and sheets laid on it
        auto = [[0, 0, 1, 1]] + [lay.get("box", [0.42, 0.0, 1.0, 1.0])] * (n - 1)
    else:
        auto = [[0, 0, 1, 1]] * n
    out = []
    for i, f in enumerate(design["fields"]):
        if f.get("points"):                              # a sheet cut to any outline
            xs, ys = [p[0] for p in f["points"]], [p[1] for p in f["points"]]
            out.append([max(0, min(xs)), max(0, min(ys)), min(1, max(xs)), min(1, max(ys))])
        else:
            out.append(f.get("box") or (auto[i] if i < len(auto) else [0, 0, 1, 1]))
    return out


def _region(field, box, W, H):
    """L mask of where the field's sheet lies."""
    m = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(m)
    x0, y0, x1, y1 = box[0] * W, box[1] * H, box[2] * W, box[3] * H
    sh = field.get("shape")
    if field.get("points"):
        d.polygon([(p[0] * W, p[1] * H) for p in field["points"]], fill=255)
        return m
    if sh == "circle":
        cx, cy, r = (x0 + x1) / 2, (y0 + y1) / 2, min(x1 - x0, y1 - y0) / 2
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=255)
    else:
        d.rectangle([x0, y0, x1, y1], fill=255)
    rot = field.get("rotate")
    if rot:
        m = m.rotate(rot, Image.BICUBIC, center=((x0 + x1) / 2, (y0 + y1) / 2))
    return m


# ---------- shapes -> polylines ----------

def _circle(cx, cy, r, a0=0, a1=360, n=None):
    n = n or max(24, int(abs(a1 - a0) / 360 * max(64, r * 0.5)))
    t = np.radians(np.linspace(a0, a1, n))
    return np.stack([cx + r * np.cos(t), cy + r * np.sin(t)], 1)


def _smooth(pts, per=24):
    """Catmull-Rom through the points."""
    p = np.asarray(pts, np.float64)
    if len(p) < 3:
        return p
    q = np.vstack([p[0], p, p[-1]])
    out = []
    for i in range(1, len(q) - 2):
        t = np.linspace(0, 1, per, endpoint=False)[:, None]
        a, b, c, d = q[i - 1], q[i], q[i + 1], q[i + 2]
        out.append(0.5 * ((2 * b) + (-a + c) * t + (2 * a - 5 * b + 4 * c - d) * t ** 2 + (-a + 3 * b - 3 * c + d) * t ** 3))
    return np.vstack(out + [p[-1:]])


def _scaled(of, k):
    """one small shape, k times its size."""
    of = dict(of)
    for key in ("r", "radius", "amp", "width"):
        if key in of:
            of[key] = of[key] * k
    if "size" in of:
        of["size"] = [of["size"][0] * k, of["size"][1] * k]
    return of


def polylines(shape, W, H):
    """a shape as a list of (points px, closed)."""
    Smin = min(W, H)
    k = shape.get("shape")
    P = lambda xy: (xy[0] * W, xy[1] * H)
    if k == "circle":
        cx, cy = P(shape["at"])
        return [(_circle(cx, cy, shape["r"] * Smin), True)]
    if k == "arc":
        cx, cy = P(shape["at"])
        return [(_circle(cx, cy, shape["r"] * Smin, shape.get("from", 0), shape.get("to", 180)), False)]
    if k == "rect":
        cx, cy = P(shape["at"])
        w, h = shape["size"][0] * Smin / 2, shape["size"][1] * Smin / 2
        rad = min(shape.get("radius", 0) * Smin, w, h)
        if rad > 1:
            pts = np.vstack([_circle(cx + w - rad, cy - h + rad, rad, -90, 0, 12), _circle(cx + w - rad, cy + h - rad, rad, 0, 90, 12),
                             _circle(cx - w + rad, cy + h - rad, rad, 90, 180, 12), _circle(cx - w + rad, cy - h + rad, rad, 180, 270, 12)])
        else:
            pts = np.array([[cx - w, cy - h], [cx + w, cy - h], [cx + w, cy + h], [cx - w, cy + h]], np.float64)
        a = math.radians(shape.get("rotate", 0))
        if a:
            d = pts - [cx, cy]
            pts = np.stack([cx + d[:, 0] * math.cos(a) - d[:, 1] * math.sin(a), cy + d[:, 0] * math.sin(a) + d[:, 1] * math.cos(a)], 1)
        return [(pts, True)]
    if k == "band":                                      # a straight bar from one point to another
        (ax, ay), (bx, by) = P(shape["from"]), P(shape["to"])
        w = shape.get("width", 0.08) * Smin / 2
        L = math.hypot(bx - ax, by - ay) or 1
        nx, ny = -(by - ay) / L * w, (bx - ax) / L * w
        return [(np.array([[ax + nx, ay + ny], [bx + nx, by + ny], [bx - nx, by - ny], [ax - nx, ay - ny]]), True)]
    if k == "wedge":                                     # a beam: narrow at the tip, opening towards `to`
        (ax, ay), (bx, by) = P(shape["tip"]), P(shape["to"])
        sp = math.radians(shape.get("spread", 16)) / 2
        L, a = math.hypot(bx - ax, by - ay), math.atan2(by - ay, bx - ax)
        return [(np.array([[ax, ay], [ax + L * math.cos(a - sp), ay + L * math.sin(a - sp)],
                           [ax + L * math.cos(a + sp), ay + L * math.sin(a + sp)]]), True)]
    if k == "wave":
        x0, x1 = shape.get("x", [0, 1])
        xs = np.linspace(x0 * W, x1 * W, 400)
        lam = shape.get("length", 0.3) * W
        ys = shape.get("y", 0.5) * H - shape.get("amp", 0.1) * Smin * np.sin((xs - x0 * W) / lam * 2 * np.pi + math.radians(shape.get("phase", 0)))
        return [(np.stack([xs, ys], 1), False)]
    if k == "spiral":
        cx, cy = P(shape["at"])
        turns, r1 = shape.get("turns", 3), shape["r"] * Smin
        t = np.linspace(0, turns * 2 * np.pi, int(160 * turns))
        r = r1 * np.exp(-0.306349 * (turns * 2 * np.pi - t))          # golden spiral growth
        sgn = -1 if shape.get("dir") == "ccw" else 1
        a0 = math.radians(shape.get("rotate", 0))
        return [(np.stack([cx + r * np.cos(sgn * t + a0), cy + r * np.sin(sgn * t + a0)], 1), False)]
    if k in ("path", "polygon"):
        pts = np.array([P(p) for p in shape["points"]], np.float64)
        closed = k == "polygon" or shape.get("closed", False)
        if shape.get("smooth", k == "path") and not closed:
            pts = _smooth(pts)
        return [(pts, closed)]
    if k == "repeat":                                    # one small shape in rows and columns
        x0, y0, x1, y1 = shape.get("box", [0.1, 0.1, 0.9, 0.9])
        cols, rows = shape.get("cols", 4), shape.get("rows", 4)
        skip = set(shape.get("skip") or [])
        only = set(shape["only"]) if shape.get("only") is not None else None
        of = dict(shape.get("of") or {"shape": "circle", "r": 0.04})
        jit, sc = float(shape.get("jitter", 0)), shape.get("scale")          # some disorder: each one off its place, each its own size
        rng = np.random.default_rng(int(shape.get("seed", 7)))
        out = []
        for j in range(rows):
            for i in range(cols):
                n = j * cols + i
                dx, dy, k_ = rng.uniform(-0.5, 0.5), rng.uniform(-0.5, 0.5), rng.uniform(0, 1)      # drawn for every cell, so skipping one moves no other
                if n in skip or (only is not None and n not in only):
                    continue
                fx_ = (i + 0.5 + (0.5 if shape.get("stagger") and j % 2 else 0)) / (cols + (0.5 if shape.get("stagger") else 0))
                one = _scaled(of, sc[0] + (sc[1] - sc[0]) * k_) if sc else dict(of)
                one["at"] = [x0 + (x1 - x0) * (fx_ + jit * dx / cols), y0 + (y1 - y0) * (j + 0.5 + jit * dy) / rows]
                out += polylines(one, W, H)
        return out
    if k == "group":                                     # the same small shape placed by hand: [x, y] or [x, y, size ×] or [x, y, size ×, turn°]
        out = []
        for a in shape.get("at") or []:
            one = _scaled(shape.get("of") or {"shape": "circle", "r": 0.04}, a[2] if len(a) > 2 else 1)
            one["at"] = [a[0], a[1]]
            if len(a) > 3:
                one["rotate"] = one.get("rotate", 0) + a[3]
            out += polylines(one, W, H)
        return out
    if k == "grid":                                      # a layer of grid lines lying over whatever is under its box
        x0, y0, x1, y1 = shape.get("box", [0, 0, 1, 1])
        X0, Y0, X1, Y1 = x0 * W, y0 * H, x1 * W, y1 * H
        p = max(0.01, shape.get("pitch", 0.06)) * Smin
        xs = list(np.arange(X0, X1 - 0.3 * p, p)) + [X1]
        ys = list(np.arange(Y0, Y1 - 0.3 * p, p)) + [Y1]
        segs = [((x, Y0), (x, Y1)) for x in xs] + [((X0, y), (X1, y)) for y in ys]
        a, cx, cy = math.radians(shape.get("rotate", 0)), (X0 + X1) / 2, (Y0 + Y1) / 2
        turn = lambda q: (cx + (q[0] - cx) * math.cos(a) - (q[1] - cy) * math.sin(a), cy + (q[0] - cx) * math.sin(a) + (q[1] - cy) * math.cos(a))
        return [(np.array([turn(s), turn(e)], np.float64), False) for s, e in segs]
    if k == "trail":                                     # a rectangle caught in steps on its way from one sheet to another
        def rect(e):                                     # the steps turn, move and shrink together, so their centres lie on a logarithmic spiral
            x0, y0, x1, y1 = e["box"]
            return complex((x0 + x1) / 2 * W, (y0 + y1) / 2 * H), (x1 - x0) * W, (y1 - y0) * H, -math.radians(e.get("rotate", 0))
        (a, aw, ah, ar), (b, bw, bh, br) = rect(shape["from"]), rect(shape["to"])
        n = max(1, int(shape.get("count", 3)))
        s_ = math.sqrt((bw * bh) / (aw * ah))
        m = s_ * cmath.exp(1j * (br - ar))
        pole = None if abs(1 - m) < 0.04 else (b - m * a) / (1 - m)
        out = []
        for j in range(1, n + 1):
            t = j / (n + 1)
            c = a + (b - a) * t if pole is None else pole + (s_ ** t) * cmath.exp(1j * (br - ar) * t) * (a - pole)
            w, h, r = aw ** (1 - t) * bw ** t / 2, ah ** (1 - t) * bh ** t / 2, ar + (br - ar) * t
            pts = [c + complex(dx, dy) * cmath.exp(1j * r) for dx, dy in ((-w, -h), (w, -h), (w, h), (-w, h))]
            out.append((np.array([[q.real, q.imag] for q in pts]), True))
        return out
    raise ValueError(f"不认识的形 {k!r}，可用：circle arc rect band wedge wave spiral path polygon repeat group grid trail")


def _dash(pts, on, off):
    seg = np.hypot(*np.diff(pts, axis=0).T)
    s = np.concatenate([[0], np.cumsum(seg)])
    out, t = [], 0.0
    while t < s[-1]:
        a, b = t, min(t + on, s[-1])
        ts = np.concatenate([[a], s[(s > a) & (s < b)], [b]])
        out.append(np.stack([np.interp(ts, s, pts[:, 0]), np.interp(ts, s, pts[:, 1])], 1))
        t += on + off
    return out


def fill_mask(pl, W, H):
    m = Image.new("L", (W * SS, H * SS), 0)
    d = ImageDraw.Draw(m)
    for pts, closed in pl:
        if closed and len(pts) >= 3:
            d.polygon([(float(x) * SS, float(y) * SS) for x, y in pts], fill=255)
    return np.asarray(m.resize((W, H), Image.LANCZOS), np.float32) / 255


def stroke_mask(pl, W, H, width, dash=None):
    m = Image.new("L", (W * SS, H * SS), 0)
    d = ImageDraw.Draw(m)
    w = max(1, int(round(width * SS)))
    for pts, closed in pl:
        if closed:
            pts = np.vstack([pts, pts[:2]])
        parts = _dash(pts, *dash) if dash else [pts]
        for p in parts:
            if len(p) >= 2:
                d.line([(float(x) * SS, float(y) * SS) for x, y in p], fill=255, width=w, joint="curve")
                if w > 3:
                    for x, y in (p[0], p[-1]):
                        d.ellipse([x * SS - w / 2, y * SS - w / 2, x * SS + w / 2, y * SS + w / 2], fill=255)
    return np.asarray(m.resize((W, H), Image.LANCZOS), np.float32) / 255


# ---------- states: how a form shows in one field ----------

def _shift(m, dx, dy):
    return np.roll(np.roll(m, int(round(dy)), 0), int(round(dx)), 1)


def apply_state(img, pl, st, vis, W, H, u, pal, seed, root=None):
    """draw the form (polylines pl) into img where `vis` (0..1) is, in the given state."""
    style = st.get("style", "solid")
    if style == "none":
        return img
    col = _col(st.get("color", "ink"), pal)
    width = st.get("width", 10) * u
    has_fill = any(c for _, c in pl)
    wants_fill = style in ("solid", "ghost", "hatch", "cut", "emboss", "glow", "broken") and has_fill and not st.get("stroke")
    if style == "dashed":
        m = stroke_mask(pl, W, H, width, [x * u for x in st.get("dash", [46, 30])])
    elif style == "dotted":
        m = stroke_mask(pl, W, H, width, [0.01, st.get("gap", 34) * u])
    elif style == "outline" or not wants_fill:
        m = stroke_mask(pl, W, H, width)
    else:
        m = fill_mask(pl, W, H)
    m = m * vis
    v3 = lambda a: a[..., None]
    if style in ("solid", "outline", "dashed", "dotted"):
        a = st.get("alpha", 1.0)
        tex = 0.94 + 0.12 * S.value_noise(H, W, 5 * u, seed + 1)          # ink is never perfectly even
        if style == "solid" and wants_fill and a >= 0.95:                 # a filled shape is card too: it has a tooth, like the sheets
            tex = tex + S.relief(S.fbm(H, W, max(2.0, 2.6 * u), seed + 2, 2, gain=0.7), 0.016) \
                + (S.fbm(H, W, 220 * u, seed + 5, 2) - 0.5) * 0.05
        return img * (1 - v3(m * a)) + np.clip(col * v3(tex), 0, 1) * v3(m * a)
    if style == "ghost":
        a = st.get("alpha", 0.28)
        return img * (1 - v3(m) * a) + img * col * v3(m) * a
    if style == "hatch":
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        ang = math.radians(st.get("angle", 45)); p = st.get("pitch", 16) * u
        t = (xx * math.cos(ang) + yy * math.sin(ang)) / p
        ln = np.clip(st.get("weight", 2.2) * u / 2 + 0.5 - np.abs(t - np.round(t)) * p, 0, 1)
        edge = stroke_mask(pl, W, H, st.get("weight", 2.2) * u) * vis
        k = np.maximum(ln * m, edge)
        return img * (1 - v3(k)) + col * v3(k)
    if style == "glow":
        halo = np.clip(S._blur(m, st.get("spread", 26) * u) * 1.5, 0, 1) * vis
        out = 1 - (1 - img) * (1 - col * v3(halo) * st.get("strength", 0.55))
        return out * (1 - v3(m)) + col * v3(m)
    if style == "broken":                                # the form is there but breaking up
        keep = st.get("keep", 0.55)
        n = S.value_noise(H, W, st.get("grain", 7) * u, seed + 3, sx=st.get("stretch", 4))
        row = S.value_noise(H, 1, 3 * u, seed + 4)
        jit = ((row - 0.5) * st.get("jitter", 40) * u).astype(np.int32)[:, 0]
        mj = np.stack([np.roll(m[y], jit[y]) for y in range(H)]) if st.get("jitter", 40) else m
        k = mj * S.smooth(1 - keep - 0.12, 1 - keep + 0.12, n) * vis
        return img * (1 - v3(k)) + col * v3(k)
    if style == "emboss":                                # pressed into (or raised from) the sheet
        d = st.get("depth", 5) * u * (1 if st.get("raised") else -1)
        hi = np.clip(_shift(m, -d, -d) - m, 0, 1); lo = np.clip(_shift(m, d, d) - m, 0, 1)
        hi2 = np.clip(m - _shift(m, d, d), 0, 1); lo2 = np.clip(m - _shift(m, -d, -d), 0, 1)
        out = img * (1 - v3(m) * st.get("tone", 0.16))
        out = out * (1 - v3(np.maximum(lo, lo2)) * 0.6)
        return np.clip(out + v3(np.maximum(hi, hi2)) * 0.32, 0, 1)
    if style == "cut":                                   # an opening: another surface shows in it (covering only, no depth)
        spec = _resolve(st.get("shows") or {"surface": "card", "color": "ink"}, pal)
        under = S.make(spec, H, W, u, seed + 9, root)
        return img * (1 - v3(m)) + under * v3(m)
    raise ValueError(f"不认识的状态 {style!r}，可用：solid outline dashed dotted ghost hatch glow broken emboss cut none")


# ---------- the picture ----------

def _edge(canvas, sheet, mask, field, u, seed):
    e = field.get("edge", "clean")
    e = {"type": e} if isinstance(e, str) else dict(e)
    t = e.pop("type", "clean")
    px = lambda k, d: int(round(e.get(k, d) * u))
    if t == "torn":                                      # the torn edge shows its paper core and fibres; it casts no shadow
        return seams.torn(canvas, sheet, mask, amp=max(6, px("amp", 34)), core=(max(2, px("core_min", 5)), max(4, px("core_max", 22))),
                          shadow=0, fibres=int(e.get("fibres", 900) * u), seed=seed, contact=0)
    if t == "reeded":
        return seams.reeded(canvas, sheet, mask, band=max(20, px("band", 260)), pitch=max(6, px("pitch", 46)),
                            vertical=e.get("vertical", True))
    if t == "halftone":
        return seams.halftone(canvas, sheet, mask, band=max(30, px("band", 420)), cell=max(6, px("cell", 34)), angle=e.get("angle", 45))
    if t == "warp":
        return seams.warp(canvas, sheet, mask, band=max(20, px("band", 300)), amp=max(4, px("amp", 90)), scale=max(10, px("scale", 180)), seed=seed)
    return seams.clean(canvas, sheet, mask)              # "clean" and "flush": a cut edge. Sheets cover each other; they have no height


def _glass(img, vis, g, u):
    """the field is seen through fluted glass: each rib bends what is behind it."""
    H, W = vis.shape
    pitch = max(4, g.get("pitch", 26) * u)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    pos = yy if g.get("dir", "h") == "h" else xx
    ph = (pos % pitch) / pitch - 0.5
    sh = np.sin(ph * 2 * np.pi) * pitch * g.get("power", 0.16)
    sy, sx = (np.clip(yy - sh, 0, H - 1), xx) if g.get("dir", "h") == "h" else (yy, np.clip(xx - sh, 0, W - 1))
    out = fx._sample(img, sx, sy) * (0.9 + 0.16 * np.cos(ph * 2 * np.pi))[..., None]
    out = out + S.smooth(0.1, 0.0, np.abs(ph + 0.18))[..., None] * 0.07          # a thin highlight down each rib
    out = out - S.smooth(0.4, 0.5, np.abs(ph))[..., None] * 0.14
    return img * (1 - vis[..., None]) + np.clip(out, 0, 1) * vis[..., None]


def _bbox(m, W, H):
    """where a mask is, as [x0, y0, x1, y1] in fractions of the picture; None when it is nowhere."""
    ys, xs = np.nonzero(m > 0.5)
    if not len(xs):
        return None
    return [round(float(xs.min() / W), 3), round(float(ys.min() / H), 3), round(float((xs.max() + 1) / W), 3), round(float((ys.max() + 1) / H), 3)]


def render(design, size=(2400, 2400), root=None, info=None):
    """the picture as an RGB PIL image. `info` (a dict) receives measurements for the quality check."""
    W, H = size
    u = min(W, H) / 2400
    pal = {**PALETTE, **(design.get("palette") or {})}
    seed = int(design.get("seed", 7))
    fields, bx = design["fields"], boxes(design)
    regions, canvas = [], None
    for i, (f, b) in enumerate(zip(fields, bx)):
        spec = _resolve({k: v for k, v in f.items() if k not in FIELD_KEYS}, pal)
        reg = _region(f, b, W, H)
        pad = int(70 * u) + (int(0.05 * max(W, H)) if f.get("rotate") else 0)
        x0, y0 = max(0, int(b[0] * W) - pad), max(0, int(b[1] * H) - pad)
        x1, y1 = min(W, int(math.ceil(b[2] * W)) + pad), min(H, int(math.ceil(b[3] * H)) + pad)
        fx0, fy0, fx1, fy1 = int(b[0] * W) - pad, int(b[1] * H) - pad, int(math.ceil(b[2] * W)) + pad, int(math.ceil(b[3] * H)) + pad
        over = spec["surface"] == "photo" and (fx0 < 0 or fy0 < 0 or fx1 > W or fy1 > H) and fx1 - fx0 <= 3 * W and fy1 - fy0 <= 3 * H
        if over:                                         # a sheet that runs past the picture: the picture crops it
            surf = S.make(spec, fy1 - fy0, fx1 - fx0, u, seed + 37 * i, root)[y0 - fy0:y1 - fy0, x0 - fx0:x1 - fx0]
        else:
            surf = S.make(spec, y1 - y0, x1 - x0, u, seed + 37 * i, root)
        sw, sh_ = (fx1 - fx0, fy1 - fy0) if over else (x1 - x0, y1 - y0)
        if spec["surface"] == "photo" and info is not None:
            im = Image.open(root / spec["file"] if root and not str(spec["file"]).startswith("/") else spec["file"])
            from . import quality
            info.setdefault("photos", []).append({"field": i, "file": str(spec["file"]), "source": list(im.size),
                                                  "scale": round(max(sw / im.width, sh_ / im.height), 2),
                                                  "blur": round(quality.blur_map(_im(surf))[1], 3)})
        sheet = Image.new("RGB", (W, H), tuple(int(c * 255) for c in _col("paper", pal)))
        sheet.paste(_im(surf), (x0, y0))
        canvas = sheet if canvas is None else _edge(canvas, sheet, reg, f, u, seed + 5 * i)
        regions.append(np.asarray(reg, np.float32) / 255)
    vis = []
    for i, r in enumerate(regions):                      # what of each sheet is not covered by later ones
        v = r.copy()
        for later in regions[i + 1:]:
            v = v * (1 - later)
        vis.append(v)
    if info is not None:                                 # how much of the picture each sheet takes; real = found materials
        info["field_share"] = [round(float(v.mean()), 3) for v in vis]
        info["field_box"] = [_bbox(v, W, H) for v in vis]
        on = []                                          # for each sheet: how much of it lies on each earlier sheet (the one showing there)
        for j, r in enumerate(regions):
            row, top = {}, np.zeros_like(r)
            for i in range(j - 1, -1, -1):
                part = regions[i] * (1 - top)
                top = np.maximum(top, regions[i])
                s_ = float((part * r).sum() / (r.sum() + 1e-6))
                if s_ > 0.005:
                    row[i] = round(s_, 3)
            on.append(row)
        info["lies_on"] = on
        info["real_share"] = round(float(sum(v.mean() for v, f in zip(vis, fields) if f.get("surface") == "photo")), 3)
    img = _f(canvas)
    cover = []
    for k, form in enumerate(design.get("forms") or []):
        if form.get("shape") == "trail":                 # "from"/"to" may name a sheet by its number: its box and tilt are used
            form = dict(form)
            for end in ("from", "to"):
                e = form.get(end)
                if isinstance(e, int) and 0 <= e < len(fields):
                    form[end] = {"box": bx[e], "rotate": fields[e].get("rotate", 0)}
                elif not (isinstance(e, dict) and e.get("box")):
                    raise ValueError(f"trail 的 {end} 写一块的序号（从 0 数），或 {{\"box\": [x0, y0, x1, y1], \"rotate\": 角度}}")
        pl = polylines(form, W, H)
        states = form.get("states")
        row, real = [], []                               # real: the sheets where this form opens onto a real picture
        for i in range(len(fields)):
            st = (states[i] if isinstance(states, list) and i < len(states) else None) or form.get("state") or {"style": "solid"}
            if isinstance(states, dict):
                st = states.get(str(i)) or states.get(fields[i].get("name", "")) or form.get("state") or {"style": "none"}
            if vis[i].max() > 0:
                img = apply_state(img, pl, st, vis[i], W, H, u, pal, seed + 11 * k + i, root)
            row.append(st.get("style", "solid"))
            if st.get("style") == "cut" and (st.get("shows") or {}).get("surface") == "photo":
                real.append(i)
        m = np.maximum(fill_mask(pl, W, H), stroke_mask(pl, W, H, 12 * u))
        ys, xs = np.nonzero(m > 0.5)
        cover.append({"fields": [i for i in range(len(fields)) if (m * vis[i]).sum() > 0.002 * m.sum() + 1 and row[i] != "none"],
                      "on": {i: round(float((m * vis[i]).sum() / (m.sum() + 1e-6)), 3) for i in range(len(fields)) if row[i] != "none"},
                      "box": _bbox(m, W, H), "real_on": real,
                      "span": [round(float(np.ptp(xs) / W), 2), round(float(np.ptp(ys) / H), 2)] if len(xs) else [0, 0],
                      "bleeds": bool(len(xs) and (xs.min() <= 2 or ys.min() <= 2 or xs.max() >= W - 3 or ys.max() >= H - 3))})
    for i, f in enumerate(fields):
        if f.get("glass"):
            img = _glass(img, vis[i], f["glass"] if isinstance(f["glass"], dict) else {}, u)
    acc = design.get("accent")
    if acc:
        s = acc.get("size", 0.02)
        sh = acc.get("shape", "dot")
        shape = ({"shape": "circle", "at": acc["at"], "r": s} if sh in ("dot", "ring") else
                 {"shape": "rect", "at": acc["at"], "size": [s * 2, s * 2], "rotate": acc.get("rotate", 0)})
        pl = polylines(shape, W, H)
        m = stroke_mask(pl, W, H, acc.get("width", 8) * u) if sh == "ring" else fill_mask(pl, W, H)
        img = img * (1 - m[..., None]) + _col(acc.get("color", "accent"), pal) * m[..., None]
    out = _im(img)
    for e in design.get("fx") or []:
        e = dict(e); name = e.pop("fx")
        at = e.pop("at", None)
        if name not in ("glow", "rays", "bloom", "zoom_blur", "streak", "swirl", "chroma", "punch", "vignette"):
            raise ValueError(f"不认识的光效 {name!r}")
        if at is not None:
            e["center"] = (at[0] * W, at[1] * H)
        for k in ("radius", "length"):
            if k in e:
                e[k] = e[k] * u if name != "bloom" else max(2, e[k] * u)
        if name == "glow" and "color" in e:
            e["color"] = tuple(int(c * 255) for c in _col(e["color"], pal))
        out = getattr(fx, name)(out, **e)
    if info is not None:
        info["forms"] = cover
        info["size"] = [W, H]
        from . import quality                            # sharpness is measured before the grain goes on: grain must not hide blur
        info["blur_before_grain"] = quality.blur_map(out)[1]
    return film(out, u, seed)


def film(im, u, seed):
    """the last pass, over everything: grain as on a print or a negative, heaviest in the middle tones, in two sizes."""
    a = _f(im)
    H, W = a.shape[:2]
    lum = a.mean(2)
    g = S.grain(H, W, seed + 901, 0.026) + (S.grain(H, W, seed + 902, 0.016, 2.4 * u) if 2.4 * u > 1.2 else 0)
    return _im(np.clip(a + (g * (0.5 + 2.2 * lum * (1 - lum)))[..., None], 0, 1))
