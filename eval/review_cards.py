#!/usr/bin/env python3
"""Build a side-by-side review page: each test text on the left, its image-core card on the right.

  python3 eval/review_cards.py [results_dir]     default: eval/results/phase1
Writes <results_dir>/review.html. Quoted source sentences are highlighted and numbered to match the seeds.
"""
import html, json, pathlib, re, sys

ROOT = pathlib.Path(__file__).resolve().parent
RES = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "results" / "phase1"
INPUTS = ROOT / "inputs"
DIST = {"literal": "字面", "metaphor": "隐喻", "far": "远"}
NUM = "①②③④⑤⑥⑦⑧"


def load_input(test_id):
    for f in INPUTS.glob("*/*.md"):
        t = f.read_text(encoding="utf-8")
        m = re.match(r"---\n(.*?)\n---\n\n?(.*)", t, re.S)
        if m and re.search(rf"^id:\s*{re.escape(test_id)}\s*$", m.group(1), re.M):
            meta = dict(l.split(":", 1) for l in m.group(1).splitlines() if ":" in l)
            return {k.strip(): v.strip() for k, v in meta.items()}, m.group(2).strip()
    return {}, ""


def source_html(text, seeds):
    esc = html.escape(text)
    for i, s in enumerate(seeds):
        q = html.escape(s.get("source", ""))
        if q and q in esc:
            esc = esc.replace(q, f'<mark><b>{NUM[i]}</b>{q}</mark>', 1)
    return "".join(f"<p>{p}</p>" for p in esc.split("\n") if p.strip())


def card_block(card):
    meta, text = load_input(card["input"])
    seeds = card["seeds"]
    if card["tier"] in ("word", "sentence"):
        left = f'<div class="word">{html.escape(text)}</div>'
        if card.get("layers"):
            left += '<h4>含义层</h4><ul>' + "".join(f"<li>{html.escape(l)}</li>" for l in card["layers"]) + "</ul>"
    else:
        left = source_html(text, seeds)
    rows = "".join(
        f'<tr><td class="n">{NUM[i]}</td><td><b>{html.escape(s["image"])}</b><br><span class="mean">{html.escape(s["meaning"])}</span>'
        + (f'<br><span class="src">依据：{html.escape(s["source"])}</span>' if card["tier"] in ("word", "sentence") else "")
        + f'</td><td class="d d-{s["distance"]}">{DIST.get(s["distance"], s["distance"])}</td></tr>'
        for i, s in enumerate(seeds))
    right = f"""
<dl><dt>核心</dt><dd>{html.escape(card['core'])}</dd>
<dt>张力</dt><dd>{html.escape(card['tension'])}</dd>
<dt>变化</dt><dd>{html.escape(card['movement'])}</dd></dl>
<h4>意象种子（编号对应左边原文里的高亮句）</h4><table>{rows}</table>
<h4>避开</h4><p class="avoid">{'、'.join(html.escape(a) for a in card['avoid'])}</p>"""
    return f"""<section><header><span class="id">{html.escape(card['input'])}</span>
<span class="genre">{html.escape(meta.get('genre', ''))}</span><span class="tier">{html.escape(card['tier'])}</span></header>
<div class="cols"><div class="left"><h3>原文</h3>{left}</div><div class="right"><h3>意象核心卡</h3>{right}</div></div></section>"""


cards = [json.loads(f.read_text(encoding="utf-8")) for f in sorted(RES.glob("*.json"))]
page = f"""<!DOCTYPE html><html lang="zh"><meta charset="utf-8"><title>意象核心卡 · 审阅</title>
<style>
body{{font:15px/1.65 -apple-system,"PingFang SC",system-ui,sans-serif;color:#1d1d1f;background:#f5f5f2;margin:0;padding:32px}}
h1{{font-size:22px;margin:0 0 4px}} .sub{{color:#666;margin:0 0 28px}}
section{{background:#fff;border-radius:10px;margin:0 0 28px;padding:20px 24px;box-shadow:0 1px 3px rgba(0,0,0,.06)}}
header{{display:flex;gap:10px;align-items:center;border-bottom:1px solid #eee;padding-bottom:10px;margin-bottom:14px}}
.id{{font-weight:700;font-size:17px}} .genre{{color:#444}} .tier{{margin-left:auto;font-size:12px;background:#eef;padding:2px 8px;border-radius:10px}}
.cols{{display:grid;grid-template-columns:1fr 1fr;gap:28px}}
h3{{font-size:13px;letter-spacing:.08em;color:#888;margin:0 0 10px;text-transform:uppercase}}
h4{{font-size:13px;color:#888;margin:16px 0 6px}}
.left p{{margin:0 0 10px}} .word{{font-size:64px;font-weight:600;line-height:1.2}}
mark{{background:#fff1b8;padding:1px 2px;border-radius:3px}} mark b{{color:#b26b00;margin-right:3px}}
dl{{margin:0}} dt{{font-size:12px;color:#888;margin-top:8px}} dd{{margin:0;font-weight:500}}
table{{border-collapse:collapse;width:100%}} td{{border-top:1px solid #eee;padding:8px 6px;vertical-align:top}}
td.n{{color:#b26b00;font-weight:700;width:20px}} .mean{{color:#555}} .src{{color:#999;font-size:13px}}
td.d{{width:40px;font-size:12px;white-space:nowrap}} .d-literal{{color:#888}} .d-metaphor{{color:#1a6}} .d-far{{color:#c50}}
.avoid{{color:#a33;margin:0}}
@media (max-width:900px){{.cols{{grid-template-columns:1fr}}}}
</style>
<h1>意象核心卡 · 审阅</h1><p class="sub">每块一份测试：左边是原文，右边是从它得出的卡。共 {len(cards)} 份。</p>
{''.join(card_block(c) for c in cards)}</html>"""
(RES / "review.html").write_text(page, encoding="utf-8")
print(RES / "review.html")
