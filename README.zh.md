<div align="center">

<h1><img alt="text-to-collage：把一段文字做成一张抽象拼贴封面" src="docs/gallery/hero.jpg" width="830"></h1>

**text-to-collage 是一个 Agent skill，能把一段文字做成一张抽象拼贴封面。**

素材用的是博物馆和开放图库里的原件，有 13 种构图，不需要图像生成模型，也不用 API key。

[English](README.md) · 中文

[它做出来的图](#它做出来的图) · [在线样品页](https://chefzihengchen.github.io/text-to-collage/ai-qc-factory/) · [安装](#安装) · [和别的做法比](#和别的做法比) · [为什么做这个](#为什么做这个) · [什么时候别用它](#什么时候别用它)

</div>

<br>

装好以后，直接跟你的 Agent 说：

- *「给这篇公众号文章做一张头图。」*
- *「给这条 LinkedIn 帖子配一张图，要 1.91:1 的。」*
- *「这是 newsletter 这一期的导语，做一张封面。」*
- *「做一张小红书封面，3:4。」*
- *「同一段文字，再做一张。」*

Agent 会先读文字、选一种构图，再去开放馆藏里找素材。做出一张以后它自己检查一遍，有问题就改。8 分钟以内，你会拿到一张 2400×2400 的主图、五个平台尺寸的图和一份素材出处。

<img src="docs/gallery/demo.gif" alt="一次真实运行：原文、Agent 读出的关系和列出的构图、找到的素材、第一版和改后、主图和各个尺寸" width="830">

上面是一次真实运行，原文是英文 README 里「Why I built it」那一节，用了 3.4 分钟。可以点开看完整的成品报告页（含 2400×2400 主图、五个平台尺寸和素材出处）：[中文样品 1](https://chefzihengchen.github.io/text-to-collage/ai-qc-factory/) · [中文样品 2](https://chefzihengchen.github.io/text-to-collage/ai-label/) · [英文样品](https://chefzihengchen.github.io/text-to-collage/)。

## 它做出来的图

下面九张都是用它做的。

<table>
<tr>
  <td width="33%"><img src="docs/gallery/wall-01.jpg"></td>
  <td width="33%"><img src="docs/gallery/wall-02.jpg"></td>
  <td width="33%"><img src="docs/gallery/wall-03.jpg"></td>
</tr>
<tr>
  <td><img src="docs/gallery/wall-04.jpg"></td>
  <td><img src="docs/gallery/wall-05.jpg"></td>
  <td><img src="docs/gallery/wall-06.jpg"></td>
</tr>
<tr>
  <td><img src="docs/gallery/wall-07.jpg"></td>
  <td><img src="docs/gallery/wall-08.jpg"></td>
  <td><img src="docs/gallery/wall-09.jpg"></td>
</tr>
</table>

## 安装

需要 Python 3.10 以上，还有一个会写代码的 Agent。我是在 Claude Code 里做的，在 Claude Code、Codex 和 Antigravity 里都测过。

它是一个标准的 Agent Skill，读这种格式的 Agent 都能装，包括 Claude Code、Codex 和 Cursor。在你自己的项目文件夹里运行（这条命令要 Node.js 22.20 以上，没有就用下面 clone 的方式）：

```bash
npx skills add ChefZihengChen/text-to-collage
```

用 Claude Code 的话，也可以装成插件。在对话里输入：

```
/plugin install text-to-collage --marketplace ChefZihengChen/text-to-collage
```

然后跟你的 Agent 说：

> 给下面这段文字做一张封面：（贴上你的文字）

第一次用的时候，skill 会检查三个 Python 库（Pillow、numpy、certifi），缺了的话 Agent 会先问你再装。做好的图在你项目里的 `text-to-collage/<名字>/out/`。

skill 要上网，去博物馆的开放图库找素材。有的 Agent 默认不让命令联网，Codex 就是这样。用 Codex 的话，在 `~/.codex/config.toml` 里加这两行，再把输入框下面的权限模式选成 Custom (config.toml)：

```toml
[sandbox_workspace_write]
network_access = true
```

skill 一开始就会试能不能联网，连不上会马上告诉你，不用等。联上了接着做就行。

### 用 clone 的方式

```bash
git clone https://github.com/ChefZihengChen/text-to-collage.git
```

```bash
cd text-to-collage
```

```bash
python3 -m pip install -r requirements.txt
```

可以先跑一下示例，确认环境没问题。这一步不需要 Agent，大约 20 秒，会画出 4 张示例图。

```bash
python3 skills/text-to-collage/scripts/run.py demo
```

然后在这个文件夹里打开你的 Agent，让它做封面。`AGENTS.md` 会把它带到 skill。

想自己写设计、不经过 Agent 也可以。照 [`ABSTRACT.md`](skills/text-to-collage/references/ABSTRACT.md) 写一份设计（JSON），或者改 `skills/text-to-collage/examples/abstract/` 里的示例，然后运行：

```bash
python3 skills/text-to-collage/scripts/run.py render skills/text-to-collage/examples/abstract/signal.json --out my-cover
```

## 和别的做法比

一段文字交出去，拿回来的是一张可以直接发的封面。五个平台的尺寸都排好了，素材的出处和许可也列好了。你不用写提示词，不用自己找图，也不用另外买图像模型。

| | text-to-collage | 图像生成模型 | 自己在设计工具里拼 |
|---|---|---|---|
| 你要做的 | **贴一段文字，8 分钟以内拿到图** | 写提示词，不满意再改提示词 | 找图、抠图、摆位置 |
| 画面 | **博物馆和开放图库里的原件：油画、版画、老照片、器物，带着年代和手工的痕迹** | 模型生成的画面 | 你找到什么就用什么 |
| 和文字的关系 | **先读出文字里讲的关系，再按这个关系选构图** | 看提示词怎么写 | 自己想 |
| 拿到手的东西 | **2400×2400 的主图，加五个平台尺寸，每个尺寸都单独排过** | 按指定的比例出图 | 每个尺寸自己重排 |
| 出处和许可 | **每张图附一份清单。只用公有领域、CC0 和 CC BY 的素材，需要署名的都写明了** | 画面是生成的，没有原件 | 自己查，自己记 |
| 花费 | **用你已经在用的 Agent 就行，不用另买图像模型的 key 或订阅** | API key 或订阅 | 你的时间 |

它只做抽象的图，画面上不放字，也不出现具体的人、产品或 logo。

## 为什么做这个

做公司官网的那段时间，我看了很多网页、视觉风格和做图的工具。找到的东西大多是三种结果。第一种只给很小、很简单的素材，单独放着撑不起一个画面。第二种效果很满，一打开就把人淹没了。第三种是照字面翻译，灯泡代表想法，握手代表合作，谁都见过。我想要的是另一种，不吵，但让人愿意停下来看。

难处在于审美很难定义。风格可以拆成符号和配比去模仿，审美更像一种直觉，是做图的人眼睛和手上的经验。我想试试，这种经验能不能写下来，让 Agent 每次都照着做出来。

能写下来的，是做拼贴的人怎么干活：先找出文字里讲的是什么关系，再选构图；素材要看过才决定用哪些；点睛色只用一处，放在事情转折的地方；照字面翻译的现成意象不用。

把审美做成工程，有时要反着来，给不那么顺理成章的选择更高的权重。语言模型算的是下一个最可能出现的东西，做图的人不这样选，有时用的偏偏是最不可能的那一个。所以选构图这一步，Agent 先列出几种讲得通的，程序再从里面抽，平时少被想到的构图抽中的机会更大。

有几处做法是碰过壁才改的。有一阵做出来的图大多是一张照片加一个点、一条线，算不上拼贴，后来建了构图库，现在有 13 种。让程序按算法配色，出来的不如人挑的，所以没有默认配色，颜色由 Agent 看着文字和素材来定。我还试过让另一个 Agent 按我定的标准挑图，它挑中的那张是我觉得最差的，所以程序只检查量得出来的东西，也就是素材的分辨率、清晰度、尺寸和许可。

到现在，这套做法和检查已经能稳定复现，绝大多数时候做出来的图符合我的审美。

画面的样子受 Anthropic 视觉风格的启发，比如剪纸一样的形状、看得出来的手工痕迹和用得很省的颜色。这个项目与 Anthropic 没有关联，也没有用它的任何素材。

## 13 种构图

一种构图只规定布局，也就是分几层、每层有哪几块、哪块压在哪块上面。素材和颜色不在构图里，每张图根据文字和找到的素材另外决定。

<img src="skills/text-to-collage/references/compositions.jpg" alt="13 种构图的布局总览">

同一段文字做两次，得到的图不一样，下面这两张就是。Agent 每次会列出几种合适的构图，程序从里面抽一种，平时较少被选到的构图抽中的机会更大。

<table>
<tr>
  <td width="50%"><img src="docs/gallery/same-text-a.jpg"></td>
  <td width="50%"><img src="docs/gallery/same-text-b.jpg"></td>
</tr>
</table>

## 运行正常时，你会看到

- Agent 动手之前，会先说它从文字里读到了什么关系，并列出 2 到 4 种能表现这个关系的构图。
- 程序从中抽一种。之后 Agent 去找素材，把找到的都看一遍，再决定这张图用哪些。
- 做完一张，Agent 会自己检查，有问题就改，最多改两次。
- `text-to-collage/<名字>/out/` 里有 `master.png`（2400×2400）、五个平台尺寸的图（1.91:1、16:9、4:5、3:4、2.35:1）、`CREDITS.md` 和 `report.html`。每个尺寸都是单独画的，不是从主图上裁出来的。
- 从开始到出图不超过 8 分钟。

如果哪一条和你看到的不一样，请提 issue。

程序会自动检查下面四项，都是可以测量的。

| 检查 | 标准 |
|---|---|
| 真实素材 | 原图长边至少 2000px，放大不超过 1.3 倍 |
| 清晰度 | 模糊（有形状、没细节）的区域超过画面的 6% 就不通过 |
| 尺寸 | 每个平台尺寸里都没有东西被切掉 |
| 许可 | 只用公有领域、CC0 和 CC BY 的素材，出处写进 `CREDITS.md` |

## 这套图的规则

每张图只表现文字里的一个关系。画面由两类东西拼成，一类是真实素材（油画、版画、老照片、器物），一类是程序画的印刷表面（纸、方格纸、等高线、实色卡纸），上面再叠平涂的几何形。文字的情绪或观点很强时，会加上光和运动的效果。点睛色只用一处，其他颜色根据这段文字的内容来选，没有默认配色。画面上不放字。完整的规则见 [`ABSTRACT.md`](skills/text-to-collage/references/ABSTRACT.md)，仓库里各个文件夹是什么见 [`docs/FOLDERS.md`](docs/FOLDERS.md)。

## 什么时候别用它

| 你需要 | 更合适的做法 |
|---|---|
| 图上有标题或正文 | 排版工具。它的画面上没有字。 |
| 具体的人、产品或界面 | 照片或截图 |
| 一套长得一样的系列封面 | 模板。它每次做出来的都不一样。 |
| 几秒钟出图 | 图像生成模型 |
| 能分层修改的源文件 | 设计工具。它交的是图片。 |

## 许可

代码用 MIT 许可证，见 [`LICENSE`](LICENSE)。工具找来的真实素材各有自己的许可，每张图的出处写在它的 `CREDITS.md` 里。这一页上的图的出处在 [`docs/gallery/CREDITS.md`](docs/gallery/CREDITS.md)。

## 关于

作者是 **Ziheng Chen**，可以在 [GitHub](https://github.com/ChefZihengChen) 和 [LinkedIn](https://www.linkedin.com/in/zane-chen-374b8b2ab/) 找到我。

觉得有用的话，给仓库点个 star。
