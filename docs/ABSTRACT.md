# 抽象拼贴：怎么想，怎么写设计

一张图是一份设计（JSON）。你写设计，程序照着画。画面上没有文字，也画不出文字。

## 一、怎么想

1. **对准一点。** 有论点的文字，对准论点或论点里关键的一环，不是话题；资讯，对准事实里最新、最反常的一点，不替作者表态；单字或口号，从几层意思里挑一层。
2. **把这一点里的那件事拆成 2–4 个状态。** 例：噪声 → 看得出轮廓 → 可以量。状态是这件事自己的先后或对比，不是文章的段落。
3. **每个状态一块（field），每块一种表面。** 表面是这个状态的质地：没整理的是噪声，看不清的是雾，量得出来的是方格纸。
4. **一个大的形穿过各块，每到一块换一种状态。** 形是抽象的（圆、波、束、带、一排方块），代表那件事本身；它在噪声里是碎的，在纸上才是实的。看图的人不用读字，看形怎么变就明白。
5. **点睛色只有一处，** 落在这件事转过来的那一刻（形第一次成形、被挖穿、有一格不一样）。
6. **能量跟着文字的语气走（card.energy）。** calm 是默认：不加运动。tense：加一点光或一处错位。wild：大胆的光和运动（楔形光束、放射、拖出速度），只给情绪强、主张强的文字。

上面是主干，不是唯一画法。别的画法同样可以用，三个方案要是三种不同的画法：

- **真实素材当一块。** 文字里有非它不可的实物或场景时，一块用开放素材库里的真实图片（`photo`），其余用画出来的表面；真实的东西用真实的图，不拿几何形去画一只手、一栋楼。
- **叠纸。** 一张纸压在底上（可以斜放、撕边），形在底上是线，到纸上被压印或挖穿。
- **挖窗。** 形是一个洞，洞里露出另一种表面（`cut`）。
- **斜切、四格、横带、圆窗。** 分块不只有竖条。
- **螺旋、成排。** 黄金螺旋从一点展开；一排相同的小形里有一个不同。

不要做的：

- 画面一分为二再画一条线；三条等宽的竖条当默认；主形正正地摆在中心。
- 密密麻麻的小记号、小点排成的「流动」。
- 各块只是并排放着，形没有穿过它们。
- 用几何形去拼一个实物（灯泡、握手、齿轮、棋子、向上的箭头）。
- 大面积模糊。`zoom_blur`、`streak`、`swirl` 要留 `keep` ≥ 0.6，程序量到模糊超过 6% 的画面就不放行。
- 画面塞满。留出空的地方，主形才有分量。
- 各块都是平的纸和卡纸。几块之间要有对比：一块暗一块亮，一块有纹理（雪花、雾、石、星空、大理石、细胞）一块干净。

## 二、设计的写法

所有位置是画面的比例：`[x, y]`，x 是宽的几分之几，y 是高的几分之几，左上角是 `[0, 0]`。形的大小（`r`、`size`、`amp`、`width`）是画面短边的几分之几。线宽、间距是 2400px 画布上的像素。所以同一份设计能原样画成正方形、横图、竖图，不用裁。

```json
{
  "id": "A",
  "idea": "一句话：哪个形，穿过哪几种表面，怎么变，点睛色落在哪",
  "palette": {"paper": "#EDE8DC", "ink": "#161715", "deep": "#1D2B4C", "light": "#F2EEE3", "accent": "#E4572E"},
  "layout": {"type": "strips", "at": [0.36, 0.62]},
  "fields": [
    {"surface": "static", "color": "#2A2B29"},
    {"surface": "fog", "edge": "flush"},
    {"surface": "grid", "ground": "paper", "edge": {"type": "torn"}}
  ],
  "forms": [
    {"shape": "wave", "y": 0.52, "amp": 0.15, "length": 0.44,
     "states": [{"style": "broken", "color": "light", "width": 16},
                {"style": "dashed", "color": "light", "width": 12},
                {"style": "solid", "color": "deep", "width": 16}]}
  ],
  "accent": {"at": [0.675, 0.432], "size": 0.017},
  "fx": [{"fx": "vignette", "strength": 0.25}]
}
```

### palette

五六个颜色，你按这段文字的语气自己定，没有默认配色：`paper`（纸）、`ink`（墨）、`deep`（一个深色）、`light`（亮部）、`accent`（点睛色，只用在 accent）。别的地方写颜色时可以写这些名字，也可以直接写 `#RRGGBB`。整张图除点睛色外控制在两三个色相以内。

### layout 和 fields

`layout.type`：

| type | 意思 | at |
|---|---|---|
| `strips` | 竖条，从左到右 | 分界的 x，如 `[0.36, 0.62]` |
| `bands` | 横带，从上到下 | 分界的 y |
| `quadrants` | 四格：左上、右上、左下、右下 | 十字的中心 `[x, y]` |
| `full` | 每块自己定位置（见下） | — |

后写的块压在先写的块上面。每块可以自己定位置，盖过 layout：

- `"box": [x0, y0, x1, y1]`：一张矩形的纸，可以超出画面（如 `[0.44, -0.1, 1.1, 0.86]`）；`"rotate": -7` 斜放；`"shape": "circle"` 圆窗。
- `"points": [[x, y], …]`：任意多边形，用来斜切。

每块的边 `edge`（它压在下面那块上的那条边）：

| edge | 样子 | 什么时候用 |
|---|---|---|
| `clean` | 刀切的纸边，带一点投影（默认） | 多数时候 |
| `flush` | 没有边，两块平接 | 同一张底片上的两段 |
| `{"type": "torn"}` | 撕开的纸边，露出纸芯和纤维 | 这块是纸，而且「撕」有意思（被打断、被揭开） |
| `{"type": "halftone"}` | 网点过渡 | 印刷、媒体、渐变 |
| `{"type": "reeded"}` | 隔着压花玻璃 | 看不真切 |
| `{"type": "warp"}` | 边缘被扭曲 | 力、扰动 |

`"glass": {"pitch": 26, "dir": "h"}`：整块隔着一层压花玻璃看（`dir` h 横棱、v 竖棱）。

表面 `surface`（括号里是可调的，都有默认值；`ground` 是线画在什么底上，可写 `paper`、`card`、`stone`、`linen`）：

| surface | 样子 | 适合的状态 |
|---|---|---|
| `paper` (color) | 纸 | 既有的、人手里的、记录 |
| `card` (color) | 实色卡纸 | 定下来的、系统、结论 |
| `stone` (color) | 粗石 | 重、硬、基础、不动 |
| `linen` (color) | 亚麻布纹 | 手工、日常 |
| `riso` (color, ink, angle) | 孔版印刷的颗粒渐层 | 由少到多、过渡 |
| `fog` (color, light) | 雾面底片 | 看不清、还没定 |
| `static` (color) | 屏幕雪花 | 噪声、没整理 |
| `stars` (color, dust) | 星空 | 很远、很大、未知 |
| `grid` (ink, ground, pitch) | 细方格纸 | 可以量、计划 |
| `contour` (ink, ground, levels) | 等高线 | 摸底、地形、判断的层次 |
| `rings` (ink, ground, center, pitch) | 年轮 / 水波 | 积累、时间、扩散 |
| `fieldlines` (ink, ground, poles) | 磁力线 | 两极、影响、拉扯 |
| `halftone` (ink, ground, pitch) | 网点 | 复制、媒体 |
| `hatch` (ink, ground, pitch, angle) | 排线 | 草稿、手画 |
| `marble` (colors, vein) | 大理石纹 | 流动、混在一起 |
| `cells` (color, ink, fill, size) | 显微镜下的细胞 | 组织、单元、生长 |
| `spots` (color, light, count) | 暗处的光斑 | 注意力、零散的亮点 |
| `photo` (query, focus, tint, mono, contrast) | 真实图片 | 非它不可的实物、场景 |

`photo`：写 `"query"`（英文检索词，2–4 个词，写东西本身，如 `"control room dials"`），程序去开放素材库（公有领域、CC0、CC BY）搜，只留长边 ≥2000px 的。`"focus": [x, y]` 是裁切时对准原图的哪里。`"tint": "deep"` 把它印成单色（和画出来的表面放在一起才像同一张图，建议用），`"mono": 1` 去色，`"contrast": 1.2` 加反差。一份设计最多两块 `photo`。素材要的是东西、质地、场所，不要人像；里面不能有可读的文字、logo、水印，也不能有认得出是谁的人脸。老物件、画作、标本搜博物馆更准：`"sources": ["met", "aic", "cleveland"]`；今天的东西搜 `["openverse", "wikimedia"]`；不写就全搜。

### forms

一份设计 1–3 个形，第一个是主形：要大（占画面 40% 以上，或者伸出画面），穿过至少两块。

| shape | 写法 |
|---|---|
| `circle` | `at`, `r` |
| `arc` | `at`, `r`, `from`, `to`（角度，0 在右，顺时针） |
| `rect` | `at`, `size: [w, h]`, `radius`, `rotate` |
| `band` | 一条直带：`from`, `to`, `width` |
| `wedge` | 一束：`tip`（尖端）, `to`（朝哪去）, `spread`（张角，度） |
| `wave` | `y`, `amp`, `length`（波长，画面宽的几分之几）, `x: [0, 1]`, `phase` |
| `spiral` | 黄金螺旋：`at`, `r`, `turns`, `dir`, `rotate` |
| `path` | 一条平滑的线：`points` |
| `polygon` | `points` |
| `repeat` | 一排相同的小形：`box`, `cols`, `rows`, `of: {一个形}`, `skip: [第几个不画]`, `stagger` |

`states`：按 fields 的顺序，每块一个状态；某一块不想画写 `{"style": "none"}`。

| style | 样子 | 常用来表示 |
|---|---|---|
| `solid` | 实心（线形是实线） | 成立了、定了 |
| `outline` | 只有轮廓线（`width`） | 设想、边界 |
| `dashed` / `dotted` | 虚线 / 点线 | 还不确定、推测 |
| `ghost` | 淡淡一层（`alpha`） | 影子、还没到 |
| `hatch` | 排线填充（`pitch`, `angle`） | 草稿、进行中 |
| `broken` | 碎的、错位的（`keep` 留下多少） | 被噪声打散、失真 |
| `glow` | 发光（`spread`, `strength`） | 点亮、能量 |
| `emboss` | 压进纸里；`"raised": true` 是凸起 | 留下痕迹、沉淀 |
| `cut` | 挖穿，洞里露出 `shows: {另一种表面}` | 看穿、打开 |
| `none` | 不画 | 这里没有它 |

每个状态可以写 `color`（palette 的名字或色值）和 `width`（线宽）。闭合的形想只要线，加 `"stroke": true`。

### accent

`{"at": [x, y], "size": 0.017}`，可选 `"shape": "dot" | "ring" | "square"`、`"rotate"`。只有一处。位置要落在看得见的东西上（形的转折处、两块的交界、那一格），不要悬在空处。

### fx（光和运动）

按顺序叠加。calm 只用 `vignette`、`punch`、`bloom`、`glow`。

| fx | 作用 | 参数 |
|---|---|---|
| `glow` | 一处光晕 | `at`, `radius`（px）, `color`, `strength` |
| `bloom` | 亮部溢光 | `threshold`, `radius`, `strength` |
| `rays` | 从一点放射的光 | `at`, `threshold`, `amount`, `strength` |
| `zoom_blur` | 朝一点冲过去的速度感 | `at`, `amount`（0.05–0.15）, `keep`（≥0.6） |
| `streak` | 一个方向的拖影 | `angle`, `length`（px）, `keep`（≥0.6） |
| `swirl` | 绕一点旋转 | `at`, `strength`, `radius` |
| `chroma` | 色散 | `at`, `amount` |
| `punch` | 加深黑位和反差 | — |
| `vignette` | 四角压暗 | `strength` |

## 三、示例

`examples/abstract/` 里有四份完整的设计，`python3 -m collage.make demo` 会把它们画出来。它们只示范写法：波穿三条、叠纸挖窗、斜切加光束、成排里有一格不同。不要照搬它们的构图和配色。
