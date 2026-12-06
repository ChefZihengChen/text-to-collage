"""The inspector of collage run: hard checks on what the Agent wrote for each ticket (docs/RUN.md).

Each check returns a list of (level, message).
  "hard": the form is wrong (a field missing, a number out of range); the run cannot go on until it is fixed.
  "gate": one of the nine hard gates of spec/SPEC.md ② 2.2 fails (the message starts with its number, H1–H9).
          It blocks like "hard"; after three failed fixes the run stops and tells the user why (D-051).
  "rule": a rule of the project is broken; after two failed tries it is let through as a warning in the report.
The inspector checks form and what can be counted. Whether a picture is good is judged by eye (tickets 6 and 7).
"""
import json, re
from PIL import Image
from .sources import licence_kind

Image.MAX_IMAGE_PIXELS = None
GRAMMARS = ("G1", "G2", "G3", "G4")
LEVELS = ("静", "张", "野")
DIST = ("literal", "metaphor", "far")
LIBRARIES = ("met", "aic", "cleveland", "openverse", "wikimedia")
FIELDS_PER_STRUCTURE = {"full": (1, 1), "split_v": (2, 2), "split_h": (2, 2), "bands_v": (3, 3), "bands_h": (3, 3),
                        "quadrants": (4, 4), "hole": (2, 2), "hinge": (2, 2), "spiral": (2, 8)}
CHUNK = 3000


# ---------- text ----------

def units(text):
    """rough length: Chinese characters + Latin words."""
    return len(re.findall(r"[一-鿿]", text)) + len(re.findall(r"[A-Za-z][A-Za-z'’-]*", text))


def tier(text):
    u = units(text)
    if u <= 3:
        return "word"
    if u <= 30:
        return "sentence"
    if u <= 300:
        return "short"
    if u <= 10000:                      # D-010: up to 10,000 characters / words is still guaranteed
        return "medium"
    if u <= 25000:
        return "long"
    return "book"


_QUOTES = "\"'“”‘’「」『』《》〈〉"


def _norm(s):
    s = re.sub(r"\s+", "", s)
    return "".join(ch for ch in s if ch not in _QUOTES).lower()


def find(quote, text):
    """position of a quote in the text (whitespace and quote marks ignored; "……" / "..." may skip a part), or None."""
    t = _norm(text)
    parts = [p for p in re.split(r"……|…|\.\.\.", quote) if _norm(p)]
    if not parts:
        return None
    pos, first = 0, None
    for p in parts:
        i = t.find(_norm(p), pos)
        if i < 0:
            return None
        first = i if first is None else first
        pos = i + len(_norm(p))
    return first


def _load(path):
    try:
        return json.loads(path.read_text()), None
    except FileNotFoundError:
        return None, f"没有找到 {path.name}"
    except json.JSONDecodeError as e:
        return None, f"{path.name} 不是合法的 JSON：{e}"


# ---------- ticket 1: the card ----------

def card(ctx):
    c, err = _load(ctx.run / "card.json")
    if err:
        return [("hard", err)]
    P = []
    for k in ("core", "tension", "movement", "seeds", "avoid", "energy"):
        if not c.get(k):
            P.append(("hard", f"card.json 缺字段 {k}"))
    if P:
        return P
    seeds = c["seeds"]
    if not 3 <= len(seeds) <= 5:
        P.append(("rule", f"种子要 3–5 个，现在 {len(seeds)} 个"))
    for i, s in enumerate(seeds, 1):
        for k in ("image", "meaning", "source", "distance"):
            if not s.get(k):
                P.append(("hard", f"种子 {i} 缺 {k}"))
        if s.get("distance") and s["distance"] not in DIST:
            P.append(("hard", f"种子 {i} 的 distance 是 {s['distance']!r}，只能是 literal / metaphor / far"))
    if all(s.get("distance") == "literal" for s in seeds):
        P.append(("rule", "至少要有一个种子不是 literal（metaphor 或 far）"))
    e = c["energy"]
    if e.get("level") not in LEVELS:
        P.append(("hard", f"energy.level 是 {e.get('level')!r}，只能是 静 / 张 / 野"))
    if not e.get("why"):
        P.append(("rule", "energy.why 要写为什么是这一档"))
    tr = ctx.tier
    if tr not in ("word", "sentence"):
        pos = []
        for i, s in enumerate(seeds, 1):
            p = find(s.get("source", ""), ctx.text)
            if p is None:
                P.append(("rule", f"种子 {i} 的 source 在原文里找不到：{s.get('source', '')[:60]!r}。要逐字照抄原句"))
            else:
                pos.append(p)
        for q in e.get("evidence") or []:
            if find(q, ctx.text) is None:
                P.append(("rule", f"energy.evidence 在原文里找不到：{q[:60]!r}"))
        n_chunks = len(_norm(ctx.text)) // CHUNK + 1
        if n_chunks >= 3 and len({p // CHUNK for p in pos}) < 3:
            P.append(("rule", f"原文能切成 {n_chunks} 块（每块约 {CHUNK} 字），种子只来自 {len({p // CHUNK for p in pos})} 块，至少要 3 块"))
    return P


# ---------- ticket 2: three concepts, each with its own materials list ----------

def _single_ok(c):
    """a one-material concept must say why, in the two terms of ② 2.1 (D-026)."""
    sg = c.get("single") or {}
    return bool(str(sg.get("complete", "")).strip() and str(sg.get("reshape", "")).strip())


def concepts(ctx):
    p, err = _load(ctx.run / "plan.json")
    if err:
        return [("hard", err)]
    P = []
    cs = p.get("concepts") or []
    if len(cs) != 3:
        P.append(("hard", f"要正好三个构思（三个都会做成成品），现在 {len(cs)} 个"))
    ids = [c.get("id") for c in cs]
    if len(set(ids)) != len(ids) or not all(isinstance(i, str) and re.fullmatch(r"[A-Z]", i or "") for i in ids):
        P.append(("hard", f"构思的 id 要是不重复的一个大写字母（A、B、C），现在是 {ids}"))
    gs = []
    for c in cs:
        cid = c.get("id")
        g = str(c.get("grammar", ""))[:2]
        if g not in GRAMMARS:
            P.append(("hard", f"构思 {cid} 的 grammar {c.get('grammar')!r} 要以 G1–G4 开头"))
        gs.append(g)
        if not c.get("picture"):
            P.append(("rule", f"构思 {cid} 缺 picture（画面一句话）"))
        ms = c.get("materials") or []
        if not ms:
            P.append(("hard", f"构思 {cid} 没有素材清单 materials"))
        elif len(ms) > 5:
            P.append(("gate", f"H7 构思 {cid} 列了 {len(ms)} 件素材，最多 5 件"))
        elif len(ms) == 1 and not _single_ok(c):
            P.append(("gate", f"H9 构思 {cid} 只有 1 件素材：要么再加一块，要么写 single 的两条理由"
                              f"（complete：这块素材自己就把论点说完了；reshape：做什么改变形状的加工）"))
        slots = [m.get("slot", "") for m in ms]
        if len(set(slots)) != len(slots):
            P.append(("hard", f"构思 {cid} 的 slot 重名：{slots}"))
        for m in ms:
            sl = m.get("slot", "")
            if not re.fullmatch(r"[a-z][a-z0-9_]*", sl):
                P.append(("hard", f"构思 {cid} 的 slot {sl!r} 只能用小写英文、数字和下划线，以字母开头"))
            if len(m.get("queries") or []) < 2:
                P.append(("rule", f"构思 {cid} 的素材 {sl} 至少要 2 个搜索词"))
            bad = [x for x in m.get("sources") or [] if x not in LIBRARIES]
            if bad:
                P.append(("hard", f"构思 {cid} 的素材 {sl} 的 sources 里有不认识的库 {bad}，只能用 {list(LIBRARIES)}"))
    if len(set(gs)) != len(gs):
        P.append(("rule", f"三个构思的语法重复了：{gs}"))
    return P


# ---------- ticket 3: picks (in a concept's own folder) ----------

MAX_SEARCH_ROUNDS = 6       # D-048


def _cands(ctx, slot):
    cf = ctx.run / "candidates" / slot / "candidates.json"
    return json.loads(cf.read_text()) if cf.exists() else []


def pieces(ctx):
    """how many material pieces the picture will have: every picked image counts (a list pick counts each)."""
    n = 0
    for x in ctx.plan.get("picks") or []:
        if x.get("pick") is None or x.get("more"):
            continue
        n += len(x["pick"]) if isinstance(x["pick"], list) else 1
    return n


def picks(ctx):
    p, err = _load(ctx.run / "plan.json")
    if err:
        return [("hard", err)]
    P = []
    pk = {x.get("slot"): x for x in p.get("picks") or []}
    rounds = (ctx.state.get("search") or {})
    asked_more = False
    for m in p.get("materials") or []:
        s = m["slot"]
        if s not in pk:
            P.append(("hard", f"素材 {s} 还没挑（plan.json 的 picks 里没有它）"))
            continue
        x = pk[s]
        if x.get("more"):                               # another search round instead of a pick
            asked_more = True
            if not isinstance(x["more"], list) or len(x["more"]) < 1:
                P.append(("hard", f"素材 {s} 的 more 要写新的英文搜索词列表"))
            if rounds.get(s, {}).get("rounds", 1) >= MAX_SEARCH_ROUNDS:
                P.append(("hard", f"素材 {s} 已经搜了 {MAX_SEARCH_ROUNDS} 轮（上限）：删掉 more，用现有候选里最好的那张，why 里写明"))
            continue
        if x.get("pick") is None:                      # a slot the picture turned out not to need
            if not x.get("why"):
                P.append(("rule", f"素材 {s} 不用了（pick 是 null），写一句为什么"))
            continue
        cands = _cands(ctx, s)
        ns = x.get("pick") if isinstance(x.get("pick"), list) else [x.get("pick")]
        for n in ns:
            if not isinstance(n, int) or not 0 <= n < len(cands):
                P.append(("hard", f"素材 {s} 的编号 {n!r} 不在候选里（0–{len(cands) - 1}）"))
                continue
            c = cands[n]
            if c.get("error"):
                P.append(("hard", f"素材 {s} 的 #{n} 缩略图都没下载成功，换一张"))
            if licence_kind(c.get("licence")) is None:
                P.append(("gate", f"H1 素材 {s} 的 #{n} 授权是 {c.get('licence')!r}，只收公有领域、CC0、CC BY（不收 BY-SA、NC、ND）"))
            if licence_kind(c.get("licence")) == "by" and not (c.get("author") or c.get("credit")):
                P.append(("gate", f"H1 素材 {s} 的 #{n} 是 CC BY，但素材库没给作者，署名写不出来：换一张"))
            if not c.get("page"):
                P.append(("gate", f"H1 素材 {s} 的 #{n} 没有来源链接：换一张"))
        cr = x.get("crop")
        if cr is not None and not (isinstance(cr, list) and len(cr) == 4 and 0 <= cr[0] < cr[2] <= 1 and 0 <= cr[1] < cr[3] <= 1):
            P.append(("hard", f"素材 {s} 的 crop {cr!r} 要是四个 0–1 之间的数 [左, 上, 右, 下]，左 < 右，上 < 下"))
        if not x.get("why"):
            P.append(("rule", f"素材 {s} 缺一句挑选理由 why"))
    if asked_more:
        return [m for m in P if m[0] != "rule"]        # the picks are finished after the extra search
    n = pieces(ctx)
    concept = p.get("concept") or {}
    if n == 0:
        P.append(("hard", "所有素材都写了 pick: null，至少要用一件"))
    elif n > 5:
        P.append(("gate", f"H7 挑了 {n} 块素材，最多 5 块"))
    elif n == 1 and not _single_ok(concept):
        P.append(("gate", "H9 只用了 1 块素材：再挑一块，或者在 plan.json 的 concept 里写 single 的两条理由"
                          "（complete：这块素材自己就把论点说完了；reshape：做什么改变形状的加工，只加点和线不算）"))
    return P


# ---------- ticket 4: the layout spec ----------

def layout_spec(ctx):
    p, err = _load(ctx.run / "plan.json")
    if err:
        return [("hard", err)]
    lay = p.get("layout")
    if not lay:
        return [("hard", "plan.json 里还没有 layout")]
    P = []
    st = lay.get("structure")
    if st not in FIELDS_PER_STRUCTURE:
        return [("hard", f"structure {st!r} 不认识，只能是 {list(FIELDS_PER_STRUCTURE)}")]
    fs = lay.get("fields") or []
    lo, hi = FIELDS_PER_STRUCTURE[st]
    if not lo <= len(fs) <= hi:
        P.append(("hard", f"{st} 要 {lo}{'' if lo == hi else f'–{hi}'} 场，现在 {len(fs)} 场"))
    for i, f in enumerate(fs):
        mp = ctx.run / "materials" / str(f.get("material"))
        if not mp.exists():
            P.append(("hard", f"第 {i} 场的素材 {f.get('material')!r} 不在 materials/ 里"))
            continue
        W, H = Image.open(mp).size
        k = f.get("key")
        if k is None:
            continue
        for name in ("box", "core"):
            b = k.get(name)
            if b is None:
                if name == "box":
                    P.append(("hard", f"第 {i} 场的 key 缺 box"))
                continue
            if not (len(b) == 4 and b[0] < b[2] and b[1] < b[3]):
                P.append(("hard", f"第 {i} 场的 {name} {b} 要写 [左, 上, 右, 下]，左 < 右，上 < 下"))
                continue
            if b[0] < -2 or b[1] < -2 or b[2] > W + 2 or b[3] > H + 2:
                P.append(("hard", f"第 {i} 场的 {name} {b} 超出了素材（{W}×{H}）"))
            if min(b[2] - b[0], b[3] - b[1]) < 40:
                P.append(("rule", f"第 {i} 场的 {name} {b} 太窄，不到 40px"))
    if st == "hole" and not lay.get("hole"):
        P.append(("hard", "hole 结构要写 hole（形状、大小、位置）"))
    if st == "hinge" and not lay.get("piece"):
        P.append(("hard", "hinge 结构要写 piece（轮廓、cut_points、hinge、angles）"))
    return P


# ---------- ticket 5: pick, render, style ----------

def render_spec(ctx):
    p, err = _load(ctx.run / "plan.json")
    if err:
        return [("hard", err)]
    P = []
    lay = p.get("layout") or {}
    cf = ctx.run / "layout" / "candidates.json"
    n = len(json.loads(cf.read_text())) if cf.exists() else 0
    if not isinstance(lay.get("pick"), int) or not 1 <= lay["pick"] <= max(n, 1):
        P.append(("hard", f"layout.pick {lay.get('pick')!r} 要是候选编号 1–{n}"))
    if not lay.get("why"):
        P.append(("rule", "layout.why 要写一句挑这个候选的理由"))
    r = p.get("render")
    if not r or not r.get("steps"):
        return P + [("hard", "plan.json 里还没有 render，或者 render 没有 steps")]
    steps = r["steps"]
    n_points = sum(1 for s in steps if "point" in s)
    if n_points > 1:
        P.append(("gate", f"H8 有 {n_points} 个强调点，点睛色只能出现在一处"))
    if ctx.energy == "静":
        loud = [s["fx"] for s in steps if "fx" in s and s["fx"] not in ("punch", "vignette")]
        if loud:
            P.append(("rule", f"档位「静」不加光效，现在用了 {loud}"))
    stl = p.get("style") or {}
    miss = [k for k in ("grammar", "structure", "seams", "energy_fx", "choices") if k not in stl]
    if miss:
        P.append(("rule", f"style 缺 {miss}"))
    return P


# ---------- ticket 6: self-review (in a concept's folder) ----------

EYE_GATES = ("H2", "H5")                 # the gates only an eye can check; the program covers the other seven
PROGRAM_GATES = {"H1": "许可和来源链接：挑素材时程序查过", "H3": "8 个尺寸主体不被切：排版候选只收做得到的",
                 "H4": "同一份配方出同一张图：渲染不带随机", "H6": "主体占比或出血：排版候选只收做得到的",
                 "H7": "最多 5 块素材：程序数过", "H8": "点睛色一处：程序数过", "H9": "至少 2 块（或单张的两条理由）：程序数过"}
SCORES = ("S1", "S2", "S3", "S4", "S5", "S6", "S7")
SENTENCES = {"link": ("S1",), "blind": ("S1", "S2"), "mood": ("S2",), "point": ("S2",), "sum": ("S4",),
             "glance": ("S4",), "lines": ("S5",)}
VERDICTS = ("pass", "redo:5", "redo:4", "redo:3")
MAX_RETURNS = 3                          # D-049


def yes(v):
    return v is True or str(v).strip().lower() in ("是", "yes", "true", "y")


def passline(gates, scores, sentences=None):
    """② 2.5: the items that fail the pass line (empty list = passes). A 2.6 sentence left empty fails its items."""
    bad = [k for k in EYE_GATES if not (gates.get(k) or {}).get("ok")]
    if not yes(scores.get("S1")):
        bad.append("S1")
    for k, lo in (("S2", 4), ("S4", 4), ("S3", 3), ("S5", 3), ("S6", 3), ("S7", 3)):
        v = scores.get(k)
        if not isinstance(v, int) or v < lo:
            bad.append(k)
    if sentences is not None:
        for key, items in SENTENCES.items():
            if not str(sentences.get(key, "")).strip():
                bad += [i for i in items if i not in bad]
    return bad


def _score_form(sc, who):
    P = []
    if not (yes(sc.get("S1")) or str(sc.get("S1")).strip().lower() in ("否", "no", "false", "n")):
        P.append(("hard", f"{who}S1 只答 是 / 否"))
    for k in SCORES[1:]:
        v = sc.get(k)
        if not isinstance(v, int) or not 1 <= v <= 5:
            P.append(("hard", f"{who}{k} 要是 1–5 的整数"))
    return P


def review(ctx):
    p, err = _load(ctx.run / "plan.json")
    if err:
        return [("hard", err)]
    rv = p.get("review") or {}
    P = []
    gates = rv.get("gates") or {}
    for k in EYE_GATES:
        if not isinstance(gates.get(k), dict) or "ok" not in gates[k]:
            P.append(("hard", f"review.gates 缺 {k} 的表态（ok 和 note）"))
    sc = rv.get("scores") or {}
    P += _score_form(sc, "review.scores 的 ")
    sn = rv.get("sentences") or {}
    miss = [k for k in SENTENCES if k not in sn]
    if miss:
        P.append(("hard", f"review.sentences 缺 {miss}（写不出来就写空字符串，对应的项算不合格）"))
    v = rv.get("verdict")
    if v not in VERDICTS:
        P.append(("hard", f"verdict {v!r} 只能是 {list(VERDICTS)}"))
    if P:
        return P
    bad = passline(gates, sc, sn)
    if v == "pass" and bad and ctx.state["rounds"] < MAX_RETURNS:
        P.append(("hard", f"没过合格线（{'、'.join(bad)}），不能 pass：退回重做（redo:5 / redo:4 / redo:3）。"
                          f"已退回 {ctx.state['rounds']} 次，退满 {MAX_RETURNS} 次以后才照样交付"))
    return P


# ---------- ticket 7: the final review (a fresh Agent, in the run's main folder) ----------

def final(ctx, ids):
    f, err = _load(ctx.run / "final.json")
    if err:
        return [("hard", err)]
    P = []
    pics = f.get("pictures") or {}
    for i in ids:
        x = pics.get(i)
        if not isinstance(x, dict):
            P.append(("hard", f"final.json 的 pictures 缺 {i}"))
            continue
        P += _score_form(x, f"构思 {i} 的 ")
        for k in EYE_GATES:
            if not isinstance(x.get(k), bool):
                P.append(("hard", f"构思 {i} 的 {k} 要写 true / false"))
    if f.get("pick") not in ids:
        P.append(("hard", f"pick {f.get('pick')!r} 要是 {ids} 之一"))
    if not f.get("why"):
        P.append(("hard", "why 要写为什么挑这张，另外几张差在哪"))
    if P:
        return P
    ok = [i for i in ids if not passline({k: {"ok": pics[i][k]} for k in EYE_GATES}, pics[i])]
    if ok and f["pick"] not in ok:
        P.append(("hard", f"有过了合格线的（{'、'.join(ok)}），挑的 {f['pick']} 没过：要挑过了合格线的"))
    return P
