"""Layer 3 of docs/STYLE.md: does a batch of pictures repeat itself?

Reads work/<id>/plan.json for every run in the batch. Uses the plan's `style` field when it has one; for older
plans without it, infers grammar / structure / seams / effects from the chosen concept, scene_notes and scene.py.

Checks (only composition choices; colour, ground and grain are computed from materials and differ anyway):
  1. batch of 5 or more: no grammar used by more than half of the pictures; no structure used by more than half
     of the pictures that are divided at all, no seam by more than half of those that have seams
  2. the same full combination (grammar + structure + seams + effects) never twice in a row

usage: python3 eval/check_variety.py [id ...]          (default: every work/<zh|en>-NN with a plan.json)
       python3 eval/check_variety.py --recent 10        (the 10 most recently changed runs)
writes eval/results/variety.md and exits 1 if a check fails.
"""
import json, re, sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "work"

SEAMS = [("玻璃纹", r"S\.reeded|reeded|玻璃纹"), ("波点", r"S\.halftone|halftone|波点|网点"),
         ("扭曲", r"S\.warp|warp\(|扭曲|液化"), ("光斑", r"S\.flare|flare\(|光斑|漏光"),
         ("撕纸", r"torn|tear|撕"), ("干净裁切", r"S\.clean|干净裁切|硬边|clean cut")]
STRUCTS = [("黄金螺旋", r"golden_squares|spiral|黄金螺旋"), ("四象限", r"quadrants|四象限"),
           ("对角/放射", r"对角|放射|diagonal|radial")]
FX = ["swirl", "zoom_blur", "streak", "bloom", "rays", "glow", "chroma"]


def _chosen(plan):
    ch = plan.get("chosen")
    for i, c in enumerate(plan.get("concepts", [])):
        if ch in (c.get("id"), c.get("name"), chr(65 + i), i):
            return c
    return (plan.get("concepts") or [{}])[0]


def infer(run):
    plan = json.loads((run / "plan.json").read_text())
    st = plan.get("style") if isinstance(plan.get("style"), dict) else {}
    text = json.dumps(plan.get("scene_notes", ""), ensure_ascii=False)
    sc = run / "scene.py" if (run / "scene.py").exists() else next(iter(sorted(run.glob("*/scene.py"))), None)
    code = sc.read_text() if sc else ""
    both = text + "\n" + code
    grammar = (st.get("grammar") or _chosen(plan).get("grammar") or "?").split()[0]
    structure = next((n for n, rx in STRUCTS if re.search(rx, both)), None)
    if not structure:
        structure = "直线分场" if grammar == "G2" else "整幅"
    seams = tuple(sorted(st["seams"])) if st.get("seams") else (tuple(sorted({n for n, rx in SEAMS if re.search(rx, both)})) or ("无接缝",))
    if st.get("structure"):
        structure = st["structure"]
    fx = tuple(sorted(st["energy_fx"])) if st.get("energy_fx") else (tuple(sorted({f for f in FX if re.search(rf"fx\.{f}\(", code)})) or ("无",))
    return {"grammar": grammar, "structure": structure, "seams": seams, "fx": fx, "src": "style" if st.get("seams") else "推断"}


def check(ids):
    rows = [(i, infer(WORK / i)) for i in ids]
    n = len(rows)
    problems = []
    if n >= 5:
        for v, c in Counter(r["grammar"] for _, r in rows).items():
            if c > n / 2:
                problems.append(f"语法「{v}」用了 {c}/{n} 张，超过一半")
        # structure and seams: count only among pictures that have a division / a seam at all
        divided = [r for _, r in rows if r["structure"] != "整幅"]
        if len(divided) >= 3:
            for v, c in Counter(r["structure"] for r in divided).items():
                if c > len(divided) / 2:
                    problems.append(f"结构「{v}」在 {len(divided)} 张分区的图里用了 {c} 张，超过一半")
        seamed = [r for _, r in rows if r["seams"] != ("无接缝",)]
        if len(seamed) >= 3:
            for v, c in Counter(x for r in seamed for x in r["seams"]).items():
                if c > len(seamed) / 2:
                    problems.append(f"接口材质「{v}」在 {len(seamed)} 张有接缝的图里出现了 {c} 张，超过一半")
    for (a, ra), (b, rb) in zip(rows, rows[1:]):
        if all(ra[k] == rb[k] for k in ("grammar", "structure", "seams", "fx")):
            problems.append(f"{a} 和 {b} 的组合完全相同，连续出现")
    return rows, problems


def main(argv):
    if argv[:1] == ["--recent"]:
        k = int(argv[1]) if len(argv) > 1 else 10
        runs = sorted((p.parent for p in WORK.glob("*/plan.json")), key=lambda p: (p / "plan.json").stat().st_mtime)
        ids = [p.name for p in runs if re.fullmatch(r"(zh|en)-\d+", p.name)][-k:]
    elif argv:
        ids = argv
    else:
        ids = sorted(p.parent.name for p in WORK.glob("*/plan.json") if re.fullmatch(r"(zh|en)-\d+", p.parent.name))
    rows, problems = check(ids)
    lines = ["# 防重复检查（docs/STYLE.md 第 3 层）", "", f"共 {len(rows)} 张。", "",
             "| id | 语法 | 结构 | 接口材质 | 特效 | 来源 |", "|---|---|---|---|---|---|"]
    lines += [f"| {i} | {r['grammar']} | {r['structure']} | {'、'.join(r['seams'])} | {'、'.join(r['fx'])} | {r['src']} |" for i, r in rows]
    lines += ["", "## 结果", ""] + ([f"- {p}" for p in problems] or ["- 没有发现重复。"])
    out = ROOT / "eval" / "results" / "variety.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
