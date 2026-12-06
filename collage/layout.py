"""Auto layout: the program proposes candidates, the Agent picks one (docs/LAYOUT.md).

Five jobs, each a function here:
  1. subject   propose_key(img)            a first guess at the key area (spectral-residual saliency); the Agent
                                            confirms or replaces it by looking at key_sheet(...)
  2. fit       fit(...)                     which window of a material to take and at what scale, so that its key
                                            area lands on an anchor of its field, within the resolution limit
  3. geometry  structure(kind, ratio)       field rectangles and seam lines for a structure
  4. checks    check(...)                   hard floors: resolution, keys clear of seams, primary key inside every
                                            platform crop, key still readable at feed size
  5. crops     crop_windows / crops_auto    one window per platform ratio, chosen around the keys, not one shared
                                            centre point

candidates(spec) enumerates structures x anchors x key sizes, drops what fails the floors, and returns a few
DIFFERENT layouts (not the n best variations of one), so the Agent's choice is a real choice. It does not rank
taste: the score only orders layouts that pass, the Agent decides by looking at candidate_sheet(...).
Coordinates: material keys in the material's own pixels; everything else in master pixels (2400 x 2400).
"""
import itertools, math
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from . import kit

S = kit.MASTER
G = 0.382
ANCHORS = {
    "center": [(0.5, 0.5)],
    "golden": [(a, b) for a in (G, 1 - G) for b in (G, 1 - G)],
    "thirds": [(a, b) for a in (1 / 3, 2 / 3) for b in (1 / 3, 2 / 3)],
    "axis": [(0.5, G), (0.5, 1 - G)],          # centred across, golden up/down: survives the WeChat share square
}
SEAM_POS = (G, 0.5, 1 - G)            # where along a seam a key may sit when its anchor is "seam"


# ---------- 1. subject ----------

def propose_key(img, keep=0.6):
    """first guess at the key area: spectral-residual saliency, then the box around the peak that holds `keep`
    of the saliency mass. Only a proposal; the Agent looks and decides."""
    small = img.convert("L"); small.thumbnail((256, 256))
    a = np.asarray(small, np.float32) / 255
    F = np.fft.fft2(a)
    logA, ph = np.log(np.abs(F) + 1e-6), np.angle(F)
    k = np.ones((3, 3), np.float32) / 9
    pad = np.pad(logA, 1, mode="wrap")
    avg = sum(pad[i:i + logA.shape[0], j:j + logA.shape[1]] * k[i, j] for i in range(3) for j in range(3))
    sal = np.abs(np.fft.ifft2(np.exp(logA - avg + 1j * ph))) ** 2
    sal = np.asarray(Image.fromarray((sal / sal.max() * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(6)), np.float32)
    h, w = sal.shape
    py, px = np.unravel_index(np.argmax(sal), sal.shape)
    tot = sal.sum()
    for r in range(4, max(w, h)):
        x0, y0, x1, y1 = max(0, px - r), max(0, py - r), min(w, px + r), min(h, py + r)
        if sal[y0:y1, x0:x1].sum() >= keep * tot:
            break
    f = img.size[0] / w
    return [int(x0 * f), int(y0 * f), int(x1 * f), int(y1 * f)]


def key_box(key, r=60):
    """a key is {"box": [x0,y0,x1,y1]} or {"point": [x,y]} (a point becomes a small box of radius r). Optional
    "pin": [x,y], the point that must land on the anchor (default: the box centre), e.g. where a bolt strikes.
    Optional "core": [x0,y0,x1,y1], the part every platform crop must keep (default: half the box, see core()).
    Optional "also": [[x0,y0,x1,y1], ...], secondary areas the crops keep where they can (the row of tubes)."""
    if "box" in key:
        return tuple(map(float, key["box"]))
    x, y = key["point"]
    return (x - r, y - r, x + r, y + r)


def key_sheet(img, keys, path, width=1200):
    """the material with its key boxes drawn, for the Agent to confirm the keys by eye."""
    im = img.convert("RGB").copy(); f = width / im.width
    im = im.resize((width, int(im.height * f)))
    d = ImageDraw.Draw(im)
    for i, k in enumerate(keys):
        x0, y0, x1, y1 = [v * f for v in key_box(k)]
        d.rectangle([x0, y0, x1, y1], outline=(255, 210, 0), width=4)
        d.text((x0 + 6, y0 + 4), str(i + 1), fill=(255, 210, 0), font=_font(28))
    im.save(path, quality=88)


# ---------- 3. geometry ----------

PHI = (1 + 5 ** 0.5) / 2


def structure(kind, ratio=0.5, size=(S, S), n=2):
    """field rectangles and seams. seams: ("v", x) or ("h", y) across the whole canvas, or ("v", x, y0, y1) /
    ("h", y, x0, x1) for a seam that runs only part of the way (golden spiral).
    quadrants: ratio = (ox, oy), the crossing point as fractions of the canvas; fields tl, tr, bl, br.
    spiral: ratio = "" | "fx" | "fy" | "fxy" (mirrored left-right / top-bottom); n fields = n - 1 pieces cut off
    in turn (each a square on a golden rectangle) and the rest at the eye."""
    W, H = size
    if kind == "full":
        return [(0, 0, W, H)], []
    if kind == "split_v":
        x = int(W * ratio); return [(0, 0, x, H), (x, 0, W, H)], [("v", x)]
    if kind == "split_h":
        y = int(H * ratio); return [(0, 0, W, y), (0, y, W, H)], [("h", y)]
    if kind == "bands_v":                       # three vertical bands, the middle one `ratio` wide
        a = int(W * (1 - ratio) / 2); b = W - a
        return [(0, 0, a, H), (a, 0, b, H), (b, 0, W, H)], [("v", a), ("v", b)]
    if kind == "bands_h":                       # three horizontal bands, the middle one `ratio` high
        a = int(H * (1 - ratio) / 2); b = H - a
        return [(0, 0, W, a), (0, a, W, b), (0, b, W, H)], [("h", a), ("h", b)]
    if kind == "quadrants":
        ox, oy = int(W * ratio[0]), int(H * ratio[1])
        return [(0, 0, ox, oy), (ox, 0, W, oy), (0, oy, ox, H), (ox, oy, W, H)], [("v", ox), ("h", oy)]
    if kind == "spiral":
        return _spiral(W, H, n, ratio)
    raise ValueError(kind)


def _spiral(W, H, n, flip=""):
    """golden spiral: cut a piece off one side, then the next side round (left, top, right, bottom on a landscape
    canvas; top, right, bottom, left on a portrait one), always across the long side of what is left. The piece is a square when what is left is a golden
    rectangle (as in seams.golden_squares); on other canvases it is 1/PHI of the side, so the rest becomes golden."""
    x0, y0, x1, y1 = 0.0, 0.0, float(W), float(H)
    order = ["l", "t", "r", "b"] if W >= H else ["t", "r", "b", "l"]
    rects, seams = [], []
    j = 0
    for i in range(n - 1):
        long_x = (x1 - x0) >= (y1 - y0)
        while (order[j % 4] in "lr") != long_x:     # cut across the long side: skip a side that runs along it
            j += 1
        side = order[j % 4]; j += 1
        along, other = (x1 - x0, y1 - y0) if side in "lr" else (y1 - y0, x1 - x0)
        c = other if other <= along / PHI * 1.01 else along / PHI
        if side == "l":
            rects.append((x0, y0, x0 + c, y1)); x0 += c; seams.append(("v", x0, y0, y1))
        elif side == "r":
            rects.append((x1 - c, y0, x1, y1)); x1 -= c; seams.append(("v", x1, y0, y1))
        elif side == "t":
            rects.append((x0, y0, x1, y0 + c)); y0 += c; seams.append(("h", y0, x0, x1))
        else:
            rects.append((x0, y1 - c, x1, y1)); y1 -= c; seams.append(("h", y1, x0, x1))
    rects.append((x0, y0, x1, y1))
    rects = [tuple(int(round(v)) for v in r) for r in rects]
    seams = [(o,) + tuple(int(round(v)) for v in s) for o, *s in seams]
    if "x" in flip:
        rects = [(W - r[2], r[1], W - r[0], r[3]) for r in rects]
        seams = [("v", W - s[1], s[2], s[3]) if s[0] == "v" else ("h", s[1], W - s[3], W - s[2]) for s in seams]
    if "y" in flip:
        rects = [(r[0], H - r[3], r[2], H - r[1]) for r in rects]
        seams = [("h", H - s[1], s[2], s[3]) if s[0] == "h" else ("v", s[1], H - s[3], H - s[2]) for s in seams]
    return rects, seams


def _seg(s, size=(S, S)):
    """a seam as (orientation, position, start, end along it)."""
    o, v = s[0], s[1]
    lo, hi = (s[2], s[3]) if len(s) > 2 else (0, size[1] if o == "v" else size[0])
    return o, v, lo, hi


def _default_ratios(kind):
    """split: share of the first field; bands: share of the middle band; quadrants: crossing point; spiral: mirror."""
    return {"full": [1.0], "bands_v": [0.333, 0.382, 0.45], "bands_h": [0.333, 0.382, 0.45],
            "quadrants": [(G, G), (1 - G, G), (G, 1 - G), (1 - G, 1 - G), (0.5, 0.5)],
            "spiral": ["", "fx", "fy", "fxy"]}.get(kind, [G, 0.5, 1 - G])


def _rkey(r):
    """a split ratio as it goes into a signature (float, crossing point, mirror flag or hole label)."""
    if isinstance(r, (list, tuple)):
        return [round(v, 3) for v in r]
    return r if isinstance(r, str) else round(r, 3)


def anchor_points(rect, kinds, seams, size=(S, S), extra=None):
    """master-pixel anchor points for one field: golden / thirds / center inside it, on a seam it touches, or
    the points listed in extra[kind] (a hole's own anchors)."""
    x0, y0, x1, y1 = rect
    pts = []
    for k in kinds:
        if k == "seam":
            for s in seams:
                o, v, lo, hi = _seg(s, size)
                a, b = (max(x0, lo), min(x1, hi)) if o == "h" else (max(y0, lo), min(y1, hi))
                if b <= a:
                    continue
                if o == "h" and v in (y0, y1):
                    pts += [((a + (b - a) * t, v), "seam") for t in SEAM_POS]
                if o == "v" and v in (x0, x1):
                    pts += [((v, a + (b - a) * t), "seam") for t in SEAM_POS]
        elif extra and k in extra:
            pts += [(tuple(p), k) for p in extra[k]]
        elif k in ANCHORS:
            pts += [((x0 + (x1 - x0) * a, y0 + (y1 - y0) * b), k) for a, b in ANCHORS[k]]
    return pts


# ---------- 2. fit ----------

def fit(src_size, key, rect, anchor, key_frac, max_up=2.0):
    """window of the material so that the key's centre lands on `anchor` and the key's long side is `key_frac`
    of the field's short side. The window must lie inside the material and cover the whole field, so the scale
    is raised if needed and the window is clamped; `miss` = how far (master px) the key ended up from the anchor."""
    W, H = src_size
    fx0, fy0, fx1, fy1 = rect; fw, fh = fx1 - fx0, fy1 - fy0
    kx0, ky0, kx1, ky1 = key_box(key)
    kcx, kcy = key.get("pin") or ((kx0 + kx1) / 2, (ky0 + ky1) / 2)    # the point that goes on the anchor
    s = key_frac * min(fw, fh) / max(kx1 - kx0, ky1 - ky0)
    s = max(s, fw / W, fh / H)
    ww, wh = fw / s, fh / s
    left = kcx - (anchor[0] - fx0) / s; top = kcy - (anchor[1] - fy0) / s
    lc, tc = min(max(left, 0), W - ww), min(max(top, 0), H - wh)
    miss = math.hypot(lc - left, tc - top) * s
    key_out = (fx0 + (kx0 - lc) * s, fy0 + (ky0 - tc) * s, fx0 + (kx1 - lc) * s, fy0 + (ky1 - tc) * s)
    px, py = fx0 + (kcx - lc) * s, fy0 + (kcy - tc) * s
    return {"scale": s, "window": (lc, tc, lc + ww, tc + wh), "miss": miss, "blurry": s > max_up,
            "key_out": key_out, "pin_out": (px, py), "rect": rect,
            "also_out": [(fx0 + (b[0] - lc) * s, fy0 + (b[1] - tc) * s, fx0 + (b[2] - lc) * s, fy0 + (b[3] - tc) * s)
                         for b in key.get("also", [])],
            "core_out": (fx0 + (key["core"][0] - lc) * s, fy0 + (key["core"][1] - tc) * s,
                         fx0 + (key["core"][2] - lc) * s, fy0 + (key["core"][3] - tc) * s) if "core" in key
                        else core(key_out, (px, py))}


def core(box, pin=None, frac=0.5, cap=900):
    """the part of a key that every platform crop must keep: half the box around the pin (or centre), at most
    `cap` px on a side so it still fits the 2.35:1 cover (1021 px high). The whole box is kept where possible."""
    cx, cy = pin or ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
    hw, hh = min((box[2] - box[0]) * frac, cap) / 2, min((box[3] - box[1]) * frac, cap) / 2
    return (cx - hw, cy - hh, cx + hw, cy + hh)


# ---------- 5. crops ----------

def _inside(box, win, margin=0):
    return box[0] >= win[0] + margin and box[1] >= win[1] + margin and box[2] <= win[2] - margin and box[3] <= win[3] - margin


OUTPUT = {"link_1.91x1": (1200, 627), "x_16x9": (1600, 900), "square_1x1": (1080, 1080),
          "portrait_4x5": (1080, 1350), "xhs_3x4": (1080, 1440), "wechat_2.35x1": (900, 383)}


def _positions(lo, hi, w, boxes, centre, axis):
    """the few window positions along one axis worth testing: the ends of the allowed range, the centred one,
    and those that put a box edge on a window edge (where 'inside' changes)."""
    if lo > hi:
        return []
    c = [lo, hi, centre - w / 2]
    for b in boxes:
        c += [b[axis], b[axis + 2] - w]
    return sorted({min(max(v, lo), hi) for v in c})


def crop_size(name, size=(S, S)):
    """a platform crop's full window on this canvas: kit.CROPS, scaled down to fit a canvas that is not 2400 square."""
    W0, H0 = kit.CROPS[name]
    f = min(1.0, size[0] / W0, size[1] / H0)
    return W0 * f, H0 * f


def crop_windows(keys_out, primary=0, step=None, cores=None, extras=None, with_zoom=False, size=(S, S)):
    """one window per platform ratio. A window need not span the whole master: it may be smaller (down to the
    platform's output size, so nothing is enlarged) and slide anywhere. Hard: the primary key's core is inside
    (for the WeChat cover also inside the centre square the share card shows). Then, in order: as many other
    cores as possible, as many whole keys as possible, as many `extras` (secondary areas) as possible, the
    largest window, the keys' centre nearest the window's centre.
    Returns {name: (window, [indices of keys not wholly inside])}; with_zoom also {name: window size / full}."""
    out = {}
    cores = cores or [core(k) for k in keys_out]
    extras = extras or []
    must = cores[primary]
    union = (min(k[0] for k in keys_out), min(k[1] for k in keys_out), max(k[2] for k in keys_out), max(k[3] for k in keys_out))
    ucx, ucy = (union[0] + union[2]) / 2, (union[1] + union[3]) / 2
    boxes = list(keys_out) + list(cores) + list(extras)
    CW, CH = size
    for name in kit.CROPS:
        W0, H0 = crop_size(name, size)
        ow = OUTPUT.get(name, (W0, H0))[0]
        best = None
        for z in (1.0, 0.9, 0.8, 0.7, 0.6, 0.5, 0.45, 0.4):
            w, h = W0 * z, H0 * z
            if w < ow:
                break
            # x range: the window holds the primary core (and, for the WeChat cover, its centre square does)
            xlo, xhi = max(0, must[2] + 8 - w), min(CW - w, must[0] - 8)
            if name.startswith("wechat"):
                xlo, xhi = max(xlo, must[2] + 8 - (w + h) / 2), min(xhi, must[0] - 8 - (w - h) / 2)
            ylo, yhi = max(0, must[3] + 8 - h), min(CH - h, must[1] - 8)
            for x0 in _positions(xlo, xhi, w, boxes, ucx, 0):
                for y0 in _positions(ylo, yhi, h, boxes, ucy, 1):
                    win = (x0, y0, x0 + w, y0 + h)
                    miss_core = sum(not _inside(c, win) for c in cores)
                    missing = [i for i, k in enumerate(keys_out) if not _inside(k, win)]
                    miss_extra = sum(not _inside(e, win) for e in extras)
                    off = math.hypot(ucx - (x0 + w / 2), ucy - (y0 + h / 2))
                    score = (miss_core, len(missing), miss_extra, -z, off)
                    if best is None or score < best[0]:
                        best = (score, tuple(int(round(v)) for v in win), missing, z)
            if best is not None and best[0][:3] == (0, 0, 0):
                break                      # everything wholly inside at this size: no need to go smaller
        out[name] = (best[1], best[2], best[3]) if best else (None, list(range(len(keys_out))), 0)
    wins = {k: v[:2] for k, v in out.items()}
    return (wins, {k: v[2] for k, v in out.items()}) if with_zoom else wins


def crops_auto(master, outdir, keys_out, primary=0, small=300, cores=None, extras=None):
    """like kit.crops, but every ratio gets its own window from crop_windows."""
    import pathlib
    outdir = pathlib.Path(outdir); outdir.mkdir(parents=True, exist_ok=True)
    wins = crop_windows(keys_out, primary, cores=cores, extras=extras, size=master.size)
    for name, (win, _) in wins.items():
        if win is None:
            win = (0, 0) + crop_size(name, master.size)
        master.crop(tuple(map(int, win))).convert("RGB").save(outdir / f"{name}.jpg", quality=90)
    wc = Image.open(outdir / "wechat_2.35x1.jpg"); s = wc.height
    wc.crop(((wc.width - s) // 2, 0, (wc.width + s) // 2, s)).resize((383, 383), Image.LANCZOS).save(outdir / "wechat_share_383.jpg", quality=90)
    Image.open(outdir / "square_1x1.jpg").resize((small, small), Image.LANCZOS).save(outdir / f"feed_{small}px.jpg", quality=90)
    return wins


# ---------- 4. checks ----------

def check(fits, seams, anchors_kind, primary=0, min_key=200, seam_clear=40, size=(S, S), extras=(), seam_by="key_out",
          extra_cores=()):
    """hard floors for one layout. Returns (problems, crop windows, crop zoom). A texture field (G3's sheet with
    nothing in it to keep) is checked for resolution only and left out of the crops. seam_by: what a seam may
    not cut, the whole key ("key_out", splits and bands) or only its core ("core_out", tiles: quadrants and
    spiral, where every material fills its tile and the tile edge crops it like the canvas edge does).
    extra_cores: boxes the crops keep before whole keys (a hinge's accent point)."""
    probs = []
    W, H = size
    for i, f in enumerate(fits):
        if f["blurry"]:
            probs.append(f"field {i + 1}: enlarged {f['scale']:.2f}x, will look soft")
        if f.get("texture"):
            continue
        if f["miss"] > 60:
            probs.append(f"field {i + 1}: key {f['miss']:.0f}px off its anchor (material too small there)")
        k = f[seam_by]
        if anchors_kind[i] != "seam":
            for s in seams:
                o, v, lo, hi = _seg(s, size)
                a, b = (k[0], k[2]) if o == "v" else (k[1], k[3])       # across the seam
                c, d = (k[1], k[3]) if o == "v" else (k[0], k[2])       # along it: a seam that stops short misses
                if a - seam_clear < v < b + seam_clear and c < hi and d > lo:
                    probs.append(f"field {i + 1}: seam cuts through the key")
        if not _inside(f["core_out"], (0, 0, W, H)):        # the whole key may bleed off (R3); its core may not
            probs.append(f"field {i + 1}: key core runs off the picture")
    idx = [i for i, f in enumerate(fits) if not f.get("texture")]
    p = idx.index(primary)
    keys_out = [fits[i]["key_out"] for i in idx]
    kp = keys_out[p]
    if math.sqrt((kp[2] - kp[0]) * (kp[3] - kp[1])) < min_key:          # area, so a tall thin pole still counts
        probs.append(f"primary key under {min_key}px: hard to read at feed size")
    wins, zoom = crop_windows(keys_out, p, cores=[fits[i]["core_out"] for i in idx] + list(extra_cores),
                              extras=[b for i in idx for b in fits[i].get("also_out", [])] + list(extras),
                              with_zoom=True, size=size)
    for name, (win, missing) in wins.items():
        if win is None:
            probs.append(f"{name}: no window holds the primary key's core")
    return probs, wins, zoom


# ---------- candidates ----------

def _size(spec):
    return tuple(spec.get("canvas") or (S, S))


def _primary(spec):
    return spec.get("primary", 1 if spec["structure"] == "hole" else 0)


def _seam_fit(fd, rect, pt, ak, kf, max_up, seams, size=(S, S), kf_scale=1.0):
    f = fit(fd["img"].size, fd["key"], rect, pt, kf * kf_scale, fd.get("max_up", max_up))
    f.update(anchor=pt, anchor_kind=ak, key_frac=kf)
    if ak == "seam":                     # only "on the seam" matters; the position along it is free
        o, v = next((o, v) for o, v, lo, hi in (_seg(s, size) for s in seams)
                    if (o == "h" and abs(pt[1] - v) < 1 and lo - 1 <= pt[0] <= hi + 1)
                    or (o == "v" and abs(pt[0] - v) < 1 and lo - 1 <= pt[1] <= hi + 1))
        f["miss"] = abs(f["pin_out"][1] - v) if o == "h" else abs(f["pin_out"][0] - v)
        f["anchor"] = f["pin_out"]
    return f


def _texture_fit(fd, rect, max_up):
    """a field with no key (key: null): the material just covers its rectangle, centred on its "focus" point
    (material pixels) if one is given. Used for G3's sheet when it is pure texture (crates, a ledger)."""
    W, H = fd["img"].size
    fx, fy = fd.get("focus") or (W / 2, H / 2)
    key = {"box": [fx - 1, fy - 1, fx + 1, fy + 1], "pin": [fx, fy], "core": [fx - 1, fy - 1, fx + 1, fy + 1]}
    f = fit((W, H), key, rect, ((rect[0] + rect[2]) / 2, (rect[1] + rect[3]) / 2), 0.0, fd.get("max_up", max_up))
    f.update(anchor=f["pin_out"], anchor_kind="texture", key_frac=0, texture=True)
    return f


def _seam_by(spec):
    return spec.get("seam_cuts", "core_out" if spec["structure"] in ("quadrants", "spiral") else "key_out")


def _crosses_seam(f, seams, size, clear=40, by="key_out"):
    k = f[by]
    for s in seams:
        o, v, lo, hi = _seg(s, size)
        a, b = (k[0], k[2]) if o == "v" else (k[1], k[3])
        c, d = (k[1], k[3]) if o == "v" else (k[0], k[2])
        if a - clear < v < b + clear and c < hi and d > lo:
            return True
    return False


def _options(fd, rect, seams, max_up, keep=24, size=(S, S), extra=None, kf_scale=1.0, ok=None):
    """the usable placements of one field: those that reach their anchor and are not soft (and pass `ok`, if
    given), deduplicated, then taken round-robin over (anchor kind, key size) so no anchor kind or size is
    crowded out by list order."""
    opts = [_seam_fit(fd, rect, pt, ak, kf, max_up, seams, size, kf_scale)
            for pt, ak in anchor_points(rect, fd.get("anchors", ["golden", "center"]), seams, size, extra)
            for kf in fd.get("key_frac", [0.35, 0.5])]
    good = [f for f in opts if not f["blurry"] and f["miss"] <= 60 and (ok is None or ok(f))]
    seen, uniq = set(), []
    for f in sorted(good, key=lambda f: f["miss"]):
        k = (round(f["anchor"][0] / 40), round(f["anchor"][1] / 40), round(f["scale"], 2))
        if k not in seen:
            seen.add(k); uniq.append(f)
    groups = {}
    for f in uniq:
        groups.setdefault((f["anchor_kind"], f["key_frac"]), []).append(f)
    out, i = [], 0
    while len(out) < keep and any(i < len(g) for g in groups.values()):
        out += [g[i] for g in groups.values() if i < len(g)]
        i += 1
    if ok is not None:
        return out[:keep]
    return out[:keep] or sorted(opts, key=lambda f: (f["blurry"], f["miss"]))[:3]   # keep a few so explain can say why


def _combos(spec, rects, seams, max_up, size=(S, S)):
    nf = len(spec["fields"])
    # four or more fields multiply fast: fewer placements per field, and those whose key a seam cuts go first
    keep, ok = (24, None) if nf <= 3 else (6, lambda f: not _crosses_seam(f, seams, size, by=_seam_by(spec)))
    per_field = [[_texture_fit(fd, rect, max_up)] if fd.get("key") is None else
                 _options(fd, rect, seams, max_up, keep, size, ok=ok)
                 for fd, rect in zip(spec["fields"], rects)]
    for combo in itertools.product(*per_field):
        combo = list(combo)
        if spec.get("same_seam_point"):
            first = next((f for f in combo if f["anchor_kind"] == "seam"), None)
            for i, f in enumerate(combo):
                if first is not None and f is not first and f["anchor_kind"] == "seam":
                    fd = spec["fields"][i]
                    g = fit(fd["img"].size, fd["key"], f["rect"], first["pin_out"], f["key_frac"], fd.get("max_up", max_up))
                    g.update(anchor=first["pin_out"], anchor_kind="seam", key_frac=f["key_frac"])
                    combo[i] = g
        yield combo


# ---------- G3: a hole cut or torn in one material, another seen through it ----------

def hole_mask(polys, size=(S, S), scale=1.0):
    """the hole as an L mask (255 inside). polys: a list of polygons in master pixels."""
    m = Image.new("L", (max(1, int(round(size[0] * scale))), max(1, int(round(size[1] * scale)))), 0)
    d = ImageDraw.Draw(m)
    for p in polys:
        d.polygon([(x * scale, y * scale) for x, y in p], fill=255)
    return m


def _box_test(arr, box, scale, want):
    """is the box wholly inside (want="in") or wholly outside (want="out") the mask (array at `scale`)?"""
    h, w = arr.shape
    x0, y0 = max(0, int(box[0] * scale)), max(0, int(box[1] * scale))
    x1, y1 = min(w, int(math.ceil(box[2] * scale)) + 1), min(h, int(math.ceil(box[3] * scale)) + 1)
    reg = arr[y0:y1, x0:x1]
    if reg.size == 0:
        return want == "out"
    return reg.min() >= 128 if want == "in" else reg.max() < 128


def _polys(points):
    """one polygon [[x, y], ...] or several [[[x, y], ...], ...] -> a list of polygons of tuples."""
    if points and isinstance(points[0][0], (int, float)):
        points = [points]
    return [[tuple(map(float, p)) for p in poly] for poly in points]


def _centroids(polys, size):
    """the "hole" anchors of a drawn outline: the centre of area of each polygon, counting only the part inside
    the canvas (corners drawn past the edge do not pull it), so with several windows there is one per window."""
    sc = 1 / 8
    out = []
    for q in polys:
        a = np.asarray(hole_mask([q], size, sc), np.float32)
        if a.sum() > 0:
            ys, xs = np.nonzero(a)
            out.append((float(xs.mean() + 0.5) / sc, float(ys.mean() + 0.5) / sc))
    return out


def _hole_shapes(hs, size, over=None):
    """the hole geometries to try: [(label, polygons, {"hole": anchor points inside it}, reference size)].
    The reference size is what the under key's key_frac is measured against: the short side of a rectangle,
    the width of a slit or a diagonal band.
      rect     size [[w, h], ...] (fractions of the canvas), centred on the canvas anchors in "at"
      slit_v   size [w, ...] (fraction of the width), full height, centred on the x of the anchors in "at";
      slit_h   "taper" widens it toward the bottom / right (en-03: 0.03)
      diag     size [w, ...] (fraction of the short side): a band from corner to corner, "dir" ["/", "\\"],
               moved off the diagonal to pass through the anchors in "at"
      poly     "points": the Agent draws the hole on the canvas (one geometry; en-02's outline)
      src_poly "points" in the over material's own pixels: the hole is part of what is in it (en-07's windows),
               so it moves with the over placement"""
    W, H = size
    shape = hs.get("shape", "rect")
    kinds = hs.get("at", ["golden", "center"])
    centres = [(W * a, H * b, k) for k in kinds for a, b in ANCHORS[k]]
    out = []
    if shape == "rect":
        for w, h in hs.get("size", [[0.25, 0.3], [0.33, 0.4]]):
            pw, ph = W * w, H * h
            for cx, cy, k in centres:
                poly = [(cx - pw / 2, cy - ph / 2), (cx + pw / 2, cy - ph / 2), (cx + pw / 2, cy + ph / 2), (cx - pw / 2, cy + ph / 2)]
                out.append((f"rect {w}x{h} {k} {cx / W:.3f},{cy / H:.3f}", [poly], {"hole": [(cx, cy)]}, min(pw, ph)))
    elif shape in ("slit_v", "slit_h"):
        taper = hs.get("taper", 0)
        v = shape == "slit_v"
        L_, A_ = (H, W) if v else (W, H)                       # along the slit, across it
        for w in hs.get("size", [0.15, 0.2]):
            pw = A_ * w
            for c in sorted({round(cx if v else cy) for cx, cy, _ in centres}):
                q = [(c - pw / 2, -40), (c + pw / 2, -40), (c + pw / 2 + (L_ + 40) * taper, L_ + 40),
                     (c - pw / 2 - (L_ + 40) * taper, L_ + 40)]
                poly = q if v else [(y, x) for x, y in q]
                anchors = [(c, L_ * t) if v else (L_ * t, c) for t in SEAM_POS]
                out.append((f"{shape} {w} {c / A_:.3f}", [poly], {"hole": anchors}, pw))
    elif shape == "diag":
        for w in hs.get("size", [0.3, 0.4]):
            bw = w * min(W, H)
            for d in hs.get("dir", ["/"]):
                p0, p1 = ((0, H), (W, 0)) if d == "/" else ((0, 0), (W, H))
                dx, dy = p1[0] - p0[0], p1[1] - p0[1]; Ln = math.hypot(dx, dy)
                ux, uy, nx, ny = dx / Ln, dy / Ln, -dy / Ln, dx / Ln
                offs = sorted({int(round(((cx - p0[0]) * nx + (cy - p0[1]) * ny) / 100)) * 100 for cx, cy, _ in centres})
                for o in offs:
                    a = (p0[0] - 0.2 * Ln * ux + nx * o, p0[1] - 0.2 * Ln * uy + ny * o)
                    b = (p1[0] + 0.2 * Ln * ux + nx * o, p1[1] + 0.2 * Ln * uy + ny * o)
                    poly = [(a[0] + nx * bw / 2, a[1] + ny * bw / 2), (b[0] + nx * bw / 2, b[1] + ny * bw / 2),
                            (b[0] - nx * bw / 2, b[1] - ny * bw / 2), (a[0] - nx * bw / 2, a[1] - ny * bw / 2)]
                    anchors = [(p0[0] + dx * t + nx * o, p0[1] + dy * t + ny * o) for t in SEAM_POS]
                    out.append((f"diag{d} {w} {o:+d}", [poly], {"hole": anchors}, bw))
    elif shape == "poly":
        polys = _polys(hs["points"])
        xs, ys = [p[0] for q in polys for p in q], [p[1] for q in polys for p in q]
        out.append(("poly", polys, {"hole": _centroids(polys, size)}, min(max(xs) - min(xs), max(ys) - min(ys))))
    elif shape == "src_poly":
        s, (wl, wt) = over["scale"], over["window"][:2]
        x0, y0 = over["rect"][:2]
        polys = [[(x0 + (x - wl) * s, y0 + (y - wt) * s) for x, y in q] for q in _polys(hs["points"])]
        xs, ys = [p[0] for q in polys for p in q], [p[1] for q in polys for p in q]
        out.append(("src_poly", polys, {"hole": _centroids(polys, size)}, min(max(xs) - min(xs), max(ys) - min(ys))))
    else:
        raise ValueError(shape)
    return out


def _hole_layouts(spec, max_up, size, why=None):
    """fields[0] is the sheet with the hole (over), fields[1] what shows through it (under). Floors of their own:
    the over key's core stays clear of the hole by `margin` (default 60 px, room for a torn or rough edge), the
    under key's core lies inside the hole by the same margin. The under field is fitted to the hole's bounding
    box; its key_frac is measured against the hole's width (see _hole_shapes)."""
    import collections
    why = why if why is not None else collections.Counter()
    W, H = size
    full = (0, 0, W, H)
    fo, fu = spec["fields"][0], spec["fields"][1]
    hs = spec["hole"]
    margin, sc = hs.get("margin", 60), 1 / 8
    k = 2 * int(math.ceil(margin * sc)) + 1
    over_opts = ([_texture_fit(fo, full, max_up)] if fo.get("key") is None
                 else _options(fo, full, [], max_up, keep=6, size=size))
    fixed = None if hs.get("shape") == "src_poly" else _hole_shapes(hs, size)
    for ov in over_opts:
        for label, polys, extra, ref in (fixed or _hole_shapes(hs, size, ov)):
            lo = hole_mask(polys, size, sc)
            if not ov.get("texture") and not _box_test(np.asarray(lo.filter(ImageFilter.MaxFilter(k))), ov["core_out"], sc, "out"):
                why["over key core inside the hole"] += 1
                continue
            xs, ys = [p[0] for q in polys for p in q], [p[1] for q in polys for p in q]
            bbox = (max(0, int(min(xs))), max(0, int(min(ys))), min(W, int(math.ceil(max(xs)))), min(H, int(math.ceil(max(ys)))))
            bw, bh = bbox[2] - bbox[0], bbox[3] - bbox[1]
            if min(bw, bh) < 100:
                why["hole too small"] += 1
                continue
            ero = np.asarray(lo.filter(ImageFilter.MinFilter(k)))
            unders = []
            for pt, ak in anchor_points(bbox, fu.get("anchors", ["hole", "center"]), [], size, extra):
                for kf in fu.get("key_frac", [0.6, 0.8, 1.0]):
                    f = _seam_fit(fu, bbox, pt, ak, kf, max_up, [], size, kf_scale=ref / min(bw, bh))
                    if f["blurry"]:
                        why[f"under: too soft at key_frac {kf}"] += 1
                    elif f["miss"] > 60:
                        why[f"under: cannot reach a {ak} anchor at key_frac {kf}"] += 1
                    elif not _box_test(ero, f["core_out"], sc, "in"):
                        why["under key core not inside the hole"] += 1
                    else:
                        unders.append(f)
            # the best placement of each anchor kind first (so "hole" points cannot crowd out "center"),
            # then the nearest others, up to 4 more
            uniq, seen = [], set()
            for f in sorted(unders, key=lambda f: f["miss"]):
                key = (round(f["anchor"][0] / 40), round(f["anchor"][1] / 40), round(f["scale"], 2))
                if key not in seen:
                    seen.add(key); uniq.append(f)
            kinds = []
            for f in uniq:
                if f["anchor_kind"] not in [g["anchor_kind"] for g in kinds]:
                    kinds.append(f)
            chosen = kinds + [f for f in uniq if f not in kinds]
            for f in chosen[:len(kinds) + 4]:
                small = bw < 0.8 * W or bh < 0.8 * H
                yield {"ratio": label, "rects": [full, bbox], "seams": [], "fits": [ov, f], "hole": polys,
                       "extras": [bbox] if small else []}


# ---------- a piece cut free and swung on a hinge (en-05) ----------

def _rot(p, c, deg):
    """turn point p about c by deg degrees, counter-clockwise on screen (PIL's rotate convention: -20 = 20 deg
    clockwise)."""
    a = math.radians(deg); dx, dy = p[0] - c[0], p[1] - c[1]
    return (c[0] + dx * math.cos(a) + dy * math.sin(a), c[1] - dx * math.sin(a) + dy * math.cos(a))


def _rot_box(b, c, deg):
    pts = [_rot(p, c, deg) for p in ((b[0], b[1]), (b[2], b[1]), (b[2], b[3]), (b[0], b[3]))]
    return (min(x for x, _ in pts), min(y for _, y in pts), max(x for x, _ in pts), max(y for _, y in pts))


def _to_canvas(f, p):
    x0, y0 = f["rect"][:2]; s = f["scale"]; wl, wt = f["window"][:2]
    return (x0 + (p[0] - wl) * s, y0 + (p[1] - wt) * s)


def _hinge_layouts(spec, max_up, size, why=None):
    """fields[0] is the sheet (over), fields[1] what shows where the piece was (under, usually key null).
    spec["piece"] = {"points": [[x, y], ...] the piece's outline in the over material's pixels (it may run past
    the material's edge), "hinge": [x, y] where it still holds, "angles": [-12, -18, -24] (degrees,
    counter-clockwise on screen; -20 = 20 deg clockwise), "min_open": 0.08, "margin": 60}.
    The over key is what sits ON the piece (the castle): its anchor is where it lands AFTER the swing, so the
    program solves the placement backwards from there, and the checks and crops follow the swung key. Anchor
    "free": no target for it; the sheet just covers the canvas around its "focus" (material pixels, default
    the centre) and only the angle varies (a sheet that barely fits the canvas cannot move anyway).
    Floors of their own: the opening is at its widest at least min_open of the canvas width; the hinge is inside
    the canvas by margin. The crops keep the hinge (where the accent point goes) right after the key's core. Reported, not a floor: padded_share, the part of the swung piece that comes from past
    the material's edge (mirrored padding)."""
    import collections
    why = why if why is not None else collections.Counter()
    W, H = size
    full = (0, 0, W, H)
    fo, fu = spec["fields"][0], spec["fields"][1]
    pc = spec["piece"]
    poly_src = _polys(pc["points"])[0]
    hinge_src = tuple(map(float, pc["hinge"]))
    min_open, margin, sc = pc.get("min_open", 0.08), pc.get("margin", 60), 1 / 8
    img = fo["img"]; Wm, Hm = img.size
    key = fo["key"]; kb = key_box(key)
    pin = tuple(key.get("pin") or ((kb[0] + kb[2]) / 2, (kb[1] + kb[3]) / 2))
    d = (pin[0] - hinge_src[0], pin[1] - hinge_src[1])
    mu = fo.get("max_up", max_up)
    seen = set()
    kinds = fo.get("anchors", ["golden", "center"])
    places = anchor_points(full, [k for k in kinds if k != "free"], [], size) + ([(None, "free")] if "free" in kinds else [])
    focus = tuple(fo.get("focus") or (Wm / 2, Hm / 2))
    for ang in pc.get("angles", [-12, -18, -24, 12, 18, 24]):
        for A, ak in places:
            for kf in (fo.get("key_frac", [0.35, 0.5]) if A is not None else [0.0]):
                s = max(kf * min(W, H) / max(kb[2] - kb[0], kb[3] - kb[1]), W / Wm, H / Hm)
                kc = list(key.get("core") or core(kb, pin, cap=900 / s))
                if A is None:                                  # free: cover the canvas around the focus
                    f = fit(img.size, dict(key, pin=list(focus), core=kc), full, (W / 2, H / 2), 0.0, mu)
                else:
                    rd = _rot((s * d[0], s * d[1]), (0, 0), ang)
                    target = (A[0] - rd[0], A[1] - rd[1])      # the hinge goes here, so the swung pin lands on A
                    f = fit(img.size, dict(key, pin=list(hinge_src), core=kc), full, target, kf, mu)
                if f["blurry"]:
                    why[f"over: too soft at key_frac {kf}"] += 1; continue
                if f["miss"] > 60:
                    why[f"over: cannot reach a {ak} anchor at key_frac {kf}"] += 1; continue
                h = _to_canvas(f, hinge_src)
                g_pin = _rot(_to_canvas(f, pin), h, ang)
                A = A if A is not None else g_pin
                sig = (ang, round(A[0] / 40), round(A[1] / 40), round(f["scale"], 2))
                if sig in seen:
                    continue
                seen.add(sig)
                if not (margin <= h[0] <= W - margin and margin <= h[1] <= H - margin):
                    why["hinge outside the picture"] += 1; continue
                poly = [_to_canvas(f, p) for p in poly_src]
                moved = [_rot(p, h, ang) for p in poly]
                pm = np.asarray(hole_mask([poly], size, sc)) > 127
                mm = np.asarray(hole_mask([moved], size, sc)) > 127
                opening = pm & ~mm
                widest = opening.sum(1).max() / pm.shape[1] if opening.any() else 0
                if widest < min_open:
                    why[f"opening under {min_open:.0%} of the width at {ang:+g} deg"] += 1; continue
                # where the swung piece shows, does its picture come from the material or from past its edge?
                ys, xs = np.nonzero(mm)
                px, py = (xs + 0.5) / sc, (ys + 0.5) / sc
                a = math.radians(-ang)
                sx = h[0] + (px - h[0]) * math.cos(a) + (py - h[1]) * math.sin(a)
                sy = h[1] - (px - h[0]) * math.sin(a) + (py - h[1]) * math.cos(a)
                e0, e1 = _to_canvas(f, (0, 0)), _to_canvas(f, (Wm, Hm))
                padded = float(np.mean((sx < e0[0]) | (sx > e1[0]) | (sy < e0[1]) | (sy > e1[1]))) if len(xs) else 0.0
                g = dict(f)
                g.update(key_out=_rot_box(f["key_out"], h, ang), core_out=_rot_box(f["core_out"], h, ang),
                         also_out=[_rot_box(b, h, ang) for b in f["also_out"]], pin_out=g_pin,
                         hinge_out=h, anchor=A, anchor_kind=ak, key_frac=kf)
                oy, ox = np.nonzero(opening)
                ob = (ox.min() / sc, oy.min() / sc, (ox.max() + 1) / sc, (oy.max() + 1) / sc)
                if fu.get("key") is None:
                    u = _texture_fit(fu, full, max_up); urect = full
                else:                                   # something to keep in the opening: fit it there
                    urect = tuple(int(v) for v in (max(0, ob[0]), max(0, ob[1]), min(W, ob[2]), min(H, ob[3])))
                    ero = np.asarray(Image.fromarray((opening * 255).astype(np.uint8)).filter(
                        ImageFilter.MinFilter(2 * int(math.ceil(margin * sc)) + 1)))
                    ctr = [((ox.mean() + 0.5) / sc, (oy.mean() + 0.5) / sc)]
                    opts = _options(fu, urect, [], max_up, keep=4, size=size, extra={"hole": ctr},
                                    ok=lambda q: _box_test(ero, q["core_out"], sc, "in"))
                    if not opts:
                        why["under key core not inside the opening"] += 1; continue
                    u = opts[0]
                hb = (h[0] - 80, h[1] - 80, h[0] + 80, h[1] + 80)
                yield {"ratio": f"hinge {ang:+g}", "rects": [full, urect], "seams": [], "fits": [g, u],
                       "piece": {"poly": poly, "moved": moved, "hinge": h, "angle": ang},
                       "extras": [ob], "extra_cores": [hb], "info": {"opening_widest": round(float(widest), 3), "padded_share": round(padded, 3)}}


def _place_padded(img, f, size, P):
    """material i in place on a canvas carried P px past every edge, mirrored past the material's own edge:
    what a piece swung on a hinge brings into view. Returns an image (W + 2P) x (H + 2P); canvas (0, 0) is (P, P)."""
    W_, H_ = size
    img = img.convert("RGB")
    x0, y0 = f["rect"][:2]
    s, (wl, wt) = f["scale"], f["window"][:2]
    sx0, sy0 = wl + (-P - x0) / s, wt + (-P - y0) / s
    sx1, sy1 = wl + (W_ + P - x0) / s, wt + (H_ + P - y0) / s
    W, H = img.size
    m = int(math.ceil(max(0, -sx0, -sy0, sx1 - W, sy1 - H))) + 2
    if m > 2:
        img = Image.fromarray(np.pad(np.asarray(img), ((m, m), (m, m), (0, 0)), mode="reflect"))
        sx0, sy0, sx1, sy1 = sx0 + m, sy0 + m, sx1 + m, sy1 + m
    return img.resize((W_ + 2 * P, H_ + 2 * P), Image.LANCZOS, box=(sx0, sy0, sx1, sy1))


def swing_render(spec, cand, P=400):
    """hard-edged version of a hinge layout for the candidate sheet: the under shows where the piece was, the
    piece is drawn swung about the hinge (the scene adds the paper rim, the drop shadow and the point)."""
    W, H = _size(spec)
    pc = cand["piece"]
    over = _place_padded(spec["fields"][0]["img"], cand["fits"][0], (W, H), P)
    u = cand["fits"][1]; ux0, uy0, ux1, uy1 = map(int, u["rect"])
    under = Image.new("RGB", (W, H))
    under.paste(spec["fields"][1]["img"].convert("RGB").crop(tuple(map(int, u["window"]))).resize((ux1 - ux0, uy1 - uy0), Image.LANCZOS), (ux0, uy0))
    base = Image.composite(under, over.crop((P, P, P + W, P + H)), hole_mask([pc["poly"]], (W, H)))
    pm = Image.new("L", over.size, 0)
    ImageDraw.Draw(pm).polygon([(x + P, y + P) for x, y in pc["poly"]], fill=255)
    piece = over.convert("RGBA"); piece.putalpha(pm)
    hx, hy = pc["hinge"]
    rot = piece.rotate(pc["angle"], resample=Image.BICUBIC, center=(hx + P, hy + P)).crop((P, P, P + W, P + H))
    base = base.convert("RGBA"); base.alpha_composite(rot)
    return base.convert("RGB")


def _layouts(spec, max_up, why=None):
    kind = spec["structure"]
    size = _size(spec)
    if kind == "hole":
        yield from _hole_layouts(spec, max_up, size, why)
        return
    if kind == "hinge":
        yield from _hinge_layouts(spec, max_up, size, why)
        return
    for r in spec.get("ratios") or _default_ratios(kind):
        r = tuple(r) if isinstance(r, list) else r
        rects, seams = structure(kind, r, size, len(spec["fields"]))
        for combo in _combos(spec, rects, seams, max_up, size):
            yield {"ratio": r, "rects": rects, "seams": seams, "fits": combo}


def candidates(spec, n=3, max_up=2.0, return_all=False, keep_sig=None):
    """spec = {"structure": "split_v" | "split_h" | "full" | "bands_v" | "bands_h" | "quadrants" | "spiral" | "hole",
               "ratios": [...], "canvas": [W, H] (default 2400 x 2400),
               "fields": [{"img": PIL image, "key": {...} or null (texture), "anchors": ["golden", "axis", "seam", ...],
                           "key_frac": [0.3, 0.45, 0.6], "max_up": 2.0}, ...], "primary": 0, "max_up": 2.0,
               "same_seam_point": true,   # fields anchored on the seam share the point (a strike landing on
                                          # the city below it): later fields are fitted to the first one's point
               "hole": {...}}             # structure "hole" only, see _hole_shapes
    max_up: how far a material may be enlarged. 2.0 by default; the Agent may raise it per material after
    looking at a 1:1 detail at that scale (a mezzotint holds 2.5x, a small photo may not hold 1.5x).
    Returns up to n layouts that pass every floor and differ from each other: the best of each split, the
    tightest crop, then others that differ. keep_sig: the Agent's earlier pick (plan.json "pick_sig"); if it
    still passes it is always on the list, added at the end when the others would leave it out."""
    max_up = spec.get("max_up", max_up)
    primary = _primary(spec)
    size = _size(spec)
    found = []
    for lay in _layouts(spec, max_up):
        combo = lay["fits"]
        probs, wins, zoom = check(combo, lay["seams"], [f["anchor_kind"] for f in combo], primary,
                                  size=size, extras=lay.get("extras", ()), seam_by=_seam_by(spec),
                                  extra_cores=lay.get("extra_cores", ()))
        if probs:
            continue
        kept_out = sum(len(m) for _, m in wins.values())
        shrink = sum(1 - z for z in zoom.values())         # crops forced to zoom in lose the picture
        score = sum(f["miss"] for f in combo) / 50 + kept_out + 2 * shrink
        found.append(dict(lay, crops=wins, zoom=zoom, score=score))
    found.sort(key=lambda c: c["score"])
    picked = []
    for c in found:                               # first the best of each split, then others that differ
        if all(c["ratio"] != p["ratio"] for p in picked):
            picked.append(c)
    picked = picked[:max(1, n - 1)]
    # the score leans toward small keys (they fit every crop); always also show the tightest crop that passes,
    # so a hard crop (G1) is a choice the Agent can see, not something the score hides
    if found:
        tight = max(found, key=lambda c: c["fits"][primary]["scale"])
        if all(_differs(tight, p) for p in picked):
            picked.append(tight)
    for c in found:
        if len(picked) >= n:
            break
        if all(_differs(c, p) for p in picked):
            picked.append(c)
    if keep_sig:
        mine = next((c for c in found if signature(c) == keep_sig), None)
        if mine is not None and all(mine is not p for p in picked):
            picked.append(mine)
    return (picked, found) if return_all else picked


def signature(c):
    """what identifies a layout regardless of the order candidates come in: split (or hole geometry), and per
    field the anchor kind, key size and anchor position (to 10 px)."""
    return {"ratio": _rkey(c["ratio"]),
            "fields": [[f["anchor_kind"], f["key_frac"], round(f["anchor"][0] / 10), round(f["anchor"][1] / 10)] for f in c["fits"]]}


def _differs(a, b, far=250):
    if a["ratio"] != b["ratio"]:
        return True
    return any(math.dist(fa["anchor"], fb["anchor"]) > far or
               abs(fa["scale"] - fb["scale"]) / max(fa["scale"], fb["scale"]) > 0.2
               for fa, fb in zip(a["fits"], b["fits"]))


# ---------- render ----------

def render(spec, cand):
    """the base composition of a candidate: each field's window, scaled into its rectangle (hard joins; the
    scene adds the real seam material, light and marks). With a hole, the under field shows only inside it."""
    if cand.get("piece"):
        return swing_render(spec, cand)
    W, H = _size(spec)
    canvas = Image.new("RGB", (W, H))
    for i, (fd, f) in enumerate(zip(spec["fields"], cand["fits"])):
        x0, y0, x1, y1 = map(int, f["rect"])
        piece = fd["img"].convert("RGB").crop(tuple(map(int, f["window"]))).resize((x1 - x0, y1 - y0), Image.LANCZOS)
        if cand.get("hole") and i == 1:
            layer = Image.new("RGB", (W, H)); layer.paste(piece, (x0, y0))
            canvas = Image.composite(layer, canvas, hole_mask(cand["hole"], (W, H)))
        else:
            canvas.paste(piece, (x0, y0))
    return canvas


CROP_COLOURS = {"link_1.91x1": (120, 200, 255), "x_16x9": (90, 160, 240), "portrait_4x5": (180, 255, 160),
                "xhs_3x4": (120, 230, 120), "wechat_2.35x1": (255, 120, 200)}


def overlay(img, cand, width=900):
    """candidate with its keys (yellow), seams and hole outline (white) and platform crop windows (thin
    coloured frames)."""
    f = width / img.width
    im = img.resize((width, int(round(img.height * f))), Image.LANCZOS).convert("RGB")
    d = ImageDraw.Draw(im)
    for name, (win, _) in cand["crops"].items():
        if win and name in CROP_COLOURS:
            d.rectangle([v * f for v in win], outline=CROP_COLOURS[name], width=2)
    for s in cand["seams"]:
        o, v, lo, hi = _seg(s, img.size)
        d.line([(v * f, lo * f), (v * f, hi * f)] if o == "v" else [(lo * f, v * f), (hi * f, v * f)], fill=(255, 255, 255), width=1)
    for poly in (cand.get("hole") or []) + ([cand["piece"]["poly"], cand["piece"]["moved"]] if cand.get("piece") else []):
        d.line([(x * f, y * f) for x, y in poly + poly[:1]], fill=(255, 255, 255), width=2)
    if cand.get("piece"):
        hx, hy = cand["piece"]["hinge"]; d.ellipse([hx * f - 7, hy * f - 7, hx * f + 7, hy * f + 7], outline=(255, 255, 255), width=2)
    for fi in cand["fits"]:
        if fi.get("texture"):
            continue
        d.rectangle([v * f for v in fi["key_out"]], outline=(255, 210, 0), width=3)
        d.rectangle([v * f for v in fi["core_out"]], outline=(255, 210, 0), width=1)
        ax, ay = fi["anchor"]; d.ellipse([ax * f - 5, ay * f - 5, ax * f + 5, ay * f + 5], fill=(255, 210, 0))
    return im


def _font(size):
    try:
        return ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial.ttf", size)
    except OSError:
        return ImageFont.load_default()

def explain(spec, max_up=2.0, top=5):
    """why a spec gets few or no candidates: for each split, how many layouts each floor rejects, plus what
    stopped single placements (soft, cannot reach the anchor). For the Agent, to decide what to change."""
    import collections, re
    kind = spec["structure"]
    max_up = spec.get("max_up", max_up)
    size = _size(spec)
    primary = _primary(spec)
    if kind in ("hole", "hinge"):
        why, cnt, ok = collections.Counter(), collections.Counter(), 0
        for lay in (_hole_layouts if kind == "hole" else _hinge_layouts)(spec, max_up, size, why):
            probs, _, _ = check(lay["fits"], [], [f["anchor_kind"] for f in lay["fits"]], primary, size=size,
                                extras=lay.get("extras", ()), extra_cores=lay.get("extra_cores", ()))
            ok += not probs
            for p in probs:
                cnt[re.sub(r"[0-9.]+(px|x)", "N", p)] += 1
        return {kind: {"pass": ok, "placements_dropped": why.most_common(top), "rejected_by": cnt.most_common(top)}}
    out = {}
    for r in spec.get("ratios") or _default_ratios(kind):
        r = tuple(r) if isinstance(r, list) else r
        rects, seams = structure(kind, r, size, len(spec["fields"]))
        single = collections.Counter()
        for i, (fd, rect) in enumerate(zip(spec["fields"], rects)):
            if fd.get("key") is None:
                continue
            for pt, ak in anchor_points(rect, fd.get("anchors", ["golden", "center"]), seams, size):
                for kf in fd.get("key_frac", [0.35, 0.5]):
                    f = _seam_fit(fd, rect, pt, ak, kf, max_up, seams, size)
                    if f["blurry"]:
                        single[f"field {i + 1}: too soft at key_frac {kf}"] += 1
                    elif f["miss"] > 60:
                        single[f"field {i + 1}: cannot reach a {ak} anchor at key_frac {kf}"] += 1
        cnt, ok = collections.Counter(), 0
        for combo in _combos(spec, rects, seams, max_up, size):
            probs, _, _ = check(combo, seams, [f["anchor_kind"] for f in combo], primary, size=size, seam_by=_seam_by(spec))
            ok += not probs
            for p in probs:
                cnt[re.sub(r"[0-9.]+(px|x)", "N", p)] += 1
        out[str(_rkey(r))] = {"pass": ok, "placements_dropped": single.most_common(top), "rejected_by": cnt.most_common(top)}
    return out


# ---------- scenes ----------

class Layout:
    """the picked candidate, as a scene uses it. Built by from_plan()."""

    def __init__(self, spec, cand, pick, all_cands):
        self.spec, self.cand, self.pick, self.cands = spec, cand, pick, all_cands
        self.size = _size(spec)
        self.primary = _primary(spec)
        self.rects, self.seams = cand["rects"], cand["seams"]
        self.fits = cand["fits"]
        self.keys = [f["key_out"] for f in self.fits]
        self.cores = [f["core_out"] for f in self.fits]
        self.pins = [f["pin_out"] for f in self.fits]
        self.hole = cand.get("hole")          # G3: list of polygons in master pixels (apply rough_outline, torn...)
        self.piece = cand.get("piece")        # hinge: {"poly", "moved", "hinge", "angle"} in master pixels

    def map(self, i, pt):
        """a point in material i's own pixels -> master pixels (for lines, accent points, light sources)."""
        f = self.fits[i]; x0, y0 = f["rect"][:2]
        return (x0 + (pt[0] - f["window"][0]) * f["scale"], y0 + (pt[1] - f["window"][1]) * f["scale"])

    def field(self, i, pad=0, fill=(0, 0, 0)):
        """a canvas-sized image with field i's material in place, carried `pad` px past its rectangle on every
        side (seams.torn / warp need real content past the boundary); past the material's own edge it is mirrored."""
        W_, H_ = self.size
        f = self.fits[i]; img = self.spec["fields"][i]["img"].convert("RGB")
        x0, y0, x1, y1 = map(int, f["rect"])
        X0, Y0, X1, Y1 = max(0, x0 - pad), max(0, y0 - pad), min(W_, x1 + pad), min(H_, y1 + pad)
        s, (wl, wt) = f["scale"], f["window"][:2]
        sx0, sy0 = wl + (X0 - x0) / s, wt + (Y0 - y0) / s
        sx1, sy1 = wl + (X1 - x0) / s, wt + (Y1 - y0) / s
        W, H = img.size
        m = int(math.ceil(max(0, -sx0, -sy0, sx1 - W, sy1 - H))) + 2
        if m > 2:
            a = np.pad(np.asarray(img), ((m, m), (m, m), (0, 0)), mode="reflect")
            img = Image.fromarray(a); sx0, sy0, sx1, sy1 = sx0 + m, sy0 + m, sx1 + m, sy1 + m
        piece = img.resize((X1 - X0, Y1 - Y0), Image.LANCZOS, box=(sx0, sy0, sx1, sy1))
        out = Image.new("RGB", (W_, H_), fill); out.paste(piece, (X0, Y0))
        return out

    def padded(self, i, P=400):
        """hinge: material i in place on the canvas carried P px past every edge (mirrored past the material's
        edge), so the swung piece has picture; canvas (0, 0) is (P, P) in it."""
        return _place_padded(self.spec["fields"][i]["img"], self.fits[i], self.size, P)

    def hole_mask(self):
        """G3: the hole at full size (255 inside), straight edges as the candidate had them."""
        return hole_mask(self.hole, self.size)

    def base(self):
        """all fields with hard joins."""
        return render(self.spec, self.cand)

    def crops(self, master, outdir):
        idx = [i for i, f in enumerate(self.fits) if not f.get("texture")]
        return crops_auto(master, outdir, [self.keys[i] for i in idx], idx.index(self.primary),
                          cores=[self.cores[i] for i in idx] + list(self.cand.get("extra_cores", [])),
                          extras=[b for i in idx for b in self.fits[i].get("also_out", [])] + list(self.cand.get("extras", [])))


def spec_from_plan(run_dir, images=None):
    """plan.json "layout" -> a spec with the materials loaded. images = {name: PIL image} for materials the
    scene prepares itself (mirrored, extended, toned); otherwise work/<id>/materials/<material>."""
    import json, pathlib
    run_dir = pathlib.Path(run_dir)
    lay = json.loads((run_dir / "plan.json").read_text())["layout"]
    spec = {k: v for k, v in lay.items() if k not in ("fields", "pick", "why")}
    spec["fields"] = []
    for fd in lay["fields"]:
        f = dict(fd)
        name = fd["material"]
        f["img"] = (images or {}).get(name) or Image.open(run_dir / "materials" / name)
        spec["fields"].append(f)
    return spec, lay


def from_plan(run_dir, images=None, n=3):
    """the layout a scene uses. plan.json "layout" holds the Agent's pick: "pick_sig" (the picked layout's
    signature, written the first time) finds the same layout even if the candidate order changes later;
    "pick" (1-based number on the candidate sheet) is used only until the signature exists."""
    import json, pathlib
    Image.MAX_IMAGE_PIXELS = None
    spec, lay = spec_from_plan(run_dir, images)
    n = max(n, 4) if spec["structure"] == "hole" else n     # a hole can sit in many places: show one more
    cands, found = candidates(spec, n=n, return_all=True, keep_sig=lay.get("pick_sig"))
    if not found:
        raise SystemExit(f"no layout passes the floors: {explain(spec)}")
    sig = lay.get("pick_sig")
    if sig:
        match = next((c for c in found if signature(c) == sig), None)
        if match is None:
            raise SystemExit(f"the picked layout {sig} no longer passes the floors; look at the new candidates and pick again")
        pick = next((k for k, c in enumerate(cands, 1) if c is match), 0)
        return Layout(spec, match, pick, cands)
    pick = min(lay.get("pick", 1), len(cands))
    plan_p = pathlib.Path(run_dir) / "plan.json"
    plan = json.loads(plan_p.read_text())
    plan["layout"]["pick_sig"] = signature(cands[pick - 1])
    plan_p.write_text(json.dumps(plan, ensure_ascii=False, indent=1))
    return Layout(spec, cands[pick - 1], pick, cands)


def sheet(run_dir, images=None, n=3):
    """write work/<id>/layout/cand<k>.jpg (with keys, anchors, crop frames) for the Agent to look at and pick."""
    import pathlib, json
    run_dir = pathlib.Path(run_dir)
    spec, lay = spec_from_plan(run_dir, images)
    n = max(n, 4) if spec["structure"] == "hole" else n
    cands = candidates(spec, n=n, keep_sig=lay.get("pick_sig"))
    d = run_dir / "layout"; d.mkdir(exist_ok=True)
    for old in d.glob("cand*.jpg"):
        old.unlink()
    W, H = _size(spec)
    rows = []
    for k, c in enumerate(cands, 1):
        base = render(spec, c)
        overlay(base, c).save(d / f"cand{k}.jpg", quality=86)
        # 1:1 detail around the primary key at master scale: look at it to judge whether the enlargement holds
        px, py = c["fits"][_primary(spec)]["pin_out"]
        x0, y0 = int(min(max(px - 350, 0), W - 700)), int(min(max(py - 350, 0), H - 700))
        base.crop((x0, y0, x0 + 700, y0 + 700)).save(d / f"cand{k}_detail.jpg", quality=90)
        rows.append({"cand": k, "ratio": _rkey(c["ratio"]), "anchors": [f["anchor_kind"] for f in c["fits"]],
                     "key_frac": [f["key_frac"] for f in c["fits"]], "scale": [round(f["scale"], 2) for f in c["fits"]],
                     "crop_zoom": {k2: round(v, 2) for k2, v in c["zoom"].items() if v < 1}, **c.get("info", {})})
    (d / "candidates.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1) if cands else
                                       json.dumps({"none": explain(spec)}, ensure_ascii=False, indent=1))
    return rows


if __name__ == "__main__":
    import sys, json
    for r in sys.argv[1:]:
        print(r, json.dumps(sheet(r), ensure_ascii=False))
