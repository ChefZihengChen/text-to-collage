#!/usr/bin/env python3
"""End-to-end report: for each run, every step from input text to final crops, with the reasoning at each step.

  python3 eval/report_run.py zh-01 en-04      -> work/report.html (images referenced relatively)
"""
import html, json, pathlib, re, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
WORK = ROOT / "work"
NUM = "①②③④⑤⑥⑦⑧"
DIST = {"literal": "字面", "metaphor": "隐喻", "far": "远"}
CROPS = [("link_1.91x1", "博客 / LinkedIn 链接 1.91:1"), ("x_16x9", "X 16:9"), ("portrait_4x5", "LinkedIn 竖图 4:5"),
         ("xhs_3x4", "小红书 3:4"), ("wechat_2.35x1", "公众号封面 2.35:1"), ("wechat_share_383", "公众号分享正方形"),
         ("feed_300px", "信息流 300px")]
e = html.escape


def load_input(test_id):
    for f in (ROOT / "eval/inputs").glob("*/*.md"):
        m = re.match(r"---\n(.*?)\n---\n\n?(.*)", f.read_text(encoding="utf-8"), re.S)
        if m and re.search(rf"^id:\s*{re.escape(test_id)}\s*$", m.group(1), re.M):
            meta = {k.strip(): v.strip() for k, v in (l.split(":", 1) for l in m.group(1).splitlines() if ":" in l)}
            return meta, m.group(2).strip()
    return {}, ""


def step(n, title, body, note=""):
    return f'<div class="step"><div class="sn">{n}</div><div class="sb"><h3>{title}</h3>{f"<p class=note>{note}</p>" if note else ""}{body}</div></div>'


def run_block(run):
    plan = json.loads((WORK / run / "plan.json").read_text())
    card = json.loads((ROOT / plan["card"]).read_text())
    credits = json.loads((WORK / run / "credits.json").read_text())
    meta, text = load_input(run)
    # 1 input
    if card["tier"] in ("word", "sentence"):
        src = f'<div class="word">{e(text)}</div>'
    else:
        esc = e(text)
        for q in card.get("energy", {}).get("evidence", []):
            q = e(q)
            if q in esc:
                esc = esc.replace(q, f'<span class="ev">{q}</span>', 1)
        for i, s in enumerate(card["seeds"]):
            q = e(s["source"])
            if q in esc:
                esc = esc.replace(q, f"<mark><b>{NUM[i]}</b>{q}</mark>", 1)
        src = "".join(f"<p>{p}</p>" for p in esc.split("\n") if p.strip())
    s1 = step(1, "输入原文", f'<div class="src">{src}</div>')
    # 2 card
    seeds = "".join(f'<tr><td class="n">{NUM[i]}</td><td><b>{e(s["image"])}</b><br><span class="g">{e(s["meaning"])}</span>'
                    f'<br><span class="q">依据：{e(s["source"])}</span></td><td class="d">{DIST[s["distance"]]}</td></tr>'
                    for i, s in enumerate(card["seeds"]))
    layers = ("<p><b>含义层：</b>" + "、".join(e(l) for l in card["layers"]) + "</p>") if card.get("layers") else ""
    s2 = step(2, "意象核心卡：这段文字真正在说什么",
              f'{layers}<dl><dt>核心</dt><dd>{e(card["core"])}</dd><dt>张力</dt><dd>{e(card["tension"])}</dd>'
              f'<dt>变化</dt><dd>{e(card["movement"])}</dd></dl><table>{seeds}</table><p class="avoid">避开：{"、".join(map(e, card["avoid"]))}</p>',
              "短文字往外扩成含义层，长文字往里收；种子编号对应原文里的高亮句。")
    # energy
    en = card.get("energy", {})
    ev = "".join(f"<li>“{e(q)}”</li>" for q in en.get("evidence", []))
    s_en = step(3, "张力档位：静 / 张 / 野", f'<div class="lv lv-{e(en.get("level", ""))}">{e(en.get("level", "?"))}</div>'
                f'<h4>决定档位的原句（原文里画了下划线）</h4><ul>{ev}</ul><h4>为什么是这一档</h4><p>{e(en.get("why", ""))}</p>',
                "默认「静」；只有原文本身情绪强烈或主张鲜明才往上提，拿不准就低一档。档位决定特效强度，不决定构图语法。")
    # 3 concepts
    cs = "".join(f'<div class="concept{" chosen" if c["id"] == plan["chosen"] else ""}"><div class="cid">方案 {c["id"]} · {e(c.get("grammar", ""))}'
                 f'{" · 选中" if c["id"] == plan["chosen"] else ""}</div><p><b>手法：</b>{e(c["method"])}</p><p>{e(c["picture"])}</p>'
                 f'<p class="g">用到：{"、".join(map(e, c["uses"]))}</p></div>' for c in plan["concepts"])
    why = "".join(f"<li>{e(w)}</li>" for w in plan["why"])
    s3 = step(4, "三个概念（三种构图语法），选一个", f'<div class="concepts">{cs}</div><h4>为什么选 {plan["chosen"]}</h4><ul>{why}</ul>',
              "每个概念用一种不同的构图语法（G1 截取 / G2 分场 / G3 剪破 / G4 碰撞），从卡里的种子出发。")
    # 4 materials
    mats = ""; unused = []
    for m in plan["materials"]:
        slot = m["slot"]
        picked = sorted(k for k in credits if k == slot or k.startswith(slot + "_"))
        if not picked:
            unused.append(f'{e(slot)}（{e(m["role"])}）')
            continue
        def mfile(k):
            d = WORK / run / "materials"
            for suf in ("_cut.png", ".jpg", ".png", ".jpeg"):
                if (d / (k + suf)).exists():
                    return f"{run}/materials/{k}{suf}"
            return ""
        thumbs = "".join(f'<figure><img src="{mfile(k)}"><figcaption>{e((credits[k].get("title") or "素材库未给标题")[:70])}<br>'
                         f'<a href="{e(credits[k].get("page") or "")}">{e(credits[k].get("licence") or "")}</a></figcaption></figure>'
                         for k in picked)
        sheet = (f'<img class="sheet" src="{run}/candidates/{slot}_sheet.jpg">' if (WORK / run / "candidates" / (slot + "_sheet.jpg")).exists()
                 else '<p class="g">直接按已知条目下载，没有候选图</p>')
        mats += (f'<div class="mat"><h4>{e(slot)}：{e(m["role"])}</h4><p class="g">搜索词：{"；".join(map(e, m["queries"]))}　·　'
                 f'素材库：{"、".join(m.get("sources", []))}</p><div class="matrow"><div><p class="lbl">候选（编号即序号）</p>'
                 f'{sheet}</div><div><p class="lbl">选中</p><div class="picks">{thumbs}</div>'
                 f'<p>{e(plan["pick_reasons"].get(slot, ""))}</p></div></div></div>')
    if unused:
        mats += f'<p class="g">也搜过、最终没用上的（备选概念或换掉的素材）：{"；".join(unused)}</p>'
    s4 = step(5, "素材需求单 → 现场搜索 → 挑选 → 抠图", mats, "按每件素材的作用写搜索词，几个开放素材库同时搜；只收库里标明公有领域 / CC0 的条目。")
    # 5 composition
    notes = "".join(f"<li>{e(n)}</li>" for n in plan["scene_notes"])
    s5 = step(6, "合成：每个决定和它的理由", f'<div class="comp"><img class="master" src="{run}/out/master.png"><ul>{notes}</ul></div>',
              "风格还是临时的；「张」「野」档位的光影和动态特效在这一步加。")
    # 6 crops
    cr = "".join(f'<figure class="crop"><img src="{run}/out/crops/{n}.jpg"><figcaption>{e(label)}</figcaption></figure>' for n, label in CROPS)
    s6 = step(7, "一张主图，裁出各平台尺寸", f'<div class="crops">{cr}</div>')
    # 7 review
    rv = plan["review"]
    g = "".join(f"<tr><td>{k}</td><td>{e(v)}</td></tr>" for k, v in rv["G"].items())
    names = {"S1": "一眼读懂", "S2": "贴合原文", "S3": "素材质感", "S4": "构图", "S5": "风格", "S6": "小图可读"}
    s = "".join(f'<tr><td>{k} {names[k]}</td><td class="sc">{v[0]}</td><td>{e(v[1])}</td></tr>' for k, v in rv["S"].items())
    pr = "".join(f"<li>{e(p)}</li>" for p in rv["problems"])
    s7 = step(8, "按评分表自评", f'<div class="rev"><div><h4>硬性门槛</h4><table>{g}</table></div><div><h4>打分</h4><table>{s}</table></div></div>'
                                 f'<h4>这张图最明显的问题</h4><ul>{pr}</ul>', "这是我的自评，供你对照；最后以你的判断为准。")
    return (f'<section id="{run}"><header><span class="id">{e(run)}</span><span>{e(meta.get("genre", ""))}</span><span class="lv-s lv-{e(en.get("level", ""))}">{e(en.get("level", ""))}</span>'
            f'<span>{e(next((c.get("grammar", "") for c in plan["concepts"] if c["id"] == plan["chosen"]), ""))}</span>'
            f'<img class="hero" src="{run}/out/master.png"></header>{s1}{s2}{s_en}{s3}{s4}{s5}{s6}{s7}</section>')


OUT, INTRO, TITLE = "report_all.html", "", "从文字到封面：全测试集一次跑完"
args = sys.argv[1:]
for a in list(args):
    if a.startswith("--out="): OUT = a[6:]; args.remove(a)
    elif a.startswith("--intro="): INTRO = (ROOT / a[8:]).read_text(encoding="utf-8"); args.remove(a)
    elif a.startswith("--title="): TITLE = a[8:]; args.remove(a)
sys.argv = [sys.argv[0]] + args


def order(r):
    return (r.split("-")[0] != "zh", r)
runs = sys.argv[1:] or sorted((d.name for d in WORK.iterdir() if (d / "plan.json").exists() and re.fullmatch(r"(zh|en)-\d\d", d.name)
                               and (d / "out/master.png").exists() and "review" in json.loads((d / "plan.json").read_text())), key=order)


def overview_row(i, run):
    plan = json.loads((WORK / run / "plan.json").read_text())
    card = json.loads((ROOT / plan["card"]).read_text())
    meta, _ = load_input(run)
    ch = next(c for c in plan["concepts"] if c["id"] == plan["chosen"])
    lv = card.get("energy", {}).get("level", "")
    sc = [v[0] for v in plan["review"]["S"].values() if isinstance(v[0], (int, float))]
    return (f'<tr><td>{i}</td><td><a href="#{run}"><img src="{run}/out/master.png"></a></td><td><a href="#{run}"><b>{e(run)}</b></a><br>'
            f'<span class="g">{e(meta.get("genre", ""))}</span></td><td><span class="lv-s lv-{e(lv)}">{e(lv)}</span></td>'
            f'<td>{e(card.get("energy", {}).get("why", ""))}</td><td style="white-space:nowrap">{e(ch.get("grammar", ""))}</td><td>{e(ch["picture"])}</td>'
            f'<td class="sc">{sum(sc) / len(sc):.1f}</td></tr>')
page = f"""<!DOCTYPE html><html lang="zh"><meta charset="utf-8"><title>全流程报告</title><style>
body{{font:15px/1.65 -apple-system,"PingFang SC",system-ui,sans-serif;color:#1d1d1f;background:#f4f3ef;margin:0;padding:32px 40px;max-width:1280px}}
h1{{font-size:24px;margin:0}} .lead{{color:#555;margin:6px 0 20px}}
.flow{{display:flex;gap:6px;flex-wrap:wrap;margin:0 0 12px}} .flow span{{background:#fff;border-radius:14px;padding:4px 12px;font-size:13px}}
.prov{{background:#fff8e6;border-radius:8px;padding:10px 16px;font-size:14px;margin-bottom:30px}}
section{{background:#fff;border-radius:12px;padding:24px 28px;margin:0 0 36px;box-shadow:0 1px 3px rgba(0,0,0,.06)}}
header{{display:flex;gap:14px;align-items:center;border-bottom:1px solid #eee;padding-bottom:14px;margin-bottom:8px}}
.id{{font-size:20px;font-weight:700}} .hero{{margin-left:auto;width:120px;border-radius:4px}}
.step{{display:grid;grid-template-columns:40px 1fr;gap:12px;padding:18px 0;border-bottom:1px solid #f0f0f0}}
.sn{{width:30px;height:30px;border-radius:50%;background:#1d1d1f;color:#fff;display:flex;align-items:center;justify-content:center;font-weight:700}}
h3{{margin:2px 0 6px;font-size:17px}} h4{{margin:14px 0 6px;font-size:14px}} .note{{color:#888;font-size:13px;margin:0 0 10px}}
.src{{background:#fafaf7;border-radius:8px;padding:12px 16px;max-height:360px;overflow:auto}} .src p{{margin:0 0 8px}}
.word{{font-size:60px;font-weight:600}} mark{{background:#fff1b8}} mark b{{color:#b26b00;margin-right:3px}}
dl{{margin:0 0 8px}} dt{{font-size:12px;color:#888;margin-top:6px}} dd{{margin:0;font-weight:500}}
table{{border-collapse:collapse;width:100%}} td{{border-top:1px solid #eee;padding:6px;vertical-align:top}}
td.n{{color:#b26b00;font-weight:700;width:20px}} td.d{{width:40px;font-size:12px;color:#1a6}} .g{{color:#666}} .q{{color:#999;font-size:13px}}
.avoid{{color:#a33}} .concepts{{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}}
.concept{{border:1px solid #e5e5e5;border-radius:8px;padding:10px 14px}} .concept p{{margin:4px 0}} .chosen{{border:2px solid #2F4BFF;background:#f5f7ff}}
.cid{{font-weight:700}} .mat{{margin-bottom:18px}} .matrow{{display:grid;grid-template-columns:1.2fr 1fr;gap:18px}}
.sheet{{width:100%;border:1px solid #eee}} .lbl{{font-size:12px;color:#888;margin:0 0 4px}}
.picks{{display:flex;flex-wrap:wrap;gap:8px}} figure{{margin:0}} .picks figure{{width:120px}} .picks img{{width:120px;height:120px;object-fit:contain;background:repeating-conic-gradient(#eee 0 25%,#fff 0 50%) 0 0/14px 14px}}
figcaption{{font-size:11px;color:#777;line-height:1.35}} .comp{{display:grid;grid-template-columns:560px 1fr;gap:20px}} .master{{width:560px;border:1px solid #eee}}
.crops{{display:flex;flex-wrap:wrap;gap:12px;align-items:flex-end}} .crop img{{height:170px;border:1px solid #ddd}}
.ev{{text-decoration:underline 2px #c0392b;text-underline-offset:3px}}
.lv{{display:inline-block;font-size:34px;font-weight:700;padding:2px 18px;border-radius:8px}}
.lv-s{{font-weight:700;padding:1px 9px;border-radius:10px;font-size:13px;white-space:nowrap}}
.lv-静{{background:#e9eef2;color:#38506a}} .lv-张{{background:#fbecd5;color:#9a5a00}} .lv-野{{background:#2b1a12;color:#ffcf8a}}
h2{{font-size:19px;margin:10px 0}} .ov{{background:#fff;border-radius:10px;margin-bottom:36px;font-size:14px}} .ov th{{text-align:left;padding:8px 6px;font-size:12px;color:#888}}
.ov img{{width:88px;height:88px;object-fit:cover;border-radius:3px}} .ov td{{padding:8px 6px}}
.rev{{display:grid;grid-template-columns:1fr 1.3fr;gap:20px}} td.sc{{font-weight:700;width:30px;text-align:center}}
</style>
<h1>{TITLE}</h1>
<p class="lead">{len(runs)} 份测试。每份按顺序展示八步，先看总表，点缩略图跳到那一份。</p>
<div class="flow"><span>① 原文</span><span>② 意象核心卡</span><span>③ 张力档位</span><span>④ 三个概念 · 三种语法</span><span>⑤ 素材搜索与抠图</span><span>⑥ 合成</span><span>⑦ 多尺寸</span><span>⑧ 自评</span></div>
<div class="prov"><b>还是临时的：</b>风格没定；构图坐标按概念手动摆（自动排版之后做）；抠图是不依赖模型的简单方法；没有接图像生成模型，全部是公有领域 / CC0 素材。自评分是我们自己打的，以你的判断为准。</div>
{INTRO}<h2>总表</h2><table class="ov"><tr><th>#</th><th>成图</th><th>输入</th><th>档位</th><th>为什么是这一档</th><th>语法</th><th>画面</th><th>自评均分</th></tr>
{''.join(overview_row(i, r) for i, r in enumerate(runs, 1))}</table>
{''.join(run_block(r) for r in runs)}</html>"""
(WORK / OUT).write_text(page, encoding="utf-8")
print(WORK / OUT)
