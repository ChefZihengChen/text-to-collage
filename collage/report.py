"""The delivery of a collage run: out/CREDITS.md (where every material comes from) and out/report.html
(the text and how it was read on the left, the picture, its platform sizes, the self-review and the inspector's
warnings on the right)."""
import datetime as dt, html, json

LABELS = {"link_1.91x1": "链接卡片 1.91:1", "x_16x9": "X 16:9", "square_1x1": "正方形 1:1", "portrait_4x5": "竖图 4:5",
          "xhs_3x4": "小红书 3:4", "wechat_2.35x1": "公众号封面 2.35:1", "wechat_share_383": "公众号分享卡",
          "feed_300px": "信息流小图 300px"}
ORDER = list(LABELS)
GATE_NAMES = {"H1": "许可和来源", "H2": "没有可读的文字、logo、水印", "H3": "8 个尺寸主体不被切", "H4": "同一配方同一张图",
              "H5": "不用画的形状代替物件", "H6": "主体 ≥40% 或出血", "H7": "最多 5 块素材", "H8": "点睛色一处",
              "H9": "至少 2 块素材"}
SCORE_NAMES = {"S1": "讲得通", "S2": "贴合", "S3": "能 relate", "S4": "画面深度", "S5": "构图", "S6": "质感和亮度", "S7": "小图可读"}
SENTENCE_NAMES = {"link": "怎么连上", "blind": "不看来历只看画面", "mood": "情绪", "point": "论点和画面", "sum": "X + Y",
                  "glance": "第一眼 / 第二眼", "lines": "线和点"}


def _t(s):
    return dt.datetime.fromisoformat(s)


def timing(log):
    """minutes per ticket (from its first ticket print to its last pass) and in total."""
    first, last = {}, {}
    for e in log:
        ev = e["event"]
        if ev.startswith("ticket "):
            first.setdefault(int(ev.split()[1]), e["t"])
        if ev.startswith("step ") and ev.endswith("passed"):
            last[int(ev.split()[1])] = e["t"]
    per = {n: round((_t(last[n]) - _t(first[n])).total_seconds() / 60, 1) for n in first if n in last}
    total = round((_t(log[-1]["t"]) - _t(log[0]["t"])).total_seconds() / 60, 1)
    return per, total


def credits_md(ctx):
    cf = ctx.run / "credits.json"
    c = json.loads(cf.read_text()) if cf.exists() else {}
    from .sources import licence_kind
    lines = ["# 素材出处", "", "这张图用到的素材都是公有领域、CC0 或 CC BY。CC BY 的素材按许可署名如下。", ""]
    for name, v in c.items():
        lines += [f"## {name}", "", f"- 标题：{v.get('title', '')}", f"- 作者 / 来源：{v.get('author') or v.get('credit', '')}",
                  f"- 素材库：{v.get('source', '')}（编号 {v.get('id', '')}）", f"- 授权：{v.get('licence', '')}",
                  f"- 原页面：{v.get('page', '')}"]
        if licence_kind(v.get("licence")) == "by":
            lic = v.get("licence", "").split(" (")[0]
            url = f"（{v['licence_url']}）" if v.get("licence_url") else ""
            lines.append(f"- 署名：“{v.get('title', '')}” by {v.get('author') or v.get('credit', '')}, {lic}{url}，"
                         f"来源 {v.get('page', '')}" + ("；有裁切" if v.get("crop") else ""))
        if v.get("crop"):
            lines.append(f"- 裁切：{v['crop']}（左、上、右、下占原图的比例）")
        lines.append("")
    (ctx.run / "out" / "CREDITS.md").write_text("\n".join(lines))
    return c


def write(ctx):
    out = ctx.run / "out"
    out.mkdir(exist_ok=True)
    cred = credits_md(ctx)
    p, c, st = ctx.plan, ctx.card, ctx.state
    e = c.get("energy") or {}
    esc = lambda s: html.escape(str(s))
    k = p.get("concept") or {}
    concepts = f'<li><b>{esc(k.get("id"))} · {esc(k.get("grammar"))}</b>：{esc(k.get("picture", ""))}</li>'
    why = k.get("sum", "")
    seeds = "".join(f'<li>{esc(s.get("image"))}<span class="m">：{esc(s.get("meaning"))}</span></li>' for s in c.get("seeds") or [])
    crops = sorted((out / "crops").glob("*.jpg"), key=lambda q: ORDER.index(q.stem) if q.stem in ORDER else 99)
    crop_html = "".join(f'<figure><img src="crops/{q.name}"><figcaption>{LABELS.get(q.stem, q.stem)}</figcaption></figure>' for q in crops)
    from .checks import PROGRAM_GATES
    rv = p.get("review") or {}
    g = rv.get("gates") or {}
    rules = "".join(f'<li>{"✓" if k in PROGRAM_GATES or (g.get(k) or {}).get("ok") else "✗"} {k} {GATE_NAMES[k]}：'
                    f'{esc(PROGRAM_GATES.get(k) or (g.get(k) or {}).get("note") or "")}</li>' for k in GATE_NAMES)
    scores = " · ".join(f'{SCORE_NAMES[k]} {esc((rv.get("scores") or {}).get(k, "-"))}' for k in SCORE_NAMES)
    sents = "".join(f'<li><b>{SENTENCE_NAMES[k]}</b>：{esc(v) or "<i>写不出来</i>"}</li>' for k, v in (rv.get("sentences") or {}).items()
                    if k in SENTENCE_NAMES)
    probs = "".join(f"<li>{esc(x)}</li>" for x in rv.get("problems") or [])
    warns = "".join(f"<li>{esc(w)}</li>" for w in st.get("warnings") or []) or "<li>没有</li>"
    cr = "".join(f'<tr><td>{esc(n)}</td><td>{esc(v.get("title", ""))[:90]}</td><td>{esc(v.get("credit", ""))[:50]}</td>'
                 f'<td>{esc(v.get("licence", ""))}</td><td><a href="{esc(v.get("page", ""))}">原页面</a></td></tr>' for n, v in cred.items())
    per, total = timing(st["log"])
    names = {1: "读懂文字", 2: "想三个画面", 3: "挑素材", 4: "框重点", 5: "写合成", 6: "自查", 7: "等三个构思", 8: "终审"}
    tm = " · ".join(f"{names[n]} {m} 分" for n, m in sorted(per.items()))
    page = f'''<!DOCTYPE html><html lang="zh"><meta charset="utf-8"><title>{esc(st["id"])} · 封面</title>
<style>body{{font:15px/1.7 -apple-system,"PingFang SC",sans-serif;margin:0;background:#faf8f3;color:#1e1d1b}}
main{{max-width:1500px;margin:0 auto;padding:28px}}h1{{font-size:22px;margin:0 0 4px}}h2{{font-size:16px;margin:22px 0 6px}}
.top{{color:#666;font-size:14px}}.row{{display:grid;grid-template-columns:5fr 7fr;gap:32px;margin-top:18px}}
.text{{white-space:pre-wrap;background:#fff;padding:14px;max-height:420px;overflow:auto;font-size:14px;border:1px solid #e2dccf}}
.core{{font-size:17px;font-weight:600}}ul{{padding-left:20px;margin:6px 0}}.m{{color:#666}}li.ch{{background:#fff3c4}}
img{{width:100%;display:block}}.crops{{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;align-items:end}}
figure{{margin:0}}figcaption{{font-size:12px;color:#666}}table{{border-collapse:collapse;font-size:13px;width:100%}}
td{{border-bottom:1px solid #e2dccf;padding:4px 6px;vertical-align:top}}.box{{background:#fff;padding:10px 14px;border-left:3px solid #e0a800}}</style>
<main><h1>{esc(st["id"])}</h1><div class="top">长度档 {esc(ctx.tier)} · 档位 {esc(e.get("level", ""))} · 用时 {total} 分钟（{tm}）· 自查退回 {st["rounds"]} 次</div>
<div class="row"><div>
<h2>输入：原文</h2><div class="text">{esc(ctx.text)}</div>
<h2>怎么读的</h2><p class="core">{esc(c.get("core", ""))}</p><p>张力：{esc(c.get("tension", ""))}<br>变化：{esc(c.get("movement", ""))}</p>
<ul>{seeds}</ul><p class="m">档位「{esc(e.get("level", ""))}」：{esc(e.get("why", ""))}</p>
<h2>这个构思</h2><ul>{concepts}</ul><p class="m">{esc(why)}</p>
</div><div>
<h2>输出：主图</h2><img src="preview.jpg">
<h2>各平台尺寸</h2><div class="crops">{crop_html}</div>
<h2>自查：硬门槛</h2><ul>{rules}</ul><h2>自查：打分</h2><p>{scores}</p>
<h2>自查句子</h2><ul>{sents}</ul><h2>问题</h2><ul>{probs}</ul>
<h2>验收员的警告</h2><div class="box"><ul>{warns}</ul></div>
<h2>素材出处</h2><table>{cr}</table>
</div></div></main></html>'''
    (out / "report.html").write_text(page)
    return out / "report.html"


def write_main(ctx, branches, final):
    """the run's report: the delivered picture and the final review on top, then each concept side by side
    (its picture, the final reviewer's and its own self-review, its self-check sentences), time and warnings."""
    from .checks import passline, EYE_GATES
    out = ctx.run / "out"
    esc = lambda s: html.escape(str(s))
    st, c = ctx.state, ctx.card
    pics = final.get("pictures") or {}
    per, total = timing(st["log"] + [{"t": dt.datetime.now().isoformat(timespec="seconds"), "event": "end"}])
    cols = []
    for b in branches:
        cid, bs = b.state["concept"], b.state
        rv = b.plan.get("review") or {}
        k = b.plan.get("concept") or {}
        fj = pics.get(cid) or {}
        mine = passline(rv.get("gates") or {}, rv.get("scores") or {}, rv.get("sentences") or {}) if rv else ["没有自查"]
        theirs = passline({g: {"ok": fj.get(g)} for g in EYE_GATES}, fj) if fj else None
        bt = timing(bs["log"])[1]
        if bs.get("stopped"):
            body = f'<p class="no">停下了：{esc("；".join(bs["stopped"]["gates"]))}</p>'
        else:
            body = (f'<a href="../c/{cid}/out/report.html"><img src="../c/{cid}/out/preview.jpg"></a>'
                    f'<p><b>终审</b>：{"过合格线" if theirs == [] else "没过：" + "、".join(theirs or ["没评"])}；'
                    + " · ".join(f'{SCORE_NAMES[s]} {esc(fj.get(s, "-"))}' for s in SCORE_NAMES) + f'<br>{esc(fj.get("note", ""))}</p>'
                    f'<p><b>自查</b>：{"过合格线" if not mine else "没过：" + "、".join(mine)}（退回 {bs["rounds"]} 次）；'
                    + " · ".join(f'{SCORE_NAMES[s]} {esc((rv.get("scores") or {}).get(s, "-"))}' for s in SCORE_NAMES) + '</p>'
                    + "<ul>" + "".join(f'<li><b>{SENTENCE_NAMES[s]}</b>：{esc(v) or "<i>写不出来</i>"}</li>'
                                       for s, v in (rv.get("sentences") or {}).items() if s in SENTENCE_NAMES) + "</ul>")
        warn = "".join(f"<li>{esc(w)}</li>" for w in bs.get("warnings") or [])
        cols.append(f'<div class="col{" ch" if cid == final.get("pick") else ""}"><h2>构思 {cid} · {esc(k.get("grammar", ""))}'
                    f'{"（交付这张）" if cid == final.get("pick") else ""}</h2><p class="m">{esc(k.get("picture", ""))}</p>'
                    f'{body}<p class="m">用时 {bt} 分钟</p>{"<ul class=w>" + warn + "</ul>" if warn else ""}</div>')
    fails = (pics.get(final.get("pick")) or {}).get("fails") or []
    note = []
    if ctx.tier in ("long", "book"):
        note.append("这段文字是长文 / 整本书（长度第 5、6 档），照做，但不在保证质量的范围内。")
    if fails:
        note.append(f"交付的这张没过合格线：{'、'.join(fails)}（终审的判断，见下面）。")
    if total > 10:
        note.append(f"这次用了 {total} 分钟，超过一般 10 分钟以内的目标。")
    warns = "".join(f"<li>{esc(w)}</li>" for w in st.get("warnings") or []) or "<li>没有</li>"
    page = f"""<!DOCTYPE html><html lang="zh"><meta charset="utf-8"><title>{esc(st["id"])} · 封面</title>
<style>body{{font:15px/1.7 -apple-system,"PingFang SC",sans-serif;margin:0;background:#faf8f3;color:#1e1d1b}}
main{{max-width:1600px;margin:0 auto;padding:28px}}h1{{font-size:22px;margin:0 0 4px}}h2{{font-size:16px;margin:18px 0 6px}}
.top{{color:#666;font-size:14px}}.hero{{display:grid;grid-template-columns:5fr 7fr;gap:32px;margin-top:18px}}
.text{{white-space:pre-wrap;background:#fff;padding:14px;max-height:360px;overflow:auto;font-size:14px;border:1px solid #e2dccf}}
img{{width:100%;display:block}}.cols{{display:grid;grid-template-columns:repeat(3,1fr);gap:24px;margin-top:12px}}
.col{{background:#fff;padding:12px 14px;border:1px solid #e2dccf}}.col.ch{{border:2px solid #e0a800}}.m{{color:#666}}
.no{{color:#a33}}.box{{background:#fff;padding:10px 14px;border-left:3px solid #e0a800}}ul{{padding-left:20px}}ul.w li{{color:#8a6d00}}</style>
<main><h1>{esc(st["id"])}</h1><div class="top">长度档 {esc(ctx.tier)} · 档位 {esc((c.get("energy") or {}).get("level", ""))} ·
从开始到交付 {total} 分钟（三个构思同时做）</div>
{"<div class=box><ul>" + "".join(f"<li>{esc(n)}</li>" for n in note) + "</ul></div>" if note else ""}
<div class="hero"><div><h2>输入：原文</h2><div class="text">{esc(ctx.text)}</div>
<h2>怎么读的</h2><p><b>{esc(c.get("core", ""))}</b></p><p class="m">容易落入的套路图：{esc("、".join(c.get("avoid") or []))}</p>
<h2>终审为什么挑这张</h2><p>{esc(final.get("why", ""))}</p></div>
<div><h2>输出：交付的图（构思 {esc(final.get("pick"))}）</h2><img src="preview.jpg">
<p class="m">各平台尺寸在 crops/，素材出处在 CREDITS.md。</p></div></div>
<h2>三个构思</h2><div class="cols">{"".join(cols)}</div>
<h2>警告</h2><div class="box"><ul>{warns}</ul></div></main></html>"""
    (out / "report.html").write_text(page)
    return out / "report.html"
