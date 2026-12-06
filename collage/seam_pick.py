"""Which seam material fits a seam: torn paper, clean cut, reeded glass, halftone, warp or light flare.

Every seam is scored on four things, and the score is their product, so one bad factor sinks a seam:

  1. meaning  — what the boundary stands for in the concept. The concept writes one sentence per seam (`means`)
                and, when the concept itself acts on the material, the `action` (tear, cut). The sentence must
                not name a seam material; it says what the boundary IS (a rupture, a change of viewpoint, a step…).
                A small bilingual lexicon maps the sentence to relations; each relation favours some seams.
  2. material — whether the two pictures at the seam can carry that seam (measured from the composite):
                torn paper needs a side dark enough for the white paper core to show and real, physical
                material (not glowing screens or night skies); a clean cut needs the two sides to differ, or the
                boundary disappears; reeded glass needs detail to refract; halftone needs a tonal step;
                warp needs sides close enough to melt into each other; a flare needs darkness to glow in.
  3. energy   — the card's level (静 / 张 / 野): a flare is energy, so it is damped at 静; warp is unstable.
  4. variety  — seams already used a lot in the batch are damped (docs/STYLE.md layer 3).

It returns every seam's score with the reason for each factor, so a reader can see why, and disagree.
"""
import re
import numpy as np
from PIL import Image

SEAMS = ["clean", "torn", "reeded", "halftone", "warp", "flare"]
ZH = {"clean": "干净裁切", "torn": "仿真撕纸", "reeded": "玻璃纹", "halftone": "波点", "warp": "扭曲", "flare": "光斑"}

# relation -> (words that signal it, how much each seam fits it)
RELATIONS = {
    "tear":      (r"撕|扯下|撕下|撕开|tear|torn|rip",                                  {"torn": 1.0, "clean": 0.2}),
    "cut":       (r"剪开|剪掉|切开|裁掉|一刀|cut|slice|slit",                            {"clean": 1.0, "torn": 0.3}),
    "rupture":   (r"顶破|打破|冲破|断裂|决裂|冲突|劈|强行|破开|break|burst|conflict|rupture", {"torn": 0.8, "warp": 0.4, "clean": 0.3}),
    "viewing":   (r"看|观看|审视|视角|隔着|对望|眼里|watch|look|view|gaze|perspective|through", {"reeded": 0.9, "clean": 0.3}),
    "transform": (r"变成|化成|转成|转为|转型|换一种状态|turn into|become|transform",       {"warp": 0.8, "reeded": 0.4, "halftone": 0.3, "clean": 0.2}),
    "media":     (r"复制|印刷|传播|媒体|数据|录音|刻|记录|record|copy|print|media|data|broadcast", {"halftone": 0.9, "clean": 0.3}),
    "energy":    (r"能量|闪电|光|燃|爆|梦|记忆|回忆|energy|light|spark|dream|memory",        {"flare": 0.8, "warp": 0.3, "clean": 0.2}),
    "division":  (r"分界|界线|阶层|等级|制度|规则|精确|边界|一条线|class line|division|boundary|rule|precise", {"clean": 0.9, "torn": 0.2}),
    "focus":     (r"聚焦|收拢|核心|层层|focus|converge|core",                               {"clean": 0.8, "reeded": 0.3, "torn": 0.3}),
    "sequence":  (r"一步|步骤|然后|下一|轮值|并列|依次|从.+到|step|then|next|sequence|side by side|from .+ to", {"clean": 0.6, "torn": 0.6, "reeded": 0.2}),
}
BASE = {"clean": 0.3, "torn": 0.1, "reeded": 0.1, "halftone": 0.1, "warp": 0.1, "flare": 0.1}

LUMINOUS = r"nasa|iss|space|galaxy|nebula|supercomputer|data cent|server|neon|night view|night photo|city of lights|lightning|thunderstorm|led|screen"


def meaning_fit(means, action=None):
    text = f"{action or ''} {means}".lower()
    hits = [k for k, (rx, _) in RELATIONS.items() if re.search(rx, text)]
    fit = dict(BASE)
    for k in hits:
        for s, v in RELATIONS[k][1].items():
            fit[s] = max(fit[s], v)
    return fit, hits


def _lum(a):
    return (a * [0.299, 0.587, 0.114]).sum(-1)


def _band(img, pts, side, width=70):
    """pixels in a band on one side of the seam polyline (side = +1 / -1 along the left-hand normal)."""
    a = np.asarray(img.convert("RGB")).astype(np.float32) / 255
    H, W = a.shape[:2]
    out = []
    for (x0, y0), (x1, y1) in zip(pts[:-1], pts[1:]):
        L = max(1.0, float(np.hypot(x1 - x0, y1 - y0)))
        nx, ny = -(y1 - y0) / L, (x1 - x0) / L
        for t in np.linspace(0, 1, int(L / 12) + 1):
            for d in range(12, width, 10):
                x = int(x0 + (x1 - x0) * t + nx * d * side); y = int(y0 + (y1 - y0) * t + ny * d * side)
                if 0 <= x < W and 0 <= y < H:
                    out.append(a[y, x])
    return np.array(out) if out else np.zeros((1, 3), np.float32)


def _detail(img, pts, side):
    """local detail on one side: mean absolute luminance difference between neighbouring band samples."""
    b = _band(img, pts, side, 120)
    l = _lum(b)
    return float(np.abs(np.diff(l)).mean()) if len(l) > 2 else 0.0


def material_fit(img, pts, luminous=(False, False), analog=(False, False)):
    A, B = _band(img, pts, +1), _band(img, pts, -1)
    la, lb = float(_lum(A).mean()), float(_lum(B).mean())
    dcol = float(np.abs(A.mean(0) - B.mean(0)).mean() + abs(la - lb)) / 2       # 0..1 rough difference of the sides
    det = min(_detail(img, pts, +1), _detail(img, pts, -1))
    darker = min(la, lb)
    f, why = {}, {}
    # torn: the white core must show against at least one side, and the material must be physical
    t = 1.0 if darker < 0.7 else 0.4
    phys = 0.5 if any(luminous) else 1.0
    f["torn"] = t * phys
    why["torn"] = f"较暗一侧亮度 {darker:.2f}（{'白色纸芯看得见' if t == 1 else '两侧都太亮，纸芯看不见'}）；" + \
                  ("素材是发光的屏幕、夜空或灯光，撕纸像假的" if any(luminous) else "素材是实物或老照片、画作，撕纸可信")
    old = all(analog)
    f["clean"] = (1.0 if dcol >= 0.08 else 0.5) * (0.85 if old else 1.0)
    why["clean"] = f"两侧差异 {dcol:.2f}（{'够分明，一刀切开看得出来' if dcol >= 0.08 else '两侧太像，硬切会看不出边界'}）" + \
                   ("；两侧都是老画作或老照片，干净裁切的当代感稍弱" if old else "")
    f["reeded"] = 1.0 if det >= 0.02 else 0.5
    why["reeded"] = f"两侧细节 {det:.3f}（{'有足够细节可以折射' if det >= 0.02 else '太平，玻璃纹看不出来'}）"
    f["halftone"] = 1.0 if abs(la - lb) >= 0.12 else 0.5
    why["halftone"] = f"两侧明暗差 {abs(la - lb):.2f}（{'网点能读出来' if abs(la - lb) >= 0.12 else '明暗太接近，网点读不出'}）"
    f["warp"] = 1.0 if dcol < 0.3 else 0.5
    why["warp"] = f"两侧差异 {dcol:.2f}（{'相近，可以融到一起' if dcol < 0.3 else '差太多，液化会变成一团泥'}）"
    f["flare"] = 1.0 if darker < 0.45 else 0.3
    why["flare"] = f"较暗一侧亮度 {darker:.2f}（{'有暗处，光斑才亮得起来' if darker < 0.45 else '太亮，光斑出不来'}）"
    return f, why, {"lum": (la, lb), "diff": dcol, "detail": det}


ENERGY = {"静": {"flare": 0.2, "warp": 0.6}, "张": {"flare": 0.8}, "野": {}}


def pick(img, pts, means, energy="静", action=None, luminous=(False, False), analog=(False, False), used=None, batch=0):
    """score every seam for one seam line. used = Counter of seams already chosen in the batch, batch = its size."""
    mf, hits = meaning_fit(means, action)
    tf, twhy, stats = material_fit(img, pts, luminous, analog)
    rows = []
    for s in SEAMS:
        e = ENERGY.get(energy, {}).get(s, 1.0)
        share = (used or {}).get(s, 0) / batch if batch else 0
        v = 1 - 0.5 * max(0.0, share - 0.34) / 0.66 if batch >= 3 else 1.0
        score = mf[s] * tf[s] * e * v
        rows.append({"seam": s, "zh": ZH[s], "score": round(score, 3), "meaning": mf[s], "material": tf[s],
                     "energy": e, "variety": round(v, 2), "material_why": twhy[s]})
    rows.sort(key=lambda r: -r["score"])
    rel = "、".join({"tear": "撕", "cut": "剪", "rupture": "破裂/冲突", "viewing": "观看/视角", "transform": "转变",
                    "media": "复制/媒介", "energy": "能量/光", "division": "分界/制度", "focus": "聚焦/收拢", "sequence": "步骤/并列"}[h] for h in hits) or "（没有识别出关系，只用基础分）"
    return {"best": rows[0]["seam"], "best_zh": rows[0]["zh"], "relations": rel, "rows": rows, "stats": stats}


def is_luminous(title):
    return bool(re.search(LUMINOUS, (title or "").lower()))


def assign_batch(pictures, fixed=None, cap=0.5):
    """choose one seam per picture for a whole batch at once, instead of greedily one by one.

    pictures: {id: {"scores": {seam: score}, "literal": seam or None}}; literal = the concept itself tears or cuts
              (G3 "撕开"/"剪开"), so that picture keeps that seam whatever the batch looks like.
    fixed:    {id: seam} already decided earlier in the batch (they count toward the shares).
    cap:      no seam may be used by more than this share of the pictures (docs/STYLE.md layer 3).
    Returns the assignment with the highest total score that respects the cap; if no assignment can respect it
    (e.g. too many literal tears), the cap is relaxed only as far as the literal pictures force it."""
    import itertools
    fixed = dict(fixed or {})
    for pid, p in pictures.items():
        if p.get("literal"):
            fixed[pid] = p["literal"]
    free = [pid for pid in pictures if pid not in fixed]
    n = len(pictures) + len([k for k in fixed if k not in pictures])
    limit = int(n * cap)
    forced = {}
    for s in fixed.values():
        forced[s] = forced.get(s, 0) + 1
    best, best_total = None, -1
    options = {pid: sorted(pictures[pid]["scores"], key=lambda s: -pictures[pid]["scores"][s])[:4] for pid in free}
    for combo in itertools.product(*[options[pid] for pid in free]):
        count = dict(forced)
        for s in combo:
            count[s] = count.get(s, 0) + 1
        if any(c > max(limit, forced.get(s, 0)) for s, c in count.items()):
            continue
        total = sum(pictures[pid]["scores"][s] for pid, s in zip(free, combo))
        if total > best_total:
            best, best_total = combo, total
    out = dict(fixed)
    if best is not None:
        out.update(dict(zip(free, best)))
    return out, limit
