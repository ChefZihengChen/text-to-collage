"""Energy effects for the 张 / 野 levels: light, motion, distortion, colour split.

Every effect works on real material already in the picture (it never draws a stand-in object).
All functions take and return RGB PIL images of the same size. numpy + Pillow only.
"""
import math
import numpy as np
from PIL import Image, ImageFilter, ImageChops


def _f(im):
    return np.asarray(im.convert("RGB")).astype(np.float32) / 255


def _im(a):
    return Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8))


def screen(base, top, amount=1.0):
    a, b = _f(base), _f(top) * amount
    return _im(1 - (1 - a) * (1 - b))


def _sample(a, x, y):
    """bilinear sample of array a (h, w, 3) at float coords x, y (h, w); edges clamp."""
    h, w = a.shape[:2]
    x = np.clip(x, 0, w - 1.001); y = np.clip(y, 0, h - 1.001)
    x0, y0 = x.astype(np.int32), y.astype(np.int32)
    fx, fy = (x - x0)[..., None], (y - y0)[..., None]
    return (a[y0, x0] * (1 - fx) * (1 - fy) + a[y0, x0 + 1] * fx * (1 - fy)
            + a[y0 + 1, x0] * (1 - fx) * fy + a[y0 + 1, x0 + 1] * fx * fy)


def swirl(im, center, strength=2.5, radius=900):
    """twist the picture around center: rotation falls off with distance (strength in radians at the centre)."""
    a = _f(im); h, w = a.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    dx, dy = xx - center[0], yy - center[1]
    r = np.hypot(dx, dy)
    t = np.arctan2(dy, dx) + strength * np.exp(-r / radius)
    x, y = center[0] + r * np.cos(t), center[1] + r * np.sin(t)
    x = np.abs(x); x = np.where(x > w - 1, 2 * (w - 1) - x, x)        # mirror at the edges instead of smearing them
    y = np.abs(y); y = np.where(y > h - 1, 2 * (h - 1) - y, y)
    return _im(_sample(a, x, y))


def zoom_blur(im, center, amount=0.25, n=24, keep=0.0):
    """radial speed blur: average of copies scaled up around center. keep = 0..1, how much of the sharp original stays."""
    w, h = im.size
    acc = np.zeros((h, w, 3), np.float32)
    for i in range(n):
        s = 1 + amount * i / (n - 1)
        big = im.resize((int(w * s), int(h * s)), Image.BILINEAR)
        ox, oy = int(center[0] * s - center[0]), int(center[1] * s - center[1])
        acc += _f(big.crop((ox, oy, ox + w, oy + h)))
    out = acc / n
    return _im(out * (1 - keep) + _f(im) * keep)


def streak(im, angle=0, length=300, n=20, keep=0.3):
    """directional motion blur (the subject moving along angle, degrees, 0 = to the right)."""
    a = _f(im); acc = np.zeros_like(a)
    r = math.radians(angle)
    for i in range(n):
        d = length * i / (n - 1)
        acc += np.asarray(ImageChops.offset(im, int(-d * math.cos(r)), int(d * math.sin(r)))).astype(np.float32) / 255
    return _im(acc / n * (1 - keep) + a * keep)


def bloom(im, threshold=0.7, radius=40, strength=0.9):
    """highlights glow: the bright parts bleed light into their surroundings."""
    a = _f(im)
    lum = a.mean(-1, keepdims=True)
    hi = _im(a * np.clip((lum - threshold) / (1 - threshold), 0, 1))
    return screen(im, hi.filter(ImageFilter.GaussianBlur(radius)), strength)


def rays(im, center, threshold=0.6, amount=0.6, strength=0.8, n=32):
    """light shafts: bright parts streak outward from a light source at center."""
    a = _f(im)
    lum = a.mean(-1, keepdims=True)
    hi = _im(a * np.clip((lum - threshold) / (1 - threshold), 0, 1))
    return screen(im, zoom_blur(hi, center, amount, n), strength)


def glow(im, center, radius=700, color=(255, 236, 205), strength=0.9):
    """a light source: soft radial light screened onto the picture."""
    w, h = im.size
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    g = np.exp(-((xx - center[0]) ** 2 + (yy - center[1]) ** 2) / (2 * radius ** 2))[..., None]
    return screen(im, _im(g * np.array(color, np.float32) / 255), strength)


def chroma(im, center, amount=0.006):
    """colour split growing towards the edges (red pushed out, blue pulled in)."""
    a = _f(im); h, w = a.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    out = a.copy()
    for ch, s in ((0, 1 - amount), (2, 1 + amount)):
        out[..., ch] = _sample(a[..., ch:ch + 1].repeat(3, -1), center[0] + (xx - center[0]) * s,
                               center[1] + (yy - center[1]) * s)[..., 0]
    return _im(out)


def punch(im, blacks=0.08, gamma=1.15, local=1.2):
    """muscle: deeper blacks, firmer mid-tones, large-radius local contrast."""
    a = np.clip((_f(im) - blacks) / (1 - blacks), 0, 1) ** gamma
    out = _im(a)
    return out.filter(ImageFilter.UnsharpMask(radius=60, percent=int(local * 100), threshold=2)) if local else out


def vignette(im, strength=0.55, power=2.2):
    w, h = im.size
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    r = np.hypot((xx - w / 2) / (w / 2), (yy - h / 2) / (h / 2)) / math.sqrt(2)
    return _im(_f(im) * (1 - strength * r[..., None] ** power))
