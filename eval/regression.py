"""Regression check against the pictures the user approved (eval/accepted/).

Any change to the shared code (collage/) or to the style rules must leave these pictures as good as they were.
This script re-renders each approved picture twice into a temp folder, from its scene.py and from its plan.json
"render" through the render engine (python3 -m collage.render), compares both with the frozen approved master, and
writes a side-by-side page (approved left, re-rendered right) to eval/results/regression.html.

  python3 eval/regression.py                 re-render with the scene's own settings: should match exactly
  python3 eval/regression.py --override '{"line_scale": 2}'   try a style change on all of them, then LOOK

A numeric match only proves nothing broke. When a change is meant to alter the look, the numbers will differ
and the page is what counts: the user judges it against the approved version.
"""
import json, os, subprocess, sys, tempfile
from pathlib import Path
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
ACC = ROOT / "eval" / "accepted"
SCENES = {   # approved picture -> the scene that made it
    "zh-01": "work/zh-01/scene.py",
    "en-04": "work/en-04b/g2/scene.py",
    "en-01": "work/en-01/a/scene.py",
    "en-09": "work/en-09/scene.py",
    "en-10": "work/en-10/scene.py",
}
RUNS = {     # approved picture -> the run folder whose plan.json "render" makes it through the engine
    "zh-01": "work/zh-01", "en-04": "work/en-04b", "en-01": "work/en-01", "en-09": "work/en-09", "en-10": "work/en-10",
}


def main(argv):
    override = argv[argv.index("--override") + 1] if "--override" in argv else None
    out = ROOT / "eval" / "results" / "regression"
    out.mkdir(parents=True, exist_ok=True)
    rows, bad = [], 0
    # a style override is read by the scenes (line_scale, line_color...); the engine only merges preset keys
    jobs = [(sid, [sys.executable, str(ROOT / scene)], "") for sid, scene in SCENES.items()]
    if not override:
        jobs += [(sid, [sys.executable, "-m", "collage.render", RUNS[sid]], " 引擎") for sid in SCENES]
    for sid0, cmd, tag0 in jobs:
        sid = sid0 + tag0.replace(" 引擎", "·engine")
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ, COLLAGE_OUT=tmp)
            if override:
                env["COLLAGE_STYLE_OVERRIDE"] = override
            r = subprocess.run(cmd, env=env, capture_output=True, text=True, cwd=ROOT)
            new_p = Path(tmp) / "master.png"
            if not new_p.exists():
                rows.append((sid, None, f"渲染失败：{r.stderr.strip().splitlines()[-1] if r.stderr.strip() else '?'}")); bad += 1
                continue
            new = Image.open(new_p).convert("RGB")
            old = Image.open(ACC / f"{sid0}.png").convert("RGB")
            if new.size != old.size:
                diff = 1.0
            else:
                diff = float(np.abs(np.asarray(new, np.int16) - np.asarray(old, np.int16)).mean() / 255)
            for im, tag in ((old, "accepted"), (new, "now")):
                im.resize((700, round(700 * im.height / im.width)), Image.LANCZOS).save(out / f"{sid}_{tag}.jpg", quality=88)
            same = diff < 0.002            # under 0.5/255 on average: rounding only
            bad += 0 if (same or override) else 1
            rows.append((sid, diff, "一样" if same else f"不同（平均差 {diff:.3f}）"))
    cells = "".join(
        f'<tr><td class="lab">{sid}<br><small>{msg}</small></td>'
        + (f'<td><img src="regression/{sid}_accepted.jpg"></td><td><img src="regression/{sid}_now.jpg"></td>' if d is not None else "<td></td><td></td>")
        + "</tr>" for sid, d, msg in rows)
    title = "回归检查" + (f"（试改：{override}）" if override else "")
    page = f'''<!DOCTYPE html><html lang="zh"><meta charset="utf-8"><title>{title}</title>
<style>body{{font:15px/1.6 -apple-system,"PingFang SC",sans-serif;margin:32px;background:#faf8f3;color:#1e1d1b}}
table{{border-collapse:separate;border-spacing:10px}}td{{vertical-align:top}}td img{{width:520px;display:block}}
td.lab{{width:140px;font-weight:600}}td.lab small{{font-weight:normal;color:#666}}th{{text-align:left}}</style>
<h1>{title}</h1><p>左边是认可的版本，右边是现在的代码重新出的图。每张出两次：一次用它的 scene.py，一次用 plan.json 的 "render" 走出图引擎（标 ·engine）。</p>
<table><tr><th></th><th>认可的版本</th><th>现在</th></tr>{cells}</table></html>'''
    (ROOT / "eval" / "results" / "regression.html").write_text(page)
    for sid, d, msg in rows:
        print(sid, msg)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
