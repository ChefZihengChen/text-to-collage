"""Run the tool once the way a real user would, in a clean place (spec ⑤, D-060).

  python3 tools/clean_run.py <text file> --id <name> [--model claude-opus-5-5] [--effort high] [--timeout 90] [--say "one more sentence"]

Copies the tool (no work/, no project memory, no workspace notes) into an empty temp folder, and runs plain `claude -p` with the fixed start prompt (prompts/start_v2.md) on the
user's subscription. Permissions are scoped (edits, the collage commands, reading, sub-Agents), never bypassed.
Afterwards the run folder is copied back to work/clean/<name>/ together with clean_run.json: the time it took,
the model, the claude version, the Agent's last message, and the user-level settings that still applied
(names only, not their content).
"""
import datetime as dt, json, pathlib, shutil, subprocess, sys, tempfile, time

ROOT = pathlib.Path(__file__).resolve().parents[1]
COPY = ["collage", "docs", "spec", "examples", "prompts", "styles", ".claude/settings.json", ".claude/skills",
        "AGENTS.md", "CLAUDE.md", "README.md", "requirements.txt",
        "eval/teach/index.json", "eval/teach/img", "eval/teach/annotations.md"]
TOOLS = ["Read", "Glob", "Grep", "Write", "Edit", "Agent", "Task",
         "Bash(python3 -m collage.make:*)", "Bash(python3 -m collage.make *)",
         "Bash(python3 -m collage.run:*)", "Bash(python3 -m collage.run *)"]


def user_settings():
    """what of the user's own setup a clean run still carries (D-060): names only."""
    home = pathlib.Path.home() / ".claude"
    out = {}
    md = home / "CLAUDE.md"
    out["全局 CLAUDE.md"] = f"有（{len(md.read_text().splitlines())} 行）" if md.exists() else "没有"
    sf = home / "settings.json"
    if sf.exists():
        s = json.loads(sf.read_text())
        out["全局设置里的键"] = sorted(s)
        out["全局钩子"] = sorted((s.get("hooks") or {}).keys())
        out["启用的插件"] = sorted(k for k, v in (s.get("enabledPlugins") or {}).items() if v)
    skills = home / "skills"
    out["全局 skill 数"] = len([p for p in skills.iterdir() if p.is_dir()]) if skills.exists() else 0
    return out


def main(argv):
    text_file = pathlib.Path(argv[0])
    rid = argv[argv.index("--id") + 1]
    model = argv[argv.index("--model") + 1] if "--model" in argv else "claude-opus-5-5"
    effort = argv[argv.index("--effort") + 1] if "--effort" in argv else "high"
    timeout = int(argv[argv.index("--timeout") + 1]) if "--timeout" in argv else 90
    dest = ROOT / "work" / "clean" / rid
    if dest.exists():
        raise SystemExit(f"{dest} 已经存在，换一个 --id")
    text = text_file.read_text().strip()
    if text.startswith("---"):                  # test files carry front matter; a real user pastes only the text
        text = text.split("---", 2)[2].strip()
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="collage-clean-"))
    for rel in COPY:
        src = ROOT / rel
        if not src.exists():
            continue
        (tmp / rel).parent.mkdir(parents=True, exist_ok=True)
        if src.is_dir():
            shutil.copytree(src, tmp / rel, ignore=shutil.ignore_patterns("__pycache__"))
        else:
            shutil.copy(src, tmp / rel)
    tpl = (ROOT / "prompts" / "start_v2.md").read_text()
    say = argv[argv.index("--say") + 1] if "--say" in argv else ""      # one more sentence a user might add, before the text
    head, body = tpl.split("-->", 1)[1].strip().split("{{text}}", 1)
    prompt = head.rstrip() + (say and "\n" + say) + "\n\n" + text + body
    cmd = ["claude", "-p", prompt, "--model", model, "--effort", effort, "--output-format", "stream-json", "--verbose",
           "--permission-mode", "acceptEdits", "--allowedTools", *TOOLS]
    ver = subprocess.run(["claude", "--version"], capture_output=True, text=True).stdout.strip()
    t0 = time.time()
    started = dt.datetime.now().isoformat(timespec="seconds")
    print(f"临时文件夹 {tmp}；开始 {started}", flush=True)
    try:
        r = subprocess.run(cmd, cwd=tmp, capture_output=True, text=True, timeout=timeout * 60)
        out, err, code = r.stdout, r.stderr, r.returncode
    except subprocess.TimeoutExpired as e:
        out, err, code = (e.stdout or b"").decode() if isinstance(e.stdout, bytes) else (e.stdout or ""), "timeout", -1
    minutes = round((time.time() - t0) / 60, 1)
    res, opened, ran = {"raw": out[-4000:]}, [], []     # the last line is the result; before it, every tool call
    for line in out.splitlines():
        try:
            ev = json.loads(line)
        except Exception:
            continue
        if ev.get("type") == "result":
            res = ev
        for c in ((ev.get("message") or {}).get("content") or []) if ev.get("type") == "assistant" else []:
            if isinstance(c, dict) and c.get("type") == "tool_use":
                i = c.get("input") or {}
                if c.get("name") in ("Read", "Glob", "Grep"):
                    opened.append(str(i.get("file_path") or i.get("path") or i.get("pattern") or "").replace(str(tmp) + "/", "").replace("/private" + str(tmp) + "/", ""))
                elif c.get("name") == "Bash":
                    ran.append(str(i.get("command", ""))[:200])
    dest.parent.mkdir(parents=True, exist_ok=True)
    runs = [p for p in (tmp / "work").iterdir() if p.is_dir() and p.name != "demo"] if (tmp / "work").exists() else []
    if runs:
        shutil.copytree(runs[0], dest)
    else:
        dest.mkdir()
    info = {"id": rid, "started": started, "minutes": minutes, "model": model, "effort": effort, "claude": ver,
            "exit": code, "prompt_version": "start_v2", "temp": str(tmp), "run_folder": runs[0].name if runs else None,
            "result": res.get("result") if isinstance(res, dict) else None,
            "num_turns": res.get("num_turns") if isinstance(res, dict) else None,
            "said": say, "opened": opened, "ran": ran, "stderr_tail": (err or "")[-1500:], "user_settings": user_settings()}
    (dest / "clean_run.json").write_text(json.dumps(info, ensure_ascii=False, indent=1))
    print(f"用时 {minutes} 分钟，退出码 {code}。结果在 {dest}")
    return 0 if code == 0 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
