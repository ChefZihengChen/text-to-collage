# Collage Cover

根据一段文字，生成一张抽象拼贴封面。
Turn a piece of text into an abstract collage cover. (English summary below.)

给它一个词、一句口号、一条帖子或一整篇文章，它交回：

- 一张 2400×2400 的主图，加 5 个平台尺寸（1.91:1、16:9、4:5、3:4、2.35:1）。每个尺寸单独画，不是从主图裁的；
- 一页报告（文字在左、图在右，用时、清晰度检查结果）；
- 素材出处（用了真实素材时）。

画面用两种素材：程序画出来的印刷质感的表面（纸、方格纸、等高线、雪花、雾面、星空、磁力线、细胞、光斑、粗石……），和开放素材库里的真实图片（只用公有领域、CC0、CC BY）。每段文字用多少画的、多少真的，由 Agent 先判断（全部程序画 / 两种混用 / 以真实素材为主），三个方案分开试，看了预览再挑。一个大的形穿过各块，每到一块换一种状态。不接任何图像生成模型，不需要 API key。

## 安装

要 Python 3.10 或更新。

```bash
git clone <这个仓库的地址> collage-cover
```

```bash
cd collage-cover
```

```bash
python3 -m pip install -r requirements.txt
```

检查装好了没有（不需要任何 Agent，约 15 秒，画出 4 张示例）：

```bash
python3 -m collage.make demo
```

图在 `work/demo/`。

## 用法

这个工具由一个会写代码的 Agent 来开：Agent 读文字、想画面、挑图，程序负责画和检查。

**在 Claude Code 里：** 在这个文件夹里打开 Claude Code，说：

> 给下面这段文字做一张封面：……

仓库自带 skill（`.claude/skills/collage-cover/`），Claude 会照它做，一张图 8 分钟以内。成品在 `work/<名字>/out/`，打开里面的 `report.html` 看。

**别的 Agent（Codex、Cursor 等）：** 入口是 `AGENTS.md`。Agent 要能运行 `python3`、读写文件、看图片。

**不用 Agent，自己写设计：** 照 `docs/ABSTRACT.md` 写一份设计（JSON），或者改 `examples/abstract/` 里的示例，然后：

```bash
python3 -m collage.make render examples/abstract/signal.json --out work/my-cover
```

## 它保证什么，不保证什么

程序把关的是量得出来的：

| 检查 | 标准 |
|---|---|
| 像素 | 主图 2400×2400 |
| 真实素材 | 原图长边 ≥2000px，放大不超过 1.3 倍 |
| 清晰度 | 可以有局部模糊；「有形状、没细节」的区域超过画面 6% 不放行 |
| 尺寸 | 每个平台尺寸单独画，没有东西被切掉 |
| 可重复 | 同一份设计画两次是同一张图 |
| 许可 | 真实素材只用公有领域、CC0、CC BY，出处写进 `CREDITS.md` |

好不好看、对不对味，程序不判断，交给开它的 Agent 和你自己。真实素材里有没有可读的文字、logo、认得出的人脸，也要靠 Agent 看。

## 文件夹

| 位置 | 是什么 |
|---|---|
| `collage/make.py` | 快流程：三张工单（方案、挑素材、挑图），出一张图 |
| `collage/abstract/` | 画图：表面（`surfaces.py`）、合成（`compose.py`）、清晰度检查（`quality.py`） |
| `collage/tickets/` | 程序交给 Agent 的工单 |
| `docs/ABSTRACT.md` | 设计语言：怎么想、设计怎么写 |
| `examples/abstract/` | 4 份示例设计 |
| `collage/run.py`、`docs/RUN.md` | 「细做」流程（约 20 分钟）：用真实素材抠图拼贴，三个构思各做成成品再终审 |
| `spec/SPEC.md` | 规格书 |

## English

**What it does.** Give it a word, a tagline, a post or a full article. A coding agent reads the text, judges the material mix (surfaces drawn by the program, real pictures from open collections, or both), writes three designs with different mixes, looks at the previews and picks one; the program draws a 2400×2400 master plus five platform sizes (each drawn on its own, never cropped), a report page and credits. No image-generation model, no API key.

**Install.** Python 3.10+, then `python3 -m pip install -r requirements.txt`. Run `python3 -m collage.make demo` to draw the four bundled examples and check the install.

**Use.** Open the folder in Claude Code and say "make a cover for this text: …". The bundled skill (`.claude/skills/collage-cover/`) drives the three-ticket flow (designs, material picks, final pick) in under 8 minutes. Other agents start from `AGENTS.md`. Without an agent, write a design by hand (see `docs/ABSTRACT.md`, in Chinese) and run `python3 -m collage.make render <design.json>`.

**What is checked.** Pixel size, source resolution of any real material, large blurred areas (more than 6% of the picture with shapes but no detail fails), repeatability, and licences (public domain, CC0, CC BY only). Taste is left to the agent and to you.

The tickets and docs are written in Chinese; agents handle them fine and report in your language.
