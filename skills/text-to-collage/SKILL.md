---
name: text-to-collage
description: Make an abstract collage cover from a piece of text (a word, a tagline, a post or a full article), with a 2400×2400 master, platform sizes, a report page and source credits, in under 8 minutes. Use when the user asks for a cover, header image, illustration or collage for a post, article or newsletter. 根据一段文字生成一张抽象拼贴封面；用户说「给这段文字做封面」「做张配图」「做张拼贴」时用。
license: MIT
compatibility: Needs Python 3.10+ with Pillow, numpy and certifi, internet access to open museum and image collections, and an agent that can run python3, read and write files, and look at images.
---

# 抽象拼贴封面

程序和资料都在这份说明所在的文件夹里（下面写作 `<skill>`：里面有 `scripts/`、`references/`、`examples/`）。你做判断（这段文字要画哪一点、用哪个构图、挑哪些素材、怎么摆、退后看哪里要改），程序做其余的（搜真实素材、画图、量清晰度、出各平台尺寸、写报告）。你不用写代码。用用户说话的语言回报。

## 怎么做（快流程，默认）

命令都在用户的项目文件夹里运行，不要 `cd` 进 `<skill>`（Python 不要加 `-I`）。成品放在项目文件夹下的 `text-to-collage/<名字>/`。程序打印的每张工单里都写着下一步要运行的完整命令和要读的文件的路径，照着用。

第一次运行时程序如果说缺 Python 库：先问用户可不可以装，可以再运行它给的那一条安装命令。

程序要上网搜素材。`start` 一开始就会试一下能不能联网，连不上会在工单 1 前面说【这条命令没有联网】：照它说的申请联网，申请不了就马上告诉用户，不要等做完工单 1。你的运行环境如果默认不让命令联网（沙箱），每一次运行 `next` 都为这条命令申请联网权限（第一次搜素材，后面下载素材）；程序说【连不上素材库】就是没联上，申请到了再运行同一条命令，不要在没有素材的情况下做图。

1. 开始：`python3 <skill>/scripts/run.py start <文字文件> --id <名字>`，或 `python3 <skill>/scripts/run.py start --text "原文" --id <名字>`。程序打印工单 1。
2. 工单 1（读、列候选构图、列素材）：读 `<skill>/references/ABSTRACT.md` 和构图库 `<skill>/references/COMPOSITIONS.md`，写 `text-to-collage/<名字>/brief.json`：读懂文字的卡片、摆得出文字里那种关系的 2–4 个候选原型（工单会点两个布局请你先试，摆不出的写进 `passed`）、6–10 条围着原文那一点找素材的检索词。运行 `python3 <skill>/scripts/run.py next <名字>`，程序在候选里按权重抽一个（平时少被列出的布局机会大一些），再去所有开放素材库里找，每条给一张候选表。
3. 工单 2（看、做一张）：把候选表都打开真的看，看完再定用多少真实素材、多少画出来的表面，对着原型的布局图 `<skill>/references/compositions/<编号>.jpg` 定每个字母在这张图里是什么，位置和大小跟着素材里的线和明暗调，写 `text-to-collage/<名字>/design.json`（只做一张）。运行 `next`：没通过就照列出的改；通过了程序画出预览。
4. 工单 3（退后看）：打开 `text-to-collage/<名字>/look.jpg` 真的看（主图、手机上的大小、横幅、竖图），写 `text-to-collage/<名字>/look.json`。有明显的毛病就改，最多改两次。运行 `next`，程序出成品。
5. 程序打印「做完了」。把 `text-to-collage/<名字>/out/report.html` 给用户看。

像做拼贴的人那样做：心里先有一个大概的摆法，再去翻素材，摆法跟着手上的东西改。构图库里的每一个都是原型：它只定布局，而且是分层的（有几层、每层上有哪几个区域、谁盖住谁：这些在 `references/COMPOSITIONS.md` 里用文字一层一层写明，布局图只画位置和大小），区域只用字母叫（A、B、C 是不同的东西，C1、C2、C3 是同一样东西出现几次）。每个区域用什么做、什么颜色，原型不管，是这张图自己的。

整个过程要在 8 分钟以内：工单一次写完，不反复打磨；退后看没有明显毛病就不改。

其他命令（都是 `python3 <skill>/scripts/run.py` 后面跟）：`status <名字>`；`demo`（不需要你，画出自带示例，用来检查安装）；`render <design.json>`（直接画一份设计）。

## 规矩

- 只写工单指定的文件（`brief.json`、`design.json`、`look.json`）。不改 `<skill>` 里的任何东西，不看 `text-to-collage/` 里别的运行，不自己写 Python 去画图或修图。
- 工单让你看图，就真的打开图看（用你读图片的工具）。
- 程序把关的是量得出来的东西：主图 2400×2400；真实素材原图长边 ≥2000px、放大不超过 1.3 倍；大面积模糊（有形状没细节的区域超过画面 6%）不放行；最多 5 块（原型 k09 可以到 6 块）、4 个形；点睛色一处；空着的纸不超过画面的 35%，方格纸、网格线各不超过 20%；真实素材不落在模仿真实材质的底上；主体占到画面宽或高的 40% 以上或出血；原型写明的层序要对（该被盖住的东西不能压在上面）；整张图不能只有一块画出来的底加形和线；同一份设计画两次是同一张图。没过就改；同一步改 3 次还过不了，程序会自己停下并用大白话说明，把那段说明原样告诉用户，不要绕过。
- 真实素材只用公有领域、CC0、CC BY 的，出处写在 `out/CREDITS.md`。画面里不能有可读的文字、logo、水印，也不能有认得出是谁的人脸：这三样程序量不出来，要你看。
- 不接任何图像生成模型，不需要 API key。
- 说做完之前，运行 `status <名字>` 确认这次运行是「做完了」或「停下了」；都不是就接着做。有的环境装了钩子，没做完时它会拦住你，照它说的接着做。

## 做完回报

一行：构图 ｜ 画面一句话 ｜ 用时；再给出报告页路径。用用户给的那段文字的语言回报：英文的文字，回报、报告页、素材出处都是英文（程序会按原文的语言出报告页，并在工单里提醒你用哪种语言写）。
