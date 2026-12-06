# 出图引擎（render）v0.1

2026-12-05。目标：每张图不再手写 Python。合成写成 plan.json 里的 `"render"`（数据），由一个程序出主图和全部平台 crop。

```bash
python3 -m collage.render work/<id>                          # → work/<id>/out/master.png、crops/、preview.jpg
COLLAGE_OUT=/tmp/x python3 -m collage.render work/<id>       # 只出主图，到别的目录（回归检查用）
```

## 分工

- **程序**负责位置和执行：素材放在哪（来自 `"layout"` 的 pick）、crop 窗口、seam 和光效的计算。
- **Agent** 负责选择并写进 `"render"`：用哪种 seam、光从哪来、线怎么走、点放哪、档位（静 / 张 / 野）对应哪些光效。
- 位置一律用引用写：`{"map": [i, [x, y]]}` 是素材 i 自己的像素经 layout 换算到画布，另外有 `{"seam": 0}`、`{"hinge": true}`、`{"pin": i}`。layout 换了 pick，线和点会跟着走。

## 结构

```json
"render": {
  "canvas": [W, H],              // 可省：有 layout 用 layout 的画布，否则 2400×2400
  "style": "tech_humanities_v0", // 可省：风格预设
  "images": "prep.py:images",    // 可省：代码里先处理好的素材（layout 也用同一份）
  "layers": { "名字": LAYER },    // 步骤要用的图，第一次用到时才生成
  "steps": [ STEP, ... ],        // 按顺序作用在当前画面上
  "crops": "layout" | {"focal": P}  // 有 layout 默认用 layout 的 crop 窗口，否则以 focal 为中心
}
```

**LAYER**
- `{"field": i, "pad": n}`：layout 的第 i 个场，多铺 n px，留给 seam 用。
- `{"padded": i, "P": n}`：场 i 往画布外多铺 P px（铰链转开的那块需要）。
- `{"image": 文件, "prep": [...], "place": ...}`：一张素材。`place` 可以是：
  - `"stretch"`：拉伸到画布；
  - `{"cover": BOX, "pad": n}`：裁满一个框；
  - `{"paste": P}`：左上角放在 P；
  - `{"center": P}`：中心放在 P。
- `{"fill": 颜色}`：纯色。加 `"box"` 时只填框内。
- `{"steps": [...]}`：子画面，用自己的步骤先合成好（例如下面两场先拼起来）。
- `{"snapshot": MASK}`：当前画面在 mask 内的部分，例如洞里的光。
- `{"ground": seed}`：预设的纸底。
- `{"scatter": {...}}`：一堆抠图散落成一片，例如金币堆。
- `{"object": 文件}`：抠图物件。
- 以上每种都可以加 `"post": [prep 操作]`。

prep 操作：crop、crop_px、crop_square、square、pad（镜像）、autocontrast、median、tone、resize、rotate、mirror、flip、brightness、contrast、blur、gain、rgb、rgba。

注意 `autocontrast` 按 R、G、B 三个通道分别拉伸，会改掉素材的颜色（暖棕的蚀刻画会变灰偏紫）。只想加对比、保住原色，用 `contrast` 或 `gain`。

**STEP**
- 拼合：
  - `base`；
  - `seam`（torn / clean / reeded / warp / halftone，每种都要 `over` 和 `mask`）；
  - `composite`、`over`、`screen`（可以加 mask 和 amount）；
  - `paste`、`place`（物件，带纸影）。
- 光效：`fx`（glow、bloom、rays、swirl、zoom_blur、streak、punch、vignette……参数照 examples/ 里的样例写，「张」「野」的强度可以参照 en-03、en-01）。
- 标记：`lines`（几条线画在同一层，可以加 glow，可以是虚线）、`point`（强调点）、`circle`、`trail`（轨迹线框）、`axes`（坐标轴）、`ruler`（刻度线数到一点，过了那点变虚线）、`spiral`、`frame_ticks`。
- 纸的物理效果：
  - `inner_shadow`：洞口内侧的阴影；
  - `edge_shadow`：洞边的接触阴影；
  - `swing`：把铰链 layout 做成真的，包括剪口的抖动、纸边、转开和投影。
- 其他：
  - `cut`：把当前画面的一块存成物件；
  - `let`：给点或数字起名，后面的步骤用 `{"var": 名字}` 引用；
  - `grain`：颗粒。

**N（数）**：数字，或 `{"seam": i}`（第 i 道接缝的位置，从 0 数：竖接缝是它的 x，横接缝是它的 y）、`{"var": 名字}`、`{"W": f}` / `{"H": f}`（画布宽 / 高的比例）。

**P（点）**：
- `[x, y]`：画布像素；
- `{"map": [i, [x, y]]}`、`{"pin": i}`、`{"hinge": true}`、`{"var": 名字}`；
- `{"frac": [fx, fy]}`：画布比例；
- `{"lerp": [P, P, t]}`：两点之间按 t 取点；
- `{"at_x": [P, P, N]}`：两点连线走到 x = N 的位置，例如线和竖接缝的交点（N 写 `{"seam": 0}`）；
- `{"at_y": [P, P, N]}`：两点连线走到 y = N 的位置，例如线和横接缝（`split_h`、`bands_h`）的交点；
- `{"spiral_eye": n}`：黄金螺旋收拢的点。

**BOX**：
- `[x0, y0, x1, y1]`，每一项可以是 N；
- `{"field": i}`；
- `{"map": [i, [x0, y0, x1, y1]]}`：素材 i 自己像素里的一个框，经 layout 换算到画布，用来只对素材的某一块做局部处理（模糊、压暗、光）；
- `{"spiral": n, "i": k}`：黄金螺旋的第 k 个方块；
- `{"quadrant": "tl", "origin": P}`：四象限的一格；
- `{"structure": ...}`、`{"hole_bbox": true}`。

**MASK**：
- `box`、`field`、`invert`；
- `alpha`：某个图层的透明度；
- `radial`：柔和的圆形渐隐；
- `poly`、`hole`（layout 的洞）、`piece`（铰链那块），三者都可以加 `rough`（边缘抖动）和 `ss`（超采样，直边不出锯齿）。

**颜色**：
- `"accent"`：强调点的颜色（取预设的 `accent_point`）；
- `"line"`：预设的线色（取预设的 `accent`，名字容易弄反）；
- `"ink"`、`"paper"`、`"marks"`；
- `"#rrggbb"` 或 `[r, g, b]`。

**一次性的元素**：`{"custom": "file.py:fn", ...}`。函数拿到上下文（画面、layout、风格），改完画面返回。只给确实不会再出现的元素用；一个元素第二次出现，就把它做成正式的步骤。

## 验收（2026-12-05）

- 5 张认可样本：zh-01、en-04、en-01、en-09、en-10。
- 4 张不同语法的图，都由 layout 排：zh-04 G2 撕纸、zh-03 G1 刻度线、en-03 G3 竖缝漏光、en-05 铰链。
- 9 张都改成 `"render"` 出图，和原来手写 scene.py 的成图逐像素一样。en-04 最大差 1/255，是取整造成的。
- 有 layout 的图，crop 也一样。
- 对比页：`work/render_port/report.html`。
- `eval/regression.py` 现在每张认可样本出两次：scene.py 一次，引擎一次。
- 顺带修掉一个问题：en-09（2400×1483）和 en-10（1600×2400）的旧 scene 按 2400 正方形算 crop，正方形和链接卡片这类 crop 裁到了画外，出现黑边。引擎按真实画布出窗口。主图不受影响。

## 没做的

- 其余 11 张还是 scene.py：en-02、en-04（旧版）、en-06、en-07、en-08、zh-02、zh-05 到 zh-09。换写法不难，但它们没有认可版，暂时没必要换。
- zh-01 飘走纸片的位置、en-04 光线的高度，现在直接写成数字。前者的问题是 layout 还不会排飘走的物件；后者原本是随机数，数字照原图抄下来。
- 风格阶段的试改键只有 scene.py 读，引擎不读：`line_scale`、`line_color`、`point`、`point_ring`、`line_halo`。引擎只合并预设里本来就有的键。要在引擎里试风格，得先把这几个键做成预设字段。
- `collage run "文字"` 整条流程：Agent 按 skill 说明做判断，程序做搜索、排版和出图。这是下一步。
