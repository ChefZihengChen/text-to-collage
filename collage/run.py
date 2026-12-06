"""collage run: text in, covers out. The program runs the flow and does the mechanical work; at every step that
needs judgement it stops and prints a ticket for the Agent; when the Agent has done it, the inspector checks the
result before the flow goes on (docs/RUN.md, spec/SPEC.md ⑥ ⑦).

The flow (spec ⑥): ticket 1 reads the text, ticket 2 writes three concepts. Each concept is then made into a
finished picture in its own folder work/<id>/c/<A|B|C>/ (tickets 3–6: picks, key boxes, render, self-review),
by three Agents at the same time (ticket 7 says how to start them). A fresh Agent that sees only the text, spec ②,
the teaching pictures and the three pictures picks one and judges it (ticket 8). Then the program delivers.

  python3 -m collage.run start <text file> [--id ID]      or   start --text "空" [--id ID]
  python3 -m collage.run next work/<id>                   check the current ticket, go on to the next one
  python3 -m collage.run next work/<id>/c/A               the same for one concept
  python3 -m collage.run status work/<id>                 where the run (and its concepts) stand
  python3 -m collage.run redo work/<id>[/c/A] <ticket>     go back to a ticket (what was written stays, edit it)
  python3 -m collage.run gate                             the "done" hook: is every active run done or stopped?
  python3 -m collage.run check-docs                       every {{doc:...}} reference in the tickets resolves

The run's state is run.json in each folder; the tickets as printed are kept in its tickets/.
"""
import datetime as dt, json, os, pathlib, re, shutil, sys, traceback
from PIL import Image, ImageDraw
from . import checks, fetch, layout as L, kit

Image.MAX_IMAGE_PIXELS = None
ROOT = pathlib.Path(__file__).resolve().parents[1]
TICKETS = pathlib.Path(__file__).parent / "tickets"
NAMES = {1: "读懂文字", 2: "想三个画面", 3: "挑素材", 4: "框重点", 5: "写合成", 6: "自查", 7: "分派三个构思", 8: "终审"}
MAIN_STEPS, BRANCH_STEPS = (1, 2, 7, 8), (3, 4, 5, 6)
MAX_GATE_FIXES = 3          # D-051: after three failed fixes of a hard gate the run stops
CROP_LABELS = {"link_1.91x1": "链接卡片 1.91:1", "x_16x9": "X 16:9", "square_1x1": "正方形 1:1", "portrait_4x5": "竖图 4:5",
               "xhs_3x4": "小红书 3:4", "wechat_2.35x1": "公众号封面 2.35:1", "wechat_share_383": "公众号分享卡",
               "feed_300px": "信息流小图 300px"}


def now():
    return dt.datetime.now().isoformat(timespec="seconds")


def show(p):
    """a path as the Agent should type it: relative to the working folder when inside it."""
    r = os.path.relpath(p, os.getcwd())
    return r if not r.startswith("..") else str(p)


class Ctx:
    def __init__(self, run):
        self.run = pathlib.Path(run).resolve()
        self.state = json.loads((self.run / "run.json").read_text())
        self.text = (self.run / "input.md").read_text()
        self.tier = self.state["tier"]
        self.branch = self.state.get("kind") == "branch"

    @property
    def name(self):
        return f"构思 {self.state['concept']}" if self.branch else self.state["id"]

    @property
    def plan(self):
        return json.loads((self.run / "plan.json").read_text())

    def save_plan(self, p):
        (self.run / "plan.json").write_text(json.dumps(p, ensure_ascii=False, indent=1))

    @property
    def card(self):
        try:
            return json.loads((self.run / "card.json").read_text())
        except Exception:
            return {}

    @property
    def energy(self):
        return (self.card.get("energy") or {}).get("level", "静")

    def save(self):
        (self.run / "run.json").write_text(json.dumps(self.state, ensure_ascii=False, indent=1))

    def log(self, event):
        self.state["log"].append({"t": now(), "event": event})


# ---------- tickets ----------

def _section(path, heading):
    """the part of a markdown file under the heading that starts with `heading`, down to the next heading of the
    same or a higher level (code blocks skipped when looking for headings). No heading: the whole file."""
    lines = (ROOT / path).read_text().splitlines()
    if not heading:
        return "\n".join(lines).strip()
    out, level, fence = None, 0, False
    for ln in lines:
        if ln.startswith("```"):
            fence = not fence
        m = re.match(r"(#+)\s+(.*)", ln) if not fence else None
        if out is None:
            if m and m.group(2).startswith(heading):
                out, level = [ln], len(m.group(1))
            continue
        if m and len(m.group(1)) <= level:
            break
        out.append(ln)
    if out is None:
        raise ValueError(f"heading {heading!r} not found in {path}")
    return "\n".join(out).strip()


# what a ticket must not send the Agent to: other runs' reports, developer tools it cannot call, code-level notes
DEV = re.compile(r"work/|seam_pick|derive\.py|measure\(|check_variety|propose_key|key_sheet|layout\.explain|"
                 r"\"custom\"|prep\.py|\bscene\b|scene\.py|\blay\.|kit\.|COLLAGE_OUT|回测|样稿：|逐像素")
INLINE = [(re.compile(r"（[^（）]*`(?:seams\.|collage/)[^（）]*）"), ""),          # (`seams.warp(...)`) asides
          (re.compile(r"，?代码在 `collage/[^`]+`"), ""),
          (re.compile(r"特效都在 `collage/fx\.py`，"), "特效"),
          (re.compile(r"（判断方法见 GRAMMARS\.md「张力档位」）"), "（判断方法见下面「张力档位」一节）"),
          (re.compile(r"`cut_points`（给 scene 用）[^。]*。"), "")]


def _rows(doc, keys):
    """only the parts of a section about the given items (e.g. "S4"): the heading, the table head, the table rows
    whose first cell is one of the keys and the bullets that name one of them."""
    keys = [k.strip() for k in keys.split(",")]
    out, n_table = [], 0
    for ln in doc.splitlines():
        if ln.startswith("#"):
            out.append(ln)
        elif ln.startswith("|"):
            n_table += 1
            first = ln.strip("|").split("|")[0].strip()
            if n_table <= 2 or first in keys:
                out.append(ln)
        elif ln.lstrip().startswith("- ") and any(k in ln for k in keys):
            out.append(ln)
    return "\n".join(out)


SPEC_REF = re.compile(r"（D-\d{3}(?:[、，, ]*D-\d{3})*）|（D-\d{3}、D-\d{3}）")


def doc_ref(path, heading, keys=None):
    sec = _section(path, heading)
    if keys:
        sec = _rows(sec, keys)
    if path.startswith("spec/"):                 # the Agent reads the standard itself, without decision numbers
        sec = SPEC_REF.sub("", sec)
    return scrub(sec)


DOC_RE = re.compile(r"\{\{doc:([^#}|]+)(?:#([^}|]+))?(?:\|([^}]+))?\}\}")


def scrub(doc):
    """a doc section as the Agent should read it: inline code asides removed; a paragraph whose first line points
    at developer material dropped together with the table right after it; other such lines dropped."""
    for pat, rep in INLINE:
        doc = pat.sub(rep, doc)
    out, drop_table = [], False
    for block in re.split(r"\n\s*\n", doc):
        first = block.lstrip().splitlines()[0] if block.strip() else ""
        if drop_table and first.startswith("|"):
            continue
        drop_table = False
        if DEV.search(first) and not first.startswith(("|", "-", "```")):
            drop_table = True
            continue
        lines = [ln for ln in block.splitlines() if not DEV.search(ln)]
        if any(l.strip() for l in lines):
            out.append("\n".join(lines))
    return "\n\n".join(out)


def _lines(paths, note=lambda p: ""):
    return "\n".join(f"  - `{show(p)}`{note(p)}" for p in paths) or "  - （没有）"


def ticket(ctx, n):
    t = (TICKETS / sorted(TICKETS.glob(f"t{n}_*.md"))[0].name).read_text()
    t = DOC_RE.sub(lambda m: doc_ref(m.group(1), m.group(2), m.group(3)), t)
    run = ctx.run
    v = {"run": show(run), "input": show(run / "input.md"), "tier": ctx.tier, "units": str(checks.units(ctx.text)),
         "energy": ctx.energy, "round": str(ctx.state["rounds"] + 1),
         "avoid": "、".join(ctx.card.get("avoid") or []) or "（卡里没写）", "concept": ctx.state.get("concept", ""),
         "returns": str(ctx.state["rounds"]), "max_returns": str(checks.MAX_RETURNS)}
    if ctx.branch:
        c = ctx.plan.get("concept") or {}
        v["concept_line"] = f"构思 {c.get('id')}（{c.get('grammar', '')}）：{c.get('picture', '')}"
    if n == 7:
        v["branches"] = "\n".join(f"  - 构思 {b}：`{show(ctx.run / 'c' / b)}`" for b in ctx.state.get("branches") or [])
        v["prompts"] = "\n\n".join(branch_prompt(ctx, b) for b in ctx.state.get("branches") or [])
    if n == 8:
        v.update(final_vars(ctx))
        v["root"] = str(ROOT)
        v["ticket"] = show(run / "tickets" / "t8.md")
    if n == 3:
        summ = ctx.state.get("search", {})
        def note(p):
            s = summ.get(p.name[:-len("_sheet.jpg")], {})
            bad = f"；没响应的库：{', '.join(s['errors'])}" if s.get("errors") else ""
            lost = f"；{s['thumbs_failed']} 格缩略图没载出来，空格子不能选" if s.get("thumbs_failed") else ""
            return (f"（{s.get('n', '?')} 个候选，其中 {s.get('sharp', 0)} 个程序量过长边 ≥{fetch.MIN_EDGE}px；"
                    f"已搜 {s.get('rounds', 1)}/{checks.MAX_SEARCH_ROUNDS} 轮{lost}{bad}）")
        v["sheets"] = _lines(sorted((run / "candidates").glob("*_sheet.jpg")), note)
    if n == 4:
        mats = [p for p in sorted((run / "materials").glob("*")) if p.suffix in (".jpg", ".png")
                and not re.search(r"_(orig|grid|cut_check)\.", p.name)]
        def note(p):
            W, H = Image.open(p).size
            extra = f"，抠图检查（深色底）`{show(p.with_name(p.stem.replace('_cut', '') + '_cut_check.jpg'))}`" if p.stem.endswith("_cut") else ""
            return f" {W}×{H}，网格图 `{show(p.with_name(p.stem + '_grid.jpg'))}`{extra}"
        v["materials"] = _lines(mats, note)
    if n == 5:
        st = kit.style()
        v["colours"] = "、".join(f'`"{k}"` = {st.get(src)}' for k, src in
                                (("accent", "accent_point"), ("line", "accent"), ("ink", "ink"), ("paper", "paper")) if st.get(src))
        d = run / "layout"
        v["cands"] = _lines(sorted(d.glob("cand[0-9].jpg")) + sorted(d.glob("cand[0-9][0-9].jpg"))) + \
            "\n- 你框的 key 画在素材上（核对框得对不对）：\n" + _lines(sorted(d.glob("key*.jpg")))
    if n == 6:
        v["crops"] = _lines(sorted((run / "out" / "crops").glob("*.jpg")), lambda p: f"（{CROP_LABELS.get(p.stem, p.stem)}）")
    for k, val in v.items():
        t = t.replace("{{" + k + "}}", val)
    return t


def goto(ctx, n, problems=(), head=None):
    ctx.state["step"] = n
    if n <= 4:                       # the layout spec may change: an old pick no longer means anything
        p = ctx.plan
        if "layout" in p:
            p["layout"].pop("pick_sig", None)
            ctx.save_plan(p)
    t = ticket(ctx, n)
    (ctx.run / "tickets").mkdir(exist_ok=True)
    (ctx.run / "tickets" / f"t{n}.md").write_text(t)
    ctx.log(f"ticket {n}")
    ctx.save()
    if problems:
        print(head or f"退回工单 {n}（{NAMES[n]}），原因：")
        for m in problems:
            print(f"  - {m}")
        print()
    print(t)


# ---------- the program's own steps (between tickets) ----------

def _images(ctx):
    """materials prepared in code (plan "images" or render "images": "prep.py:images"), if any."""
    from . import render as R
    p = ctx.plan
    ref = p.get("images") or (p.get("render") or {}).get("images")
    return R._images(ctx.run, {"images": ref}, kit.style()) if ref else None


def do_search(ctx):
    summ = fetch.search_slots(ctx.run / "plan.json", keep={m["slot"] for m in ctx.plan.get("materials") or []})
    ctx.state["search"] = summ
    empty = [s for s, v in summ.items() if v["n"] == 0]
    if empty:
        return [f"素材 {s} 一张候选都没搜到{('（没响应的库：' + ', '.join(summ[s]['errors']) + '）') if summ[s]['errors'] else ''}："
                f"换搜索词（作品名、作者、更宽泛的描述）或换库；库没响应多半是限流，原样再运行一次 next 也行" for s in empty], 2
    return [], None


def grid(src, dest, width=1100):
    """the material with a labelled pixel grid (labels are the material's own pixels), for marking keys."""
    im = Image.open(src)
    if im.mode == "RGBA":
        bg = Image.new("RGB", im.size, (40, 40, 40)); bg.paste(im, mask=im.getchannel("A")); im = bg
    im = im.convert("RGB"); W, H = im.size
    f = min(width / W, width / H)
    t = im.resize((max(1, int(W * f)), max(1, int(H * f))), Image.LANCZOS)
    d = ImageDraw.Draw(t)
    step = next(s for s in (50, 100, 200, 250, 500, 1000, 2000, 5000) if max(W, H) / s <= 14)
    font = L._font(18)
    for v in range(step, max(W, H), step):
        for horiz in (False, True):
            if (v >= H) if horiz else (v >= W):
                continue
            x = v * f
            line = [(0, x), (t.width, x)] if horiz else [(x, 0), (x, t.height)]
            d.line(line, fill=(255, 225, 0) if v % (step * 5) == 0 else (255, 255, 255), width=1)
            pos = (2, x + 2) if horiz else (x + 3, 2)
            d.rectangle([pos[0] - 1, pos[1] - 1, pos[0] + 9 * len(str(v)) + 3, pos[1] + 19], fill=(0, 0, 0))
            d.text(pos, str(v), fill=(255, 255, 255), font=font)
    t.save(dest, quality=88)


def do_more(ctx):
    """picks that ask for another search round (D-048): search, then hand ticket 3 back with the new sheets."""
    p = ctx.plan
    asks = [x for x in p.get("picks") or [] if x.get("more")]
    if not asks:
        return None
    srch = ctx.state.setdefault("search", {})
    mats = {m["slot"]: m for m in p.get("materials") or []}
    msgs = []
    for x in asks:
        s = x["slot"]
        sm = fetch.more(ctx.run, s, x["more"], sources=mats.get(s, {}).get("sources"))
        srch[s] = sm
        mats[s]["queries"] = list(mats[s].get("queries") or []) + list(x["more"])
        msgs.append(f"素材 {s}：第 {sm['rounds']} 轮搜了 {len(x['more'])} 个词，新加 {sm['added']} 个候选（编号接在后面，旧编号不变），"
                    f"现在 {sm['n']} 个，其中 {sm['sharp']} 个量过长边 ≥{fetch.MIN_EDGE}px")
        del x["more"]
    p["materials"] = list(mats.values())
    ctx.save_plan(p)
    ctx.log("search more")
    return msgs


def do_download(ctx):
    from .cutout import cutout
    more = do_more(ctx)
    if more:
        return more, 3
    p = ctx.plan
    run, M = ctx.run, ctx.run / "materials"
    M.mkdir(exist_ok=True)
    done = ctx.state.setdefault("downloaded", {})
    probs = []
    for x in p.get("picks") or []:
        if x.get("pick") is None:              # slot dropped in ticket 3
            continue
        s = x["slot"]
        ns = x["pick"] if isinstance(x["pick"], list) else [x["pick"]]
        names = [s] if len(ns) == 1 else [f"{s}_{k}" for k in range(len(ns))]
        if done.get(s) != ns or not all((M / f"{nm}_orig.jpg").exists() for nm in names):
            try:
                fetch.pick(run / "plan.json", [f"{s}={','.join(map(str, ns))}"])
            except Exception as e:
                probs.append(f"素材 {s} 下载失败（{type(e).__name__}: {str(e)[:120]}），换一张")
                continue
            for nm in names:
                shutil.move(M / f"{nm}.jpg", M / f"{nm}_orig.jpg")
            done[s] = ns
        for nm in names:
            im = Image.open(M / f"{nm}_orig.jpg").convert("RGB")
            cr = x.get("crop")
            if cr:
                w, h = im.size
                im = im.crop((int(cr[0] * w), int(cr[1] * h), int(cr[2] * w), int(cr[3] * h)))
            im.save(M / f"{nm}.jpg", quality=92)
            grid(M / f"{nm}.jpg", M / f"{nm}_grid.jpg")
            o = Image.open(M / f"{nm}_orig.jpg").size
            w = f"素材 {nm} 原图长边 {max(o)}px，不到 {fetch.MIN_EDGE}px"
            if max(o) < fetch.MIN_EDGE and w not in ctx.state["warnings"]:
                ctx.state["warnings"].append(w)
            if max(im.size) < 1500:
                ctx.state["warnings"].append(f"素材 {nm} 裁过以后只有 {im.size[0]}×{im.size[1]}，放大后可能糊")
            for old in (M / f"{nm}_cut.png", M / f"{nm}_cut_check.jpg", M / f"{nm}_cut_grid.jpg"):
                old.unlink(missing_ok=True)
            co = x.get("cutout")
            if co:
                kw = co if isinstance(co, dict) else {}
                c = cutout(im, **{k: kw[k] for k in ("tol", "holes", "erode") if k in kw})
                c.save(M / f"{nm}_cut.png")
                bg = Image.new("RGB", c.size, (28, 28, 30)); bg.paste(c, mask=c.getchannel("A"))
                bg.thumbnail((1100, 1100)); bg.save(M / f"{nm}_cut_check.jpg", quality=88)
                grid(M / f"{nm}_cut.png", M / f"{nm}_cut_grid.jpg")
    cred = run / "credits.json"
    if cred.exists():                 # note the crop next to the credit
        c = json.loads(cred.read_text())
        used = set()
        for x in p.get("picks") or []:
            if x.get("pick") is None:
                continue
            for nm in [k for k in c if k == x["slot"] or k.startswith(x["slot"] + "_")]:
                c[nm]["crop"] = x.get("crop")
                used.add(nm)
        c = {k: v for k, v in c.items() if k in used}     # a slot dropped or re-picked leaves no stale credit
        cred.write_text(json.dumps(c, ensure_ascii=False, indent=1))
    return probs, (3 if probs else None)


def do_layout(ctx):
    p = ctx.plan
    p["layout"].pop("pick_sig", None); p["layout"].pop("pick", None)
    ctx.save_plan(p)
    try:
        rows = L.sheet(ctx.run, images=_images(ctx))
    except Exception as e:
        return [f"算排版时出错：{type(e).__name__}: {str(e)[:300]}"], 4
    if not rows:
        why = json.loads((ctx.run / "layout" / "candidates.json").read_text()).get("none")
        head = "一种合格的排法都没有。下面是被刷掉的原因（次数是试过的排法里有几次因此不合格），按次数从多到少："
        return [head] + explain_zh(why), 4
    spec, lay = L.spec_from_plan(ctx.run, _images(ctx))
    for i, f in enumerate(spec["fields"]):
        if f.get("key"):
            L.key_sheet(f["img"], [f["key"]], ctx.run / "layout" / f"key{i}.jpg", width=900)
    return [], None


NORM_LABELS = {re.sub(r"[0-9.]+(px|x)", "N", k): v for k, v in CROP_LABELS.items()}
ZH = [  # layout's reasons (fields counted from 1 there) -> plain words, fields counted from 0 as in plan.json
    (r"field (\d+): (?:enlarged N|too soft at key_frac ([\d.]+)).*", lambda m: f"fields[{int(m[1]) - 1}] 要放大太多，会糊{'（key_frac ' + m[2] + '）' if m[2] else ''}：key_frac 调小，或换更大的图"),
    (r"field (\d+): (?:key N off its anchor|cannot reach a (\w+) anchor).*", lambda m: f"fields[{int(m[1]) - 1}] 的素材不够大，key 够不到{(' ' + m[2] + ' ') if m[2] else ''}锚点：删掉这个锚点，或把 key_frac 调小"),
    (r"field (\d+): seam cuts through the key", lambda m: f"接缝穿过 fields[{int(m[1]) - 1}] 的 key：key 框小一点，或换分割方向（竖长的素材适合左右分，横长的适合上下分）"),
    (r"field (\d+): key core runs off the picture", lambda m: f"fields[{int(m[1]) - 1}] 的 core 跑出了画面：core 框小一点，或换锚点"),
    (r"primary key under N", lambda m: "主体的 key 太小，缩略图上看不清：key_frac 调大"),
    (r"wechat_share_383: no window.*|wechat_N1: no window.*", lambda m: "公众号分享卡装不下主体的 core：分享卡是封面中间的正方形，边长等于 2.35:1 封面的高度（正方形画布上约为画布宽的 43%）。core 只框最关键的一小块"),
    (r"(\S+): no window holds the primary key's core", lambda m: f"{NORM_LABELS.get(m[1], m[1])} 的裁切装不下主体的 core：core 框小一点"),
    (r"(over|under): too soft at key_frac ([\d.]+)", lambda m: f"{'上层' if m[1] == 'over' else '下层'}素材要放大太多会糊（key_frac {m[2]}）：key_frac 调小"),
    (r"(over|under): cannot reach a (\w+) anchor.*", lambda m: f"{'上层' if m[1] == 'over' else '下层'}素材够不到 {m[2]} 锚点：删掉这个锚点或把 key_frac 调小"),
    (r"hole too small", lambda m: "洞太小"),
    (r"over key core inside the hole", lambda m: "上层的 core 落进了洞里（洞会把它挖掉）"),
    (r"under key core not inside the (hole|opening)", lambda m: "下层的 core 没露在洞口里"),
    (r"hinge outside the picture", lambda m: "铰链点在画面外"),
    (r"opening under (\d+)% of the width at ([+-]?[\d.]+) deg", lambda m: f"转 {m[2]}° 时开口不到画面宽的 {m[1]}%：转角加大，或换一块更大的纸"),
]


def explain_zh(why):
    """layout.explain's output summed over splits, each reason in plain words with a hint, most frequent first."""
    import collections
    tot = collections.Counter()
    for v in (why or {}).values():
        for r, n in list(v.get("rejected_by", [])) + list(v.get("placements_dropped", [])):
            tot[r] += n
    out = []
    for r, n in tot.most_common(8):
        for pat, f in ZH:
            m = re.fullmatch(pat, r)
            if m:
                r = f(m); break
        out.append(f"{r}（{n} 次）")
    return out or ["程序没说出原因：试试换结构"]


def do_render(ctx):
    from . import render as R
    try:
        R.render(ctx.run)
    except SystemExit as e:
        return [f"出图失败：{e}"], 5
    except Exception as e:
        tb = traceback.format_exc().strip().splitlines()
        return [f"出图失败：{type(e).__name__}: {e}", "出错位置：" + " / ".join(l.strip() for l in tb[-4:-1])], 5
    return [], None


def do_deliver(ctx):
    """a concept's picture is finished: its own report page (kept as the archive of the concepts not picked)."""
    from . import report
    report.write(ctx)
    return [], None


# ---------- the three concepts as branches ----------

def branches(ctx):
    return [Ctx(ctx.run / "c" / b) for b in ctx.state.get("branches") or [] if (ctx.run / "c" / b / "run.json").exists()]


def make_branches(ctx):
    """one folder per concept, each a run of its own that starts at ticket 3 (the search runs on its first next)."""
    p = ctx.plan
    root = ctx.run / "c"
    if root.exists():                       # ticket 2 was redone: the old concepts are archived, not mixed in
        shutil.move(root, ctx.run / f"c_old_{dt.datetime.now().strftime('%H%M%S')}")
    ids = []
    for c in p["concepts"]:
        b = root / c["id"]
        b.mkdir(parents=True)
        shutil.copy(ctx.run / "input.md", b / "input.md")
        shutil.copy(ctx.run / "card.json", b / "card.json")
        concept = {k: v for k, v in c.items() if k != "materials"}
        (b / "plan.json").write_text(json.dumps({"input": "input.md", "concept": concept, "materials": c["materials"]},
                                                ensure_ascii=False, indent=1))
        (b / "run.json").write_text(json.dumps({
            "id": f"{ctx.state['id']}/{c['id']}", "kind": "branch", "concept": c["id"], "tier": ctx.tier, "step": 3,
            "searched": False, "tries": {}, "gate_tries": {}, "rounds": 0, "warnings": [], "done": False, "stopped": None,
            "log": [{"t": now(), "event": "start"}]}, ensure_ascii=False, indent=1))
        ids.append(c["id"])
    ctx.state["branches"] = ids
    return [], None


def branch_prompt(ctx, b):
    run = show(ctx.run / "c" / b)
    return (f"构思 {b} 的 Agent（`model` 写 `opus`）：\n\n```\n在 {ROOT} 里，用拼贴封面工具（规矩见 docs/RUN.md 的「给 Agent 的规矩」）做构思 {b}："
            f"运行 python3 -m collage.run next {run}，照它打印的工单做，每张做完再运行同一条 next，"
            f"直到打印「构思 {b} 做完了」或「停下了」。只写 {run} 里的文件，不看别的构思的文件夹。"
            f"做完回报一行：做完了还是停下了，最后一次自查的结论。\n```")


def final_vars(ctx):
    """ticket 8 shows the fresh Agent only the text, spec ②, the teaching pictures and the finished pictures."""
    done = [b for b in branches(ctx) if b.state["done"]]
    pics = []
    for b in done:
        o = b.run / "out"
        pics.append(f"  - 构思 {b.state['concept']}：主图 `{show(o / 'preview.jpg')}`，信息流小图 `{show(o / 'crops' / 'feed_300px.jpg')}`")
    return {"pictures": "\n".join(pics), "ids": "、".join(b.state["concept"] for b in done),
            "teach": teach_list(), "final_json": show(ctx.run / "final.json"),
            "pics_json": ", ".join(f'"{b.state["concept"]}": {{...}}' for b in done)}


def teach_list():
    """the teaching set (spec ④ 4.2): pictures with the owner's words; the annotations once he has checked them."""
    T = ROOT / "eval" / "teach"
    idx = json.loads((T / "index.json").read_text())
    ann = T / "annotations.md"
    checked = ann.exists() and "状态：已核对" in ann.read_text()[:400]
    lines = [f"  {k}. `{show(T / x['img'])}`：{x['verdict']}。他的原话：{x['words']}" for k, x in enumerate(idx, 1)]
    tail = (f"\n\n每张图的逐项标注在 `{show(ann)}`，打分前先读。" if checked else "")
    return "\n".join(lines) + tail


# ---------- stopping (D-051) ----------

ADVICE = {"H1": "换一张许可清楚的素材（公有领域、CC0、CC BY 且有作者），或换一个素材库",
          "H2": "换掉带字、logo、水印的素材，或者把那一块裁掉",
          "H5": "把画出来代替物件的形状换成真实素材",
          "H7": "减到 5 块素材以内",
          "H8": "只留一个强调点",
          "H9": "再加一块素材；只想用一块，就写清它为什么自己就说完了论点、做了什么改变形状的加工"}


def stop(ctx, n, msgs):
    ctx.state["stopped"] = {"step": n, "gates": msgs, "t": now()}
    ctx.log("stopped")
    ctx.save()
    gates = sorted({m[:2] for m in msgs if re.match(r"H\d", m)})
    print(f"停下了：{ctx.name} 的第 {n} 步（{NAMES[n]}）有硬门槛改了 {MAX_GATE_FIXES} 次还过不了。")
    for m in msgs:
        print(f"  - {m}")
    print("可以怎么办：")
    for g in gates:
        print(f"  - {g}：{ADVICE.get(g, '换素材或换构思')}")
    if ctx.branch:
        print(f"\n这个构思不再往下做，只用另外的构思交图。把这段原样回报给分派你的 Agent。")
    deactivate(ctx)


# ---------- the active-run list the "done" hook reads ----------

ACTIVE = ROOT / "work" / ".active"


def _active():
    return [l for l in ACTIVE.read_text().splitlines() if l.strip()] if ACTIVE.exists() else []


def activate(ctx):
    ACTIVE.parent.mkdir(exist_ok=True)
    ACTIVE.write_text("\n".join(sorted(set(_active() + [str(ctx.run)]))) + "\n")


def deactivate(ctx):
    if ctx.branch:
        return
    left = [a for a in _active() if a != str(ctx.run)]
    if left:
        ACTIVE.write_text("\n".join(left) + "\n")
    else:
        ACTIVE.unlink(missing_ok=True)


# ---------- the main run's program steps ----------

def check_branches(ctx):
    left = [b for b in branches(ctx) if not (b.state["done"] or b.state.get("stopped"))]
    if left:
        return [("hard", f"{b.name} 还没做完（在工单 {b.state['step']}：{NAMES[b.state['step']]}）") for b in left]
    return []


def after_branches(ctx):
    if not any(b.state["done"] for b in branches(ctx)):
        stop(ctx, 7, [f"{b.name}：{'；'.join(b.state['stopped']['gates'])}" for b in branches(ctx)])
        return None, "stopped"
    return [], None


def check_final(ctx):
    return checks.final(ctx, [b.state["concept"] for b in branches(ctx) if b.state["done"]])


def deliver_main(ctx):
    from . import report
    f = json.loads((ctx.run / "final.json").read_text())
    src = ctx.run / "c" / f["pick"] / "out"
    out = ctx.run / "out"
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(src, out)
    report.write_main(ctx, branches(ctx), f)
    return [], None


STEPS = {1: (checks.card, None), 2: (checks.concepts, make_branches), 3: (checks.picks, do_download),
         4: (checks.layout_spec, do_layout), 5: (checks.render_spec, do_render), 6: (checks.review, do_deliver),
         7: (check_branches, after_branches), 8: (check_final, deliver_main)}
NEXT = {1: 2, 2: 7, 7: 8, 3: 4, 4: 5, 5: 6}
DOING = {2: "给三个构思各建一个文件夹", 3: "下载素材、记授权、裁切和抠图", 4: "算排版候选", 5: "出主图和各平台尺寸",
         6: "写这个构思的报告页", 7: "收齐三个构思", 8: "把选中的那张打包交付"}


# ---------- commands ----------

def cmd_start(args):
    rid = args[args.index("--id") + 1] if "--id" in args else None
    if "--text" in args:
        text = args[args.index("--text") + 1]
    else:
        files = [a for i, a in enumerate(args) if not a.startswith("--") and (i == 0 or args[i - 1] not in ("--id", "--text"))]
        if not files:
            raise SystemExit("start 需要一个文字文件，或者 --text \"...\"")
        text = pathlib.Path(files[0]).read_text()
    meta = {}
    if text.startswith("---"):                                  # YAML front matter: keep id and length_tier
        _, head, text = text.split("---", 2)
        meta = dict(re.findall(r"^(\w+):\s*(.+)$", head, re.M))
    text = text.strip() + "\n"
    rid = rid or meta.get("id") or "run-" + dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    run = ROOT / "work" / rid
    if run.exists():
        raise SystemExit(f"{show(run)} 已经存在：换一个 --id，或者用 next / redo 接着做")
    run.mkdir(parents=True)
    (run / "input.md").write_text(text)
    (run / "plan.json").write_text(json.dumps({"input": "input.md"}, ensure_ascii=False, indent=1))
    tr = meta.get("length_tier") or checks.tier(text)
    (run / "run.json").write_text(json.dumps({"id": rid, "kind": "main", "tier": tr, "step": 1, "tries": {}, "gate_tries": {},
                                               "rounds": 0, "warnings": [], "done": False, "stopped": None,
                                               "log": [{"t": now(), "event": "start"}]}, ensure_ascii=False, indent=1))
    ctx = Ctx(run)
    activate(ctx)
    print(f"新建 {show(run)}。先读懂文字、想三个画面；三个画面会各自做成成品，最后由一个新 Agent 挑一张。"
          f"每张工单做完运行 next，程序检查后给下一张。\n")
    goto(ctx, 1)


def finish_branch(ctx):
    st = ctx.state
    st["done"] = True
    ctx.log("done")
    ctx.save()
    print(f"\n构思 {st['concept']} 做完了。主图 {show(ctx.run / 'out' / 'preview.jpg')}，报告 {show(ctx.run / 'out' / 'report.html')}。")
    if st["warnings"]:
        print("记了这些警告：\n" + "\n".join(f"  - {w}" for w in st["warnings"]))


def finish_main(ctx):
    st = ctx.state
    st["done"] = True
    ctx.log("done")
    ctx.save()
    deactivate(ctx)
    f = json.loads((ctx.run / "final.json").read_text())
    print(f"\n做完了。终审挑了构思 {f['pick']}。交付在 {show(ctx.run / 'out')}：主图 master.png、crops/ 里的各平台尺寸、"
          f"CREDITS.md（素材出处）、report.html（报告页，三个构思和终审的判断都在里面）。把报告页给用户看。")


def cmd_next(run):
    ctx = Ctx(run)
    st = ctx.state
    if st.get("stopped"):
        print(f"{ctx.name} 已经停下了：{'；'.join(st['stopped']['gates'])}")
        return 1
    if st["done"]:
        print(f"{ctx.name} 已经做完了。交付在 {show(ctx.run / 'out')}")
        return 0
    if ctx.branch and not st.get("searched"):           # a concept's first next: search its materials
        print(f"构思 {st['concept']}：去素材库搜候选……", flush=True)
        probs, back = do_search(ctx)
        if probs:
            st["searched"] = False
            ctx.save()
            print("\n".join(f"  - {m}" for m in probs))
            print(f"\n这个构思的素材清单在 {show(ctx.run / 'plan.json')} 的 materials：改搜索词以后再运行 next。")
            return 1
        st["searched"] = True
        ctx.log("searched")
        goto(ctx, 3)
        return 0
    n = st["step"]
    check, after = STEPS[n]
    probs = check(ctx)
    hard = [m for lv, m in probs if lv == "hard"]
    gate = [m for lv, m in probs if lv == "gate"]
    rule = [m for lv, m in probs if lv == "rule"]
    tries = st["tries"].get(str(n), 0)
    if gate:
        gt = st.setdefault("gate_tries", {})
        gt[str(n)] = gt.get(str(n), 0) + 1
        if gt[str(n)] > MAX_GATE_FIXES:
            stop(ctx, n, gate)
            return 1
    if n == 7 and hard:                                   # waiting for the concepts is not a failed try
        print("还不能终审：\n" + "\n".join(f"  - {m}" for m in hard))
        print(f"\n等三个构思都回报「做完了」或「停下了」，再运行 python3 -m collage.run next {show(ctx.run)}")
        return 1
    if hard or gate or (rule and tries < 2):
        st["tries"][str(n)] = tries + 1
        ctx.log(f"check {n} failed: {len(hard)} hard, {len(gate)} gate, {len(rule)} rule")
        ctx.save()
        print(f"工单 {n}（{NAMES[n]}）没通过验收：")
        for m in gate + hard + rule:
            print(f"  - {m}")
        if gate:
            left = MAX_GATE_FIXES - st["gate_tries"][str(n)] + 1
            print(f"\n硬门槛没过：还能再改 {left} 次，改 {MAX_GATE_FIXES} 次还过不了就停下。")
        elif rule:
            print(f"\n只剩规则问题：再被拦 {2 - tries} 次以后会放行，记为警告写进报告。")
        print(f"\n改好以后再运行 python3 -m collage.run next {show(ctx.run)}（工单原文：{show(ctx.run / 'tickets' / f't{n}.md')}）")
        return 1
    st["warnings"] += [f"工单 {n}：{m}" for m in rule]
    st["tries"][str(n)] = 0
    st.setdefault("gate_tries", {})[str(n)] = 0
    ctx.log(f"step {n} passed")
    if n == 6:
        rv = ctx.plan["review"]
        v = rv["verdict"]
        if v.startswith("redo") and st["rounds"] < checks.MAX_RETURNS:
            st["rounds"] += 1
            goto(ctx, int(v.split(":")[1]), [f"自查第 {st['rounds']} 次退回（{v}）：{'；'.join(rv.get('problems') or [])}"])
            return 0
        bad = checks.passline(rv.get("gates") or {}, rv.get("scores") or {}, rv.get("sentences") or {})
        eye = [k for k in checks.EYE_GATES if k in bad]
        if eye:                                           # D-051: a gate still failing after the returns stops the concept
            stop(ctx, 6, [f"{k} 自查说没过：{(rv['gates'][k] or {}).get('note') or '没写原因'}" for k in eye])
            return 1
        if bad:                                           # D-037: delivered, with what failed written down
            st["warnings"].append(f"自查退回 {st['rounds']} 次以后仍没过合格线：{'、'.join(bad)}")
    if after:
        print(f"工单 {n} 通过。程序接着做：{DOING[n]}……", flush=True)
        probs2, back = after(ctx)
        if back == "stopped":
            return 1
        if probs2:
            ctx.log(f"program after {n} failed")
            goto(ctx, back, probs2, head=("又搜了一轮：" if n == 3 and back == 3 and ctx.state["log"][-2]["event"] == "search more" else None))
            return 1
    else:
        print(f"工单 {n} 通过。")
    if n == 6:
        finish_branch(ctx)
        return 0
    if n == 8:
        finish_main(ctx)
        return 0
    print()
    goto(ctx, NEXT[n])
    return 0


def cmd_status(run):
    ctx = Ctx(run)
    st = ctx.state
    def line(c):
        s = c.state
        where = "做完了" if s["done"] else ("停下了" if s.get("stopped") else f"在工单 {s['step']}（{NAMES[s['step']]}）")
        return f"{c.name}：{where}，自查退回 {s['rounds']} 次，警告 {len(s['warnings'])} 条"
    print(line(ctx))
    for w in st["warnings"]:
        print("  -", w)
    if not ctx.branch:
        for b in branches(ctx):
            print("  " + line(b))


def cmd_redo(run, n):
    ctx = Ctx(run)
    n = int(n)
    allowed = BRANCH_STEPS if ctx.branch else (1, 2, 8)
    if n not in allowed:
        raise SystemExit(f"{'构思文件夹' if ctx.branch else '主文件夹'}里能回到的工单是 {list(allowed)}")
    ctx.state["done"] = False
    ctx.state["stopped"] = None
    ctx.state["tries"][str(n)] = 0
    ctx.state.setdefault("gate_tries", {})[str(n)] = 0
    if not ctx.branch:
        activate(ctx)
    goto(ctx, n, [f"按要求回到工单 {n}，之前写的内容都还在，改要改的部分" +
                  ("；三个构思会重新建文件夹，旧的存档" if n <= 2 and not ctx.branch else "")])


def cmd_gate():
    """the "done" hook (D-061; .claude/settings.json, Stop): block the end of the turn while an active run is
    neither done nor stopped. After 5 blocks with nothing changed in the run, let the turn end and note it
    (so a stuck Agent does not loop forever; my proposal)."""
    try:
        json.loads(sys.stdin.read() or "{}")
    except Exception:
        pass
    open_runs = []
    for a in _active():
        r = pathlib.Path(a)
        if not (r / "run.json").exists():
            continue
        ctx = Ctx(r)
        st = ctx.state
        if st["done"] or st.get("stopped"):
            continue
        sig = len(st["log"]) + sum(len(b.state["log"]) for b in branches(ctx))
        h = st.setdefault("hook", {"sig": None, "blocks": 0})
        h["blocks"] = h["blocks"] + 1 if h["sig"] == sig else 1
        h["sig"] = sig
        if h["blocks"] > 5:
            w = "「做完了」钩子连续拦了 5 次，运行没有进展，放行了"
            if w not in st["warnings"]:
                st["warnings"].append(w)
            ctx.save()
            continue
        ctx.save()
        n = st["step"]
        open_runs.append(f"{show(r)} 还在工单 {n}（{NAMES[n]}）。照工单做完，运行 python3 -m collage.run next {show(r)}；"
                         f"做不下去时，同一处硬门槛改 {MAX_GATE_FIXES} 次还过不了，程序会自己停下并说明")
    if open_runs:
        print("还没做完，不能结束：\n" + "\n".join(open_runs), file=sys.stderr)
        return 2
    return 0


def cmd_check_docs():
    """every {{doc:path#heading|rows}} in the tickets resolves (D-045)."""
    bad = []
    for t in sorted(TICKETS.glob("t*.md")):
        for m in DOC_RE.finditer(t.read_text()):
            try:
                if not doc_ref(m.group(1), m.group(2), m.group(3)).strip():
                    bad.append(f"{t.name}: {m.group(0)} 是空的")
            except Exception as e:
                bad.append(f"{t.name}: {m.group(0)} 断了（{e}）")
    print("\n".join(bad) or "工单里的引用都找得到。")
    return 1 if bad else 0


def main(argv):
    if not argv or argv[0] not in ("start", "next", "status", "redo", "gate", "check-docs"):
        print(__doc__)
        return 2
    c, rest = argv[0], argv[1:]
    if c == "start":
        return cmd_start(rest)
    if c == "next":
        return cmd_next(rest[0])
    if c == "status":
        return cmd_status(rest[0])
    if c == "gate":
        return cmd_gate()
    if c == "check-docs":
        return cmd_check_docs()
    return cmd_redo(rest[0], rest[1])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]) or 0)
