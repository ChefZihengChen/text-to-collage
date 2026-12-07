# Collage Cover

根据一段文字，生成一张抽象拼贴封面。
Turn a piece of text into an abstract collage cover. (English summary below.)

给它一个词、一句口号、一条帖子或一整篇文章，它交回：

- 一张 2400×2400 的主图，加 5 个平台尺寸（1.91:1、16:9、4:5、3:4、2.35:1）。每个尺寸单独画，不是从主图裁的；
- 一页报告（文字在左、图在右，用时、清晰度检查结果）；
- 素材出处（用了真实素材时）。

Agent 像做拼贴的人那样做：先读懂文字，按文字里的关系从构图库（14 个原型）里列出几个摆得出它的构图，程序在里面抽一个（平时少被想到的构图机会大一些），出去翻素材（三家艺术馆藏和两个图库里的公有领域、CC0、CC BY 图片），把翻到的摊开看，再决定这张图用什么做、怎么摆；做一张，退后看，有毛病就改。手上有两类东西：开放素材库里的真实图片（油画、版画、老照片、器物、今天的照片），和程序画出来的印刷质感的表面（纸、方格纸、等高线、雾面、星空、实色卡纸……）；再加平涂的几何形、光和运动。用多少真的、多少画的，每张图看着素材定。不接任何图像生成模型，不需要 API key。

## 安装

要 Python 3.10 或更新。

```bash
git clone https://github.com/ChefZihengChen/collage-cover.git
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
| `collage/make.py` | 快流程：三张工单（读和列候选构图、看素材做一张、退后看），出一张图 |
| `collage/skeletons/` | 构图库：每个原型一个文件，只有文字（它摆得出的几种关系、一层一层的布局、要小心什么）。原型只定布局：有几层、每层上有哪几个区域（A、B、C）、谁压着谁；不定哪个区域用什么做。每个原型的布局图在 `docs/compositions/`，由 `collage/diagram.py` 画。自己加原型：在这里加一个文件，把布局图的原稿（写法见 `collage/diagram.py` 开头）放进一个文件夹，运行 `python3 -m collage.make skeletons --sketches <文件夹>`，重新生成布局图和 `docs/COMPOSITIONS.md` |
| `collage/diagram.py` | 画原型的布局图：各层叠在一起的样子，加每一层单独的样子 |
| `collage/abstract/` | 画图：表面（`surfaces.py`）、合成（`compose.py`）、清晰度检查（`quality.py`） |
| `collage/tickets/` | 程序交给 Agent 的工单 |
| `docs/ABSTRACT.md` | 设计语言：怎么想、设计怎么写 |
| `docs/COMPOSITIONS.md` | 构图库的说明，给 Agent 读的：每个原型说的关系和它一层一层的布局。`docs/compositions/<编号>.jpg` 是各个原型的布局图，`docs/compositions.jpg` 是总览 |
| `examples/abstract/` | 4 份示例设计 |
| `collage/run.py`、`docs/RUN.md` | 「细做」流程（约 20 分钟）：用真实素材抠图拼贴，三个构思各做成成品再终审 |
| `spec/SPEC.md` | 规格书 |

## 许可证

代码用 MIT 许可证，见 `LICENSE`。工具找回来的真实素材各有各的许可（公有领域、CC0、CC BY），每张图的出处写在它自己的 `CREDITS.md` 里。

## English

**What it does.** Give it a word, a tagline, a post or a full article. A coding agent reads the text, lists the compositions that can carry the relation the text is about, from a library of fourteen prototypes (a prototype fixes the layout only; the program draws one of the listed ones, with a larger chance for layouts that are seldom listed, so the same text can come out differently and no layout goes unused), gathers material from open collections (three art museums and two image libraries), looks at what it found, makes one picture from it together with surfaces drawn by the program, steps back and revises at most twice; the program draws a 2400×2400 master plus five platform sizes (each drawn on its own, never cropped), a report page and credits. No image-generation model, no API key.

**Install.** Python 3.10+, then `python3 -m pip install -r requirements.txt`. Run `python3 -m collage.make demo` to draw the four bundled examples and check the install.

**Use.** Open the folder in Claude Code and say "make a cover for this text: …". The bundled skill (`.claude/skills/collage-cover/`) drives the three-ticket flow (read and choose a composition, look and compose, step back) in under 8 minutes. Other agents start from `AGENTS.md`. Without an agent, write a design by hand (see `docs/ABSTRACT.md`, in Chinese) and run `python3 -m collage.make render <design.json>`.

**What is checked.** Pixel size, source resolution of any real material, large blurred areas (more than 6% of the picture with shapes but no detail fails), repeatability, and licences (public domain, CC0, CC BY only). Taste is left to the agent and to you.

The tickets and docs are written in Chinese; agents handle them fine and report in your language.

**Licence.** The code is under the MIT licence (see `LICENSE`). Material the tool gathers keeps its own licence (public domain, CC0, CC BY); each picture's sources are listed in its `CREDITS.md`.
