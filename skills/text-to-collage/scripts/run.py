"""Entry point of the text-to-collage skill. Run it from your project folder:

  python3 <skill>/scripts/run.py start <text file> --id <name>
  python3 <skill>/scripts/run.py demo

It checks the Python version and the three libraries first, and says what to install when one is missing.
"""
import importlib.util, pathlib, shlex, sys

HERE = pathlib.Path(__file__).resolve().parent
NEEDS = {"PIL": "Pillow", "numpy": "numpy", "certifi": "certifi"}


def main():
    if sys.version_info < (3, 10):
        print(f"需要 Python 3.10 或更新，现在是 {sys.version.split()[0]}。 / Python 3.10 or later is required.", file=sys.stderr)
        return 3
    missing = [pkg for mod, pkg in NEEDS.items() if importlib.util.find_spec(mod) is None]
    if missing:
        req = shlex.quote(str(HERE.parent / "requirements.txt"))
        print("缺少 Python 库：" + "、".join(missing) + "。先问用户可不可以安装，可以的话运行下面这一条，再重跑刚才的命令：\n"
              f"  {shlex.quote(sys.executable)} -m pip install -r {req}\n"
              "Missing Python libraries: " + ", ".join(missing) + ". Ask the user before installing, then run the line above and repeat the command.",
              file=sys.stderr)
        return 3
    sys.path.insert(0, str(HERE))
    from collage.make import main as make_main
    return make_main(sys.argv[1:])


if __name__ == "__main__":
    sys.exit(main())
