"""Search materials for a run and build one contact sheet per slot, so the agent can look and pick.

  python3 -m collage.fetch work/<run>/plan.json            search every slot in plan["materials"]
  python3 -m collage.fetch work/<run>/plan.json --pick slot=N [slot=N ...]   download the full image of candidate N

Candidates land in work/<run>/candidates/<slot>/; picks in work/<run>/materials/<slot>.jpg with a
credits entry in work/<run>/credits.json.
"""
import textwrap
import io, json, pathlib, re, sys, threading, time, urllib.error, urllib.request
from PIL import Image, ImageDraw
from .sources import search, UA, _CTX


def _get_bytes(url, timeout):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout, context=_CTX) as r:
        return r.read()


def _wikimedia_thumb(url, width=3840):
    """upload.wikimedia.org/wikipedia/commons/a/ab/Name.jpg -> .../commons/thumb/a/ab/Name.jpg/3840px-Name.jpg"""
    m = re.match(r"(https://upload\.wikimedia\.org/wikipedia/commons)/(\w/\w\w)/([^?]+)", url)
    if not m:
        return None
    base, d, name = m.groups()
    thumb = f"{width}px-{name}" + (".jpg" if name.lower().endswith((".tif", ".tiff")) else "")
    if name.lower().endswith((".tif", ".tiff")):
        thumb = "lossy-page1-" + thumb
    return f"{base}/thumb/{d}/{name}/{thumb}"


_SLOW = {"upload.wikimedia.org": 0.6}     # hosts that refuse bursts: seconds to leave between two requests
_LOCKS, _LAST = {}, {}


def _paced(url, timeout):
    """one request; to a host that refuses bursts, requests queue up and keep a distance."""
    host = url.split("/")[2] if "://" in url else ""
    gap = _SLOW.get(host)
    if not gap:
        return _get_bytes(url, timeout)
    with _LOCKS.setdefault(host, threading.Lock()):
        wait = _LAST.get(host, 0) + gap - time.time()
        if wait > 0:
            time.sleep(wait)
        try:
            return _get_bytes(url, timeout)
        finally:
            _LAST[host] = time.time()


def download(url, timeout=60, waits=(0, 4, 9)):
    """the file at url. Wikimedia refuses bursts and often full originals to scripts (HTTP 429 / 403): its
    3840 px rendering is asked first (enough for a 2400 px canvas), requests to it keep a distance, and a
    refusal is retried after a wait."""
    url = url.split("?utm_")[0]
    alt = _wikimedia_thumb(url) if "/commons/thumb/" not in url else None
    last = None
    for k, wait in enumerate(waits):
        time.sleep(wait)
        for u in ([alt] if alt else []) + [url]:
            try:
                return _paced(u, timeout)
            except urllib.error.HTTPError as e:
                last = e
                if e.code == 404 and u == alt:              # smaller than 3840 px: there is no such rendering
                    continue
                if e.code not in (429, 403, 503):
                    raise
    raise last


MIN_EDGE = 2000   # long edge a candidate needs to count as sharp enough (D-048)


def edge_label(c):
    """the candidate's long edge as the collection reports it: "2400px ok", "1686px", or "?px" (not reported)."""
    sz = c.get("size")
    if not sz or not all(sz):
        return "?px"
    e = max(sz)
    return f"{e}px ok" if e >= MIN_EDGE else f"{e}px"


def sheet(images, dest, cell=260, labels=None, titles=None):
    """numbered thumbnails; `titles`: what each collection calls the picture, two short lines under its number."""
    cols = 4
    head = 24 + (28 if titles else 0)
    rows = (len(images) + cols - 1) // cols
    S = Image.new("RGB", (cols * cell, rows * (cell + head)), "white")
    d = ImageDraw.Draw(S)
    for i, im in enumerate(images):
        x, y = (i % cols) * cell, (i // cols) * (cell + head)
        if im is not None:
            t = im.copy()
            t.thumbnail((cell - 10, cell - 10))
            S.paste(t, (x + (cell - t.width) // 2, y + head + (cell - t.height) // 2))
        d.text((x + 6, y + 4), f"#{i}" + (f"  {labels[i]}" if labels else ""), fill="black")
        if titles:
            name = " ".join(str(titles[i] or "").encode("latin-1", "replace").decode("latin-1").split())
            lines = textwrap.wrap(name, 40)
            for k, part in enumerate(lines[:2]):
                d.text((x + 6, y + 18 + 13 * k), part + ("..." if k == 1 and len(lines) > 2 else ""), fill="#444444")
    S.save(dest, quality=85)


def search_slots(plan_path, keep=()):
    """returns {slot: {"n": candidates with a thumbnail, "errors": {library: "failed on k of n search words: error"}}}.
    Slots named in keep whose queries and libraries did not change since the last search keep their candidates
    (a redo of one slot does not re-roll the others). Sheets of slots no longer in the plan are removed."""
    plan = json.loads(plan_path.read_text())
    run = plan_path.parent
    (run / "candidates").mkdir(exist_ok=True)
    slots = {m["slot"] for m in plan["materials"]}
    for old in (run / "candidates").glob("*_sheet.jpg"):
        if old.name[:-len("_sheet.jpg")] not in slots:
            old.unlink()
    summary = {}
    for m in plan["materials"]:
        slot = m["slot"]
        d = run / "candidates" / slot
        ask = {k: m.get(k) for k in ("queries", "sources", "per_source", "max")}
        if slot in keep and (d / "ask.json").exists() and json.loads((d / "ask.json").read_text()) == ask \
                and (d / "summary.json").exists() \
                and json.loads((d / "summary.json").read_text()).get("n"):
            summary[slot] = json.loads((d / "summary.json").read_text())
            print(f"{slot}: unchanged, kept {summary[slot]['n']} candidates")
            continue
        cands, seen, fails = [], set(), {}
        for q in m["queries"]:
            res, errs = search(q, n=m.get("per_source", 4), sources=m.get("sources"))
            for lib, e in errs.items():
                fails.setdefault(lib, []).append(e)
            for r in res:
                key = (r["source"], r["id"])
                if key not in seen:
                    seen.add(key)
                    r["query"] = q
                    cands.append(r)
        cands = cands[: m.get("max", 16)]
        if d.exists():
            for f in d.glob("*.jpg"):
                f.unlink()
        d.mkdir(parents=True, exist_ok=True)
        thumbs = _thumbs(cands, d)
        lost = _sheet(run, slot, cands, thumbs)
        nq = len(m["queries"])
        errors = {lib: f"{len(es)}/{nq} 个搜索词没响应：{es[-1][:90]}" for lib, es in fails.items()}
        summary[slot] = {"n": sum(t is not None for t in thumbs), "errors": errors, "thumbs_failed": lost, "rounds": 1,
                         "sharp": sum(edge_label(c).endswith("ok") for c in cands)}
        (d / "ask.json").write_text(json.dumps(ask, ensure_ascii=False))
        (d / "summary.json").write_text(json.dumps(summary[slot], ensure_ascii=False))
        print(f"{slot}: {summary[slot]['n']} candidates" + (f" ({lost} thumbnails failed to load)" if lost else ""))
    return summary


def _thumbs(cands, d, start=0):
    out = []
    for i, c in enumerate(cands[start:], start):
        try:
            im = Image.open(io.BytesIO(download(c["thumb"]))).convert("RGB")
            im.save(d / f"{i:02d}.jpg", quality=85)
            out.append(im)
        except Exception as e:
            c["error"] = repr(e)[:120]
            out.append(None)
    return out


def _sheet(run, slot, cands, thumbs):
    """write candidates.json and the contact sheet (each cell labelled with its number and long edge); returns how
    many thumbnails failed to load."""
    d = run / "candidates" / slot
    (d / "candidates.json").write_text(json.dumps(cands, indent=1, ensure_ascii=False))
    sh = run / "candidates" / f"{slot}_sheet.jpg"
    if any(t is not None for t in thumbs):
        sheet(thumbs, sh, labels=[edge_label(c) for c in cands])
    else:
        sh.unlink(missing_ok=True)
    return sum(t is None for t in thumbs)


def more(run, slot, queries, sources=None, per_source=4):
    """one more search round for a slot (D-048): new candidates are appended, so the numbers already seen stay valid.
    Returns the slot's updated summary."""
    d = run / "candidates" / slot
    cands = json.loads((d / "candidates.json").read_text()) if (d / "candidates.json").exists() else []
    seen = {(c["source"], c["id"]) for c in cands}
    start, fails = len(cands), {}
    for q in queries:
        res, errs = search(q, n=per_source, sources=sources)
        for lib, e in errs.items():
            fails.setdefault(lib, []).append(e)
        for r in res:
            if (r["source"], r["id"]) not in seen:
                seen.add((r["source"], r["id"]))
                r["query"] = q
                cands.append(r)
    d.mkdir(parents=True, exist_ok=True)
    old = [Image.open(d / f"{i:02d}.jpg") if (d / f"{i:02d}.jpg").exists() else None for i in range(start)]
    thumbs = old + _thumbs(cands, d, start)
    lost = _sheet(run, slot, cands, thumbs)
    sm = json.loads((d / "summary.json").read_text()) if (d / "summary.json").exists() else {"rounds": 1}
    sm.update({"n": sum(t is not None for t in thumbs), "thumbs_failed": lost, "added": len(cands) - start,
               "rounds": sm.get("rounds", 1) + 1, "sharp": sum(edge_label(c).endswith("ok") for c in cands),
               "errors": {lib: f"{len(es)}/{len(queries)} 个搜索词没响应：{es[-1][:90]}" for lib, es in fails.items()}})
    (d / "summary.json").write_text(json.dumps(sm, ensure_ascii=False))
    return sm


def pick(plan_path, picks):
    run = plan_path.parent
    credits_f = run / "credits.json"
    credits = json.loads(credits_f.read_text()) if credits_f.exists() else {}
    (run / "materials").mkdir(exist_ok=True)
    for p in picks:
        slot, ns = p.split("=")
        ns = ns.split(",")
        cands = json.loads((run / "candidates" / slot / "candidates.json").read_text())
        for k, n in enumerate(ns):
            c = cands[int(n)]
            name = slot if len(ns) == 1 else f"{slot}_{k}"
            im = Image.open(io.BytesIO(download(c["image"]))).convert("RGB")
            size = list(im.size)                     # what was actually downloaded (D-048)
            im.thumbnail((6000, 6000))  # keep resolution for hard crops
            im.save(run / "materials" / f"{name}.jpg", quality=92)
            credits[name] = {kk: c.get(kk, "") for kk in ("source", "id", "title", "licence", "page", "credit", "query",
                                                          "author", "licence_url")}
            credits[name]["size"] = size
            credits[name]["candidate"] = int(n)
            print(f"{name}: #{n} {c['title'][:60]} ({c['source']})")
    credits_f.write_text(json.dumps(credits, indent=1, ensure_ascii=False))
    return credits


if __name__ == "__main__":
    pp = pathlib.Path(sys.argv[1])
    if "--pick" in sys.argv:
        pick(pp, sys.argv[sys.argv.index("--pick") + 1:])
    else:
        search_slots(pp)
