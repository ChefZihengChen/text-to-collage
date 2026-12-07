"""What can be measured about picture quality (the owner's rule: pixels, resolution, sharpness; some blur is
fine, a large blurred area is not).

  blur_map(img)   per tile: does it have shapes but no fine detail? (a flat, even area is not blur)
  check(img, info) -> list of problems in plain words (empty = passes)
"""
import numpy as np
from PIL import Image

MIN_LONG_EDGE = 2000        # a delivered master and every real material
MAX_BLUR_SHARE = 0.06       # share of the picture that may be blurred
MAX_PHOTO_BLUR = 0.3         # share of one real material's field that may be out of focus
MAX_PHOTO_SCALE = 1.3       # a real material may be enlarged at most this much


def _box(a, r):
    k = 2 * r + 1
    P = np.pad(a, r, mode="reflect")
    c = np.cumsum(np.cumsum(np.pad(P, ((1, 0), (1, 0))), 0), 1)
    return (c[k:, k:] - c[:-k, k:] - c[k:, :-k] + c[:-k, :-k]) / (k * k)


def blur_map(img):
    """(density map 0..1, share of the picture). A place counts as blurred when the tone changes smoothly across it
    (something is depicted) while there is no detail at all: the look of an out-of-focus or over-enlarged photo.
    Even areas (flat paper, dark ground) are not blur; grain, texture and sharp edges are not blur.
    Measured on a copy reduced to 320 px on the short side, so film grain does not hide a blurred photo.
    Thresholds were set on pictures the owner accepted (all under 2%) and one he rejected as blurred (12%)."""
    w, h = img.size
    k = 320 / min(w, h)
    D = np.asarray(img.convert("L").resize((max(8, round(w * k)), max(8, round(h * k))), Image.BOX), np.float64) / 255
    hi = D - _box(D, 1)
    detail = np.sqrt(np.maximum(_box(hi * hi, 4), 0))
    gy, gx = np.gradient(_box(D, 3))
    ramp = np.hypot(gx, gy)
    dens = _box(((ramp > 0.005) & (detail < 0.005)).astype(np.float64), 10)
    return dens, float((dens > 0.2).mean())


def check(img, info=None, final=True):
    P = []
    w, h = img.size
    if final and max(w, h) < MIN_LONG_EDGE:
        P.append(f"分辨率不够：长边 {max(w, h)}px，要 ≥{MIN_LONG_EDGE}px")
    share = (info or {}).get("blur_before_grain")
    if share is None:
        _, share = blur_map(img)
    if share > MAX_BLUR_SHARE:
        P.append(f"大面积模糊：画面约 {round(share * 100, 1)}% 的区域有形状、没有细节（上限 {round(MAX_BLUR_SHARE * 100)}%）。"
                 f"多半是真实素材被放大太多、素材本身虚焦，或光效（zoom_blur、streak、swirl）盖得太大")
    for ph in (info or {}).get("photos") or []:
        if max(ph["source"]) < MIN_LONG_EDGE:
            P.append(f"素材 {ph['file']} 原图长边只有 {max(ph['source'])}px，要 ≥{MIN_LONG_EDGE}px：换一张更大的")
        if ph.get("blur", 0) > MAX_PHOTO_BLUR:
            P.append(f"素材 {ph['file']} 放进格子的那一块约 {round(ph['blur'] * 100)}% 是虚的（上限 {round(MAX_PHOTO_BLUR * 100)}%）：换一张实的，或把 focus 移到清楚的部位")
        if ph["scale"] > MAX_PHOTO_SCALE:
            P.append(f"素材 {ph['file']} 被放大了 {ph['scale']} 倍（上限 {MAX_PHOTO_SCALE}），会糊：换更大的图，或让它占小一点的格")
    return P


def report(img, info=None):
    share = (info or {}).get("blur_before_grain")
    if share is None:
        _, share = blur_map(img)
    return {"size": list(img.size), "blur_share": round(share, 3), "photos": (info or {}).get("photos") or [],
            "real_share": (info or {}).get("real_share", 0.0)}
