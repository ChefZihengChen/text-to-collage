"""Render engine: plan.json "render" -> master + platform crops, with no Python written per picture (docs/RENDER.md).

    python3 -m collage.render work/<id>            writes work/<id>/out/master.png, crops/, preview.jpg
    COLLAGE_OUT=/tmp/x python3 -m collage.render work/<id>   master only, into another folder (regression)

plan.json "render" = {
  "canvas": [W, H],                  optional; else the layout's canvas, else 2400 x 2400
  "style": "tech_humanities_v0",     optional preset name
  "images": "prep.py:images",        optional: materials prepared in code, passed to the layout and to layers
  "layers": {name: LAYER, ...},      the pictures the steps use, built when first used
  "steps": [STEP, ...],              applied in order to the current picture
  "crops": "layout" | {"focal": P}   optional; default: the layout's crop windows if there is a layout, else centre
}
LAYER, STEP, P (point), N (number), BOX and MASK are described where they are handled below; docs/RENDER.md
lists them all. Everything that is not position (seam material, light, marks) stays a choice the Agent writes.
"""
import importlib.util, inspect, json, math, os, pathlib, random, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps, ImageEnhance, ImageChops
from . import kit, fx, seams, layout as L

Image.MAX_IMAGE_PIXELS = None


class Ctx:
    def __init__(self, run_dir, plan, size, st, lay, images):
        self.run, self.plan, self.size, self.st, self.lay, self.images = run_dir, plan, size, st, lay, images
        self.spec = plan["render"]
        self.layers, self.objects, self.vars = {}, {}, {}
        self.img = None


# ---------- values ----------

def colour(ctx, c, alpha=None):
    """"accent" (the accent point colour), "line" (the style's accent line colour), "ink", "paper", "marks",
    "#rrggbb" or [r, g, b]; with alpha, an RGBA tuple."""
    st = ctx.st
    if isinstance(c, str):
        named = {"accent": st.get("accent_point"), "line": st.get("accent"), "ink": st.get("ink"),
                 "paper": st.get("paper"), "marks": st.get("marks_color", st.get("ink"))}
        rgb = kit.hexrgb(named.get(c) or c)
    else:
        rgb = tuple(int(v) for v in c[:3])
    return rgb if alpha is None else (*rgb, int(alpha))


def num(ctx, v):
    """N: a number, {"var": name}, {"seam": i} (position of the layout's seam i), {"W": f} / {"H": f} (fraction
    of the canvas)."""
    if isinstance(v, (int, float)):
        return v
    if isinstance(v, dict):
        if "var" in v:
            return ctx.vars[v["var"]]
        if "seam" in v:
            return ctx.lay.seams[v["seam"]][1]
        if "W" in v:
            return ctx.size[0] * v["W"]
        if "H" in v:
            return ctx.size[1] * v["H"]
    raise ValueError(f"not a number: {v}")


def pt(ctx, v):
    """P: [x, y] in canvas pixels (each may be an N), or {"map": [i, [x, y]]} (material i's own pixels, through the
    layout), {"pin": i} (where field i's pin landed), {"hinge": true}, {"var": name}, {"frac": [fx, fy]},
    {"lerp": [P, P, t]}, {"at_x": [P, P, N]} (where the line through them reaches x = N, e.g. a vertical seam), {"at_y": [P, P, N]}
    (where it reaches y = N, e.g. a horizontal seam), {"spiral_eye": n} (where a golden spiral of n squares converges)."""
    if isinstance(v, (list, tuple)) and len(v) == 2 and not isinstance(v[0], (list, tuple)):
        return (float(num(ctx, v[0])), float(num(ctx, v[1])))
    if isinstance(v, dict):
        if "map" in v:
            return ctx.lay.map(v["map"][0], v["map"][1])
        if "pin" in v:
            return ctx.lay.pins[v["pin"]]
        if "hinge" in v:
            return tuple(ctx.lay.piece["hinge"])
        if "var" in v:
            return ctx.vars[v["var"]]
        if "frac" in v:
            return (ctx.size[0] * v["frac"][0], ctx.size[1] * v["frac"][1])
        if "lerp" in v:
            a, b, t = pt(ctx, v["lerp"][0]), pt(ctx, v["lerp"][1]), v["lerp"][2]
            return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
        if "at_x" in v:                      # [P, P, N]: where the line through the two points reaches x = N
            a, b, x = pt(ctx, v["at_x"][0]), pt(ctx, v["at_x"][1]), num(ctx, v["at_x"][2])
            t = (x - a[0]) / (b[0] - a[0])
            return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
        if "at_y" in v:                      # [P, P, N]: where the line through the two points reaches y = N
            a, b, y = pt(ctx, v["at_y"][0]), pt(ctx, v["at_y"][1]), num(ctx, v["at_y"][2])
            t = (y - a[1]) / (b[1] - a[1])
            return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
        if "spiral_eye" in v:
            e = seams.golden_squares(*ctx.size, n=v["spiral_eye"])[1]
            return ((e[0] + e[2]) // 2, (e[1] + e[3]) // 2)
    raise ValueError(f"not a point: {v}")


def box(ctx, v):
    """BOX: [x0, y0, x1, y1] (each an N), or {"field": i} (the layout's rectangle for field i),
    {"structure": kind, "ratio": r, "n": n, "i": k} (a rectangle of layout.structure), {"quadrant": "tl"|"tr"|"bl"|"br",
    "origin": P}, {"spiral": n, "i": k} (square k of seams.golden_squares), {"hole_bbox": true}."""
    if isinstance(v, (list, tuple)):
        return tuple(num(ctx, x) for x in v)
    if "map" in v:
        i, (x0, y0, x1, y1) = v["map"]
        a, b = ctx.lay.map(i, (x0, y0)), ctx.lay.map(i, (x1, y1))
        return (min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1]))
    if "field" in v:
        return tuple(ctx.lay.rects[v["field"]])
    if "structure" in v:
        r = v.get("ratio", 0.5)
        r = tuple(r) if isinstance(r, list) else r
        return tuple(L.structure(v["structure"], r, ctx.size, v.get("n", 2))[0][v["i"]])
    if "quadrant" in v:
        o = pt(ctx, v["origin"])
        return seams.quadrants(*ctx.size, origin=(int(o[0]), int(o[1])))[0][v["quadrant"]]
    if "spiral" in v:
        return seams.golden_squares(*ctx.size, n=v["spiral"])[0][v["i"]][0]
    if "hole_bbox" in v:
        return tuple(ctx.lay.rects[1])
    raise ValueError(f"not a box: {v}")


# ---------- material preparation ----------

def _material(ctx, name):
    if name in ctx.images:
        return ctx.images[name].copy()
    for d in (ctx.run / "materials", ctx.run, ctx.run.parent / "materials", ctx.run.parent):
        if (d / name).exists():
            return Image.open(d / name)
    raise FileNotFoundError(name)


def prep(ctx, im, ops):
    """prep ops, in order: {"crop": [fx0, fy0, fx1, fy1]} fractions, {"crop_px": BOX}, {"autocontrast": cutoff},
    {"median": size}, {"mirror": true}, {"flip": true}, {"rotate": deg} or {"rotate": {"deg": d, "expand": true}},
    {"tone": amount or null (the preset's amount)}, {"resize": [w, h]}, {"brightness": f}, {"contrast": f},
    {"blur": r}, {"gain": f}, {"rgb": true}, {"rgba": true}, {"square": "top" | "center"},
    {"crop_square": [fx, fy, f]} (side f x the short side, centred at fx, fy), {"pad": [l, t, r, b]} (mirrored)."""
    for op in ops or []:
        (k, v), = op.items()
        if k == "crop":
            w, h = im.size
            im = im.crop((int(v[0] * w), int(v[1] * h), int(v[2] * w), int(v[3] * h)))
        elif k == "crop_px":
            im = im.crop(tuple(int(x) for x in v))
        elif k == "autocontrast":
            im = ImageOps.autocontrast(im.convert("RGB"), cutoff=v)
        elif k == "median":
            im = im.filter(ImageFilter.MedianFilter(v))
        elif k == "mirror":
            im = ImageOps.mirror(im)
        elif k == "flip":
            im = ImageOps.flip(im)
        elif k == "rotate":
            d = v if isinstance(v, dict) else {"deg": v, "expand": True}
            im = im.rotate(d["deg"], resample=Image.BICUBIC, expand=d.get("expand", True))
        elif k == "tone":
            im = kit.tone(im, ctx.st, v)
        elif k == "resize":
            im = im.resize((int(v[0]), int(v[1])), Image.LANCZOS)
        elif k == "brightness":
            im = ImageEnhance.Brightness(im).enhance(v)
        elif k == "contrast":
            im = ImageEnhance.Contrast(im).enhance(v)
        elif k == "blur":
            im = im.filter(ImageFilter.GaussianBlur(v))
        elif k == "gain":                         # multiply every channel, clipped (light layers)
            im = fx._im(fx._f(im) * v)
        elif k == "rgb":
            im = im.convert("RGB")
        elif k == "rgba":
            im = im.convert("RGBA")
        elif k == "crop_square":                  # [fx, fy, f]: a square of side f x the short side, centred at (fx, fy)
            w, h = im.size; side = int(min(w, h) * v[2]); cx, cy = int(w * v[0]), int(h * v[1])
            im = im.crop((cx - side // 2, cy - side // 2, cx + side // 2, cy + side // 2))
        elif k == "square":                       # the largest square: "top" or "center"
            s = min(im.size)
            x = (im.width - s) // 2 if v == "center" else 0
            y = (im.height - s) // 2 if v == "center" else 0
            im = im.crop((x, y, x + s, y + s)) if v == "center" else im.crop((0, 0, s, s))
        elif k == "pad":                          # reflect-pad [left, top, right, bottom] px
            l, t_, r, b = v
            im = Image.fromarray(np.pad(np.asarray(im), ((t_, b), (l, r)) + ((0, 0),) * (np.asarray(im).ndim - 2), mode="reflect"))
        else:
            raise ValueError(f"unknown prep op {k}")
    return im


def layer(ctx, name):
    """LAYER (canvas-sized unless it is an object), one of:
      {"field": i, "pad": n}            field i of the layout, carried pad px past its rectangle
      {"padded": i, "P": n}             field i on a canvas carried P px past every edge (hinge pieces)
      {"image": file, "prep": [...], "place": PLACE, "bg": colour}   a material file (or a name from "images")
            PLACE: "stretch" (resize to the canvas) | {"cover": BOX, "pad": n} (crop-to-fill the box, carried pad
            px past it) | {"paste": P} (top-left at P, keeps transparency outside) | {"center": P}
      {"fill": colour}                  a flat colour; with "box": BOX only inside it (transparent elsewhere)
      {"steps": [STEP, ...]}            a sub-picture made by its own steps (e.g. two lower fields seamed first)
      {"snapshot": MASK | true}         the picture as it is when the layer is first used, black outside the mask
      {"ground": seed}                  the preset's paper (or ground) with its grain
      {"layer": name}                   another layer, then "post"
      {"scatter": {...}}                many cut-out copies strewn over a box (see _scatter)
      {"object": file, "prep": [...]}   an RGBA cut-out for "place"
    every kind takes "post": [prep ops] applied after it is built."""
    if name in ctx.layers:
        return ctx.layers[name]
    if name not in ctx.spec.get("layers", {}):
        raise ValueError(f"render 用到的图层 {name!r} 没有在 layers 里定义（已有：{list(ctx.spec.get('layers', {}))}）")
    sp = ctx.spec["layers"][name]
    W, H = ctx.size
    if "field" in sp:
        im = ctx.lay.field(sp["field"], pad=sp.get("pad", 0))
    elif "padded" in sp:
        im = ctx.lay.padded(sp["padded"], sp.get("P", 400))
    elif "image" in sp:
        src = prep(ctx, _material(ctx, sp["image"]), sp.get("prep"))
        pl = sp.get("place", "stretch")
        bg = colour(ctx, sp["bg"]) if sp.get("bg") else (0, 0, 0)
        if pl == "stretch":
            im = src.convert("RGB").resize((W, H), Image.LANCZOS)
        elif "cover" in pl:
            b = box(ctx, pl["cover"]); p = pl.get("pad", 0)
            b = (max(0, b[0] - p), max(0, b[1] - p), min(W, b[2] + p), min(H, b[3] + p))
            b = tuple(int(v) for v in b)
            im = Image.new("RGB", (W, H), bg); im.paste(seams.cover(src.convert("RGB"), b), b[:2])
        elif "paste" in pl or "center" in pl:
            im = Image.new("RGBA", (W, H), (*bg, 0) if not sp.get("bg") else (*bg, 255))
            s = src.convert("RGBA")
            x, y = pt(ctx, pl.get("paste") or pl["center"])
            if "center" in pl:
                x, y = x - s.width / 2, y - s.height / 2
            im.paste(s, (int(x), int(y)), s)
        else:
            raise ValueError(f"unknown place {pl}")
    elif "fill" in sp and "box" in sp:          # a flat colour inside a box, transparent elsewhere
        im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        b = tuple(int(v) for v in box(ctx, sp["box"]))
        im.paste(colour(ctx, sp["fill"], 255), b)
    elif "fill" in sp:
        im = Image.new("RGB", (W, H), colour(ctx, sp["fill"]))
    elif "steps" in sp:                         # a sub-picture made by its own steps (two fields seamed first)
        keep = ctx.img
        for s in sp["steps"]:
            step(ctx, s)
        im, ctx.img = ctx.img, keep
    elif "snapshot" in sp:                      # the picture as it is now, inside a mask (black outside)
        cur = ctx.img.convert("RGB")
        im = cur if sp["snapshot"] is True else Image.composite(cur, Image.new("RGB", (W, H)), _mask_img(ctx, sp["snapshot"]))
    elif "ground" in sp:
        im = kit.ground(ctx.st, seed=sp["ground"])
        if im.size != (W, H):
            im = im.resize((W, H))
    elif "layer" in sp:
        im = layer(ctx, sp["layer"]).copy()
    elif "scatter" in sp:
        im = _scatter(ctx, sp["scatter"])
    elif "object" in sp:
        im = prep(ctx, _material(ctx, sp["object"]), sp.get("prep")).convert("RGBA")
    else:
        raise ValueError(f"unknown layer {name}: {sp}")
    im = prep(ctx, im, sp.get("post"))
    ctx.layers[name] = im
    return im


def _scatter(ctx, s):
    """a hoard: {"objects": [files], "size": [w, h] of the region, "n": 150, "scale": [150, 300] (px, long side),
    "rot": [0, 360], "spill": [120, 60] (how far past the left/top and short of the right/bottom edge a copy may
    start), "shadow": {"alpha": 0.5, "blur": 8, "offset": [8, 12]}, "seed": 7, "bg": colour, "at": P}.
    Returns a canvas-sized RGBA layer with the region pasted at "at" (default [0, 0])."""
    rng = random.Random(s.get("seed", 1))
    objs = [_material(ctx, f).convert("RGBA") for f in s["objects"]]
    w, h = s["size"]
    reg = Image.new("RGBA", (w, h), colour(ctx, s.get("bg", [40, 30, 20]), 255))
    sh_cfg = s.get("shadow")
    lo, hi = s.get("spill", [120, 60])
    for k in range(s["n"]):
        c = objs[k % len(objs)]
        size = rng.randint(*s["scale"])
        t = kit.transform(c, size / max(c.size), rng.uniform(*s.get("rot", [0, 360])))
        sh = Image.new("RGBA", t.size, (0, 0, 0, 0))
        if sh_cfg:
            a = sh_cfg.get("alpha", 0.5)
            sh.putalpha(t.getchannel("A").point(lambda v: int(v * a)))
        x, y = rng.randint(-lo, w - hi), rng.randint(-lo, h - hi)
        if sh_cfg:
            dx, dy = sh_cfg.get("offset", [8, 12])
            if x + dx >= 0 and y + dy >= 0:
                reg.alpha_composite(sh.filter(ImageFilter.GaussianBlur(sh_cfg.get("blur", 8))), (max(0, x + dx), max(0, y + dy)))
        reg.paste(t, (x, y), t)
    reg.putalpha(255)                       # the region has its own ground: opaque (paste leaves edge alphas below 255)
    out = Image.new("RGBA", ctx.size, (0, 0, 0, 0))
    out.paste(reg, tuple(int(v) for v in pt(ctx, s.get("at", [0, 0]))))
    return out


# ---------- masks ----------

def mask(ctx, m):
    """MASK (L, 255 = the "over" side), one of: {"box": BOX}, {"field": i}, {"poly": [P, ...] or [[P, ...], ...]},
    {"hole": true}, {"piece": "poly" | "moved"} (hinge), {"radial": {"at": P, "sigma": s}} (soft), {"alpha": layer},
    {"invert": MASK}. Polygons take "rough": {seams.rough_outline args} and "ss": supersampling (exact straight edges)."""
    W, H = ctx.size
    if "box" in m:
        return seams.box_mask((W, H), box(ctx, m["box"]))
    if "field" in m:
        return seams.box_mask((W, H), tuple(ctx.lay.rects[m["field"]]))
    if "invert" in m:
        return ImageOps.invert(mask(ctx, m["invert"]))
    if "alpha" in m:
        return layer(ctx, m["alpha"]).getchannel("A")
    if "radial" in m:
        r = m["radial"]; cx, cy = pt(ctx, r["at"])
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        a = np.exp(-(((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * r["sigma"] ** 2)))
        return Image.fromarray((a * 255).astype(np.uint8)), a          # float kept for exact screens
    if "poly" in m or "hole" in m or "piece" in m:
        if "poly" in m:
            polys = m["poly"]
            polys = [polys] if not isinstance(polys[0][0], (list, tuple, dict)) else polys
            polys = [[pt(ctx, p) for p in q] for q in polys]
        elif "hole" in m:
            polys = ctx.lay.hole
        else:
            polys = [ctx.lay.piece[m["piece"]]]
        if m.get("rough"):
            polys = [seams.rough_outline(q, **m["rough"]) for q in polys]
        ss = m.get("ss", 1)
        big = Image.new("L", (W * ss, H * ss), 0); d = ImageDraw.Draw(big)
        for q in polys:
            d.polygon([(x * ss, y * ss) for x, y in q], fill=255)
        return big.resize((W, H), Image.LANCZOS) if ss > 1 else big
    raise ValueError(f"unknown mask {m}")


def _mask_img(ctx, m):
    r = mask(ctx, m)
    return r[0] if isinstance(r, tuple) else r


# ---------- steps ----------

def _rgba(ctx):
    if ctx.img.mode != "RGBA":
        ctx.img = ctx.img.convert("RGBA")


def _args(ctx, kw, skip=()):
    """step parameters for a library call: points, colours and layers converted."""
    out = {}
    for k, v in kw.items():
        if k in skip:
            continue
        if k in ("center", "at"):
            out["center"] = pt(ctx, v)
        elif k in ("color", "paper") and not isinstance(v, (int, float)):
            out[k] = colour(ctx, v)
        else:
            out[k] = v
    return out


def _lines(ctx, s):
    """{"lines": [{"points": [P, ...], "color": c, "alpha": a, "width": w, "dash": [on, off]}, ...], "glow": blur}
    all drawn on one transparent layer; glow = that layer blurred and laid under it first."""
    lay = Image.new("RGBA", ctx.size, (0, 0, 0, 0))
    for ln in s["lines"]:
        pts = [pt(ctx, p) for p in ln["points"]]
        kit.hairline(lay, pts, colour(ctx, ln.get("color", "paper"), ln.get("alpha", 255)), width=round(ln.get("width", 3)),
                     dash=ln.get("dash"))
    _rgba(ctx)
    if s.get("glow"):
        ctx.img.alpha_composite(lay.filter(ImageFilter.GaussianBlur(s["glow"])))
    ctx.img.alpha_composite(lay)


def _trail(ctx, t):
    """a motion trail of hairline outlines of a w x h rectangle between two points (zh-01's drifting piece):
    {"size": [w, h], "from": P, "to": P, "at": [0.25, 0.5, 0.75], "scale": [s0, ds], "rot": [r0, dr],
    "alpha": [a0, da], "color": c, "width": w}: at fraction f the outline is scaled s0 + ds f, turned r0 + dr f
    degrees, with alpha a0 + da f."""
    _rgba(ctx)
    a, b = pt(ctx, t["from"]), pt(ctx, t["to"])
    w0, h0 = t["size"]
    s0, ds = t.get("scale", [1, 0]); r0, dr = t.get("rot", [0, 0]); a0, da = t.get("alpha", [120, 0])
    col = colour(ctx, t.get("color", "line"))
    for f in t.get("at", [0.25, 0.5, 0.75]):
        c = (a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f)
        sc, rot, al = s0 + ds * f, r0 + dr * f, int(a0 + da * f)
        w, h = w0 * sc / 2, h0 * sc / 2
        r = math.radians(-rot)
        pts = [(c[0] + x * math.cos(r) - y * math.sin(r), c[1] + x * math.sin(r) + y * math.cos(r))
               for x, y in [(-w, -h), (w, -h), (w, h), (-w, h), (-w, -h)]]
        lay = Image.new("RGBA", ctx.size, (0, 0, 0, 0))
        ImageDraw.Draw(lay).line(pts, fill=(*col, al), width=round(t.get("width", 3)))
        ctx.img.alpha_composite(lay)


def _ruler(ctx, r):
    """a counted line along the direction from -> to (zh-03's key): solid from the frame edge up to `gap` px before
    `from`, with a tick every `every` px counted back from there (every `major[0]`-th tick `major[1]` long); past
    `to` only dashed, from `dash[0]` to `dash[1]` px, `dash[2]` on in every `every` px.
    {"from": P, "to": P, "gap": 20, "every": 56, "tick": 36, "major": [5, 70], "dash": [40, 1400, 22],
     "color": c, "alpha": 235, "dash_alpha": 190, "width": 5}"""
    _rgba(ctx)
    a, b = pt(ctx, r["from"]), pt(ctx, r["to"])
    ang = math.atan2(b[1] - a[1], b[0] - a[0]); ux, uy = math.cos(ang), math.sin(ang)
    at = lambda t: (b[0] + ux * t, b[1] + uy * t)
    col = colour(ctx, r.get("color", "paper")); al, wd = r.get("alpha", 235), round(r.get("width", 5))
    every = r.get("every", 56)
    back = math.hypot(*b) + 200                                  # far enough back to leave the frame
    g0 = -math.hypot(b[0] - a[0], b[1] - a[1]) - r.get("gap", 20)
    lay = Image.new("RGBA", ctx.size, (0, 0, 0, 0)); d = ImageDraw.Draw(lay)
    d.line([at(-back), at(g0)], fill=(*col, al), width=wd)
    mj = r.get("major", [5, 70])
    for j in range(1, 10000):
        t = g0 - (j - 1) * every
        if t < -back:
            break
        nx, ny = -uy, ux; L_ = r.get("tick", 36) if j % mj[0] else mj[1]
        p = at(t); d.line([(p[0] - nx * L_ / 2, p[1] - ny * L_ / 2), (p[0] + nx * L_ / 2, p[1] + ny * L_ / 2)], fill=(*col, al), width=wd)
    t0, t1, on = r.get("dash", [40, 1400, 22])
    t = t0
    while t < t1:
        d.line([at(t), at(min(t + on, t1))], fill=(*col, r.get("dash_alpha", 190)), width=wd); t += every
    ctx.img.alpha_composite(lay)


def _swing(ctx, w):
    """the hinge layout (en-05) made real. The piece's cut (its first cut_points points) gets a scissor wobble; where
    the piece was, the under layer shows; the fixed side keeps a thin paper edge; the piece, cut from field 0 carried
    P px past the canvas, gets a paper rim and swings about the hinge by the layout's angle, casting a drop shadow.
    {"under": layer, "over": layer, "P": 400, "wobble": {"jitter": 6, "step": 40, "seed": 5},
     "edge": {"color": "paper", "alpha": 210, "width": 5}, "rim": {"color": "paper", "width": 22},
     "shadow": {"color": [6, 8, 12], "alpha": 0.7, "blur": 30, "offset": [30, 42]}}"""
    W, H_ = ctx.size
    pc = ctx.lay.piece; hx, hy = pc["hinge"]
    n_cut = ctx.lay.spec["piece"]["cut_points"]
    path, close = pc["poly"][:n_cut], pc["poly"][n_cut:]
    wb = w.get("wobble", {}); rng = random.Random(wb.get("seed", 5)); j, stp = wb.get("jitter", 6), wb.get("step", 40)
    cut = []
    for a, b in zip(path, path[1:]):
        n = max(1, int(math.dist(a, b) / stp))
        for i in range(n):
            t = i / n
            cut.append((a[0] + (b[0] - a[0]) * t + rng.uniform(-j, j), a[1] + (b[1] - a[1]) * t + rng.uniform(-j, j)))
    cut.append(path[-1])
    pmask = Image.new("L", (W, H_), 0); ImageDraw.Draw(pmask).polygon(cut + close, fill=255)
    img = Image.composite(layer(ctx, w["under"]), layer(ctx, w["over"]), pmask).convert("RGBA")
    e = w.get("edge", {})
    ImageDraw.Draw(img).line(cut, fill=colour(ctx, e.get("color", "paper"), e.get("alpha", 210)), width=round(e.get("width", 5)))
    P = w.get("P", 400)
    padded = ctx.lay.padded(0, P)
    edge_pts = [(x + P, y + P) for x, y in cut] + [(close[0][0] + P, close[0][1] + P)]
    pm = Image.new("L", padded.size, 0)
    ImageDraw.Draw(pm).polygon(edge_pts + [(close[1][0] + P, close[1][1] + P)], fill=255)
    piece = padded.convert("RGBA")
    rim = w.get("rim", {})
    ImageDraw.Draw(piece).line(edge_pts, fill=colour(ctx, rim.get("color", "paper"), 255), width=round(rim.get("width", 22)))
    piece.putalpha(pm)
    rot = piece.rotate(pc["angle"], resample=Image.BICUBIC, center=(hx + P, hy + P)).crop((P, P, P + W, P + H_))
    sh = w.get("shadow")
    if sh:
        a_ = sh.get("alpha", 0.7)
        shadow = Image.new("RGBA", (W, H_), (*colour(ctx, sh.get("color", [6, 8, 12])), 0))
        shadow.putalpha(rot.getchannel("A").point(lambda v: int(v * a_)))
        shadow = shadow.filter(ImageFilter.GaussianBlur(sh.get("blur", 30)))
        dx, dy = sh.get("offset", [30, 42])
        img.alpha_composite(shadow.transform((W, H_), Image.AFFINE, (1, 0, -dx, 0, 1, -dy)))
    img.alpha_composite(rot)
    ctx.img = img


def _axes(ctx, a):
    """chart axes through an origin (en-10): {"origin": P, "color": c, "width": 3, "margin": 40,
    "ticks": {"every": 52, "n": 11, "length": 9, "width": 2}, "arrows": ["up", "right", "left", "down"],
    "arrow": [30, 13] (length, half width), "inset": 22}."""
    _rgba(ctx)
    W, H = ctx.size
    ox, oy = pt(ctx, a["origin"])
    col = colour(ctx, a.get("color", "paper"))
    m, wd = a.get("margin", 40), round(a.get("width", 3))
    d = ImageDraw.Draw(ctx.img)
    d.line([(ox, m), (ox, H - m)], fill=col, width=wd)
    d.line([(m, oy), (W - m, oy)], fill=col, width=wd)
    tk = a.get("ticks")
    if tk:
        e, ln, tw = tk.get("every", 52), tk.get("length", 9), round(tk.get("width", 2))
        for t in range(1, tk.get("n", 11) + 1):
            for x in (ox - t * e, ox + t * e):
                if m < x < W - m: d.line([(x, oy - ln), (x, oy + ln)], fill=col, width=tw)
            for y in (oy - t * e, oy + t * e):
                if m < y < H - m: d.line([(ox - ln, y), (ox + ln, y)], fill=col, width=tw)
    al, ah = a.get("arrow", [30, 13]); i = a.get("inset", 22)
    for dirn in a.get("arrows", []):
        if dirn == "up": d.polygon([(ox, i), (ox - ah, i + al), (ox + ah, i + al)], fill=col)
        if dirn == "down": d.polygon([(ox, H - i), (ox - ah, H - i - al), (ox + ah, H - i - al)], fill=col)
        if dirn == "right": d.polygon([(W - i, oy), (W - i - al, oy - ah), (W - i - al, oy + ah)], fill=col)
        if dirn == "left": d.polygon([(i, oy), (i + al, oy - ah), (i + al, oy + ah)], fill=col)


def _custom(ctx, s):
    """{"custom": "file.py:function", ...args}: the escape hatch for a one-off element. The function gets the
    context (ctx.img, ctx.lay, ctx.st, layer(ctx, name), pt(ctx, P)...) and the args; it returns the new picture
    or None (changed in place)."""
    f, fn = s["custom"].split(":")
    spec = importlib.util.spec_from_file_location(f"custom_{ctx.run.name}_{fn}", ctx.run / f)
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    out = getattr(mod, fn)(ctx, **{k: v for k, v in s.items() if k != "custom"})
    if out is not None:
        ctx.img = out


def step(ctx, s):
    """STEP, one of:
      {"base": layer}                                 start from a layer
      {"seam": "torn"|"clean"|"reeded"|"warp"|"halftone", "over": layer, "mask": MASK, ...seams.<kind> args}
      {"composite": layer, "mask": MASK}              the layer where the mask is white (hard or soft)
      {"over": layer}                                 alpha-composite a layer that has transparency
      {"screen": layer, "mask": MASK, "amount": a}    screen blend, masked
      {"fx": "glow"|"bloom"|"rays"|"swirl"|"zoom_blur"|"streak"|"chroma"|"punch"|"vignette", ...fx args}
      {"lines": [...], "glow": blur} / {"line": [P, ...], "color", "alpha", "width", "dash"}
      {"point": P, "r": 20, "color": "accent", "ring": c}
      {"circle": P, "r": r, "color": c, "width": w}
      {"cut": BOX, "as": name}                        keep a piece of the current picture as an object
      {"place": object, "at": P, "scale": s, "rot": deg, "shadow": [dx, dy, blur, opacity] | "style"}
      {"paste": object, "at": P}                      pasted top-left at P through its own alpha (no shadow)
      {"edge_shadow": MASK, "blur": 15, "gain": 1.6, "max": 205, "color": c}   contact shadow inside a hole's edges
      {"swing": {...}}                                a hinge layout made real: cut, swing, rim, shadow (see _swing)
      {"ruler": {...}}                                a counted line: ticks up to a point, dashed past it (see _ruler)
      {"inner_shadow": BOX, "bands": [["top", px, alpha], ["left", px, alpha]], "blur": b, "color": c}
      {"trail": {...}}  {"axes": {...}}  {"spiral": {"n": 9, "color": c, "width": w}}
      {"frame_ticks": c, "every": 200, "length": 22, "width": 2}
      {"let": {name: P or N}}                         name a point or number for later steps
      {"custom": "file.py:function", ...}
      {"grain": strength | "style", "seed": n, "size": s}"""
    if "base" in s:
        ctx.img = layer(ctx, s["base"]).copy()
    elif "seam" in s:
        kind = s["seam"]
        fn = {"torn": seams.torn, "clean": seams.clean, "reeded": seams.reeded, "warp": seams.warp,
              "halftone": seams.halftone}[kind]
        kw = _args(ctx, s, skip=("seam", "over", "mask"))
        ctx.img = fn(ctx.img.convert("RGB"), layer(ctx, s["over"]).convert("RGB"), _mask_img(ctx, s["mask"]), **kw)
    elif "composite" in s:
        ctx.img = Image.composite(layer(ctx, s["composite"]).convert(ctx.img.mode), ctx.img, _mask_img(ctx, s["mask"]))
    elif "over" in s:
        _rgba(ctx); ctx.img.alpha_composite(layer(ctx, s["over"]).convert("RGBA"))
    elif "screen" in s:
        a = np.asarray(ctx.img.convert("RGB")).astype(np.float32) / 255
        g = np.asarray(layer(ctx, s["screen"]).convert("RGB")).astype(np.float32) / 255
        m = 1.0
        if s.get("mask"):
            r = mask(ctx, s["mask"])
            m = (r[1] if isinstance(r, tuple) else np.asarray(r).astype(np.float32) / 255)[..., None]
        ctx.img = fx._im(1 - (1 - a) * (1 - g * m * s.get("amount", 1.0)))
    elif "fx" in s:
        ctx.img = getattr(fx, s["fx"])(ctx.img.convert("RGB"), **_args(ctx, s, skip=("fx",)))
    elif "lines" in s:
        _lines(ctx, s)
    elif "line" in s:
        _lines(ctx, {"lines": [dict(s, points=s["line"])], "glow": s.get("glow")})
    elif "point" in s:
        _rgba(ctx)
        kit.point(ctx.img, pt(ctx, s["point"]), s.get("r", 20), colour(ctx, s.get("color", "accent")),
                  ring=colour(ctx, s["ring"]) if s.get("ring") else None)
    elif "circle" in s:
        _rgba(ctx); x, y = pt(ctx, s["circle"]); r = s.get("r", 13)
        ImageDraw.Draw(ctx.img).ellipse([x - r, y - r, x + r, y + r], outline=colour(ctx, s.get("color", "paper"), 255),
                                        width=round(s.get("width", 4)))
    elif "cut" in s:
        b = tuple(int(v) for v in box(ctx, s["cut"]))
        ctx.objects[s["as"]] = ctx.img.crop(b).convert("RGBA")
    elif "place" in s:
        _rgba(ctx)
        obj = ctx.objects.get(s["place"]) or layer(ctx, s["place"])
        sh = s.get("shadow")
        sh = tuple(ctx.st["shadow"]) if sh == "style" else (tuple(sh) if sh else None)
        kit.place(ctx.img, obj, pt(ctx, s["at"]), scale=s.get("scale", 1.0), rot=s.get("rot", 0.0),
                  opacity=s.get("opacity", 1.0), shadow=sh)
    elif "paste" in s:                              # PIL paste through the object's own alpha, top-left at P
        _rgba(ctx)
        obj = ctx.objects.get(s["paste"]) or layer(ctx, s["paste"])
        x, y = pt(ctx, s["at"])
        ctx.img.paste(obj, (int(x), int(y)), obj if obj.mode == "RGBA" else None)
    elif "edge_shadow" in s:                        # dark contact shadow inside the cut edges of a hole
        m = _mask_img(ctx, s["edge_shadow"])
        g, mx = s.get("gain", 1.6), s.get("max", 205)
        inner = Image.composite(ImageOps.invert(m).filter(ImageFilter.GaussianBlur(s.get("blur", 15))), Image.new("L", ctx.size, 0), m)
        img = ctx.img.convert("RGB")
        ctx.img = Image.composite(Image.new("RGB", ctx.size, colour(ctx, s.get("color", [6, 6, 10]))), img,
                                  inner.point(lambda v: int(min(mx, v * g))))
    elif "ruler" in s:
        _ruler(ctx, s["ruler"])
    elif "swing" in s:
        _swing(ctx, s["swing"])
    elif "inner_shadow" in s:
        _rgba(ctx)
        x0, y0, x1, y1 = (int(v) for v in box(ctx, s["inner_shadow"]))
        w, h = x1 - x0, y1 - y0
        col = colour(ctx, s.get("color", [15, 15, 15]))
        sh = Image.new("RGBA", (w, h), (0, 0, 0, 0)); sd = ImageDraw.Draw(sh)
        for side, px, al in s.get("bands", [["top", 26, 110], ["left", 20, 90]]):
            r = {"top": (0, 0, w, px), "left": (0, 0, px, h), "bottom": (0, h - px, w, h), "right": (w - px, 0, w, h)}[side]
            sd.rectangle(r, fill=(*col, al))
        ctx.img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(s.get("blur", 14))), (x0, y0))
    elif "trail" in s:
        _trail(ctx, s["trail"])
    elif "axes" in s:
        _axes(ctx, s["axes"])
    elif "spiral" in s:
        sp = s["spiral"]
        seams.spiral(ImageDraw.Draw(ctx.img), seams.golden_squares(*ctx.size, n=sp.get("n", 9))[0],
                     colour(ctx, sp.get("color", "paper")), width=round(sp.get("width", 3)))
    elif "frame_ticks" in s:
        _rgba(ctx)
        kit.frame_ticks(ctx.img, colour(ctx, s["frame_ticks"], 255), every=s.get("every", 200), length=s.get("length", 22),
                        width=s.get("width", 2))
    elif "let" in s:
        for k, v in s["let"].items():
            ctx.vars[k] = num(ctx, v) if not isinstance(v, (list, dict)) or (isinstance(v, dict) and set(v) & {"seam", "W", "H"}) else pt(ctx, v)
    elif "custom" in s:
        _custom(ctx, s)
    elif "grain" in s:
        g = s["grain"]
        ctx.img = kit.grain(ctx.img.convert("RGB"), ctx.st["image_grain"] if g == "style" else g, seed=s.get("seed", 1),
                            size=s.get("size", ctx.st.get("grain_size", 1) if g == "style" else 1))
    else:
        raise ValueError(f"unknown step {s}")


# ---------- the whole picture ----------

def _images(run_dir, spec, st):
    ref = spec.get("images")
    if not ref:
        return {}
    f, fn = ref.split(":")
    sys.path.insert(0, str(run_dir))
    sp = importlib.util.spec_from_file_location(f"prep_{run_dir.name}", run_dir / f)
    mod = importlib.util.module_from_spec(sp); sp.loader.exec_module(mod)
    g = getattr(mod, fn)
    return g(st) if inspect.signature(g).parameters else g()


def render(run_dir, out=None):
    """render work/<id> from its plan.json "render"; returns (master, Ctx)."""
    run_dir = pathlib.Path(run_dir)
    plan = json.loads((run_dir / "plan.json").read_text())
    spec = plan["render"]
    st = kit.style(spec.get("style", "tech_humanities_v0"))
    st.update(json.loads(os.environ.get("COLLAGE_STYLE_OVERRIDE", "{}")))     # style-phase samples only
    images = _images(run_dir, spec, st)
    lay = L.from_plan(run_dir, images=images) if "layout" in plan else None
    size = tuple(spec.get("canvas") or (lay.size if lay else (kit.MASTER, kit.MASTER)))
    ctx = Ctx(run_dir, plan, size, st, lay, images)
    for s in spec["steps"]:
        step(ctx, s)
    master = ctx.img.convert("RGB")
    env_out = os.environ.get("COLLAGE_OUT")
    out = pathlib.Path(out or env_out or run_dir / "out"); out.mkdir(parents=True, exist_ok=True)
    master.save(out / "master.png")
    if env_out:
        return master, ctx
    cr = spec.get("crops", "layout" if lay else {"focal": [size[0] / 2, size[1] / 2]})
    if cr == "layout":
        lay.crops(master, out / "crops")
    else:
        f = pt(ctx, cr["focal"])
        if size == (kit.MASTER, kit.MASTER):
            kit.crops(master, out / "crops", focal=f)
        else:   # a canvas that is not 2400 square: the crop windows scaled to it, around the focal point
            L.crops_auto(master, out / "crops", [(f[0] - 150, f[1] - 150, f[0] + 150, f[1] + 150)])
    p = master.copy(); p.thumbnail((1000, 1000)); p.save(out / "preview.jpg", quality=88)
    return master, ctx


if __name__ == "__main__":
    for r in sys.argv[1:]:
        m, c = render(r)
        print(pathlib.Path(r) / "out" / "master.png", m.size, f"layout candidate {c.lay.pick}" if c.lay else "no layout")
