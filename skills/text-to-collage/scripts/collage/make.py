"""One abstract collage from a text, in three tickets (references/ABSTRACT.md).

  python3 <skill>/scripts/run.py start <text file> [--id name]      (or: start --text "..." --id name)
  python3 <skill>/scripts/run.py next <name>                         check what the Agent wrote, do the next step
  python3 <skill>/scripts/run.py status <name>
  python3 <skill>/scripts/run.py render <design.json> [--out dir]    draw a design directly, no Agent (all sizes)
  python3 <skill>/scripts/run.py demo                                draw the bundled examples: checks the install
  python3 <skill>/scripts/run.py skeletons                           rebuild references/COMPOSITIONS.md and the layout diagrams
  python3 <skill>/scripts/run.py weights <run folders>               refit how much each prototype is favoured in the draw
  python3 <skill>/scripts/run.py gate                                the "done" hook

<skill> is the folder this program lives in (SKILL.md, scripts/, references/, examples/). It reads its own files from
there. What it makes goes into the folder the command is run from: <project>/text-to-collage/<name>/.

Three tickets, in the order someone making a collage works: read the text, list the compositions in the library
(scripts/collage/skeletons/) that can carry the relation the text is about (the program draws one of them; layouts that are seldom listed get a larger chance)
and say what to look for; look at what
the open collections gave and make ONE picture on that composition; step back, look at it, revise at most twice.
The Agent decides everything about the picture; the program searches, draws, checks what can be measured
(sizes, sharpness, licences, the countable rules) and writes the report.
"""
import base64, datetime as dt, html, io, json, os, pathlib, random, re, secrets, shlex, shutil, sys, time
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from .abstract import compose as C, quality as Q, surfaces as S
from . import diagram as DG

PKG = pathlib.Path(__file__).resolve().parent
HOME = PKG.parent.parent          # the skill folder: SKILL.md, scripts/, references/, examples/. Read from, never written to by a run
REF = HOME / "references"         # what the Agent reads: ABSTRACT.md, COMPOSITIONS.md, the layout diagrams
EXAMPLES = HOME / "examples" / "abstract"
BASE = pathlib.Path(os.environ.get("TEXT_TO_COLLAGE_DIR") or pathlib.Path.cwd()).resolve()   # the user's project: where the command is run
WORK = BASE / "text-to-collage"   # everything a run makes lands here, one folder per picture
TICKETS = PKG / "tickets"
SKEL = PKG / "skeletons"      # what the Agent reads of each prototype: words only
WEIGHTS = SKEL / "weights.json"   # how much each prototype is favoured: {"point": {...}, "draw": {...}}; 1 where nothing is written
LINES = SKEL / "lines.npz"    # per prototype, where the lines of its drawn example are (see structure()); no design is shipped
SKETCHES = WORK / "sketches"  # the drawn examples themselves: kept out of the repository, so no Agent can copy one
ACTIVE = WORK / ".active_make"
LIMIT_MIN = 8                 # one picture should take no longer than this
PREVIEW = 1000
CAND_MIN, CAND_MAX = 2, 4     # candidate compositions the Agent lists; the program draws one, by weight
POINT_N = 2                   # prototypes the program points at in ticket 1 ("can this one carry the text?")
WEIGHT_CAP = 6                # the largest weight a prototype may get when weights are fitted (the smallest is 1)
FIELDS_MAX = 5                # sheets in one picture; a prototype whose layout needs more says so in its file ("fields_max")
MAX_FIX = 3                   # tries at one step before the run stops and says why
MAX_MORE = 1                  # extra rounds of searching the Agent may ask for while composing
MAX_REVISE = 2                # times the Agent may redo the picture after stepping back
GREY_MAX = 0.75                   # above this share of black, white and grey the picture gets a reminder (not a stop)
BLANK_MAX, GRID_MAX = 0.35, 0.2   # above this share of the picture, blank paper / grid paper stops the picture
MATERIALS = ("paper", "card", "linen", "stone", "marble")   # drawn sheets that imitate a material
SIM_MAX = 0.0395                  # a drawn sheet showing more texture than this reads as a real material (see texture_of)
SIM_SHARE = 0.15                  # a real picture may lie on such a sheet with no more than this much of itself
ORDER_MIN = 0.03                  # a thing the prototype says is covered counts as lying on top when this much of it does
SUBJECT_MIN = 0.4                 # the subject spans this much of the picture's width or height, or runs off an edge
ENERGY = ("calm", "tense", "wild")
MOTION_FX = ("zoom_blur", "streak", "swirl", "chroma", "rays")
RESHAPE_FX = ("zoom_blur", "streak", "swirl", "rays", "bloom", "glow")   # what changes the shape of a single piece of material
SHAPES = ("circle", "arc", "rect", "band", "wedge", "wave", "spiral", "path", "polygon", "repeat", "group", "grid", "trail")
STYLES = ("solid", "outline", "dashed", "dotted", "ghost", "hatch", "glow", "broken", "emboss", "cut", "none")
EDGES = ("clean", "flush", "torn", "reeded", "halftone", "warp")
MIX_ZH = {"drawn": "全部程序画", "mixed": "真实素材和程序画的表面混用", "found": "以真实素材为主"}


def now():
    return dt.datetime.now().isoformat(timespec="seconds")


class Run:
    def __init__(self, name):
        p = pathlib.Path(name)
        self.dir = p if p.is_absolute() else BASE / p if len(p.parts) > 1 and (BASE / p).exists() else WORK / p.name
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
        return shown(p)


def shown(p):
    """a path the way the Agent should type it: from the project folder when it lies inside it, else in full."""
    p = pathlib.Path(p)
    for q in (p, p.resolve()):
        try:
            return str(q.relative_to(BASE))
        except ValueError:
            pass
    return str(p)


def cmd_line():
    """the command that runs this program, as the Agent should type it from the project folder."""
    return "python3 " + shlex.quote(shown(HOME / "scripts" / "run.py"))


def skeletons():
    """the composition library: {id: skeleton}. One file per skeleton; adding a file adds a skeleton."""
    return {x["id"]: x for x in (json.loads(f.read_text()) for f in sorted(SKEL.glob("k*.json")))}


def lines_of(sid):
    """where the lines of a prototype's layout diagram are (an array), or None."""
    if not LINES.exists():
        return None
    with np.load(LINES) as z:
        return z[sid].astype(np.float32) if sid in z.files else None


def letters_of(sk):
    """the region letters a prototype names (A, B, C ...), read from its layer texts."""
    return sorted(set(re.findall(r"[A-Z]", "".join(sk.get("layers") or []))))


def order_lines(sk):
    """the layers of a prototype in words, bottom first: what is on each, what it covers, what covers it. This text,
    not the diagram, is what fixes which layer lies over which."""
    order, texts = sk.get("order") or [], sk.get("layers") or []
    sp = lambda x: (" " if x[:1].isascii() and x[:1].isalnum() else "") + x
    L = []
    for n, (o, text) in enumerate(zip(order, texts), 1):
        where = "（最底下）" if n == 1 else "（最上面）" if n == len(order) else ""
        covers = "；".join(sp(c["say"]).strip() for c in o.get("covers") or []) or "没有，它在最底下"
        over = ["{}（第 {} 层）盖住{}".format(u["label"], m, sp(c["say"]))
                for m, u in enumerate(order[n:], n + 1) for c in u.get("covers") or [] if set(c["of"]) & set(o["names"])]
        L += [f"{n}. {where}{text}",
              f"   - 这一层盖住：{covers}。",
              f"   - 盖住这一层的：{'；'.join(over) if over else '没有，它在最上面' if n == len(order) else '没有'}。"]
        if o.get("within"):
            L.append(f"   - 这一层里面：{o['within']}")
        elif len(o["names"]) > 1:
            L.append(f"   - 这一层里面：{'、'.join(o['names'])} 互不遮挡。")
    if sk.get("write"):
        L += ["", f"写进设计：{sk['write']}"]
    return L


def ticket(name, **vars):
    t = (TICKETS / name).read_text()
    vars = {"cmd": cmd_line(), "ref": shown(REF), "lang_note": "", **vars}
    for k, v in vars.items():
        t = t.replace("{{" + k + "}}", str(v))
    return t


# ---------- checking a design ----------

def check_card(card):
    P = []
    if not isinstance(card, dict):
        return ["brief.json 里要有 card（一个对象）"]
    for k, hint in (("type", "argument / news / word 三选一"), ("aim", "一句话：画面对准原文的哪一点"),
                    ("relation", "这一点里的关系，一句话：什么和什么，谁在变、怎么变"), ("mood", "原文的语气"), ("energy", "calm / tense / wild")):
        if not str(card.get(k, "")).strip():
            P.append(f"card.{k} 没写（{hint}）")
    if card.get("type") and card["type"] not in ("argument", "news", "word"):
        P.append("card.type 只能是 argument（有论点）、news（资讯）、word（单字或口号）")
    if card.get("energy") and card["energy"] not in ENERGY:
        P.append("card.energy 只能是 calm、tense、wild")
    return P


def weights(kind):
    """{prototype id: weight}. "point": how often the program points at a prototype in ticket 1; "draw": its weight
    when one of the candidates is drawn. Layouts that Agents seldom list carry more, so that over many texts every
    prototype is used about as often. No file, or a prototype not in it: 1."""
    w = (json.loads(WEIGHTS.read_text()).get(kind) or {}) if WEIGHTS.exists() else {}
    return {sid: max(float(w.get(sid, 1)), 1e-6) for sid in skeletons()}


def point_at(seed):
    """the prototypes ticket 1 asks the Agent to try on the text before it looks for its own: POINT_N different
    ones, drawn by weight. The Agent may turn one down (brief.json `passed`), so this widens what is considered and
    forces nothing."""
    w, rnd, out = weights("point"), random.Random(f"{seed}:point"), []
    while len(out) < min(POINT_N, len(w)):
        ids = [k for k in w if k not in out]
        out.append(rnd.choices(ids, weights=[w[k] for k in ids])[0])
    return out


def chances(ids, w):
    t = sum(w.get(i, 1) for i in ids)
    return {i: w.get(i, 1) / t for i in ids}


def fit_weights(lists, ids, cap=WEIGHT_CAP):
    """draw weights under which, over these candidate lists, every prototype is expected to be drawn about equally
    often. The smallest weight is 1 and none is above `cap`: a prototype that is almost never listed cannot be
    evened out by weight alone. Returns (weights, expected draws per prototype)."""
    def expected(w):
        e = dict.fromkeys(ids, 0.0)
        for l in lists:
            for i, p in chances(l, w).items():
                e[i] += p
        return e
    w, target = dict.fromkeys(ids, 1.0), len(lists) / len(ids)
    for _ in range(600):
        e = expected(w)
        w = {i: w[i] * (target / e[i]) ** 0.5 if e[i] else float(cap) for i in ids}
        low = min(w.values())
        w = {i: min(v / low, cap) for i, v in w.items()}
    w = {i: round(v, 2) for i, v in w.items()}
    return w, expected(w)


def draw_skeleton(run, brief):
    """one of the candidates, drawn by weight (see weights()). The seed is made when the run starts and kept in
    make.json, so the same run always draws the same one. The result is written into brief.json as `skeleton`."""
    cs, seed = brief["candidates"], run.state.setdefault("seed", secrets.randbelow(2 ** 32))
    ch = chances([c["id"] for c in cs], weights("draw"))
    c = random.Random(f"{seed}:{len(cs)}").choices(cs, weights=[ch[x["id"]] for x in cs])[0]
    brief["skeleton"] = {"id": c["id"], "why": c["how"], "drawn_from": [x["id"] for x in cs],
                         "chances": {i: round(p, 2) for i, p in ch.items()}, "seed": seed}
    (run.dir / "brief.json").write_text(json.dumps(brief, ensure_ascii=False, indent=1))
    return brief["skeleton"]


def lang_of(text):
    """"zh" when the text is written in Chinese, otherwise "en": what the user reads (report page, credits, the
    closing messages) follows the language of the text they gave."""
    letters = [c for c in text if c.isalpha()]
    cjk = sum(1 for c in letters if "\u4e00" <= c <= "\u9fff")
    return "zh" if letters and cjk / len(letters) >= 0.1 else "en"


LANG_NOTE = ("**The text is in English, so the user reads English.** Every sentence you write for a person in this ticket's file "
             "(aim, relation, mood, how, why, letters, fit, idea, seen and the like) is written in English. Keys, ids and codes stay as they are. Where a ticket asks for 「不用」, write 'not used' and the reason.\n\n")


def real_count(d):
    return sum(1 for f in d.get("fields") or [] if f.get("surface") == "photo")


def mix_of(d):
    """what the picture is made of, counted: drawn (no real material), found (mostly real), mixed."""
    n, total = real_count(d), len(d.get("fields") or [])
    return "drawn" if n == 0 else "found" if n >= 2 and total - n <= 1 else "mixed"


def check_brief(brief, pointed=()):
    P = check_card(brief.get("card"))
    lib, cs = skeletons(), brief.get("candidates")
    if not isinstance(cs, list) or not all(isinstance(c, dict) for c in cs) or not CAND_MIN <= len(cs) <= CAND_MAX:
        P.append(f"candidates 写 {CAND_MIN}–{CAND_MAX} 个候选构图：每个 {{\"id\": \"k02\", \"how\": \"原文那一点放进这个布局怎么摆\"}}；"
                 "摆得出原文那一点的都算，程序在里面抽一个")
    else:
        ids = [c.get("id") for c in cs]
        if any(i not in lib for i in ids):
            P.append("candidates 里的 id 写构图库里的编号（" + " ".join(lib) + f"，见 {shown(REF / 'COMPOSITIONS.md')}）")
        elif len(set(ids)) != len(ids):
            P.append("candidates 里有重复的编号：每个候选是一个不同的构图")
        elif not all(str(c.get("how", "")).strip() for c in cs):
            P.append("每个候选都写 how：原文那一点放进这个布局怎么摆（哪个区域大概是什么），哪里摆不出来也照实写")
        ps = {x.get("id"): str(x.get("why", "")).strip() for x in brief.get("passed") or [] if isinstance(x, dict)}
        for sid in pointed:
            if sid not in ids and not ps.get(sid):
                P.append(f"程序点的 {sid} 还没有交代：摆得出原文那一点就列进 candidates；摆不出就在 passed 里写 "
                         f"{{\"id\": \"{sid}\", \"why\": \"为什么摆不出\"}}")
    S_ = brief.get("searches")
    if not isinstance(S_, list) or not 4 <= len(S_) <= 12:
        return P + ["searches 写 4–12 条：你想摊开来看的素材，每条 {\"id\": \"s1\", \"query\": \"英文检索词\", \"why\": \"为什么想看它\"}"]
    ids = [x.get("id") for x in S_ if isinstance(x, dict)]
    if len(ids) != len(S_) or len(set(ids)) != len(ids) or not all(isinstance(i, str) and re.fullmatch(r"[a-z0-9]+", i) for i in ids):
        P.append("searches 每条要有不重复的 id（小写字母和数字，如 s1、s2）")
    for x in S_:
        if isinstance(x, dict) and not str(x.get("query", "")).strip():
            P.append(f"searches 的 {x.get('id')} 没写 query")
    return P


def check_design(d, card, searched=None, fmax=FIELDS_MAX):
    """what can be told from the design alone; returns (problems, reminders)."""
    P, R = [], []
    did = d.get("id", "?")
    for k in ("idea", "palette", "fields"):
        if not d.get(k):
            P.append(f"{did}：缺 {k}")
    if not isinstance(d.get("forms") or [], list):
        P.append(f"{did}：forms 写成一个列表（没有形就写 []）")
    if P:
        return P, R
    d["forms"] = d.get("forms") or []
    F = d["fields"]
    if not 1 <= len(F) <= fmax:
        P.append(f"{did}：要 1–{fmax} 块（现在 {len(F)} 块）。块再多画面就碎了")
    kinds = []
    for i, f in enumerate(F):
        s = f.get("surface")
        if s not in S.SURFACES:
            P.append(f"{did} 第 {i} 块：不认识的表面 {s!r}，可用：{' '.join(sorted(S.SURFACES))}")
            continue
        if s == "photo" and not f.get("file"):
            n = (searched or {}).get(f.get("from"))
            if n is None:
                P.append(f"{did} 第 {i} 块：真实素材要写 from（你看过的那张候选表的 id：{' '.join(searched or {}) or '还没有'}）和 pick（表上的编号）")
            elif not (isinstance(f.get("pick"), int) and 0 <= f["pick"] < n):
                P.append(f"{did} 第 {i} 块：{f.get('from')} 这张表上没有 {f.get('pick')!r} 号（只有 0–{n - 1}）")
        e = f.get("edge", "clean")
        e = e.get("type", "clean") if isinstance(e, dict) else e
        if e not in EDGES:
            P.append(f"{did} 第 {i} 块：不认识的边 {e!r}，可用：{' '.join(EDGES)}")
        kinds.append(f"photo:{f.get('from')}:{f.get('pick')}:{f.get('file', '')}" if s == "photo" else s)
    if len(set(kinds)) < 2 and len(F) >= 2:
        P.append(f"{did}：各块用的是同一种表面。至少两种不同的表面（或一块真实素材加一种表面）")
    for k, fm in enumerate(d["forms"]):
        if fm.get("shape") not in SHAPES:
            P.append(f"{did} 第 {k} 个形：不认识 {fm.get('shape')!r}，可用：{' '.join(SHAPES)}")
        sts = fm.get("states")
        sts = list(sts.values()) if isinstance(sts, dict) else (sts or [])
        for st in sts + ([fm["state"]] if fm.get("state") else []):
            if st and st.get("style", "solid") not in STYLES:
                P.append(f"{did} 第 {k} 个形：不认识的状态 {st.get('style')!r}，可用：{' '.join(STYLES)}")
    if len(d["forms"]) > 4:
        P.append(f"{did}：形最多 4 个（现在 {len(d['forms'])} 个）。再多就成了密密麻麻的小记号")
    sub = d.get("subject")
    ok = isinstance(sub, dict) and (sub.get("fields") or sub.get("forms")) and all(
        isinstance(v, list) and all(isinstance(i, int) and 0 <= i < n for i in v)
        for v, n in ((sub.get("fields") or [], len(F)), (sub.get("forms") or [], len(d["forms"]))))
    if not ok:
        P.append(f"{did}：写 subject：这张图的主体是 fields 里的第几块、forms 里的第几个形，都从 0 数，如 {{\"fields\": [1, 2]}}、"
                 f"{{\"forms\": [0]}} 或两样都写（同一样东西出现几次的都写；现在有 {len(F)} 块、{len(d['forms'])} 个形）")
    acc = d.get("accent")
    if isinstance(acc, list):
        P.append(f"{did}：点睛色只能有一处（accent 写成一个对象，不是列表）")
    used = json.dumps([d["forms"], d.get("fields")])
    if acc and '"accent"' in used.replace('"accent":', ""):
        P.append(f"{did}：点睛色只能出现在 accent 那一处，形和表面不要再用 accent 这个颜色")
    fxs = [e.get("fx") for e in d.get("fx") or []]
    if card.get("energy") == "calm" and any(x in MOTION_FX for x in fxs):
        P.append(f"{did}：card.energy 是 calm，不用 {'、'.join(x for x in fxs if x in MOTION_FX)}（这些是给 tense、wild 的）")
    opens = any((st or {}).get("style") == "cut" and ((st or {}).get("shows") or {}).get("surface") == "photo"
                for fm in d["forms"] for st in ((list(fm["states"].values()) if isinstance(fm.get("states"), dict) else (fm.get("states") or [])) + [fm.get("state")]))
    if len(F) == 1 and F[0].get("surface") != "photo" and not opens and not any(x in RESHAPE_FX for x in fxs):
        P.append(f"{did}：整张图只有一块画出来的底，上面只有形、线和点，没有任何真实素材。这不算拼贴：拼进一样真实素材，"
                 "或者再拼一块不同的表面，让两块放在一起说出原文那一点")
    elif len(F) == 1 and not any(x in RESHAPE_FX for x in fxs):
        R.append(f"{did}：整张图只有一块素材，也没有改变它形状的加工。一块素材上只加线和点不算拼贴：拼进第二块（画出来的表面也算），"
                 "或者确认这块素材自己就说完了原文那一点，并对它做改变形状的加工")
    if card.get("energy") == "wild" and not any(x in MOTION_FX or x in ("glow", "bloom") for x in fxs):
        R.append(f"{did}：card.energy 是 wild，但没有任何光效或运动；野 = 大胆的光和运动")
    return P, R


def grey_share(img):
    """how much of a picture is black, white or grey: the share of pixels with next to no colour in them."""
    a = np.asarray(img.convert("RGB").resize((300, 300)), np.float32) / 255
    return round(float(((a.max(2) - a.min(2)) < 0.08).mean()), 3)


def texture_of(field, pal):
    """how much a drawn sheet shows as a material, as the eye gets it in the finished picture: the fine light-and-dark
    of the sheet at full size with the grain on. Measured on the picture this rule came from: a dark card 0.037 (fine
    under a real picture), a mid-grey card 0.042 and woven cloth 0.058 (both read as real materials); a flat card
    0.021-0.032 at any tone."""
    spec = C._resolve({k: v for k, v in field.items() if k not in C.FIELD_KEYS}, pal)
    a = np.asarray(C.film(C._im(S.make(spec, 600, 600, 1.0, 7)), 1.0, 7), np.float32) / 255
    lum = a.mean(2)
    return float((lum - S._blur(lum, 3)).std())


def _unused(text):
    return str(text or "").strip().lower().startswith(("不用", "not used", "unused"))


def _where(d, proto, letters):
    """(the letters in use, design.where) for a prototype."""
    return [k for k in letters_of(proto) if not _unused((letters or {}).get(k))], d.get("where")


def check_where(d, proto, letters):
    """design.where says, for every region letter of the prototype, which entries of the design it is: without it the
    program cannot tell which sheet is A and which is D, and so cannot check which lies over which."""
    did, P = d["id"], []
    need, w = _where(d, proto, letters)
    sizes = (("fields", len(d["fields"])), ("forms", len(d.get("forms") or [])), ("shows", len(d.get("forms") or [])), ("fx", len(d.get("fx") or [])))
    how = ("每个字母写它是 fields 里的第几块、forms 里的第几个形（都从 0 数，同一样东西出现几次的都写），如 "
           '{"A": {"fields": [0]}, "D": {"fields": [1, 3]}, "E": {"forms": [0]}}；它是 cut 的口里露出来的东西，写 {"shows": [那几个形的序号]}；'
           '它是 fx 里的一道光，写 {"fx": [序号]}。letters 里写了「不用」的字母不用写')
    if not isinstance(w, dict) or any(k not in w for k in need):
        return [f"{did}：写 where：{proto['id']} 的 {'、'.join(need)} 各是设计里的哪几项。{how}"]
    for k in need:
        e = w[k]
        if not (isinstance(e, dict) and any(e.get(x) for x, _ in sizes) and all(
                isinstance(e.get(x) or [], list) and all(isinstance(i, int) and not isinstance(i, bool) and 0 <= i < n for i in e.get(x) or [])
                for x, n in sizes)):
            P.append(f"{did}：where 里 {k} 写得不对（现在有 {sizes[0][1]} 块、{sizes[1][1]} 个形、{sizes[3][1]} 个 fx）。{how}")
    if P:
        return P
    for kind in ("fields", "forms"):
        seen = {}
        for k in need:
            for i in w[k].get(kind) or []:
                if i in seen:
                    P.append(f"{did}：where 里 {seen[i]} 和 {k} 都写了 {kind} 的第 {i} 项。不同的字母是不同的东西，一项只属于一个字母")
                seen[i] = k
    for k in need:
        for i in w[k].get("shows") or []:
            fm = d["forms"][i]
            sts = fm.get("states")
            sts = (list(sts.values()) if isinstance(sts, dict) else list(sts or [])) + [fm.get("state")]
            if not any(isinstance(st, dict) and st.get("style") == "cut" and st.get("shows") for st in sts):
                P.append(f"{did}：where 里 {k} 写的是第 {i} 个形的口里露出来的东西，但这个形没有 cut 状态和 shows")
    return P


def check_order(d, info, proto, letters):
    """which lies over which, against the prototype's written order: a thing the order says is covered by a later layer
    must not lie on top of that layer. Measured on the rendered picture, so sheets that only sit side by side pass."""
    did, P = d["id"], []
    need, w = _where(d, proto, letters)
    if not isinstance(w, dict):
        return P
    lies, forms, share = info.get("lies_on") or [], info.get("forms") or [], info.get("field_share") or []
    box = lambda k: (forms[k].get("box") if k < len(forms) else None)
    def overlap(a, b):                                   # how much of box a lies inside box b
        if not a or not b:
            return 0.0
        ix, iy = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
        return max(ix, 0) * max(iy, 0) / max((a[2] - a[0]) * (a[3] - a[1]), 1e-6)
    for o in proto.get("order") or []:
        for c in o.get("covers") or []:
            for u in (x for x in o["names"] if x in need):
                for n in (x for x in c["of"] if x in need):
                    U, N = w[u], w[n]
                    if c.get("how") == "openings":       # the lower layer is seen through openings in the upper one
                        seen = N.get("shows") or N.get("forms") or N.get("fx") or any(i < len(share) and share[i] > 0.005 for i in N.get("fields") or [])
                        if not seen:
                            P.append(f"{did}：{n} 在画面里看不见：它被 {u} 整个盖住了，{u} 上的口没有开出来。{proto.get('write', '')}")
                        continue
                    for j in N.get("fields") or []:
                        for i in U.get("fields") or []:
                            if j > i and j < len(lies) and float(lies[j].get(i, 0)) > ORDER_MIN:
                                P.append(f"{did}：{n}（fields 第 {j} 块）压在 {u}（fields 第 {i} 块）上面，可 {proto['id']} 的层序是 {u} 盖住 {n}。"
                                         f"fields 里后写的盖住先写的：把 {n} 写到 {u} 前面，where、subject、states 里的序号跟着改")
                    for k in N.get("forms") or []:
                        on = (forms[k].get("on") or {}) if k < len(forms) else {}
                        hit = [i for i in U.get("fields") or [] if float(on.get(i, 0)) > ORDER_MIN]
                        if hit:
                            P.append(f"{did}：{n} 写成了 forms 里的形（第 {k} 个），forms 盖在所有块上面，所以它浮在 {u}（fields 第 {hit[0]} 块）上面；"
                                     f"可 {proto['id']} 的层序是 {u} 盖住 {n}。把 {n} 写成 fields 里的一块（圆的用 \"shape\": \"circle\"，里面是一个颜色就用 card），排在 {u} 之前")
                        for m in U.get("forms") or []:
                            if k > m and overlap(box(k), box(m)) > ORDER_MIN:
                                P.append(f"{did}：{n}（forms 第 {k} 个）压在 {u}（forms 第 {m} 个）上面，可 {proto['id']} 的层序是 {u} 盖住 {n}。"
                                         f"forms 里也是后写的在上：把 {n} 写到 {u} 前面，where、subject 里的序号跟着改")
    return list(dict.fromkeys(P))


def check_rendered(d, info, img):
    P, R = [], []
    did = d["id"]
    grey = grey_share(img)
    if grey > GREY_MAX:
        R.append(f"{did}：画面的 {round(grey * 100)}% 是黑、白、灰，几乎没有颜色（点睛色那一点撑不起一张图）。除非原文讲的就是黑白、褪色或空，"
                 "看看颜色从哪里来：一张本身有颜色的素材，一块用原文那个世界里的颜色做的表面或色块，或把一张黑白的照片印成一种颜色（`tint`）")
    forms = info.get("forms") or []
    F = d["fields"]
    sub = d.get("subject") if isinstance(d.get("subject"), dict) else {}
    try:                                                              # the subject: big enough to read, or running off an edge
        bs = [info["field_box"][i] for i in sub.get("fields") or []] + [forms[k]["box"] for k in sub.get("forms") or []]
    except (IndexError, TypeError, KeyError):
        bs = None
    if not bs or not all(bs):
        P.append(f"{did}：subject 里写的块或形，有的在画面里看不见（被后面的块整个盖住，或在画面外）。主体写看得见的那几块、那几个形，都从 0 数")
    else:
        x0, y0, x1, y1 = min(b[0] for b in bs), min(b[1] for b in bs), max(b[2] for b in bs), max(b[3] for b in bs)
        if not (x0 <= 0.002 or y0 <= 0.002 or x1 >= 0.998 or y1 >= 0.998 or max(x1 - x0, y1 - y0) >= SUBJECT_MIN):
            P.append(f"{did}：主体只占画面宽的 {round((x1 - x0) * 100)}%、高的 {round((y1 - y0) * 100)}%，四边都没碰到。"
                     f"主体要占到画面宽或高的 {round(SUBJECT_MIN * 100)}% 以上，或者出血（伸出至少一条边）：把它放大，或让它伸出画面")
    share = lambda name: sum(s for f, s in zip(F, info.get("field_share") or []) if f.get("surface") == name)
    if share("paper") > BLANK_MAX:
        P.append(f"{did}：空着的纸占了画面的 {round(share('paper') * 100)}%（最多 {round(BLANK_MAX * 100)}%）。大片留白像没做完："
                 "这里交给一样真实素材或一块有颜色的表面，或让已有的那块更大")
    if share("grid") > GRID_MAX:
        P.append(f"{did}：方格纸占了画面的 {round(share('grid') * 100)}%（最多 {round(GRID_MAX * 100)}%）。方格纸用多了每张图都像同一套："
                 "这一块换成真实素材或别的质地，或者缩小")
    lines = sum(max(0.0, min(1, b[2]) - max(0, b[0])) * max(0.0, min(1, b[3]) - max(0, b[1]))
                for b in (f.get("box", [0, 0, 1, 1]) for f in d.get("forms") or [] if f.get("shape") == "grid"))
    if lines > GRID_MAX:
        P.append(f"{did}：网格线这一层盖了画面的 {round(min(lines, 1) * 100)}%（最多 {round(GRID_MAX * 100)}%）。张张都铺网格，图就成了同一套："
                 "去掉它，或者只盖一块")
    for fm, cov in zip(d.get("forms") or [], forms):                 # grid lines on an empty sheet of paper read as grid paper again
        on = [i + 1 for i in cov.get("fields") or [] if fm.get("shape") == "grid" and F[i].get("surface") == "paper"]
        if on:
            R.append(f"{did}：网格线压在一张空着的纸上（第 {'、'.join(map(str, on))} 块），合起来就是一块方格纸。"
                     "网格线是压在别的东西上面的一层：让它下面是一样有自己内容的东西（一张真实素材、一种有质地的表面），或者这一块换掉")
    pal = {**C.PALETTE, **(d.get("palette") or {})}                   # a real picture on a sheet that imitates a real material
    sim = {i: texture_of(f, pal) for i, f in enumerate(F) if f.get("surface") in MATERIALS}
    sim = {i: t for i, t in sim.items() if t > SIM_MAX}
    on_sim = []
    for j, f in enumerate(F):
        low = {int(i): v for i, v in ((info.get("lies_on") or [{}] * len(F))[j] or {}).items() if int(i) in sim}
        if f.get("surface") == "photo" and sum(low.values()) > SIM_SHARE:
            on_sim.append((f"第 {j} 块", low))
    for k, cov in enumerate(forms):
        low = {int(i): v for i, v in (cov.get("on") or {}).items() if int(i) in sim and int(i) in (cov.get("real_on") or [])}
        if sum(low.values()) > SIM_SHARE:
            on_sim.append((f"第 {k} 个形里露出来的那张", low))
    for what, low in on_sim:
        under = "、".join(f"第 {i} 块（{F[i].get('surface')}）" for i in low)
        P.append(f"{did}：{what}是真实素材，落在{under}上，而这块底画得像一种真实的材质（看得出织纹、颗粒或石纹）。"
                 "真实素材下面只能是平的颜色：把这块底换成 {\"surface\": \"card\", \"color\": …, \"flat\": true}，"
                 "或者把真实素材挪开、换成平涂的形（块都从 0 数）")
    box = lambda f: [max(0.0, f.get("box", [0, 0, 1, 1])[0]), max(0.0, f.get("box", [0, 0, 1, 1])[1]), min(1.0, f.get("box", [0, 0, 1, 1])[2]), min(1.0, f.get("box", [0, 0, 1, 1])[3])]
    area = lambda b: max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])
    on_photo = []                                                     # a real picture pasted on a real picture
    for j, f in enumerate(d["fields"]):
        b = box(f)
        if f.get("surface") != "photo" or not f.get("box") or b[2] - b[0] > 0.9 or b[3] - b[1] > 0.9:
            continue                                                  # a sheet across the whole width or height lies beside the others
        for g in d["fields"][:j]:
            c = box(g)
            both = [max(b[0], c[0]), max(b[1], c[1]), min(b[2], c[2]), min(b[3], c[3])]
            if g.get("surface") == "photo" and area(b) and area(both) / area(b) > 0.8:
                on_photo.append(f"第 {j + 1} 块")
                break
    for k, (fm, cov) in enumerate(zip(d.get("forms") or [], forms)):
        shows = ((fm.get("state") or {}).get("shows") or {}) if isinstance(fm.get("state"), dict) else {}
        if shows.get("surface") == "photo" and any(d["fields"][i].get("surface") == "photo" for i in cov.get("fields") or []):
            on_photo.append(f"第 {k + 1} 个形里露出来的那张")
    if on_photo:
        R.append(f"{did}：{'、'.join(on_photo)}是一张真实照片压在另一张真实照片上。照片上贴照片读起来像相册、像网页截图："
                 "压在照片上面的换成平涂的形、实色卡纸或线，或者让两张并排、各占一块")
    for p in Q.check(img, info, final=False):
        P.append(f"{did}：{p}")
    return P, R


_GREYS = ("#F2F2F2", "#9A9A9A", "#D0D0D0", "#6E6E6E", "#B6B6B6", "#868686")


def structure(d, n=240):
    """where the lines of a design are, whatever it is made of: every sheet drawn as a flat grey, every form as an
    outline, then the edges, blurred by 3% of the picture."""
    flat = {"layout": d.get("layout") or {"type": "full"}, "forms": [], "fields": [
        {**{k: v for k, v in f.items() if k in ("box", "rotate", "shape", "points", "name")},
         "surface": "card", "color": _GREYS[i % len(_GREYS)], "edge": "flush"} for i, f in enumerate(d.get("fields") or [])]}
    for fm in d.get("forms") or []:
        flat["forms"].append({**{k: v for k, v in fm.items() if k not in ("states", "state")},
                              "state": {"style": "outline", "color": "#000000", "width": 14}})
    if d.get("accent"):
        flat["accent"] = {**d["accent"], "color": "#000000"}
    return _edges(C.render(flat, (n, n)), n)


def _edges(img, n):
    a = np.asarray(img.convert("L").filter(ImageFilter.GaussianBlur(1.2)), np.float32) / 255
    e = (np.abs(np.diff(a, axis=0, prepend=a[:1])) + np.abs(np.diff(a, axis=1, prepend=a[:, :1]))) > 0.03
    return np.asarray(Image.fromarray((e * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(n * 0.03)), np.float32)


def alike(a, b):
    """0–1: how much the lines of two layouts overlap. Measured on earlier runs: four pictures that had all followed
    one recipe scored 0.83–0.95 with each other; pictures from different prototypes 0.36 on average."""
    return float((a * b).sum() / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-9))


# ---------- real materials ----------

def searched(run):
    """{search id: number of candidates} for every sheet the Agent has been shown."""
    out = {}
    for cf in sorted((run.dir / "photos").glob("*.json")) if (run.dir / "photos").exists() else []:
        out[cf.stem] = len(json.loads(cf.read_text()).get("cands") or [])
    return out


def gather(run, searches):
    """search the open collections for everything the Agent wants to look at: one numbered sheet per search,
    with what each collection found side by side. Nothing is chosen here."""
    from . import sources, fetch
    (run.dir / "photos").mkdir(exist_ok=True)
    big = lambda c: max(c["size"]) if c.get("size") and all(c["size"]) else None

    def one(x):
        sid, q = x["id"], str(x["query"]).strip()
        cf = run.dir / "photos" / f"{sid}.json"
        old = json.loads(cf.read_text()) if cf.exists() else {}
        if old.get("query") == q and old.get("cands"):
            return
        words = q.split()
        cands, errs, used = [], {}, q
        for q2 in [q] + [" ".join(words[:k]) for k in (3, 2) if len(words) > k]:        # nothing found: search wider
            found, errs = sources.search(q2, n=8, sources=x.get("sources"), min_edge=fetch.MIN_EDGE)
            ok = [c for c in found if sources.licence_kind(c.get("licence")) and (big(c) is None or big(c) >= fetch.MIN_EDGE)]
            by = {}
            for c in ok:
                by.setdefault(c["source"], []).append(c)
            said = lambda c: sum(1 for w in q2.lower().split() if len(w) > 2 and w[:5] in str(c.get("title", "")).lower())
            by = {n: sorted(v, key=lambda c: -said(c)) for n, v in by.items()}        # within a collection, a title that names what was asked for goes first
            first = [v[0] for v in by.values()]                                       # every collection shows one picture
            rest = [by[n][k] for k in range(1, 8) for n in by if k < len(by[n])]      # then the collections take turns,
            cands, used = (first + sorted(rest, key=lambda c: -said(c)))[:12], q2     # those whose title names it ahead of the others
            if cands:
                break
        def thumb(c):
            try:
                return Image.open(io.BytesIO(fetch.download(c["thumb"], timeout=12, waits=(0,)))).convert("RGB")
            except Exception:
                return None
        with ThreadPoolExecutor(6) as tx:                                       # a picture that cannot be shown is not offered
            got = [(c, t) for c, t in zip(cands, tx.map(thumb, cands)) if t is not None]
        cands, thumbs = [c for c, _ in got], [t for _, t in got]
        cf.write_text(json.dumps({"query": q, "searched": used, "why": x.get("why", ""), "cands": cands, "errors": errs}, ensure_ascii=False, indent=1))
        if cands:
            fetch.sheet(thumbs, run.dir / "photos" / f"{sid}_sheet.jpg", labels=[c["source"] + " " + fetch.edge_label(c) for c in cands],
                        titles=[c.get("title", "") for c in cands])

    with ThreadPoolExecutor(min(6, max(1, len(searches)))) as ex:
        list(ex.map(one, searches))


def sheet_rows(run, ids):
    rows = ""
    for sid in ids:
        cf = run.dir / "photos" / f"{sid}.json"
        c = json.loads(cf.read_text()) if cf.exists() else {}
        n = len(c.get("cands") or [])
        where = (f"`{run.rel(run.dir / 'photos' / (sid + '_sheet.jpg'))}`（0–{n - 1} 号）" if n else
                 f"素材库没连上（{'、'.join(c['errors'])}），不是没搜到" if c.get("errors") and len(c["errors"]) >= 3 else "没搜到够大又能用的图")
        rows += f"| `{sid}` | {c.get('query', '')} | {where} |\n"
    return rows


def used_titles(run, d):
    """what the collections call the pictures a design uses, one line each (for the look ticket)."""
    rows = ""
    for i, f in enumerate(d.get("fields") or []):
        if f.get("surface") == "photo" and f.get("from"):
            cf = run.dir / "photos" / f"{f['from']}.json"
            cands = json.loads(cf.read_text()).get("cands") if cf.exists() else []
            c = cands[f["pick"]] if isinstance(f.get("pick"), int) and 0 <= f["pick"] < len(cands or []) else {}
            rows += f"  - 第 {i + 1} 块（{f['from']} #{f.get('pick')}）：{c.get('title') or '没有标题'}\n"
    return rows or "  - （没有用真实素材）\n"


def fetch_picks(run, designs):
    """download the pictures the designs use (field "from" = a sheet, "pick" = the number on it). Returns problems."""
    from . import fetch
    jobs = [(d, i, f) for d in designs for i, f in enumerate(d["fields"]) if f.get("surface") == "photo" and f.get("from")]

    def one(job):
        d, i, f = job
        sid, n = f["from"], f["pick"]
        dest = run.dir / "photos" / f"{sid}_{n}.jpg"
        if f.get("_cand") == n and f.get("file") and (run.dir / f["file"]).exists():
            return None
        try:
            if not dest.exists():
                cand = json.loads((run.dir / "photos" / f"{sid}.json").read_text())["cands"][n]
                im = Image.open(io.BytesIO(fetch.download(cand["image"], timeout=45))).convert("RGB")
                if max(im.size) < fetch.MIN_EDGE:
                    return f"{d['id']} 第 {i} 块：{sid} 的 {n} 号原图只有 {max(im.size)}px，不够大（要 ≥{fetch.MIN_EDGE}px）。换一张，或让它占小一点的格"
                if max(im.size) > 4200:
                    im.thumbnail((4200, 4200), Image.LANCZOS)
                im.save(dest, quality=93)
            f["file"], f["_cand"] = str(dest.relative_to(run.dir)), n
            return None
        except Exception as ex:
            if type(ex).__name__ in ("URLError", "gaierror", "TimeoutError", "ConnectionError", "ConnectionRefusedError", "ConnectionResetError", "timeout"):
                net.append(f"{type(ex).__name__}: {ex}"[:110])       # the connection itself failed, not this one picture
            return f"{d['id']} 第 {i} 块：{sid} 的 {n} 号下载不了（{type(ex).__name__}）。换表上另一张"

    if not jobs:
        return []
    net = []
    with ThreadPoolExecutor(min(6, len(jobs))) as ex:
        P = [p for p in ex.map(one, jobs) if p]
    if P and len(net) == len(P):                         # every download that failed, failed at the connection: the command is offline
        run.log("unreachable", downloads=len(P), error=net[0])
        if run.state.get("lang") == "en":
            return [f"[Cannot reach the open collections] {len(P)} pictures could not be downloaded because this command has no network access ({net[0]}). "
                    "Nothing is wrong with the pictures you chose: do not pick others. In a sandbox each command may need network access of its own: "
                    f"ask for it for this command and run {cmd_line()} next {run.name} again. If you cannot ask, or it is refused, tell the user this in English and ask them to allow network access."]
        return [f"【连不上素材库】{len(P)} 张素材下载不了，是这条命令没有联上网（{net[0]}）。你选的图没有问题，不要换图。"
                f"沙箱里每条命令的联网可能要单独申请：为这条命令申请联网，再运行 {cmd_line()} next {run.name}。申请不了或被拒绝，把这段原样告诉用户，请他们允许联网。"]
    return P


def credits(run, d):
    out = []
    for i, f in enumerate(d["fields"]):
        if f.get("surface") != "photo" or "_cand" not in f or not f.get("from"):
            continue
        c = json.loads((run.dir / "photos" / f"{f['from']}.json").read_text())["cands"][f["_cand"]]
        out.append({"field": i, **{k: c.get(k, "") for k in ("title", "author", "credit", "source", "id", "licence", "licence_url", "page")}})
    return out


def credits_md(cr, lang="zh"):
    from .sources import licence_kind
    en = lang == "en"
    L = ["# Credits" if en else "# 素材出处", ""]
    if not cr:
        return "\n".join(L + ["This picture was drawn entirely by the program. It uses no one else's material and needs no credit." if en
                              else "这张图全部由程序画出，没有用别人的素材，不需要署名。", ""])
    L += ["The found materials below are in the public domain, CC0 or CC BY. CC BY items are credited as their licence asks. Everything else was drawn by the program." if en
          else "下面的真实素材都是公有领域、CC0 或 CC BY。CC BY 的按许可署名。其余部分由程序画出。", ""]
    for c in cr:
        who = c["author"] or c["credit"]
        if en:
            L += [f"## Piece {c['field']}", "", f"- Title: {c['title']}", f"- Author / source: {who}",
                  f"- Collection: {c['source']} (id {c['id']})", f"- Licence: {c['licence']}", f"- Page: {c['page']}"]
        else:
            L += [f"## 第 {c['field']} 块", "", f"- 标题：{c['title']}", f"- 作者 / 来源：{who}",
                  f"- 素材库：{c['source']}（编号 {c['id']}）", f"- 授权：{c['licence']}", f"- 原页面：{c['page']}"]
        if licence_kind(c["licence"]) == "by":
            lic = c["licence"].split(" (")[0]
            L.append(f"- Credit line: “{c['title']}” by {who}, {lic}" + (f" ({c['licence_url']})" if c["licence_url"] else "") + f", from {c['page']}; cropped and toned" if en
                     else f"- 署名：“{c['title']}” by {who}, {lic}" + (f"（{c['licence_url']}）" if c["licence_url"] else "") + f"，来源 {c['page']}；有裁切和调色")
        L.append("")
    return "\n".join(L)


# ---------- drawing ----------

def clean(d):
    """the design without the program's own notes."""
    return json.loads(json.dumps(d))


def draw(d, size, root, info=None):
    return C.render(d, size, root=root, info=info)


def look_sheet(run, d, main):
    """what the Agent steps back to look at: the square picture, and beside it the same design at phone size,
    as a wide card and as a tall one (each drawn on its own)."""
    pad, side = 16, 480
    wide = draw(d, (960, 503), run.dir).resize((side, 251), Image.LANCZOS)
    tall = draw(d, (600, 800), run.dir).resize((300, 400), Image.LANCZOS)
    sh = Image.new("RGB", (PREVIEW + side + 3 * pad, PREVIEW + 2 * pad), "#F3F1EC")
    dr = ImageDraw.Draw(sh)
    sh.paste(main, (pad, pad))
    x, y = PREVIEW + 2 * pad, pad
    for label, im in (("phone", main.resize((200, 200), Image.LANCZOS)), ("1.91:1", wide), ("3:4", tall)):
        dr.text((x, y), label, fill="#555", font=_font(18))
        sh.paste(im, (x, y + 26))
        y += im.height + 26 + 22
    sh.save(run.dir / "look.jpg", quality=88)


def _font(size):
    from PIL import ImageFont
    try:
        return ImageFont.load_default(size)
    except TypeError:                                    # older Pillow
        return ImageFont.load_default()


def _cjk_font(size):
    """a font on this machine that can write Chinese, or None. Looked up, never bundled."""
    from PIL import ImageFont
    for f in ("/System/Library/Fonts/PingFang.ttc", "/System/Library/Fonts/Hiragino Sans GB.ttc", "/System/Library/Fonts/STHeiti Medium.ttc",
              "C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/simhei.ttf",
              "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc",
              "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc"):
        try:
            return ImageFont.truetype(f, size)
        except OSError:
            continue
    return None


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


LABELS = {"square_1x1": ("正方形 1:1", "Square 1:1"), "link_1.91x1": ("链接卡片 1.91:1", "Link card 1.91:1"), "x_16x9": ("X 16:9", "X 16:9"),
          "portrait_4x5": ("竖图 4:5", "Portrait 4:5"), "xhs_3x4": ("小红书 3:4", "Portrait 3:4"), "wechat_2.35x1": ("公众号头图 2.35:1", "Banner 2.35:1")}
MIX_EN = {"drawn": "all drawn by the program", "mixed": "found materials mixed with drawn surfaces", "found": "mostly found materials"}


def report_html(run, d, card, rep, cr, text):
    e = lambda x: html.escape(str(x))
    en = run.state.get("lang") == "en"
    t = lambda zh, eng: eng if en else zh
    mins = run.minutes()
    blur = rep["square_1x1"]["blur_share"]
    rows = "".join(f'<figure><img src="sizes/{n}.jpg" loading="lazy"><figcaption>{e(LABELS[n][en])} · {rep[n]["size"][0]}×{rep[n]["size"][1]}</figcaption></figure>'
                   for n in C.SIZES if n != "square_1x1")
    crs = "".join((f"<li>Piece {c['field']}: {e(c['title'])}, {e(c['author'] or c['credit'])}, {e(c['licence'])}, <a href='{e(c['page'])}'>page</a></li>" if en else
                   f"<li>第 {c['field']} 块：{e(c['title'])}，{e(c['author'] or c['credit'])}，{e(c['licence'])}，<a href='{e(c['page'])}'>原页面</a></li>") for c in cr) \
        or t("<li>全部由程序画出，没有用别人的素材。</li>", "<li>Drawn entirely by the program; no one else's material was used.</li>")
    mat, sk, looks = run.state.get("material") or {}, run.state.get("skeleton") or {}, run.state.get("looks") or []
    nreal, share = real_count(d), rep["square_1x1"].get("real_share", 0)
    if en:
        mixline = (f"{MIX_EN[mix_of(d)].capitalize()}: {nreal} found piece{'s' if nreal != 1 else ''}, about {round(share * 100)}% of the picture; the rest was drawn by the program"
                   if nreal else "All drawn by the program: no found material")
        skline = f"{sk.get('id', '')} {sk.get('name_en') or sk.get('name', '')}: {sk.get('why', '')}"
        if len(sk.get("drawn_from") or []) > 1:
            skline += f" (candidates: {', '.join(sk['drawn_from'])}; the program drew {sk.get('first', '')} by weight)"
        if sk.get("changed"):
            skline += f" (drawn: {sk.get('first', '')}; changed after looking at the materials: {sk['changed']})"
        lookline = "; ".join(f"look {k + 1}: {x.get('seen', '')} ({x.get('why', '')})" for k, x in enumerate(looks))
    else:
        mixline = (f"{MIX_ZH[mix_of(d)]}：真实素材 {nreal} 块，占画面约 {round(share * 100)}%，其余由程序画出"
                   if nreal else "全部程序画：没有用真实素材")
        skline = f"{sk.get('id', '')} {sk.get('name', '')}：{sk.get('why', '')}"
        if len(sk.get("drawn_from") or []) > 1:
            skline += f"（候选是 {'、'.join(sk['drawn_from'])}，程序按权重抽中 {sk.get('first', '')}）"
        if sk.get("changed"):
            skline += f"（抽中的是 {sk.get('first', '')}，看完素材换的：{sk['changed']}）"
        lookline = "；".join(f"第 {k + 1} 次看：{x.get('seen', '')}（{x.get('why', '')}）" for k, x in enumerate(looks))
    nrev = run.state.get("revised", 0)
    first = f'<figure><img src="first.jpg"><figcaption>{t("改之前的第一版", "The first version, before it was revised")}</figcaption></figure>' if nrev and (run.dir / "out" / "first.jpg").exists() else ""
    sep = " " if en else "　"
    page = f"""<!doctype html><meta charset="utf-8"><title>{e(run.name)}</title>
<style>body{{font:16px/1.6 -apple-system,"PingFang SC","Noto Sans SC",sans-serif;margin:0;background:#f4f2ed;color:#1b1b1a}}
main{{max-width:1240px;margin:0 auto;padding:36px 28px 80px}}h1{{font-size:22px;margin:0 0 20px}}h2{{font-size:16px;margin:34px 0 10px}}
.two{{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.15fr);gap:28px;align-items:start}}
.text{{white-space:pre-wrap;background:#fff;padding:20px 22px;border-radius:6px;max-height:720px;overflow:auto;font-size:15px}}
img{{max-width:100%;display:block;border-radius:4px}}table{{border-collapse:collapse}}td{{padding:4px 18px 4px 0;vertical-align:top}}
.sizes{{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:18px;align-items:end}}figure{{margin:0}}figcaption{{font-size:13px;color:#666;margin-top:6px}}
.sk{{display:flex;gap:18px;align-items:flex-start;margin-top:12px}}.sk figure{{width:440px;flex:none}}
.ok{{color:#1c6b3a}}.no{{color:#a8321e}}@media(max-width:800px){{.two{{grid-template-columns:1fr}}}}</style><main>
<h1>{e(run.name)}</h1>
<div class="two"><div><h2 style="margin-top:0">{t("文字", "Text")}</h2><div class="text">{e(text)}</div></div>
<div><h2 style="margin-top:0">{t("拼贴", "Collage")}</h2><img src="master.png"></div></div>
<h2>{t("这张图画的是什么", "What the picture shows")}</h2>
<table><tr><td>{t("对准原文的", "The point it takes from the text")}</td><td>{e(card.get('aim',''))}</td></tr><tr><td>{t("这一点里的关系", "The relation in that point")}</td><td>{e(card.get('relation',''))}</td></tr>
<tr><td>{t("构图原型", "Composition")}</td><td>{e(skline)}</td></tr>
<tr><td>{t("布局图上的各个区域，这张图里是什么", "What each region of the layout is in this picture")}</td><td>{'<br>'.join(f"<b>{e(k)}</b>{sep}{e(v)}" for k, v in (sk.get('letters') or {}).items())}</td></tr>
<tr><td>{t("布局哪里跟着素材挪了", "Where the layout moved to follow the materials")}</td><td>{e(sk.get('fit', ''))}</td></tr>
<tr><td>{t("看完素材后的判断", "The call made after looking at the materials")}</td><td>{e(mat.get('why', ''))}</td></tr>
<tr><td>{t("这张图的素材", "What it is made of")}</td><td>{e(mixline)}</td></tr>
<tr><td>{t("画法", "How it is put together")}</td><td>{e(d.get('idea',''))}</td></tr>
<tr><td>{t("退后看", "Stepping back")}</td><td>{e(lookline)}{t(f"；改了 {nrev} 次", f"; revised {nrev} time{'s' if nrev != 1 else ''}")}</td></tr></table>
<div class="sk"><figure><img src="skeleton.jpg"><figcaption>{t("这个原型的布局图：左边各层叠在一起，右边每层单独，从底下往上编号；灰色只为分清区域", "The layout of this composition: all layers together on the left, each layer on its own on the right, numbered from the bottom up. The greys only tell the regions apart.")}</figcaption></figure>{first}</div>
<h2>{t("量得出来的检查", "Measured checks")}</h2>
<table><tr><td>{t("用时", "Time")}</td><td class="{'ok' if mins <= LIMIT_MIN else 'no'}">{t(f"{mins} 分钟（上限 {LIMIT_MIN} 分钟）", f"{mins} minutes (limit {LIMIT_MIN})")}</td></tr>
<tr><td>{t("主图像素", "Master size")}</td><td class="ok">{rep['square_1x1']['size'][0]}×{rep['square_1x1']['size'][1]}</td></tr>
<tr><td>{t("大面积模糊", "Blur")}</td><td class="{'ok' if blur <= Q.MAX_BLUR_SHARE else 'no'}">{t(f"{round(blur*100,1)}% 的画面有形状没细节（上限 {round(Q.MAX_BLUR_SHARE*100)}%）", f"{round(blur*100,1)}% of the picture has shape without detail (limit {round(Q.MAX_BLUR_SHARE*100)}%)")}</td></tr>
<tr><td>{t("各尺寸", "Sizes")}</td><td class="ok">{t("每个尺寸单独画，不是从主图裁的，没有东西被切掉", "Each size is drawn on its own, not cropped from the master; nothing is cut off")}</td></tr>
<tr><td>{t("画两次是同一张", "Same picture when drawn twice")}</td><td class="{'ok' if rep.get('same_twice') else 'no'}">{t('是', 'yes') if rep.get('same_twice') else t('不是', 'no')}</td></tr></table>
<h2>{t("各平台尺寸", "Platform sizes")}</h2><div class="sizes">{rows}</div>
<h2>{t("素材出处", "Credits")}</h2><ul>{crs}</ul></main>"""
    (run.dir / "out" / "report.html").write_text(page)


# ---------- steps ----------

def stop(run, why, what):
    run.state["stopped"] = {"why": why, "what": what}
    run.log("stopped")
    run.save()
    _deactivate(run)
    print(f"【停下了】{why}\n\n可以怎么办：{what}\n\n" + ("Tell the user the two paragraphs above in English: what stopped the run and what they can do. Keep the meaning, drop nothing."
                                                      if run.state.get("lang") == "en" else "把上面这段原样告诉用户。"))
    return 1


def fail(run, step, problems, reminders=()):
    if problems and all(str(x).startswith(("【连不上素材库】", "[Cannot reach")) for x in problems):
        run.save()                                           # the command was offline: nothing to fix in the design, so no try is used up
        print("\n".join(problems))
        return 1
    n = run.state["tries"].get(step, 0) + 1
    run.state["tries"][step] = n
    run.log("failed", step=step, n=n, problems=problems[:8])
    run.save()
    if n >= MAX_FIX:
        return stop(run, f"「{step}」改了 {MAX_FIX} 次还是没通过：" + "；".join(problems[:4]),
                    f"换一段文字再试，或者照 {shown(REF / 'ABSTRACT.md')} 手写一份设计后用 {cmd_line()} render 直接画")
    print(f"没通过（第 {n} 次，最多 {MAX_FIX} 次）。改下面这些，再运行 {cmd_line()} next {run.name}：\n")
    for p in problems:
        print("- " + p)
    for r in reminders:
        print("- （提醒，不拦）" + r)
    return 1


def step_read(run):
    f = run.dir / "brief.json"
    if not f.exists():
        return fail(run, "读文字选构图", [f"还没有 {run.rel(f)}"])
    try:
        brief = json.loads(f.read_text())
    except Exception as ex:
        return fail(run, "读文字选构图", [f"brief.json 不是合法的 JSON：{ex}"])
    P = check_brief(brief, run.state.get("pointed") or [])
    if P:
        return fail(run, "读文字选构图", P)
    drawn = draw_skeleton(run, brief)
    gather(run, brief["searches"])
    got = [json.loads(q.read_text()) for q in (run.dir / "photos" / f"{x['id']}.json" for x in brief["searches"]) if q.exists()]
    if got and not any(c.get("cands") for c in got) and all(c.get("errors") for c in got):    # not "nothing found": nothing could be reached
        err = next(iter(got[0]["errors"].items()))
        run.log("unreachable", searches=len(got), error=f"{err[0]}: {err[1]}"[:160])
        run.save()
        if run.state.get("lang") == "en":
            print(f"[Cannot reach the open collections] All {len(got)} searches failed in every collection ({err[0]}: {str(err[1])[:90]}). "
                  "This is not an empty result: this machine cannot get online right now. The environment the agent runs in most likely has network access turned off.\n\n"
                  f"If your environment lets you ask for network access for a command (a sandbox that needs approval to go online), ask for it now and run {cmd_line()} next {run.name} again; every later next downloads pictures and needs it too. "
                  "If you cannot ask, or it is refused, tell the user this in English and ask them to allow network access, then run the same command again. "
                  "Do not go on and make a picture without materials.")
        else:
            print(f"【连不上素材库】{len(got)} 条检索在每个素材库都没连上（{err[0]}：{str(err[1])[:90]}）。这不是没搜到，是这台机器现在上不了网："
                  "很可能是运行 Agent 的环境没有开联网权限。\n\n"
                  f"如果你的运行环境可以为一条命令申请联网（沙箱里的命令要批准才能上网），现在就申请，然后再运行 {cmd_line()} next {run.name}；后面每一次 next 也要下载素材，同样要联网。"
                  "申请不了或被拒绝，把上面这段原样告诉用户，请他们允许联网，允许以后再运行同一条命令。不要在没有素材的情况下接着做图。")
        return 1
    sk = skeletons()[drawn["id"]]
    run.state["step"] = "compose"
    run.log("gathered", searches=len(brief["searches"]), drawn=drawn["id"], drawn_from=drawn["drawn_from"], chances=drawn["chances"])
    run.save()
    print(ticket("m2_compose.md", lang_note=LANG_NOTE if run.state.get("lang") == "en" else "", run=run.name, dir=run.rel(run.dir), rows=sheet_rows(run, [x["id"] for x in brief["searches"]]),
                 letters="、".join(letters_of(sk)), cands="、".join(drawn["drawn_from"]), how=drawn["why"],
                 limit=LIMIT_MIN, skeleton=sk["id"], skeleton_name=sk["name"], fields_max=sk.get("fields_max", FIELDS_MAX),
                 order="\n".join(order_lines(sk))))
    return 0


def _render_look(run, d, proto=None, letters=None):
    """draw the preview and the look sheet; returns (problems, reminders)."""
    try:
        info = {}
        im = draw(d, (PREVIEW, PREVIEW), run.dir, info)
    except Exception as ex:
        return [f"画不出来：{ex}"], []
    P, R = check_rendered(d, info, im)
    if proto:
        P += check_order(d, info, proto, letters)
    if not P:
        im.save(run.dir / "preview.jpg", quality=90)
        look_sheet(run, d, im)
    return P, R


def step_compose(run):
    f = run.dir / "design.json"
    if not f.exists():
        return fail(run, "做一张图", [f"还没有 {run.rel(f)}"])
    try:
        data = json.loads(f.read_text())
    except Exception as ex:
        return fail(run, "做一张图", [f"design.json 不是合法的 JSON：{ex}"])
    brief = json.loads((run.dir / "brief.json").read_text())
    card, lib = brief["card"], skeletons()
    more = data.get("more")
    if isinstance(more, list) and more:                                           # the Agent wants to look at more first
        if run.state.get("more_rounds", 0) >= MAX_MORE:
            print(f"（已经加搜过 {MAX_MORE} 轮，这次的 more 不再搜；用手上的素材把 design.json 写完）")
        else:
            have = searched(run)
            more = [x for x in more if isinstance(x, dict) and re.fullmatch(r"[a-z0-9]+", str(x.get("id", ""))) and x["id"] not in have and str(x.get("query", "")).strip()][:6]
            gather(run, more)
            run.state["more_rounds"] = run.state.get("more_rounds", 0) + 1
            run.log("gathered", searches=len(more))
            run.save()
            print("加搜的素材在这里，打开看：\n\n| id | 检索词 | 候选表 |\n|---|---|---|\n" + sheet_rows(run, [x["id"] for x in more])
                  + f"\n看完把 `{run.rel(f)}` 写完（去掉 more），再运行 {cmd_line()} next {run.name}。")
            return 0
    P, R = [], []
    mat, sk, d = data.get("material"), data.get("skeleton"), data.get("design")
    if not isinstance(mat, dict) or not str(mat.get("why", "")).strip():
        P.append("material.why 没写：看完素材以后，这张图打算用多少真实素材、多少画出来的表面，为什么（一两句）")
    first = brief["skeleton"]["id"]
    if not isinstance(sk, dict) or sk.get("id") not in lib:
        P.append("skeleton.id 写这张图用的原型编号（" + " ".join(lib) + "）")
    else:
        need, lt = letters_of(lib[sk["id"]]), sk.get("letters")
        if not isinstance(lt, dict) or any(not str(lt.get(k, "")).strip() for k in need):
            P.append(f"skeleton.letters 没写全：{sk['id']} 的布局图上有 {'、'.join(need)} 这几个区域，每个字母写一条：这张图里它是什么。"
                     "布局里写了可有可无的，不用就写「不用」和原因")
        else:
            used = {k: re.sub(r"\s+", "", str(lt[k])) for k in need if not str(lt[k]).strip().lower().startswith(("不用", "not used", "unused"))}
            same = [(x, y) for x in used for y in used if x < y and used[x] == used[y]]
            if same:
                P.append(f"skeleton.letters 里 {same[0][0]} 和 {same[0][1]} 写的是同一样东西。不同的字母是不同的东西；"
                         "同一样东西出现几次，布局图上是同一个字母加数字")
        if not str(sk.get("fit", "")).strip():
            P.append("skeleton.fit 没写：布局图上的位置和大小，哪里跟着素材挪了（素材里的哪条线、哪处明暗定了哪条分界、哪个形的位置）；没挪也写明")
        if sk["id"] != first and not str(sk.get("changed") or "").strip():
            P.append(f"程序抽中的原型是 {first}，这里写的是 {sk['id']}。换原型可以，在 skeleton.changed 里写素材里看到了什么让你换")
    if not isinstance(d, dict):
        P.append(f"design 没写：这张图的设计（一个对象，写法见 {shown(REF / 'ABSTRACT.md')} 第二部分）")
    if P:
        return fail(run, "做一张图", P)
    d["id"] = "设计"
    have = searched(run)
    P, R = check_design(d, card, have, lib[sk["id"]].get("fields_max", FIELDS_MAX))
    if not P:
        P += check_where(d, lib[sk["id"]], sk.get("letters"))
    if not P:
        P += fetch_picks(run, [d])
    if not P:
        p, r = _render_look(run, d, lib[sk["id"]], sk.get("letters"))
        P += p; R += r
    f.write_text(json.dumps(data, ensure_ascii=False, indent=1))
    if P:
        return fail(run, "做一张图", P, R)
    shutil.copy(run.dir / "preview.jpg", run.dir / "preview_v0.jpg")
    run.state["step"] = "look"
    run.state["material"] = mat
    run.state["skeleton"] = {"id": sk["id"], "name": lib[sk["id"]]["name"], "name_en": lib[sk["id"]].get("name_en", ""), "why": brief["skeleton"].get("why", ""), "fit": sk.get("fit", ""),
                             "letters": sk.get("letters") or {},
                             "first": first, "changed": sk.get("changed") if sk["id"] != first else None,
                             "drawn_from": brief["skeleton"].get("drawn_from") or [first], "seed": brief["skeleton"].get("seed")}
    run.log("preview")
    run.save()
    print(ticket("m3_look.md", lang_note=LANG_NOTE if run.state.get("lang") == "en" else "", run=run.name, dir=run.rel(run.dir), reminders="".join(f"- {r}\n" for r in R) or "- 没有\n", revise=MAX_REVISE,
                 materials=used_titles(run, d)))
    return 0


def step_look(run):
    f = run.dir / "look.json"
    if not f.exists():
        return fail(run, "退后看", [f"还没有 {run.rel(f)}"])
    try:
        look = json.loads(f.read_text())
    except Exception as ex:
        return fail(run, "退后看", [f"look.json 不是合法的 JSON：{ex}"])
    df = run.dir / "design.json"
    data = json.loads(df.read_text())
    card, d = json.loads((run.dir / "brief.json").read_text())["card"], data["design"]
    have = searched(run)
    P = []
    if not str(look.get("seen", "")).strip():
        P.append("seen 没写：不读说明，只看图，你看到的是什么（一两句）")
    if not str(look.get("why", "")).strip():
        P.append("why 没写：对得上就写为什么可以交；要改就写改哪里、为什么")
    if P:
        return fail(run, "退后看", P)
    new = look.get("revise")
    done_rev = run.state.get("revised", 0)
    must = bool(run.state.get("must_fix"))                             # the finished picture failed a measured check: fixing it is not a revision of choice
    if isinstance(new, dict) and new and done_rev >= MAX_REVISE and not must:
        print(f"（已经改过 {MAX_REVISE} 次，这次的 revise 不再用，按上一版出图）")
    elif isinstance(new, dict) and new:
        new = new.get("design") if isinstance(new.get("design"), dict) and "fields" not in new else new
        new["id"] = d["id"]
        new.setdefault("idea", d.get("idea", ""))
        proto, lt = skeletons().get((data.get("skeleton") or {}).get("id")), (data.get("skeleton") or {}).get("letters")
        p, r = check_design(new, card, have, (proto or {}).get("fields_max", FIELDS_MAX))
        if not p and proto:
            p += check_where(new, proto, lt)
        if not p:
            p += fetch_picks(run, [new])
        if not p:
            p2, r2 = _render_look(run, new, proto, lt)
            p += p2; r += r2
        if p:
            return fail(run, "退后看", p, r)
        data["design"] = new
        df.write_text(json.dumps(data, ensure_ascii=False, indent=1))
        if must:
            run.state["must_fix"] = False
        else:
            run.state["revised"] = done_rev + 1
            shutil.copy(run.dir / "preview.jpg", run.dir / f"preview_v{done_rev + 1}.jpg")
        run.state.setdefault("looks", []).append({"seen": look["seen"], "why": look["why"], "revised": True})
        run.log("revised")
        run.save()
        f.unlink()
        left = MAX_REVISE - run.state.get("revised", 0)
        print(f"改过的图画好了：`{run.rel(run.dir / 'look.jpg')}`。打开再退后看一次，重新写 `{run.rel(f)}`（seen、why 照这一版写）：\n"
              f"- 可以交了：revise 写 null，运行 {cmd_line()} next {run.name} 出成品；\n"
              + (f"- 还有明显的毛病：再写 revise（还能改 {left} 次），然后运行 next。" if left else "- 已经改满 2 次，这一版就是成品，不要再写 revise。"))
        return 0
    if real_count(d) and look.get("photos_checked") is not True:
        return fail(run, "退后看", ["这张图用了真实素材：打开图看过，确认三件事以后在 look.json 里写 \"photos_checked\": true："
                                "① 画面里没有可读的文字、logo、水印；② 没有认得出是谁的人脸；③ 图里确实是你要的那样东西。"
                                "有一条不对，就在 revise 里换表上另一张、换 focus，或把这一块改掉"])
    out = run.dir / "out"
    try:
        rep, problems = outputs(d, out, run.dir)
    except Exception as ex:
        return fail(run, "出成品", [f"画不出来：{ex}"])
    if problems:
        shutil.rmtree(out, ignore_errors=True)           # a picture that did not pass is not left where the finished one goes
        run.state["must_fix"] = True
        return fail(run, "出成品", problems + ["在 look.json 里写 revise（改过的整份设计，把没过的那一块换掉或改小）再运行 next；这次不算在两次修改里"])
    run.state.setdefault("looks", []).append({"seen": look["seen"], "why": look["why"], "revised": False})
    cr = credits(run, d)
    (out / "CREDITS.md").write_text(credits_md(cr, run.state.get("lang", "zh")))
    sk = run.state.get("skeleton") or {}
    (out / "design.json").write_text(json.dumps({"card": card, "skeleton": sk, "design": clean(d)}, ensure_ascii=False, indent=1))
    ex, like = lines_of(sk.get("id")), None
    if ex is not None:
        like = round(alike(structure(d), ex), 2)
    if (REF / "compositions" / f"{sk.get('id')}.jpg").exists():
        shutil.copy(REF / "compositions" / f"{sk['id']}.jpg", out / "skeleton.jpg")
    if run.state.get("revised") and (run.dir / "preview_v0.jpg").exists():
        Image.open(run.dir / "preview_v0.jpg").resize((440, 440), Image.LANCZOS).save(out / "first.jpg", quality=88)
    run.state["step"] = "done"
    run.state["done"] = True
    run.log("done")
    run.save()
    report_html(run, d, card, rep, cr, (run.dir / "text.md").read_text())
    (out / "quality.json").write_text(json.dumps({"minutes": run.minutes(), "skeleton": sk.get("id"), "skeleton_changed": bool(sk.get("changed")), "alike_sketch": like, "grey_share": grey_share(Image.open(out / "master.png")),
                                                  "revised": run.state.get("revised", 0), "mix": mix_of(d), "real_pieces": real_count(d), **rep}, ensure_ascii=False, indent=1))
    _deactivate(run)
    mins = run.minutes()
    print(f"做完了。用时 {mins} 分钟" + ("" if mins <= LIMIT_MIN else f"（超过了 {LIMIT_MIN} 分钟的上限，照实告诉用户）") + "。\n"
          f"- 主图：{run.rel(out / 'master.png')}（2400×2400）\n- 各平台尺寸：{run.rel(out / 'sizes')}/\n"
          f"- 报告页：{run.rel(out / 'report.html')}\n- 素材出处：{run.rel(out / 'CREDITS.md')}\n\n"
          + (f"Report to the user in English, one line: composition ({sk.get('name_en') or sk.get('name', '')}) | the picture in one sentence | {mins} minutes; then the path of the report page."
             if run.state.get("lang") == "en" else f"回报用户一行：构图（{sk.get('name', '')}）｜ 画面一句话 ｜ 用时 {mins} 分钟；再给出报告页路径。"))
    return 0


# ---------- commands ----------

def _activate(run):
    WORK.mkdir(parents=True, exist_ok=True)
    ACTIVE.write_text(run.name)


def _deactivate(run):
    if ACTIVE.exists() and ACTIVE.read_text().strip() == run.name:
        ACTIVE.unlink()


PROBES = ("https://collectionapi.metmuseum.org/public/collection/v1/departments", "https://api.artic.edu/api/v1/artworks?limit=1",
          "https://commons.wikimedia.org/w/api.php?action=query&meta=siteinfo&format=json")


def online(timeout=5):
    """can this command reach the open collections? Asked once at the start, so that a sandbox that keeps commands
    offline is found in the first seconds and not after the first ticket. Any answer counts, also an HTTP error:
    only a failed connection means offline. Returns (yes, the error if not)."""
    import urllib.error, urllib.request
    from . import sources

    def one(url):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=sources.UA), timeout=timeout, context=sources._CTX) as r:
                r.read(64)
            return None
        except urllib.error.HTTPError:
            return None
        except Exception as ex:
            return f"{type(ex).__name__}: {ex}"[:110]
    with ThreadPoolExecutor(len(PROBES)) as ex:
        errs = list(ex.map(one, PROBES))
    return (True, "") if not all(errs) else (False, errs[0])


def offline_note(lang, err, next_cmd):
    if lang == "en":
        return (f"[This command is offline] It could not reach the open collections ({err}). The next step searches them, so it needs network access.\n"
                f"- If your environment lets you ask for network access for a command (a sandbox that needs approval to go online), ask for it when you run {next_cmd}, and for every later next.\n"
                "- If you cannot ask, tell the user now, before doing anything else: commands in this environment are offline and the cover needs real materials from the web. "
                "In Codex: add `[sandbox_workspace_write]` with `network_access = true` to ~/.codex/config.toml and set the permission mode to Custom (config.toml).\n")
    return (f"【这条命令没有联网】连不上素材库（{err}）。下一步要去素材库搜素材，需要联网。\n"
            f"- 你的运行环境如果可以为一条命令申请联网（沙箱里的命令要批准才能上网），运行 {next_cmd} 时就申请，之后每一次 next 也要。\n"
            "- 申请不了，现在就告诉用户，不要等做完这一步：这个环境里的命令上不了网，做封面要从网上找真实素材。"
            "Codex 的做法：在 ~/.codex/config.toml 里加 `[sandbox_workspace_write]` 和 `network_access = true`，再把权限模式选成 Custom (config.toml)。\n")


def cmd_start(argv):
    text = None
    if "--text" in argv:
        text = argv[argv.index("--text") + 1]
    else:
        files = [a for a in argv if not a.startswith("--") and (argv.index(a) == 0 or argv[argv.index(a) - 1] not in ("--id",))]
        if not files:
            raise SystemExit(f"用法：{cmd_line()} start <文字文件> [--id 名字]，或 start --text \"原文\" [--id 名字]")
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
    run.state = {"step": "read", "done": False, "tries": {}, "log": [], "seed": secrets.randbelow(2 ** 32), "lang": lang_of(text)}
    run.state["pointed"] = point_at(run.state["seed"])
    lib = skeletons()
    run.log("start", pointed=run.state["pointed"])
    ok, err = online()
    if not ok:
        run.log("offline", error=err)
        print(offline_note(run.state["lang"], err, f"{cmd_line()} next {name}"))
    run.save()
    _activate(run)
    shown = text if len(text) <= 6000 else text[:6000] + f"\n\n……（全文 {len(text)} 字，在 {run.rel(run.dir / 'text.md')}，读完再做）"
    print(ticket("m1_read.md", lang_note=LANG_NOTE if run.state.get("lang") == "en" else "", run=run.name, dir=run.rel(run.dir), text=shown, limit=LIMIT_MIN,
                 pointed=" 和 ".join(f"`{i}`（{lib[i]['name']}）" for i in run.state["pointed"])))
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
    return {"read": step_read, "compose": step_compose, "look": step_look}[run.state["step"]](run)


def cmd_status(argv):
    run = Run(argv[0])
    if not run.state:
        raise SystemExit(f"没有这个运行：{argv[0]}")
    st = run.state
    print(f"{run.name}：" + ("做完了" if st["done"] else "停下了" if st.get("stopped") else {"read": "在工单 1（读文字、选构图、列素材）", "compose": "在工单 2（看素材、做一张图）", "look": "在工单 3（退后看）"}[st["step"]])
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
    ex = sorted(EXAMPLES.glob("*.json"))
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
    print(f"{len(ex)} 张示例画在 {shown(out)}/，用时 {round(time.time() - t0, 1)} 秒。" + ("安装没问题。" if ex and not bad else ""))
    ok, err = online()
    print("联网：能连上素材库，可以做封面了。" if ok else
          "联网：这条命令连不上素材库。示例不用联网，但做封面要从网上找真实素材。\n" + offline_note("zh", err, f"{cmd_line()} next <名字>"))
    return 1 if bad or not ex else 0


def cmd_skeletons(argv):
    """rebuild what the Agent reads of the composition library: references/COMPOSITIONS.md from scripts/collage/skeletons/*.json
    (words), and the layout diagrams from the diagram specs (scripts/collage/diagram.py) in --sketches <folder>."""
    lib = skeletons()
    src = pathlib.Path(argv[argv.index("--sketches") + 1]) if "--sketches" in argv else SKETCHES
    drawn = {sid: json.loads((src / f"{sid}.json").read_text()) for sid in lib if (src / f"{sid}.json").exists()}
    for sid, sk in lib.items():                              # the written order is the authority: it must be complete
        order, below = sk.get("order") or [], set()
        if len(order) != len(sk["layers"]) or (sid in drawn and len(drawn[sid]["layers"]) != len(order)):
            raise SystemExit(f"{sid}：layers、order 和布局图原稿的层数不一样，先改齐")
        for o in order:
            bad = [n for c in o.get("covers") or [] for n in c["of"] if n not in below]
            if bad:
                raise SystemExit(f"{sid}：order 里「{o['label']}」盖住的 {'、'.join(bad)} 不在它下面的层里")
            below |= set(o["names"])
    if drawn:
        cell, pad, top, cols = 360, 14, 34, 7
        cjk = _cjk_font(18)                                  # the names are Chinese; without such a font, ids only
        rows_n = -(-len(drawn) // cols)
        sh = Image.new("RGB", (cols * (cell + pad) + pad, rows_n * (cell + top + pad) + pad), "#FFFFFF")
        dr = ImageDraw.Draw(sh)
        (REF / "compositions").mkdir(exist_ok=True)
        for old in (REF / "compositions").glob("k*.jpg"):
            old.unlink()
        for k, (sid, spec) in enumerate(drawn.items()):
            short = cols - (len(drawn) - (k // cols) * cols) if k // cols == rows_n - 1 else 0   # a last row that is not full sits in the middle
            x, y = pad + (k % cols) * (cell + pad) + max(short, 0) * (cell + pad) // 2, pad + (k // cols) * (cell + top + pad)
            dr.text((x + 2, y + 4), f"{sid}  {lib[sid]['name']}" if cjk else sid, fill="black", font=cjk or _font(18))
            DG.sheet(spec).save(REF / "compositions" / f"{sid}.jpg", quality=90)
            sh.paste(DG.diagram(spec, (cell, cell)), (x, y + top))
        sh.save(REF / "compositions.jpg", quality=88)
        np.savez_compressed(LINES, **{sid: _edges(DG.diagram(spec, (240, 240), labels=False, frame=False), 240).astype(np.uint8)
                                      for sid, spec in drawn.items()})
    L = ["# 构图库", "",
         "一张图先从这里列出几个摆得出原文那一点的构图原型，程序在里面抽一个，再去找素材。这份文档由程序的 `skeletons` 命令从 `scripts/collage/skeletons/` 生成，不要手改。布局图和它在同一个文件夹里。", "",
         "## 怎么用", "",
         "- **一个布局摆得出好几种关系，一种关系也有好几个布局可去。** 先问：这段文字最要紧的那一点，是什么和什么的关系？"
         "一件事在变、两边对照、从很多里出一个、指出一点、一股力、盖着和露出来、几样东西并列……然后把摆得出这种关系的布局都找出来。"
         "每个原型下面列着它摆得出的几种关系：是见过的例子，不是全部。看着布局图，你想得出原文那一点怎么放进去，这个布局就算一个。",
         "- **列 2–4 个候选，用哪一个由程序抽。** 所以每一个候选都得是你愿意做的：不要列一个真想用的，再配几个凑数。"
         "候选之间不排名次。同一段文字做两次，可以是两个不同的构图，这是有意的。",
         "- **少有人想到的布局，程序会多给一点机会。** 有几个布局谁都顺手，另几个很少被想到。所以每张图开始时程序点两个布局请你先试"
         "（摆不出原文那一点就不列，写一句为什么）；抽的时候，平时少被列出的布局权重大一些。权重在 `scripts/collage/skeletons/weights.json`，"
         "是拿一批文字的候选名单算出来的（程序的 `weights` 命令），可以用你自己的文字重算。",
         "- **原型只定布局，布局是分层的。** 拼贴是一层盖一层做出来的：每个原型写的是有几层、每层上有哪几个区域、谁盖住谁。",
         "- **谁盖住谁，以文字为准。** 每个原型下面从最底下往上一层一层写着：这一层上是什么、它盖住谁、谁盖住它。照这几行写设计，不用从图上认层。"
         "层只是谁盖住谁，没有高度：上面一层不在下面一层上投影子。同一层的几样东西互不遮挡，除非那一层另外写了。",
         "- **层怎么写进设计。** 从第 1 层写起，照层号的次序写。`fields` 里后写的盖住先写的；`forms` 里的形盖在所有 `fields` 上面，也是后写的在上；"
         "网格线写成 `forms` 里的 `grid`，排在盖住它的形之前。所以一样东西要被后面某一层盖住一部分，它就得写成 `fields` 里的一块（圆的用 `\"shape\": \"circle\"`），"
         "排在盖住它的那一块之前；写成 `forms`，或者排到那一块之后，它就整个浮在上面，层就丢了。个别原型另有写法，写在它那一节的「写进设计」里，照那一句。"
         "程序会查：设计的 `where` 里写每个字母是第几块、第几个形，层序里写了被谁盖住的东西，画出来却压在那一层上面，不放行。",
         "- **布局图只画位置和大小。** 每个原型有一张 `compositions/<编号>.jpg`（和这份文档同一个文件夹）：左边是各层叠在一起的样子，右边是每一层单独的样子，"
         "编号和文字里的层号相同。全部原型的总览在 `compositions.jpg`。",
         "- **字母只是区域的名字。** A、B、C 是不同的东西；C1、C2、C3 是同一样东西出现几次（或同一样东西的几种样子）。"
         "布局图上的灰只是为了把区域分清，不代表任何素材、颜色或明暗。",
         "- **原型不管每个区域用什么做。** 每个字母在这张图里是什么（一张照片、一幅版画、一种画出来的表面、一块实色……），由你读完原文、看完素材定。"
         "两张图用同一个原型，布局相近是应该的；它们的不同在每个字母是什么。",
         "- **网格线自己是一层。** 方格、坐标格这类铺开的线，是压在一块东西上面的一层，不是那块东西的材质：它下面那一块照样要定是什么，"
         "洒上去的形在它上面。有的原型里写了这一层（标着「可有可无」），是因为在现成的图上见过；不是每张图都要它。",
         "- **位置和大小是出发点。** 分界可以挪到素材里已有的一条线上，区域的大小可以跟着素材里的东西调，数量写了「几个」的由你定。挪的是位置和大小，层的次序不挪：文字里写了谁盖住谁，成品里就是谁盖住谁。",
         "- **拿得松一点。** 找回来的素材明显更适合另一个原型，可以换一次，写明看到了什么。",
         "- **哪里不贴切，照实写。** 每个候选都写：原文那一点里，这个布局摆不出来的是什么。", "",
         "| 编号 | 原型 | 它摆得出的关系 |", "|---|---|---|"]
    L += [f"| `{sid}` | {sk['name']} | {'<br>'.join(sk['says'])} |" for sid, sk in lib.items()]
    for sid, sk in lib.items():
        L += ["", f"## {sid}　{sk['name']}", "", "这个布局摆得出的关系（见过的例子，不是全部）：", ""] + [f"- {x}" for x in sk["says"]]
        L += ["", f"层的上下关系（以这里的文字为准；布局图 `compositions/{sid}.jpg` 只画位置和大小，图上的编号就是这里的层号）。从最底下往上：", ""]
        L += order_lines(sk)
        if sk.get("seen"):
            L += ["", "在现成的图上见过的（只是例子，不是要照着做的）：", ""] + [f"- {x}" for x in sk["seen"]]
        L += ["", f"要小心的：{sk['care']}"]
    (REF / "COMPOSITIONS.md").write_text("\n".join(L) + "\n")
    print(f"{len(lib)} 个原型：{shown(REF / 'COMPOSITIONS.md')}" + (f"；{len(drawn)} 张布局图：compositions.jpg、compositions/、{LINES.name}" if drawn else "（没有布局图的原稿，图没有重画）"))
    return 0


def cmd_weights(argv):
    """fit the draw weights from the candidate lists of earlier runs, and write scripts/collage/skeletons/weights.json.
      run.py weights <run folder or brief.json> ... [--point] [--cap 6]
    --point also uses the result for which prototypes ticket 1 points at."""
    cap = float(argv[argv.index("--cap") + 1]) if "--cap" in argv else WEIGHT_CAP
    paths = [pathlib.Path(a) for k, a in enumerate(argv) if not a.startswith("--") and (k == 0 or argv[k - 1] != "--cap")]
    lib, lists = skeletons(), []
    for p in paths:
        f = p / "brief.json" if p.is_dir() else p
        if f.exists():
            l = [c.get("id") for c in json.loads(f.read_text()).get("candidates") or [] if isinstance(c, dict)]
            if l and all(i in lib for i in l):
                lists.append(l)
    if len(lists) < 20:
        raise SystemExit(f"只读到 {len(lists)} 份候选名单，太少，权重没有改（给 20 份以上：每个是一次运行的文件夹，或它的 brief.json）")
    w, e = fit_weights(lists, list(lib), cap)
    old = json.loads(WEIGHTS.read_text()) if WEIGHTS.exists() else {}
    listed = {i: sum(i in l for l in lists) for i in lib}
    data = {"about": "How much each prototype is favoured. draw: its weight when one of an Agent's candidates is drawn. "
                     "point: how often ticket 1 asks the Agent to try it on the text. Fitted with "
                     "`run.py weights <runs>` so that, over those texts, every prototype is expected about "
                     "equally often; 1 where nothing is written. Delete this file for equal chances.",
            "fitted_on": len(lists), "cap": cap, "point": w if "--point" in argv else old.get("point") or {}, "draw": w}
    WEIGHTS.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n")
    print(f"{len(lists)} 份候选名单，平均每个原型该被用到 {len(lists) / len(lib):.1f} 次。")
    for i in lib:
        print(f"  {i}  被列出 {listed[i]:>3} 次  权重 {w[i]:>5}  期望被用到 {e[i]:.1f} 次")
    print(f"写进了 {shown(WEIGHTS)}" + ("（点名也用这组权重）" if "--point" in argv else ""))
    return 0


def cmd_gate(argv):
    """the "done" hook: do not let the turn end while the active run is neither done nor stopped.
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
                print(f"还没做完，不能结束：{run.name} " + {"read": "在工单 1：写好 brief.json", "compose": "在工单 2：写好 design.json", "look": "在工单 3：写好 look.json"}[st["step"]]
                      + f"，然后运行 {cmd_line()} next {run.name}", file=sys.stderr)
                code = 2
    return code


def main(argv):
    cmds = {"start": cmd_start, "next": cmd_next, "status": cmd_status, "render": cmd_render, "demo": cmd_demo, "skeletons": cmd_skeletons, "weights": cmd_weights, "gate": cmd_gate}
    if not argv or argv[0] not in cmds:
        print(__doc__)
        return 1
    return cmds[argv[0]](argv[1:])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
