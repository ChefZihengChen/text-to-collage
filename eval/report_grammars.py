#!/usr/bin/env python3
"""Grammar comparison page: one input, one version per composition grammar, next to an accepted and a rejected run.

  python3 eval/report_grammars.py en-04b     -> work/<run>/report.html
"""
import html, json, pathlib, re, sys
ROOT = pathlib.Path(__file__).resolve().parent.parent
e = html.escape
run = sys.argv[1]
RUN = ROOT / "work" / run
data = json.loads((RUN / "versions.json").read_text(encoding="utf-8"))
credits = json.loads((RUN / "credits.json").read_text(encoding="utf-8"))
for f in (ROOT / "work").glob("*/credits.json"):
    for k, v in json.loads(f.read_text(encoding="utf-8")).items():
        credits.setdefault(k, v)
gram = (ROOT / "docs/GRAMMARS.md").read_text(encoding="utf-8")
def prompt(key):
    m = re.search(rf"### {key} .*?\n\n> (.*?)\n", gram, re.S)
    return m.group(1) if m else ""
def card(test_id):
    p = ROOT / "eval/results/phase1" / f"{test_id}.json"
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    plan = RUN / "plan.json"
    return json.loads(plan.read_text(encoding="utf-8")).get("card", {}) if plan.exists() else {}
def text(test_id):
    for f in (ROOT / "eval/inputs").glob("*/*.md"):
        m = re.match(r"---\n(.*?)\n---\n\n?(.*)", f.read_text(encoding="utf-8"), re.S)
        if m and re.search(rf"^id:\s*{test_id}\s*$", m.group(1), re.M):
            return m.group(2).strip()
    return ""
CROPS = [("link_1.91x1", "链接 1.91:1"), ("x_16x9", "X 16:9"), ("portrait_4x5", "4:5"), ("xhs_3x4", "小红书 3:4"),
         ("wechat_2.35x1", "公众号 2.35:1"), ("feed_300px", "信息流 300px")]
c = card(data["input"])
refs = "".join(f'<div><h4>{e(r["label"])}</h4><img src="{e(r["src"])}"></div>' for r in data.get("refs", []))
rows = []
for n, v in enumerate(data["versions"], 1):
    mats = "".join(f'<li><a href="{e(credits[k]["page"])}">{e(credits[k]["title"])}</a> · {e(credits[k]["licence"])}</li>'
                   for k in dict.fromkeys(v["materials"]) if k in credits)
    chk = "".join(f"<tr><td>{r}</td><td class=m>{s}</td><td>{e(t)}</td></tr>" for r, (s, t) in v["check"].items())
    crops = "".join(f'<figure><img src="{v["id"]}/out/crops/{k}.jpg"><figcaption>{l}</figcaption></figure>' for k, l in CROPS)
    rows.append(f'''<section id="v{n}"><h2>{n}. {e(v["grammar"])}</h2><div class=pair>
<div class=left>
<h4>语法提示词（固定）</h4><blockquote>{e(prompt(v["prompt_key"]))}</blockquote>
{"<h4>特效（按顺序）</h4><p>" + e(v["fx"]) + "</p>" if v.get("fx") else ""}<h4>这次填进去的</h4><p>{e(v["fill"])}</p>
<h4>用到卡里的种子</h4><p>{e(v["seeds"])}</p>
<h4>为什么这样贴合原文</h4><p>{e(v["why"])}</p>
<h4>素材（全部 CC0 / 公有领域）</h4><ul>{mats}</ul>
<h4>硬性规则自检</h4><table>{chk}</table>
<h4>我看到的问题</h4><p class=risk>{e(v["risk"])}</p>
</div>
<div class=right><img class=master src="{v["id"]}/out/master.png"><div class=crops>{crops}</div></div>
</div></section>''')
nav = " · ".join(f'<a href="#v{n}">{n}. {e(v["grammar"])}</a>' for n, v in enumerate(data["versions"], 1))
page = f'''<!DOCTYPE html><html lang=zh><meta charset=utf-8><title>{run} 构图语法对比</title>
<style>
body{{font:15px/1.6 -apple-system,"PingFang SC",sans-serif;margin:0;background:#f4f2ee;color:#1e1d1b}}
main{{max-width:1500px;margin:0 auto;padding:32px 40px 80px}}
h1{{font-size:26px;margin:0 0 6px}} h2{{font-size:21px;margin:0 0 14px}} h4{{margin:16px 0 4px;font-size:14px;color:#6b665d}}
nav{{margin:10px 0 28px}} nav a{{color:#2f4bff}}
section{{background:#fff;border-radius:6px;padding:26px 28px;margin:0 0 26px}}
.pair{{display:grid;grid-template-columns:minmax(360px,1fr) 1.35fr;gap:34px;align-items:start}}
blockquote{{margin:0;padding:8px 14px;background:#f4f2ee;border-left:3px solid #c9c3b6;font-size:14px}}
p,ul{{margin:0}} ul{{padding-left:18px;font-size:14px}} a{{color:#2f4bff}}
table{{border-collapse:collapse;font-size:14px}} td{{padding:3px 10px 3px 0;vertical-align:top}} td.m{{font-weight:600}}
.risk{{color:#8a3b12}}
img.master{{width:100%;display:block}}
.crops{{display:flex;flex-wrap:wrap;gap:10px;margin-top:12px;align-items:flex-end}}
.crops figure{{margin:0}} .crops img{{height:110px;display:block}} figcaption{{font-size:12px;color:#6b665d}}
.input{{white-space:pre-wrap;font-size:14px;max-height:330px;overflow:auto;background:#f4f2ee;padding:12px 14px}}
.refs{{display:grid;grid-template-columns:1fr 1fr;gap:24px}} .refs img{{width:100%;display:block}}
</style><main>
<h1>{e(data.get("title", run))}</h1>\n<p>{e(data.get("intro", ""))}</p>
<nav>{nav} · <a href="#ref">对照</a></nav>
<section><h2>输入</h2><div class=pair><div class=left><div class=input>{e(text(data["input"]))}</div></div>
<div class=right><h4>意象核心卡</h4><p><b>core</b> {e(c.get("core",""))}<br><b>tension</b> {e(c.get("tension",""))}<br><b>movement</b> {e(c.get("movement",""))}{"<br><b>energy</b> " + e(c["energy"]) if c.get("energy") else ""}</p></div></div></section>
{"".join(rows)}
<section id=ref><h2>对照</h2><div class=refs>
{refs}
</div></section></main></html>'''
(RUN / "report.html").write_text(page, encoding="utf-8")
print(RUN / "report.html")
