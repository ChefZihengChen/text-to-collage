"""Zero-dependency cutout for objects shot on a plain museum background.

Pixels close to the border colour AND connected to the border become transparent; enclosed areas
(e.g. inside a glass) stay. Swap in rembg or another model later through the same function signature.
"""
import numpy as np
from PIL import Image, ImageDraw, ImageFilter


def cutout(im, tol=38, work=700, feather=1.5, holes=False, erode=3):
    """holes: also clear background-coloured areas enclosed by the object (gaps between scissor blades).
    erode: odd pixel size (at work scale) shaved off the edge; larger drops shadow rings left by the photo."""
    im = im.convert("RGB")
    small = im.copy()
    small.thumbnail((work, work))
    a = np.asarray(small).astype(np.int16)
    border = np.concatenate([a[0], a[-1], a[:, 0], a[:, -1]])
    bg = np.median(border, axis=0)
    dist = np.sqrt(((a - bg) ** 2).sum(-1))
    cand = Image.fromarray(np.where(dist < tol, 255, 0).astype(np.uint8)).copy()  # 255 = looks like background; copy() makes it writable
    # flood from every border pixel that looks like background: mark connected bg as 128
    w, h = cand.size
    px = cand.load()
    for x in range(0, w, 4):
        for y in (0, h - 1):
            if px[x, y] == 255:
                ImageDraw.floodfill(cand, (x, y), 128)
    for y in range(0, h, 4):
        for x in (0, w - 1):
            if px[x, y] == 255:
                ImageDraw.floodfill(cand, (x, y), 128)
    m = np.asarray(cand)
    alpha = np.where((m == 128) | (holes & (m == 255)), 0, 255).astype(np.uint8)
    am = Image.fromarray(alpha).filter(ImageFilter.MinFilter(erode)).filter(ImageFilter.GaussianBlur(feather))
    am = am.resize(im.size, Image.LANCZOS)
    out = im.convert("RGBA")
    out.putalpha(am)
    return out.crop(out.getbbox())


if __name__ == "__main__":
    import sys
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+"); ap.add_argument("--holes", action="store_true")
    ap.add_argument("--erode", type=int, default=3); ap.add_argument("--tol", type=int, default=38)
    a = ap.parse_args()
    for p in a.files:
        r = cutout(Image.open(p), tol=a.tol, holes=a.holes, erode=a.erode)
        r.save(p.rsplit(".", 1)[0] + "_cut.png")
        print(p, "->", r.size)
