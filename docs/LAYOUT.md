# 自动排版（v0.4，2026-12-05）

程序出候选，Agent 挑。代码在 `collage/layout.py`，试跑和报告在 `work/layout_test/`。

## 分工

| 谁 | 做什么 |
|---|---|
| Agent | 给每块素材标 key（主体框），需要时加 pin、core；写 spec（结构、锚点、key 大小的范围） |
| 程序 | 枚举 分割比例 × 锚点 × key 大小，过一遍硬性检查，返回 2–3 个互相不同的候选；按平台比例各自找 crop 窗口 |
| Agent | 看候选图，挑一个，在 `plan.json` 写一句理由（指向原文或素材）；然后 scene 照这个候选的窗口出图，再加 seam 材质、光和标注线 |

程序只排除不合格的，不替 Agent 判断哪个好看。

## Agent 怎么标 key

- `box`：承载意思的那一整块，不只是最小的细节。例：zh-04 的门那一场要框整个门洞（意思是"通向下一间屋"），只框钥匙的话，程序会把门框裁掉。
- `core`：每个平台 crop 都必须留住的部分。默认是 box 中间一半，最大 900px。细节就是重点时自己指定（zh-04 的钥匙、zh-02 的雷击落点）。
- `pin`：必须落在锚点上的那一点，默认是 box 中心。例：闪电的落点要压在 seam 上。
- `propose_key()` 用显著性给初猜，目前框得太大，只当参考；以 Agent 看图标的为准，用 `key_sheet()` 出图自查。

## 写进 plan.json

```json
"layout": {"structure": "split_v", "primary": 0, "same_seam_point": false, "max_up": 2.0,
  "fields": [{"material": "deal.jpg", "key": {"box": [...], "pin": [...], "core": [...], "also": [[...]]},
              "anchors": ["golden", "thirds", "center", "axis", "seam"], "key_frac": [0.45, 0.6, 0.75], "max_up": 2.0}],
  "pick": 1, "pick_sig": {...}, "why": "一句理由，指向原文或素材"}
```

- 结构：`full`、`split_v`、`split_h`、`bands_v`、`bands_h`（三条带的比例 = 中间那条的份额）、`quadrants`、`spiral`、`hole`（见下面「v0.3 新结构」）。
- `canvas`：画布不是 2400×2400 时写 `[W, H]`（en-09 `[2400, 1483]`，en-10 `[1600, 2400]`）。平台 crop 的窗口按画布等比缩小。
- `key: null`：这一场没有要保住的主体，是纯质感（板条箱、账本）。程序只让它铺满、不放糊，可以用 `focus: [x, y]`（素材像素）指定铺的中心；它不参与 crop。
- 锚点：`golden` 黄金分割点；`thirds` 三分点；`center`；`axis` 横向居中、纵向黄金分割；`seam` 压在 seam 上，沿 seam 的位置由程序求。
- `key_frac`：key 的长边占这一场短边的比例；大于 1 就是 key 出血（闪电顶端出画）。
- `max_up`：素材最多放大几倍，默认 2.0。要裁得更狠时，先看候选的 `cand<k>_detail.jpg`（主 key 附近 1:1 局部），确认不糊再提高。zh-03 的 Velázquez 放大 2.61 倍读起来仍是笔触。
- `also`：次要区域，crop 尽量留住，放不下就让给 core。
- `same_seam_point`：几场都用 `seam` 锚点时，后面的场对齐第一场的实际落点。
- `pick` 是候选图上的编号；第一次出图时程序把这个候选的特征写进 `pick_sig`，以后候选顺序变了也找得回同一个；它不再过检查时会报错，要重挑。
- 素材要先在代码里处理（翻转、补边、去 logo、裁掉画框）时，scene 和出候选都用 `images={"文件名": 处理后的图}` 传进去；共用的处理写在 `prep.py`。

## v0.3 新结构

**四象限 `quadrants`**：四场按 左上、右上、左下、右下 排。`ratios` 是交点，默认 4 个黄金点和正中心，例 `[[0.382, 0.618]]`。

**黄金螺旋 `spiral`**：n 场 = 先依次切下 n−1 块（每次横切长边，剩下的是黄金矩形时切下的就是正方形），最后一场是螺旋眼里剩下的那块。横幅从左边开始，顺时针：左、上、右、下。`ratios` 是镜像：`""`、`"fx"`（左右镜像）、`"fy"`、`"fxy"`。seam 只走一段，写成 `("v", x, y0, y1)`。en-09 的切法逐像素对得上。

四象限和螺旋里每块素材都铺满自己那一格，主体框伸过格子边是正常的，所以 seam 只不许切到 core（和框可以出画、core 不行是同一个道理）。拆分和条带还是不许切到整个框。要改用 `"seam_cuts": "key_out"` 或 `"core_out"`。

**G3 剪破的洞 `hole`**：`fields[0]` 是被剪破的那张（over），`fields[1]` 是从洞里露出来的（under），`primary` 默认 1。

```json
"layout": {"structure": "hole", "primary": 1,
  "hole": {"shape": "rect", "size": [[0.25, 0.3], [0.33, 0.4]], "at": ["golden", "center"], "margin": 60},
  "fields": [{"material": "crates.jpg", "key": null},
             {"material": "syndics.jpg", "key": {"box": [...]}, "anchors": ["hole", "center"], "key_frac": [0.6, 0.8, 1.0]}]}
```

| shape | 怎么写 | 例 |
|---|---|---|
| `rect` | `size` 是 `[宽, 高]` 占画布的比例；洞的中心放在 `at` 列的锚点上 | zh-01 |
| `slit_v` / `slit_h` | `size` 是缝宽占画布的比例，贯穿全幅；`taper` 让它往下（往右）变宽 | en-03 |
| `diag` | `size` 是带宽占短边的比例，从一角撕到对角；`dir` 是 `"/"` 或 `"\"`；整条带平移到经过 `at` 的锚点 | zh-05 |
| `poly` | `points`：Agent 直接在画布上画洞的轮廓（可以几个多边形），程序只排 under | en-02 |
| `src_poly` | `points` 用 over 素材自己的像素：洞是素材里的东西（窗），跟着 over 的位置走 | en-07 |

- under 的锚点 `hole`：矩形洞的中心，缝和斜带的中线上 0.382 / 0.5 / 0.618 三处，手画轮廓每个多边形的面积重心（只算画布里面的部分；en-07 四扇窗就是四个点）。每个洞先取每种锚点最好的一个摆法，再补最近的 4 个，`hole` 点挤不掉 `center`。
- 洞的候选默认出 4 个（位置选项多）。plan 里已经有 `pick_sig` 时，Agent 选过的那个只要还过检查就一定在候选页上（排不进前几个就加在最后），`pick` 编号跟着改。也可以用 `center`、`golden`（在洞的外接框里）。
- under 的 `key_frac` 按洞的宽度算：矩形的短边、缝宽、斜带的宽度。大于 1 就是主体比洞大，从洞里只露一部分。
- 检查：over 的 core 离洞至少 `margin`（默认 60px），under 的 core 在洞里面、离洞边至少 `margin`。60px 留给 `rough_outline` 和撕纸边缘的起伏。
- crop 尽量把整个洞装进去（洞不是几乎满幅时）。

scene 里：`lay.hole` 是洞的多边形（画布像素），先过 `seams.rough_outline` 再画成 mask，交给 `seams.torn` / `seams.clean`；`lay.hole_mask()` 是直边的 mask；`lay.field(1, pad=80)` 是 under 铺在洞的外接框上、再往外延 80px。

回测（`work/layout_g3/run.py`，只看候选，不重排认可样本）：zh-01 认可版的洞（中心，540×660）、en-09 的螺旋（不镜像）、en-10 的四象限（交点 0.382, 0.618）在候选里都排第 1。

**铰链 `hinge`**：一张纸上剪下一块，这块绕铰链转开，露出底下（en-05）。`fields[0]` 是那张纸，它的 key 是**长在转开那块上**的东西（城堡）；`fields[1]` 是露出来的底，通常 `key: null`。

```json
"layout": {"structure": "hinge", "primary": 0,
  "piece": {"points": [[x, y], ...], "cut_points": 9, "hinge": [x, y], "angles": [-12, -16, -20, -24], "min_open": 0.08},
  "fields": [{"material": "ice", "key": {"box": [...], "core": [...]}, "anchors": ["free", "thirds", "golden"], "key_frac": [0.33, 0.36]},
             {"material": "sea", "key": null}]}
```

- `points`：那块的轮廓，用纸这张素材自己的像素，可以画出素材边外；`cut_points`（给 scene 用）是前几个点是剪口、后面是闭合的边。`hinge`：还连着的那一点。`angles`：转角，屏幕上逆时针为正，`-20` 是顺时针 20°。
- 锚点管的是**转完以后**城堡落在哪：程序从锚点倒推纸该怎么放。`free`：不给锚点，纸按 `focus`（默认素材中心）铺满，只变转角。纸刚好盖满画布、挪不动时用它（en-05 的冰面只有约 200px 余量）。
- 检查：楔形最宽处至少 `min_open`（默认画面宽度的 8%）；铰链在画面里、离边至少 `margin`；转过去的 core 不出画；每个 crop 留住转过去的 core，铰链（点睛的地方）紧跟着 core 保留，排在整座城堡前面。
- `candidates.json` 里每个候选附 `opening_widest`（楔形最宽处占宽度的比例）和 `padded_share`（转开那块里来自素材边外、镜像补出来的部分）。
- scene 里：`lay.piece` 有 `poly`（转之前的轮廓）、`moved`（转之后）、`hinge`、`angle`，都是画布像素；`lay.padded(0, P)` 是纸往画布外多铺 P px（素材边外镜像），从它剪下那块再转，转出来的角才有画。

回测：en-05 用手做版的剪口，`free` + 20° 的候选和手做版完全重合（铰链 (2030, 1520)、城堡落在 (1789, 735)、楔形最宽 20.3%）。

## scene 怎么用

```python
lay = layout.from_plan(HERE)                 # 或 from_plan(HERE, images=...)
a = lay.field(0, pad=80)                     # 这一场的素材放好位置，超出边界 pad px（撕纸、扭曲需要）
p = lay.map(0, (1395, 2162))                 # 素材自己的像素坐标 -> 画面坐标：线、点睛、光源、特效中心
x = lay.seams[0][1]                          # seam 位置
lay.crops(master, out / "crops")             # 代替 kit.crops
```

出候选：`python3 -m collage.layout work/<id>`，看 `work/<id>/layout/cand*.jpg` 和 `cand*_detail.jpg`；没候选时 `candidates.json` 里是 `explain` 的结果（按分割比例列出被哪条检查刷掉）。

## 硬性检查

| 检查 | 说明 |
|---|---|
| 不放糊 | 素材放大不超过 `max_up`（默认 2.0，可按素材调） |
| 落得到 | key 离锚点不超过 60px（素材太小、到不了就淘汰） |
| seam 不切主体 | 不是 `seam` 锚点的 key，离 seam 至少 40px |
| core 不出画 | box 可以出血（H6），core 不行 |
| 主体读得出 | 主 key 面积开方至少 200px（细长的主体也算） |
| 每个比例都留住 core | 公众号 2.35:1 还要落在分享卡显示的中间方块里 |

没候选时跑 `layout.explain(spec)`：按分割比例列出被哪条检查刷掉了多少，Agent 据此改素材、锚点或 key 大小。

## crop

每个比例一个窗口，不再全部围着同一个中心点硬裁。窗口可以比母图小（最小到平台输出尺寸，不放大），可以滑到任何位置。先保证主 key 的 core，再依次尽量包住其他场的 core、整个 key、`also` 次要区域，再尽量取大窗口，最后让 key 居中。位置按区间直接求解，不逐格扫。函数是 `crops_auto()`，代替 `kit.crops()`。

## 候选怎么挑出来

先取每种分割比例里最好的一个，再加上裁得最紧的一个（评分偏向小 key，因为小 key 每个 crop 都装得下；最紧的那个总会给 Agent 看到），再补其他明显不同的。评分 = key 离锚点的距离 + 各 crop 漏掉的 key 数 + crop 被迫缩小的程度。

## 已经改成自动排版的图（2026-12-05）

zh-04、zh-02、zh-09、en-08（G2），zh-03、zh-06、zh-07、zh-08、en-06（G1），对比页 `work/relayout/report.html`；zh-05（`diag`）、en-02（`poly`）、en-03（`slit_v`）、en-07（`src_poly`）、en-05（`hinge`）（G3），对比页 `work/relayout_g3/report.html`。手做版留在各自的 `scene_hand.py` 和 `out_hand/`。认可样本（zh-01、en-04、en-01、en-09、en-10）没动。

## 还没做

- 结构：飘走的那块（zh-01：剪下的一块平移、缩小、转一点，离开原位）。铰链只管绕一点转，管不了平移和缩小；zh-01 是认可样本，本来也不重排。
- en-05 的公众号封面和链接卡装不下铰链上的黄点：城堡的 core 在上、铰链在下，相距约 1300px，比这两个比例的高度还大，crop 先保城堡。手做版留住了点，但切掉了城堡顶。
- 素材里哪些像素是真的：转过、补过边的素材（zh-05 的竹笋、en-07 的晶圆）补出来的镜像边或黑角，程序当成能用的素材，候选可能过了检查、洞里却露出假内容。现在靠 scene 自己检查（zh-05 打印「real photo covers the rip」）。要加：素材带一张「真像素」mask，洞里只许出现真像素。
- 洞的 under 必须有 key，`key: null` 只支持 over。
- `diag` 是等宽的带，zh-05 的撕口两头收窄到 0.62，检查看不到这个差别（落点在中间，这张没影响）。
- 洞在 under 素材的像素里画（en-02"从站着的理事左边到摊开的手下面"）不支持，用画布上的 `poly` 代替。
- 缝和洞只能放在命名锚点上（en-03 手做版 x 1440，现在是黄金点 1483）。
- 锚点只到画面三分之二高度；重点贴近下缘的紧裁（zh-08 的杆根、en-06 的蹄下空隙）只能借代用点，靠 core 保住重点。
- 跨场关系（zh-09"从笔尖斜 18° 落到圆筒上"）表达不了，在 scene 里检查。
- 三条横带的图，任何宽幅都装不下三张脸（en-08），是结构本身的限制。
- 排版还没并入防重复检查（结构 + 分割比例 + 锚点）。
