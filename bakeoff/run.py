#!/usr/bin/env python3
"""Image-model bake-off: every material spec x every model, one image each, on fal.ai.

  python3 run.py --dry-run   check params against fal's published schemas, show cost; spends nothing
  python3 run.py             generate (needs FAL_KEY in ../.env); stops before going over budget_usd

Outputs go to out/<model>/<spec>.png, a cost log to out/log.json, and a contact sheet to out/sheet.html.
Images already in out/ are skipped, so a re-run only fills gaps.
"""
import json, os, sys, time, urllib.request, urllib.error, pathlib, ssl

try:  # python.org builds on macOS ship without CA certificates
    import certifi
    _CTX = ssl.create_default_context(cafile=certifi.where())
except ImportError:
    _CTX = ssl.create_default_context(cafile="/etc/ssl/cert.pem") if os.path.exists("/etc/ssl/cert.pem") else None
urllib.request.install_opener(urllib.request.build_opener(urllib.request.HTTPSHandler(context=_CTX)))

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "out"
SPECS = json.loads((HERE / "specs.json").read_text())


def load_key():
    env = HERE.parent / ".env"
    if env.exists():
        for line in env.read_text().splitlines():
            if line.strip().startswith("FAL_KEY="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    return os.environ.get("FAL_KEY")


def http(url, data=None, headers=None, timeout=60):
    req = urllib.request.Request(url, data=json.dumps(data).encode() if data is not None else None,
                                 headers={"Content-Type": "application/json", **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout, context=_CTX) as r:
        return json.loads(r.read())


def schema_input(endpoint):
    d = http(f"https://fal.ai/api/openapi/queue/openapi.json?endpoint_id={endpoint}")
    s = d["components"]["schemas"]
    name = next(k for k in s if k.lower().endswith("input"))
    return s[name].get("properties", {})


def check_params(model):
    props = schema_input(model["endpoint"])
    problems = []
    for k, v in model["params"].items():
        if k not in props:
            problems.append(f"unknown param {k}")
            continue
        p = props[k]
        enum = p.get("enum")
        if enum is None and "anyOf" in p:
            for alt in p["anyOf"]:
                if "enum" in alt:
                    enum = (enum or []) + alt["enum"]
                if alt.get("type") == "object" or "$ref" in alt:
                    enum = None  # free-form alternative allowed
                    break
        if enum is not None and v not in enum:
            problems.append(f"{k}={v!r} not in {enum}")
    return problems


def generate(model, spec, key):
    body = {"prompt": spec["prompt"] + " " + SPECS["common_suffix"], **model["params"]}
    auth = {"Authorization": f"Key {key}"}
    t0 = time.time()
    sub = http(f"https://queue.fal.run/{model['endpoint']}", body, auth)
    while True:
        st = http(sub["status_url"], headers=auth)
        if st.get("status") == "COMPLETED":
            break
        if time.time() - t0 > 600:
            raise TimeoutError("no result after 10 minutes")
        time.sleep(2)
    res = http(sub["response_url"], headers=auth)
    url = res["images"][0]["url"]
    dest = OUT / model["id"] / f"{spec['id']}.png"
    dest.parent.mkdir(parents=True, exist_ok=True)
    urllib.request.urlretrieve(url, dest)
    return {"seconds": round(time.time() - t0, 1), "request_id": sub.get("request_id")}


def sheet():
    rows = []
    for m in SPECS["models"]:
        cells = "".join(
            f'<td><img src="{m["id"]}/{s["id"]}.png" onerror="this.replaceWith(\'—\')"></td>' for s in SPECS["specs"])
        rows.append(f'<tr><th>{m["id"]}<br><small>{m["maker"]}<br>transparent: {"yes" if m["transparent"] else "no"}</small></th>{cells}</tr>')
    head = "".join(f'<th>{s["id"]}<br><small>{s["role"]}</small></th>' for s in SPECS["specs"])
    html = f"""<!DOCTYPE html><meta charset="utf-8"><title>bake-off</title>
<style>body{{font:14px system-ui;margin:24px}}table{{border-collapse:collapse}}td,th{{border:1px solid #ddd;padding:8px;vertical-align:top}}
td{{background:repeating-conic-gradient(#eee 0 25%,#fff 0 50%) 0 0/16px 16px}}img{{width:220px;height:220px;object-fit:contain;display:block}}</style>
<h1>Bake-off: 5 specs × 5 models</h1><p>Checkerboard = transparent area.</p><table><tr><th></th>{head}</tr>{''.join(rows)}</table>"""
    (OUT / "sheet.html").write_text(html)


def main():
    dry = "--dry-run" in sys.argv
    models, specs = SPECS["models"], SPECS["specs"]
    est = sum(m["est_usd"] for m in models) * len(specs)
    print(f"{len(models)} models x {len(specs)} specs = {len(models) * len(specs)} images, estimated ${est:.2f} (cap ${SPECS['budget_usd']:.2f})")
    bad = False
    for m in models:
        probs = check_params(m)
        print(f"  {m['id']:<14} {m['endpoint']:<48} {'OK' if not probs else '; '.join(probs)}")
        bad |= bool(probs)
    if bad or dry:
        sys.exit(1 if bad else 0)
    if est > SPECS["budget_usd"]:
        sys.exit("estimate over budget; edit specs.json")
    key = load_key()
    if not key:
        sys.exit("no FAL_KEY: put FAL_KEY=... in .env")
    OUT.mkdir(exist_ok=True)
    logf = OUT / "log.json"
    log = json.loads(logf.read_text()) if logf.exists() else {}
    for m in models:
        for s in specs:
            k = f"{m['id']}/{s['id']}"
            if (OUT / m["id"] / f"{s['id']}.png").exists():
                continue
            try:
                log[k] = {"ok": True, **generate(m, s, key)}
                print("done ", k, log[k]["seconds"], "s")
            except urllib.error.HTTPError as e:
                log[k] = {"ok": False, "error": f"HTTP {e.code}: {e.read()[:300].decode(errors='ignore')}"}
                print("FAIL ", k, log[k]["error"])
            except Exception as e:
                log[k] = {"ok": False, "error": repr(e)[:300]}
                print("FAIL ", k, log[k]["error"])
            logf.write_text(json.dumps(log, indent=1, ensure_ascii=False))
    sheet()
    print("contact sheet:", OUT / "sheet.html")


if __name__ == "__main__":
    main()
