"""The fast flow: one abstract collage from a text, in two tickets (docs/ABSTRACT.md).

  python3 -m collage.make start <text file> [--id name]      (or: start --text "..." --id name)
  python3 -m collage.make next <name>                         check what the Agent wrote, do the next step
  python3 -m collage.make status <name>
  python3 -m collage.make render <design.json> [--out dir]    draw a design directly, no Agent (all sizes)
  python3 -m collage.make demo                                draw the bundled examples: checks the install
  python3 -m collage.make gate                                the "done" hook

The Agent decides (what the picture is about, three designs, which one); the program draws, searches real
materials, checks what can be measured (sizes, sharpness, licences, the countable rules) and writes the report.
"""
import base64, datetime as dt, html, io, json, pathlib, re, shutil, sys, time
from concurrent.futures import ThreadPoolExecutor
from PIL import Image, ImageDraw

from .abstract import compose as C, quality as Q, surfaces as S

ROOT = pathlib.Path(__file__).resolve().parent.parent
WORK = ROOT / "work"
TICKETS = pathlib.Path(__file__).resolve().parent / "tickets"
ACTIVE = WORK / ".active_make"
LIMIT_MIN = 8                 # one picture should take no longer than this
PREVIEW = 1000
MAX_FIX = 3                   # tries at one step before the run stops and says why
MAX_MAT = 2                   # rounds of looking at candidate sheets; after that the first usable candidate is taken
IDS = ("A", "B", "C")
ENERGY = ("calm", "tense", "wild")
MOTION_FX = ("zoom_blur", "streak", "swirl", "chroma", "rays")
SHAPES = ("circle", "arc", "rect", "band", "wedge", "wave", "spiral", "path", "polygon", "repeat")
STYLES = ("solid", "outline", "dashed", "dotted", "ghost", "hatch", "glow", "broken", "emboss", "cut", "none")
EDGES = ("clean", "flush", "torn", "reeded", "halftone", "warp")
MIXES = ("drawn", "mixed", "found")   # all drawn by the program / real materials next to drawn surfaces / mostly real materials
MIX_ZH = {"drawn": "全部程序画", "mixed": "真实素材和程序画的表面混用", "found": "以真实素材为主"}


def now():
    return dt.datetime.now().isoformat(timespec="seconds")


class Run:
    def __init__(self, name):
        p = pathlib.Path(name)
        self.dir = p if p.is_absolute() or p.parts[:1] == ("work",) and (ROOT / p).exists() else WORK / p.name
        if not self.dir.is_absolute():
            self.dir = ROOT / self.dir
        self.sf = self.dir / "make.json"
        self.state = json.loads(self.sf.read_text()) if self.sf.exists() else None

    @property
    def name(self):
        return self.dir.name

    def save(self):
        self.sf.write_text(json.dumps(self.state, ensure_ascii=False, indent=1))

    def log(self, ev, **kw):
        self.state["log"].append({"t": now(), "ev": ev, **kw})

    def minutes(self):
        lg = self.state["log"]
        t = lambda s: dt.datetime.fromisoformat(s)
        return round((t(lg[-1]["t"]) - t(lg[0]["t"])).total_seconds() / 60, 1)

    def rel(self, p):
        return str(pathlib.Path(p).relative_to(ROOT)) if str(p).startswith(str(ROOT)) else str(p)


def ticket(name, **vars):
    t = (TICKETS / name).read_text()
    for k, v in vars.items():
        t = t.replace("{{" + k + "}}", str(v))
    return t


# ---------- checking a design ----------

def check_card(card):
    P = []
    if not isinstance(card, dict):
        return ["designs.json 里要有 card（一个对象）"]
    for k, hint in (("type", "argument / news / word 三选一"), ("aim", "一句话：画面对准原文的哪一点"),
                    ("process", "这一点里的那件事，拆成 2–4 个状态"), ("mood", "原文的语气"), ("energy", "calm / tense / wild")):
        if not str(card.get(k, "")).strip():
            P.append(f"card.{k} 没写（{hint}）")
    if card.get("type") and card["type"] not in ("argument", "news", "word"):
        P.append("card.type 只能是 argument（有论点）、news（资讯）、word（单字或口号）")
    if card.get("energy") and card["energy"] not in ENERGY:
        P.append("card.energy 只能是 calm、tense、wild")
    st = card.get("process")
    if isinstance(st, list) and not 2 <= len(st) <= 4:
        P.append("card.process 拆成 2–4 个状态")
    m = card.get("material")
    if not isinstance(m, dict):
        P.append("card.material 没写（素材配比的判断：real 列出原文里能用真图的东西，lean 写 drawn / mixed / found，why 写理由）")
    else:
        if not isinstance(m.get("real"), list):
            P.append("card.material.real 写成列表：原文里能用真图的实物、场所、质地；真没有就写 []")
        if m.get("lean") not in MIXES:
            P.append("card.material.lean 只能是 drawn（全部程序画）、mixed（真实素材和画出来的表面混用）、found（以真实素材为主）")
        if not str(m.get("why", "")).strip():
            P.append("card.material.why 没写：一句话，为什么这段文字适合这个配比")
    return P


def real_count(d):
    return sum(1 for f in d.get("fields") or [] if f.get("surface") == "photo")


def check_design(d, card):
    """what can be told from the design alone; returns (problems, reminders)."""
    P, R = [], []
    did = d.get("id", "?")
    for k in ("idea", "palette", "fields", "forms"):
        if not d.get(k):
            P.append(f"{did}：缺 {k}")
    if P:
        return P, R
    F = d["fields"]
    if not 2 <= len(F) <= 5:
        P.append(f"{did}：要 2–5 块（现在 {len(F)} 块）。拼贴至少两块不同的东西，最多五块")
    kinds = []
    for i, f in enumerate(F):
        s = f.get("surface")
        if s not in S.SURFACES:
            P.append(f"{did} 第 {i} 块：不认识的表面 {s!r}，可用：{' '.join(sorted(S.SURFACES))}")
            continue
        if s == "photo" and not (f.get("query") or f.get("file")):
            P.append(f"{did} 第 {i} 块：真实素材要写 query（英文检索词，2–4 个词）")
        e = f.get("edge", "clean")
        e = e.get("type", "clean") if isinstance(e, dict) else e
        if e not in EDGES:
            P.append(f"{did} 第 {i} 块：不认识的边 {e!r}，可用：{' '.join(EDGES)}")
        kinds.append(s + ":" + str(f.get("query", "")) if s == "photo" else s)
    if len(set(kinds)) < 2 and len(F) >= 2:
        P.append(f"{did}：各块用的是同一种表面。至少两种不同的表面（或一块真实素材加一种表面）")
    nph, mix = real_count(d), d.get("mix")
    if mix not in MIXES:
        P.append(f"{did}：mix 没写。写 drawn（全部程序画）、mixed（真实素材和画出来的表面混用）或 found（以真实素材为主）")
    elif mix == "drawn" and nph:
        P.append(f"{did}：mix 写的是 drawn，却有 {nph} 块真实素材。改 mix，或把那几块换成画出来的表面")
    elif mix == "mixed" and not (nph >= 1 and len(F) - nph >= 1):
        P.append(f"{did}：mix 写的是 mixed，要至少一块真实素材（surface 写 photo）加至少一块画出来的表面（现在真实素材 {nph} 块，共 {len(F)} 块）")
    elif mix == "found" and not (nph >= 2 and len(F) - nph <= 1):
        P.append(f"{did}：mix 写的是 found，要至少两块真实素材，画出来的表面最多一块（现在真实素材 {nph} 块，共 {len(F)} 块）")
    for k, fm in enumerate(d["forms"]):
        if fm.get("shape") not in SHAPES:
            P.append(f"{did} 第 {k} 个形：不认识 {fm.get('shape')!r}，可用：{' '.join(SHAPES)}")
        sts = fm.get("states")
        sts = list(sts.values()) if isinstance(sts, dict) else (sts or [])
        for st in sts + ([fm["state"]] if fm.get("state") else []):
            if st and st.get("style", "solid") not in STYLES:
                P.append(f"{did} 第 {k} 个形：不认识的状态 {st.get('style')!r}，可用：{' '.join(STYLES)}")
    if len(d["forms"]) > 3:
        P.append(f"{did}：形最多 3 个（现在 {len(d['forms'])} 个）。一个大的形为主，别的只做陪衬")
    acc = d.get("accent")
    if isinstance(acc, list):
        P.append(f"{did}：点睛色只能有一处（accent 写成一个对象，不是列表）")
    used = json.dumps([d["forms"], d.get("fields")])
    if acc and '"accent"' in used.replace('"accent":', ""):
        P.append(f"{did}：点睛色只能出现在 accent 那一处，形和表面不要再用 accent 这个颜色")
    fxs = [e.get("fx") for e in d.get("fx") or []]
    if card.get("energy") == "calm" and any(x in MOTION_FX for x in fxs):
        P.append(f"{did}：card.energy 是 calm，不用 {'、'.join(x for x in fxs if x in MOTION_FX)}（这些是给 tense、wild 的）")
    if card.get("energy") == "wild" and not any(x in MOTION_FX or x in ("glow", "bloom") for x in fxs):
        R.append(f"{did}：card.energy 是 wild，但没有任何光效或运动；野 = 大胆的光和运动")
    return P, R


def check_rendered(d, info, img):
    P, R = [], []
    did = d["id"]
    forms = info.get("forms") or []
    if forms:
        m = forms[0]
        if not (m["bleeds"] or max(m["span"]) >= 0.4):
            P.append(f"{did}：主形太小（占画面宽 {m['span'][0]}、高 {m['span'][1]}）。主形要占画面 40% 以上，或者出血到画面外")
        if len(m["fields"]) < 2:
            R.append(f"{did}：主形只落在一块里。让它穿过至少两块，每块换一种状态，才看得出变化")
    for p in Q.check(img, info, final=False):
        P.append(f"{did}：{p}")
    return P, R


def check_variety(designs, card):
    P = []
    mixes = [d.get("mix") for d in designs]
    lean = (card.get("material") or {}).get("lean")
    if len(set(mixes)) < 2:
        P.append(f"三个方案的素材配比都是 {mixes[0]}。三个方案里至少要有两种配比（drawn / mixed / found），这样才看得出哪种更对")
    if all(m == "drawn" for m in mixes):
        P.append("三个方案都没用真实素材。至少一个方案用开放素材库里的真实图片；原文没有实物时，用真实的抽象素材（星云、显微、矿物切面、航拍地貌、微距纹理）")
    if lean in MIXES and lean not in mixes:
        P.append(f"card.material.lean 判断的是 {lean}，三个方案里却没有一个是这种配比。至少一个方案照这个判断做")
    lay = [json.dumps([(d.get("layout") or {}).get("type", "full"), [bool(f.get("points") or f.get("box")) for f in d["fields"]]]) for d in designs]
    main = [d["forms"][0].get("shape") for d in designs]
    if len(set(lay)) == 1 and (designs[0].get("layout") or {}).get("type", "full") != "full":
        P.append("三个方案的分块方式一样。至少一个换一种分法（竖条、横带、四格、叠纸、斜切、圆窗）")
    if len(set(main)) == 1:
        P.append(f"三个方案的主形都是 {main[0]}。三个方案要是三种不同的画法，至少换一个主形")
    return P


# ---------- real materials ----------

def find_photos(run, designs, download=True, notes=None):
    """for every photo field with a query: search the open collections once and save a numbered candidate sheet;
    with download, fetch the candidate the Agent picked (field "pick"), or the first usable one. Returns problems."""
    from . import sources, fetch
    P = []
    (run.dir / "photos").mkdir(exist_ok=True)
    for d in designs:                                    # the query changed since the last search: the old choice no longer holds
        for i, f in enumerate(d["fields"]):
            cf = run.dir / "photos" / f"{d['id']}{i}.json"
            if f.get("surface") == "photo" and f.get("query") and cf.exists() and json.loads(cf.read_text()).get("query") != f["query"]:
                for k in ("file", "_cand", "pick"):
                    f.pop(k, None)
    jobs = [(d, i, f) for d in designs for i, f in enumerate(d["fields"]) if f.get("surface") == "photo" and not f.get("file")]

    def one(job):
        d, i, f = job
        slot = f"{d['id']}{i}"
        cf = run.dir / "photos" / f"{slot}.json"
        old = json.loads(cf.read_text()) if cf.exists() else {}
        if old.get("query") == f["query"] and old.get("cands"):
            cands = old["cands"]
        else:
            big = lambda c: max(c["size"]) if c.get("size") and all(c["size"]) else None
            words = f["query"].split()
            tries = [f["query"]] + [" ".join(words[:k]) for k in (3, 2) if len(words) > k]     # nothing found: search wider
            cands, errs, used = [], [], f["query"]
            for src in (f.get("sources") or ["openverse", "wikimedia"], None):                   # then every collection
                for q in tries:
                    found, errs = sources.search(q, n=10, sources=src)
                    ok = [c for c in found if sources.licence_kind(c.get("licence"))]
                    ok = [c for c in ok if big(c) is None or big(c) >= fetch.MIN_EDGE]
                    ok.sort(key=lambda c: 0 if big(c) else 1)
                    cands, used = ok[:8], q
                    if cands:
                        break
                if cands:
                    break
            cf.write_text(json.dumps({"query": f["query"], "searched": used, "cands": cands, "errors": errs}, ensure_ascii=False, indent=1))
            thumbs = []
            for c in cands:
                try:
                    thumbs.append(Image.open(io.BytesIO(fetch.download(c["thumb"], timeout=20))).convert("RGB"))
                except Exception:
                    thumbs.append(None)
            if cands:
                fetch.sheet(thumbs, run.dir / "photos" / f"{slot}_sheet.jpg", labels=[fetch.edge_label(c) for c in cands])
        if not cands:
            return f"{d['id']} 第 {i} 块：“{f['query']}” 在开放素材库里没搜到够大（长边 ≥{fetch.MIN_EDGE}px）又能用的图。换检索词，或把这块改成画出来的表面"
        if not download:
            return None
        want = f.get("pick")
        order = ([want] if isinstance(want, int) and 0 <= want < len(cands) else []) + [n for n in range(len(cands)) if n != want]
        for n in order[:4]:
            dest = run.dir / "photos" / f"{slot}_{n}.jpg"
            try:
                if not dest.exists():
                    im = Image.open(io.BytesIO(fetch.download(cands[n]["image"], timeout=45))).convert("RGB")
                    if max(im.size) < fetch.MIN_EDGE:
                        continue
                    if max(im.size) > 4200:
                        im.thumbnail((4200, 4200), Image.LANCZOS)
                    im.save(dest, quality=93)
                f["file"], f["_cand"] = str(dest.relative_to(run.dir)), n
                if notes is not None and isinstance(want, int) and n != want:
                    notes.append(f"{d['id']} 第 {i} 块：你挑的 {want} 号下载不了或不够大，换成了 {n} 号。挑中这个方案的话，打开 {slot}_{n}.jpg 再看一眼")
                return None
            except Exception:
                continue
        return f"{d['id']} 第 {i} 块：“{f['query']}” 的候选图都下载不了或不够大。换检索词，或把这块改成画出来的表面"

    if jobs:
        with ThreadPoolExecutor(min(6, len(jobs))) as ex:
            P = [p for p in ex.map(one, jobs) if p]
    return P


def apply_materials(run, designs, chosen):
    """materials.json: for each open slot a candidate number, {"pick": n, "focus": [x, y]}, or {"query": "..."} to search again."""
    P = []
    if not isinstance(chosen, dict):
        return ["materials.json 写成一个对象：{\"A0\": 2, \"B1\": {\"pick\": 0, \"focus\": [0.5, 0.4]}}"]
    for d in designs:
        for i, x in enumerate(d.get("fields") or []):
            slot = f"{d.get('id')}{i}"
            if x.get("surface") != "photo" or x.get("file") or isinstance(x.get("pick"), int):
                continue
            c = chosen.get(slot)
            c = {"pick": c} if isinstance(c, int) and not isinstance(c, bool) else c
            cf = run.dir / "photos" / f"{slot}.json"
            n = len(json.loads(cf.read_text())["cands"]) if cf.exists() else 0
            if not isinstance(c, dict) or not (isinstance(c.get("pick"), int) or str(c.get("query", "")).strip()):
                P.append(f"{slot} 没挑：写候选编号（0–{max(n - 1, 0)}），或写 {{\"query\": \"新的检索词\"}} 重搜")
            elif c.get("query"):
                x["query"] = str(c["query"]).strip()
                if c.get("sources"):
                    x["sources"] = c["sources"]
                x.pop("pick", None)
            elif not 0 <= c["pick"] < n:
                P.append(f"{slot}：没有 {c['pick']} 号候选（只有 0–{n - 1}）")
            else:
                x["pick"] = c["pick"]
                if isinstance(c.get("focus"), list) and len(c["focus"]) == 2:
                    x["focus"] = c["focus"]
    return P


def credits(run, d):
    out = []
    for i, f in enumerate(d["fields"]):
        if f.get("surface") != "photo" or "_cand" not in f:
            continue
        slot = f"{d['id']}{i}"
        c = json.loads((run.dir / "photos" / f"{slot}.json").read_text())["cands"][f["_cand"]]
        out.append({"field": i, **{k: c.get(k, "") for k in ("title", "author", "credit", "source", "id", "licence", "licence_url", "page")}})
    return out


def credits_md(cr):
    from .sources import licence_kind
    L = ["# 素材出处", ""]
    if not cr:
        return "\n".join(L + ["这张图全部由程序画出，没有用别人的素材，不需要署名。", ""])
    L += ["下面的真实素材都是公有领域、CC0 或 CC BY。CC BY 的按许可署名。其余部分由程序画出。", ""]
    for c in cr:
        L += [f"## 第 {c['field']} 块", "", f"- 标题：{c['title']}", f"- 作者 / 来源：{c['author'] or c['credit']}",
              f"- 素材库：{c['source']}（编号 {c['id']}）", f"- 授权：{c['licence']}", f"- 原页面：{c['page']}"]
        if licence_kind(c["licence"]) == "by":
            L.append(f"- 署名：“{c['title']}” by {c['author'] or c['credit']}, {c['licence'].split(' (')[0]}"
                     + (f"（{c['licence_url']}）" if c["licence_url"] else "") + f"，来源 {c['page']}；有裁切和调色")
        L.append("")
    return "\n".join(L)


# ---------- drawing ----------

def clean(d):
    """the design without the program's own notes."""
    return json.loads(json.dumps(d))


def draw(d, size, root, info=None):
    return C.render(d, size, root=root, info=info)


def preview_sheet(run, designs, imgs):
    cell, pad, top = 620, 16, 44
    sh = Image.new("RGB", (len(imgs) * (cell + pad) + pad, cell + top + pad), "#F3F1EC")
    dr = ImageDraw.Draw(sh)
    for k, (d, im) in enumerate(zip(designs, imgs)):
        x = pad + k * (cell + pad)
        sh.paste(im.resize((cell, cell), Image.LANCZOS), (x, top))
        dr.text((x + 2, 14), f"{d['id']}", fill="black", font=_font(22))
    sh.save(run.dir / "previews.jpg", quality=88)


def _font(size):
    from PIL import ImageFont
    try:
        return ImageFont.load_default(size)
    except TypeError:                                    # older Pillow
        return ImageFont.load_default()


def outputs(d, out, root):
    """master + every platform size, each drawn on its own (nothing is cut off); returns the quality report."""
    out.mkdir(parents=True, exist_ok=True)
    (out / "sizes").mkdir(exist_ok=True)
    info = {}
    master = draw(d, C.SIZES["square_1x1"], root, info)
    master.save(out / "master.png")
    master.resize((300, 300), Image.LANCZOS).save(out / "small_300.jpg", quality=88)
    rep = {"square_1x1": Q.report(master, info)}
    problems = Q.check(master, info)
    for name, size in C.SIZES.items():
        if name == "square_1x1":
            master.save(out / "sizes" / f"{name}.jpg", quality=93)
            continue
        inf = {}
        im = draw(d, size, root, inf)
        im.save(out / "sizes" / f"{name}.jpg", quality=93)
        rep[name] = Q.report(im, inf)
        problems += [f"{name}：{p}" for p in Q.check(im, inf) if "素材" not in p and "分辨率" not in p]
    again = draw(d, C.SIZES["square_1x1"], root)
    rep["same_twice"] = again.tobytes() == master.tobytes()
    if not rep["same_twice"]:
        problems.append("同一份设计画两次不是同一张图")
    return rep, problems


LABELS = {"square_1x1": "正方形 1:1", "link_1.91x1": "链接卡片 1.91:1", "x_16x9": "X 16:9", "portrait_4x5": "竖图 4:5",
          "xhs_3x4": "小红书 3:4", "wechat_2.35x1": "公众号头图 2.35:1"}


def report_html(run, d, card, rep, cr, text, pick):
    e = lambda x: html.escape(str(x))
    mins = run.minutes()
    blur = rep["square_1x1"]["blur_share"]
    rows = "".join(f'<figure><img src="sizes/{n}.jpg" loading="lazy"><figcaption>{e(LABELS[n])} · {rep[n]["size"][0]}×{rep[n]["size"][1]}</figcaption></figure>'
                   for n in C.SIZES if n != "square_1x1")
    crs = "".join(f"<li>第 {c['field']} 块：{e(c['title'])}，{e(c['author'] or c['credit'])}，{e(c['licence'])}，<a href='{e(c['page'])}'>原页面</a></li>" for c in cr) \
        or "<li>全部由程序画出，没有用别人的素材。</li>"
    mat = card.get("material") or {}
    nreal, share = real_count(d), rep["square_1x1"].get("real_share", 0)
    mixline = (f"{MIX_ZH.get(d.get('mix'), d.get('mix', ''))}：真实素材 {nreal} 块，占画面约 {round(share * 100)}%，其余由程序画出"
               if nreal else "全部程序画：没有用真实素材")
    page = f"""<!doctype html><meta charset="utf-8"><title>{e(run.name)}</title>
<style>body{{font:16px/1.6 -apple-system,"PingFang SC","Noto Sans SC",sans-serif;margin:0;background:#f4f2ed;color:#1b1b1a}}
main{{max-width:1240px;margin:0 auto;padding:36px 28px 80px}}h1{{font-size:22px;margin:0 0 20px}}h2{{font-size:16px;margin:34px 0 10px}}
.two{{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.15fr);gap:28px;align-items:start}}
.text{{white-space:pre-wrap;background:#fff;padding:20px 22px;border-radius:6px;max-height:720px;overflow:auto;font-size:15px}}
img{{max-width:100%;display:block;border-radius:4px}}table{{border-collapse:collapse}}td{{padding:4px 18px 4px 0;vertical-align:top}}
.sizes{{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:18px;align-items:end}}figure{{margin:0}}figcaption{{font-size:13px;color:#666;margin-top:6px}}
.ok{{color:#1c6b3a}}.no{{color:#a8321e}}@media(max-width:800px){{.two{{grid-template-columns:1fr}}}}</style><main>
<h1>{e(run.name)}</h1>
<div class="two"><div><h2 style="margin-top:0">文字</h2><div class="text">{e(text)}</div></div>
<div><h2 style="margin-top:0">拼贴</h2><img src="master.png"></div></div>
<h2>这张图画的是什么</h2>
<table><tr><td>对准原文的</td><td>{e(card.get('aim',''))}</td></tr><tr><td>这件事的状态</td><td>{e(' → '.join(card['process']) if isinstance(card.get('process'), list) else card.get('process',''))}</td></tr>
<tr><td>素材配比的判断</td><td>{e(MIX_ZH.get(mat.get('lean'), ''))}。{e(mat.get('why', ''))}</td></tr>
<tr><td>这张图的素材</td><td>{e(mixline)}</td></tr>
<tr><td>画法（方案 {e(d['id'])}）</td><td>{e(d.get('idea',''))}</td></tr><tr><td>为什么选它</td><td>{e(pick.get('why',''))}</td></tr></table>
<h2>量得出来的检查</h2>
<table><tr><td>用时</td><td class="{'ok' if mins <= LIMIT_MIN else 'no'}">{mins} 分钟（上限 {LIMIT_MIN} 分钟）</td></tr>
<tr><td>主图像素</td><td class="ok">{rep['square_1x1']['size'][0]}×{rep['square_1x1']['size'][1]}</td></tr>
<tr><td>大面积模糊</td><td class="{'ok' if blur <= Q.MAX_BLUR_SHARE else 'no'}">{round(blur*100,1)}% 的画面有形状没细节（上限 {round(Q.MAX_BLUR_SHARE*100)}%）</td></tr>
<tr><td>各尺寸</td><td class="ok">每个尺寸单独画，不是从主图裁的，没有东西被切掉</td></tr>
<tr><td>画两次是同一张</td><td class="{'ok' if rep.get('same_twice') else 'no'}">{'是' if rep.get('same_twice') else '不是'}</td></tr></table>
<h2>各平台尺寸</h2><div class="sizes">{rows}</div>
<h2>素材出处</h2><ul>{crs}</ul></main>"""
    (run.dir / "out" / "report.html").write_text(page)


# ---------- steps ----------

def stop(run, why, what):
    run.state["stopped"] = {"why": why, "what": what}
    run.log("stopped")
    run.save()
    _deactivate(run)
    print(f"【停下了】{why}\n\n可以怎么办：{what}\n\n把上面这段原样告诉用户。")
    return 1


def fail(run, step, problems, reminders=()):
    n = run.state["tries"].get(step, 0) + 1
    run.state["tries"][step] = n
    run.log("failed", step=step, n=n, problems=problems[:8])
    run.save()
    if n >= MAX_FIX:
        return stop(run, f"「{step}」改了 {MAX_FIX} 次还是没通过：" + "；".join(problems[:4]),
                    "换一段文字再试，或者照 docs/ABSTRACT.md 手写一份设计后用 python3 -m collage.make render 直接画")
    print(f"没通过（第 {n} 次，最多 {MAX_FIX} 次）。改下面这些，再运行 python3 -m collage.make next {run.name}：\n")
    for p in problems:
        print("- " + p)
    for r in reminders:
        print("- （提醒，不拦）" + r)
    return 1


def step_design(run):
    f = run.dir / "designs.json"
    if not f.exists():
        return fail(run, "三个方案", [f"还没有 {run.rel(f)}"])
    try:
        data = json.loads(f.read_text())
    except Exception as ex:
        return fail(run, "三个方案", [f"designs.json 不是合法的 JSON：{ex}"])
    card, designs = data.get("card"), data.get("designs") or []
    P = check_card(card)
    R = []
    mf = run.dir / "materials.json"
    if run.state["step"] == "materials" and not P:                                   # ticket 1b came back
        if not mf.exists():
            return fail(run, "挑素材", [f"还没有 {run.rel(mf)}"])
        try:
            chosen = json.loads(mf.read_text())
        except Exception as ex:
            return fail(run, "挑素材", [f"materials.json 不是合法的 JSON：{ex}"])
        p = apply_materials(run, designs, chosen)
        if p:
            return fail(run, "挑素材", p)
        f.write_text(json.dumps(data, ensure_ascii=False, indent=1))
        mf.unlink()
        run.state["step"] = "design"
        run.save()
    if [d.get("id") for d in designs] != list(IDS):
        P.append("designs 要正好三个，id 依次是 A、B、C")
    if P:
        return fail(run, "三个方案", P)
    for d in designs:
        p, r = check_design(d, card)
        P += p; R += r
    if not P:
        P += check_variety(designs, card)
    if P:
        return fail(run, "三个方案", P, R)
    P += find_photos(run, designs, download=False)
    if P:
        f.write_text(json.dumps(data, ensure_ascii=False, indent=1))
        return fail(run, "三个方案", P, R)
    open_slots = [(d, i, x) for d in designs for i, x in enumerate(d["fields"])
                  if x.get("surface") == "photo" and not x.get("file") and not isinstance(x.get("pick"), int)]
    if open_slots and run.state.get("mat_rounds", 0) < MAX_MAT:                      # the Agent looks and picks: ticket 1b
        run.state["mat_rounds"] = run.state.get("mat_rounds", 0) + 1
        run.state["step"] = "materials"
        run.log("materials", slots=len(open_slots))
        run.save()
        f.write_text(json.dumps(data, ensure_ascii=False, indent=1))
        rows = "".join(f"| `{d['id']}{i}` | {d['id']} 第 {i} 块 | {x['query']} | `{run.rel(run.dir / 'photos' / (d['id'] + str(i) + '_sheet.jpg'))}` |\n" for d, i, x in open_slots)
        print(ticket("m1b_materials.md", run=run.name, dir=run.rel(run.dir), rows=rows,
                     example=json.dumps({f"{d['id']}{i}": 0 for d, i, x in open_slots}, ensure_ascii=False)))
        return 0
    notes = []
    P += find_photos(run, designs, notes=notes)
    R += notes
    if P:
        f.write_text(json.dumps(data, ensure_ascii=False, indent=1))
        return fail(run, "三个方案", P, R)
    imgs = []
    for d in designs:
        try:
            info = {}
            im = draw(d, (PREVIEW, PREVIEW), run.dir, info)
        except Exception as ex:
            P.append(f"{d['id']}：画不出来：{ex}")
            continue
        im.save(run.dir / f"preview_{d['id']}.jpg", quality=90)
        imgs.append(im)
        p, r = check_rendered(d, info, im)
        P += p; R += r
    f.write_text(json.dumps(data, ensure_ascii=False, indent=1))
    if P:
        return fail(run, "三个方案", P, R)
    preview_sheet(run, designs, imgs)
    run.state["step"] = "pick"
    run.log("previews")
    run.save()
    sheets = sorted(p.name for p in (run.dir / "photos").glob("*_sheet.jpg")) if (run.dir / "photos").exists() else []
    ph = ("\n真实素材的候选图（每格左上角是编号，程序先用了能下载的第一张，记在 designs.json 那一块的 `_cand` 里）：\n"
          + "\n".join(f"- `{run.rel(run.dir / 'photos' / s)}`" for s in sheets) + "\n") if sheets else ""
    print(ticket("m2_pick.md", run=run.name, dir=run.rel(run.dir), photos=ph,
                 reminders="".join(f"- {r}\n" for r in R) or "- 没有\n"))
    return 0


def step_pick(run):
    f = run.dir / "pick.json"
    if not f.exists():
        return fail(run, "挑一个", [f"还没有 {run.rel(f)}"])
    try:
        pick = json.loads(f.read_text())
    except Exception as ex:
        return fail(run, "挑一个", [f"pick.json 不是合法的 JSON：{ex}"])
    data = json.loads((run.dir / "designs.json").read_text())
    card, designs = data["card"], {d["id"]: d for d in data["designs"]}
    P = []
    if pick.get("choice") not in designs:
        P.append("choice 写 A、B 或 C")
    if not str(pick.get("why", "")).strip():
        P.append("why 没写：一句话，为什么这个最对得上原文那一点")
    if P:
        return fail(run, "挑一个", P)
    d = designs[pick["choice"]]
    if pick.get("revise"):
        if run.state.get("revised", 0) >= 2:
            print("（已经改过 2 次，这次的 revise 不再用，按上一版出图）")
        else:
            new = pick["revise"]
            new["id"] = d["id"]
            new.setdefault("idea", d.get("idea", ""))
            p, r = check_design(new, card)
            if not p:
                p += find_photos(run, [new])
            if not p:
                try:
                    info = {}
                    im = draw(new, (PREVIEW, PREVIEW), run.dir, info)
                    p2, _ = check_rendered(new, info, im)
                    p += p2
                except Exception as ex:
                    p.append(f"画不出来：{ex}")
            if p:
                return fail(run, "挑一个", p)
            im.save(run.dir / f"preview_{d['id']}.jpg", quality=90)
            data["designs"] = [new if x["id"] == d["id"] else x for x in data["designs"]]
            (run.dir / "designs.json").write_text(json.dumps(data, ensure_ascii=False, indent=1))
            run.state["revised"] = run.state.get("revised", 0) + 1
            run.log("revised")
            run.save()
            pick.pop("revise")
            f.write_text(json.dumps(pick, ensure_ascii=False, indent=1))
            print(f"改过的方案 {d['id']} 画好了：`{run.rel(run.dir / ('preview_' + d['id'] + '.jpg'))}`。打开看一眼：\n"
                  f"- 满意：直接运行 python3 -m collage.make next {run.name} 出成品；\n"
                  f"- 还要改（最多再 {2 - run.state['revised']} 次）：在 pick.json 里再写 revise，然后运行 next。")
            return 0
    photos = [i for i, x in enumerate(d["fields"]) if x.get("surface") == "photo"]
    if photos:
        ch = pick.get("photos") or {}
        redo = False
        for i in photos:
            want = ch.get(str(i))
            if isinstance(want, int) and want != d["fields"][i].get("_cand"):
                d["fields"][i]["pick"] = want
                d["fields"][i].pop("file", None)
                redo = True
        if redo:
            p = find_photos(run, [d])
            if p:
                return fail(run, "挑一个", p)
            (run.dir / "designs.json").write_text(json.dumps(data, ensure_ascii=False, indent=1))
        if pick.get("photos_checked") is not True:
            return fail(run, "挑一个", ["这个方案用了真实素材：打开预览和候选图看过，确认三件事以后在 pick.json 里写 \"photos_checked\": true："
                                    "① 画面里没有可读的文字、logo、水印；② 没有认得出是谁的人脸；③ 图里确实是你要的那样东西。"
                                    "有一条不对就换一张候选（photos 写编号）、换 focus，或在 revise 里把这块改成画出来的表面"])
    out = run.dir / "out"
    try:
        rep, problems = outputs(d, out, run.dir)
    except Exception as ex:
        return fail(run, "出成品", [f"画不出来：{ex}"])
    if problems:
        return fail(run, "出成品", problems + ["在 pick.json 里写 revise（改过的整份设计）再运行 next"])
    cr = credits(run, d)
    (out / "CREDITS.md").write_text(credits_md(cr))
    final = {k: v for k, v in clean(d).items()}
    (out / "design.json").write_text(json.dumps({"card": card, "design": final}, ensure_ascii=False, indent=1))
    run.state["step"] = "done"
    run.state["done"] = True
    run.log("done")
    run.save()
    report_html(run, d, card, rep, cr, (run.dir / "text.md").read_text(), pick)
    (out / "quality.json").write_text(json.dumps({"minutes": run.minutes(), "mix": d.get("mix"), "real_pieces": real_count(d), **rep}, ensure_ascii=False, indent=1))
    _deactivate(run)
    mins = run.minutes()
    print(f"做完了。用时 {mins} 分钟" + ("" if mins <= LIMIT_MIN else f"（超过了 {LIMIT_MIN} 分钟的上限，照实告诉用户）") + "。\n"
          f"- 主图：{run.rel(out / 'master.png')}（2400×2400）\n- 各平台尺寸：{run.rel(out / 'sizes')}/\n"
          f"- 报告页：{run.rel(out / 'report.html')}\n- 素材出处：{run.rel(out / 'CREDITS.md')}\n\n"
          f"回报用户一行：方案 {d['id']} ｜ 画面一句话 ｜ 用时 {mins} 分钟；再给出报告页路径。")
    return 0


# ---------- commands ----------

def _activate(run):
    WORK.mkdir(exist_ok=True)
    ACTIVE.write_text(run.name)


def _deactivate(run):
    if ACTIVE.exists() and ACTIVE.read_text().strip() == run.name:
        ACTIVE.unlink()


def cmd_start(argv):
    text = None
    if "--text" in argv:
        text = argv[argv.index("--text") + 1]
    else:
        files = [a for a in argv if not a.startswith("--") and (argv.index(a) == 0 or argv[argv.index(a) - 1] not in ("--id",))]
        if not files:
            raise SystemExit("用法：python3 -m collage.make start <文字文件> [--id 名字]，或 start --text \"原文\" [--id 名字]")
        text = pathlib.Path(files[0]).read_text()
    text = text.strip()
    if text.startswith("---") and text.count("---") >= 2:
        text = text.split("---", 2)[2].strip()
    if not text:
        raise SystemExit("文字是空的")
    name = argv[argv.index("--id") + 1] if "--id" in argv else "c-" + dt.datetime.now().strftime("%m%d-%H%M%S")
    if not re.fullmatch(r"[A-Za-z0-9_\-\.]+", name):
        raise SystemExit("--id 只用字母、数字、- _ .")
    run = Run(name)
    if run.dir.exists():
        raise SystemExit(f"{run.rel(run.dir)} 已经存在，换一个 --id")
    run.dir.mkdir(parents=True)
    (run.dir / "text.md").write_text(text)
    run.state = {"step": "design", "done": False, "tries": {}, "log": []}
    run.log("start")
    run.save()
    _activate(run)
    shown = text if len(text) <= 6000 else text[:6000] + f"\n\n……（全文 {len(text)} 字，在 {run.rel(run.dir / 'text.md')}，读完再做）"
    print(ticket("m1_design.md", run=run.name, dir=run.rel(run.dir), text=shown, limit=LIMIT_MIN))
    return 0


def cmd_next(argv):
    run = Run(argv[0])
    if not run.state:
        raise SystemExit(f"没有这个运行：{argv[0]}")
    if run.state.get("stopped"):
        s = run.state["stopped"]
        print(f"这个运行已经停下：{s['why']}\n可以怎么办：{s['what']}")
        return 1
    if run.state["done"]:
        print(f"已经做完了：{run.rel(run.dir / 'out' / 'report.html')}")
        return 0
    return {"design": step_design, "materials": step_design, "pick": step_pick}[run.state["step"]](run)


def cmd_status(argv):
    run = Run(argv[0])
    if not run.state:
        raise SystemExit(f"没有这个运行：{argv[0]}")
    st = run.state
    print(f"{run.name}：" + ("做完了" if st["done"] else "停下了" if st.get("stopped") else {"design": "在工单 1（三个方案）", "materials": "在工单 1b（挑真实素材）", "pick": "在工单 2（挑一个）"}[st["step"]])
          + f"；已用 {run.minutes()} 分钟；没通过的次数 {st['tries']}")
    return 0


def cmd_render(argv):
    src = pathlib.Path(argv[0])
    data = json.loads(src.read_text())
    d = data.get("design") or data
    out = pathlib.Path(argv[argv.index("--out") + 1]) if "--out" in argv else src.with_suffix("")
    rep, problems = outputs(d, out, src.parent)
    print(f"画好了：{out}/master.png 和 {out}/sizes/")
    for p in problems:
        print("- 没过：" + p)
    return 1 if problems else 0


def cmd_demo(argv):
    out = WORK / "demo"
    ex = sorted((ROOT / "examples" / "abstract").glob("*.json"))
    t0 = time.time()
    bad = 0
    for f in ex:
        d = json.loads(f.read_text())
        d = d.get("design") or d
        info = {}
        im = draw(d, C.SIZES["square_1x1"], f.parent, info)
        out.mkdir(parents=True, exist_ok=True)
        im.save(out / f"{f.stem}.jpg", quality=92)
        p = Q.check(im, info)
        bad += bool(p)
        print(f"{f.stem}: {im.size[0]}×{im.size[1]} " + ("通过" if not p else "没过：" + "；".join(p)))
    print(f"{len(ex)} 张示例画在 {out}/，用时 {round(time.time() - t0, 1)} 秒。" + ("安装没问题。" if ex and not bad else ""))
    return 1 if bad or not ex else 0


def cmd_gate(argv):
    """the "done" hook: do not let the turn end while the active fast run is neither done nor stopped.
    After 3 blocks with nothing new in the run, let it end (a stuck Agent must not loop forever)."""
    try:
        sys.stdin.read()
    except Exception:
        pass
    code = 0
    if ACTIVE.exists():
        run = Run(ACTIVE.read_text().strip())
        st = run.state
        if st and not st["done"] and not st.get("stopped"):
            h = st.setdefault("hook", {"sig": None, "blocks": 0})
            sig = len(st["log"])
            h["blocks"] = h["blocks"] + 1 if h["sig"] == sig else 1
            h["sig"] = sig
            run.save()
            if h["blocks"] <= 3:
                print(f"还没做完，不能结束：{run.name} " + {"design": "在工单 1：写好 designs.json", "materials": "在工单 1b：写好 materials.json", "pick": "在工单 2：写好 pick.json"}[st["step"]]
                      + f"，然后运行 python3 -m collage.make next {run.name}", file=sys.stderr)
                code = 2
    if code == 0 and (WORK / ".active").exists():
        from . import run as slow
        return slow.cmd_gate()
    return code


def main(argv):
    cmds = {"start": cmd_start, "next": cmd_next, "status": cmd_status, "render": cmd_render, "demo": cmd_demo, "gate": cmd_gate}
    if not argv or argv[0] not in cmds:
        print(__doc__)
        return 1
    return cmds[argv[0]](argv[1:])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
