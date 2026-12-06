"""Open-collection search adapters. Each adapter returns a list of candidate dicts:

  {source, id, title, thumb, image, licence, page, credit, author, licence_url, size}

Only items the collection itself marks as public domain, CC0 or CC BY (no BY-SA, NC, ND) are returned
(spec/SPEC.md ② H1, D-011). `size` is [width, height] of the image `image` points to, when the collection says it;
None when it does not (the program measures it after download). Collections whose terms bar AI tools from
picking (Unsplash, Pexels, Pixabay) are not added.
Add a collection by writing one function with the same signature and listing it in ADAPTERS.
"""
import html, json, re, ssl, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor

try:
    import certifi
    _CTX = ssl.create_default_context(cafile=certifi.where())
except ImportError:  # pragma: no cover
    _CTX = ssl.create_default_context()

def licence_kind(lic):
    """"pd" (public domain, PDM, CC0), "by" (CC BY, any version) or None (BY-SA, NC, ND, unknown)."""
    l = (lic or "").upper().replace("-", " ").replace("_", " ")
    if re.search(r"\bCC ?0\b|\bPDM\b|PUBLIC DOMAIN", l) or re.match(r"PD\b", l):
        return "pd"
    if re.search(r"\bCC BY\b", l) and not re.search(r"\b(SA|NC|ND)\b", l):
        return "by"
    return None


def _plain(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", s or ""))).strip()


UA = {"User-Agent": "open-collage/0.1 (research prototype)", "AIC-User-Agent": "open-collage/0.1"}


def _get(url, timeout=25):
    """JSON from url. A rate limit (HTTP 429 / 503) gets one more try after 3 s; an API that answers with an
    error body (Wikimedia does when it throttles) raises, so a throttled library is reported, not taken as
    "nothing found"."""
    import time, urllib.error
    req = urllib.request.Request(url, headers=UA)
    for attempt in (0, 1):
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=_CTX) as r:
                data = json.loads(r.read())
            break
        except urllib.error.HTTPError as e:
            if attempt or e.code not in (429, 503):
                raise
            time.sleep(3)
    if isinstance(data, dict) and isinstance(data.get("error"), dict):
        raise RuntimeError(f"API error: {data['error'].get('code', '')} {data['error'].get('info', '')}"[:160])
    return data


def met(q, n=8):
    base = "https://collectionapi.metmuseum.org/public/collection/v1"
    # v1/search was retired 2026-10-01; v1.1 is paginated
    ids = _get(f"{base}.1/search?hasImages=true&limit={n * 3}&q={urllib.parse.quote(q)}").get("objectIDs") or []
    out = []

    def one(i):
        try:
            o = _get(f"{base}/objects/{i}")
        except Exception:
            return None
        if not (o.get("isPublicDomain") and o.get("primaryImageSmall")):
            return None
        return {"source": "met", "id": str(i), "title": o.get("title", ""), "thumb": o["primaryImageSmall"],
                "image": o.get("primaryImage") or o["primaryImageSmall"], "licence": "CC0 (Met Open Access)",
                "page": o.get("objectURL", ""), "credit": f"The Metropolitan Museum of Art, {o.get('creditLine', '')}".strip(", "),
                "author": o.get("artistDisplayName", ""), "licence_url": "", "size": None}

    with ThreadPoolExecutor(8) as ex:
        for r in ex.map(one, ids):
            if r:
                out.append(r)
            if len(out) >= n:
                break
    return out


def _aic_size(o):
    t = o.get("thumbnail") or {}
    w, h = t.get("width"), t.get("height")
    if not (w and h):
        return None
    f = min(1, 1686 / w)
    return [round(w * f), round(h * f)]


def aic(q, n=8):
    url = ("https://api.artic.edu/api/v1/artworks/search?" + urllib.parse.urlencode({
        "q": q, "limit": n * 2, "fields": "id,title,image_id,is_public_domain,artist_display,thumbnail",
        "query[term][is_public_domain]": "true"}))
    out = []
    for o in _get(url).get("data", []):
        if not (o.get("is_public_domain") and o.get("image_id")):
            continue
        iid = o["image_id"]
        out.append({"source": "aic", "id": str(o["id"]), "title": o.get("title", ""),
                    "thumb": f"https://www.artic.edu/iiif/2/{iid}/full/400,/0/default.jpg",
                    "image": f"https://www.artic.edu/iiif/2/{iid}/full/1686,/0/default.jpg",
                    "licence": "CC0 (Art Institute of Chicago)", "page": f"https://www.artic.edu/artworks/{o['id']}",
                    "credit": f"Art Institute of Chicago; {o.get('artist_display', '')}".strip("; "),
                    "author": o.get("artist_display", ""), "licence_url": "", "size": _aic_size(o)})
        if len(out) >= n:
            break
    return out


def cleveland(q, n=8):
    url = "https://openaccess-api.clevelandart.org/api/artworks/?" + urllib.parse.urlencode(
        {"q": q, "cc0": 1, "has_image": 1, "limit": n})
    out = []
    for o in _get(url).get("data", []):
        imgs = o.get("images") or {}
        web = (imgs.get("web") or {}).get("url")
        if not web or o.get("share_license_status") != "CC0":
            continue
        pr = imgs.get("print") or {}
        full = pr.get("url") or web
        sz = [int(pr["width"]), int(pr["height"])] if pr.get("url") and pr.get("width") and pr.get("height") else None
        out.append({"source": "cleveland", "id": str(o["id"]), "title": o.get("title", ""), "thumb": web, "image": full,
                    "licence": "CC0 (Cleveland Museum of Art)", "page": o.get("url", ""),
                    "credit": "The Cleveland Museum of Art", "author": ", ".join(c.get("description", "") for c in o.get("creators") or []),
                    "licence_url": "", "size": sz})
    return out


def openverse(q, n=8):
    url = "https://api.openverse.org/v1/images/?" + urllib.parse.urlencode(
        {"q": q, "license": "cc0,pdm,by", "page_size": n, "mature": "false"})
    out = []
    for o in _get(url).get("results", []):
        code, ver = (o.get("license") or "").lower(), o.get("license_version") or ""
        lic = {"cc0": "CC0", "pdm": "PDM", "by": f"CC BY {ver}".strip()}.get(code)
        if not lic or licence_kind(lic) is None:
            continue
        w, h = o.get("width"), o.get("height")
        out.append({"source": "openverse", "id": o["id"], "title": o.get("title", ""), "thumb": o.get("thumbnail") or o["url"],
                    "image": o["url"], "licence": f"{lic} (via Openverse, {o.get('source', '')})",
                    "page": o.get("foreign_landing_url", ""), "credit": o.get("creator") or o.get("source", ""),
                    "author": o.get("creator") or "", "licence_url": o.get("license_url") or "",
                    "size": [w, h] if w and h else None})
    return out


def wikimedia(q, n=8):
    """Wikimedia Commons files whose licence field says public domain, CC0 or CC BY. Large originals, good for hard crops."""
    url = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode({
        "action": "query", "format": "json", "generator": "search", "gsrnamespace": 6, "gsrsearch": q,
        "gsrlimit": n * 2, "prop": "imageinfo", "iiprop": "url|size|extmetadata|mime", "iiurlwidth": 600})
    out = []
    pages = sorted(_get(url).get("query", {}).get("pages", {}).values(), key=lambda p: p.get("index", 0))
    for p in pages:
        ii = (p.get("imageinfo") or [{}])[0]
        meta = ii.get("extmetadata", {})
        lic = (meta.get("LicenseShortName", {}) or {}).get("value", "")
        if not ii.get("mime", "").startswith("image/") or licence_kind(lic) is None:
            continue
        w, h = ii.get("width"), ii.get("height")
        out.append({"source": "wikimedia", "id": str(p["pageid"]), "title": p["title"].removeprefix("File:"),
                    "thumb": ii.get("thumburl") or ii["url"], "image": ii["url"], "licence": f"{lic} (Wikimedia Commons)",
                    "page": ii.get("descriptionurl", ""), "credit": "Wikimedia Commons",
                    "author": _plain((meta.get("Artist", {}) or {}).get("value", "")),
                    "licence_url": (meta.get("LicenseUrl", {}) or {}).get("value", ""),
                    "size": [w, h] if w and h else None})
        if len(out) >= n:
            break
    return out


ADAPTERS = {"met": met, "aic": aic, "cleveland": cleveland, "openverse": openverse, "wikimedia": wikimedia}


def search(q, n=6, sources=None):
    """Query every enabled collection in parallel; failures in one collection don't stop the others."""
    sources = sources or list(ADAPTERS)
    results, errors = [], {}

    def run(name):
        try:
            return name, ADAPTERS[name](q, n)
        except Exception as e:
            return name, e

    with ThreadPoolExecutor(len(sources)) as ex:
        for name, r in ex.map(run, sources):
            if isinstance(r, Exception):
                errors[name] = repr(r)[:200]
            else:
                results += r
    return results, errors
