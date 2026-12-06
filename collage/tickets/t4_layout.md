# 工单 4：框出重点，选结构（构思 {{concept}}）

- 你做的画面：{{concept_line}}

- 看：下载好的素材（带像素坐标网格，格线上的数字是原图像素）
{{materials}}
- 写到：`{{run}}/plan.json` 的 `layout`

在每件素材上框出**承载意思的部分**（key），选画面结构。程序据此算出几种排法，每种都保证主体在所有平台尺寸里不被切掉；下一张工单里你看图挑一种。

结构怎么跟语法对应：

| 语法 | 常用结构 |
|---|---|
| G1 截取 | `full`：一张图铺满，key 框住关键细节（裁得狠：`key_frac` 大，`max_up` 看清晰度） |
| G2 分场 | `split_v` / `split_h`（两场）、`bands_v` / `bands_h`（三场）、`quadrants`（四象限）、`spiral`（黄金螺旋） |
| G3 剪破 | `hole`（洞、缝、斜撕、手画轮廓）、`hinge`（剪下一块绕一点转开） |
| G4 碰撞 | 大的那件用 `full` 或分场；小而密的物件用抠图，在下一张工单的 render 里用 `place` 直接写位置 |

```json
{
  "layout": {
    "structure": "split_v", "primary": 0,
    "fields": [
      {"material": "deal.jpg", "key": {"box": [1100, 1200, 1950, 2350]}, "anchors": ["golden", "thirds", "axis"], "key_frac": [0.45, 0.6, 0.75]},
      {"material": "door.jpg", "key": {"box": [1250, 350, 3550, 3150], "core": [2250, 1600, 2800, 2250]}, "anchors": ["golden", "thirds", "center"], "key_frac": [0.85, 1.0, 1.15]}
    ]
  }
}
```

- `fields` 从 0 数：`"primary": 0` 是第一个 field，后面工单里的 `{"field": 1}`、`{"map": [1, …]}` 都指第二个。
- `material` 写 `materials/` 里的文件名（抠过的写 `_cut.png` 那个）。
- 坐标都是素材原图的像素 `[左, 上, 右, 下]`，照网格图读；框好以后程序会把框画在图上给你核对。
- `core` 只框最关键的一小块：公众号分享卡是封面中间的正方形，边长等于 2.35:1 封面的高度，正方形画布上只有画布宽的约 43%。core 大了，一种排法都排不出来。
- 分割方向看素材的形状：竖长的素材适合左右分（`split_v`），横长的适合上下分（`split_h`）。
- `pick` 和 `why` 这一步先不写。

{{doc:docs/LAYOUT.md#Agent 怎么标 key}}

{{doc:docs/LAYOUT.md#写进 plan.json}}

{{doc:docs/LAYOUT.md#v0.3 新结构}}

{{doc:docs/LAYOUT.md#硬性检查}}

## 验收员会查

- 结构是上面这些之一，场数对得上（`full` 1、`split` 2、`bands` 3、`quadrants` 4、`hole` 和 `hinge` 2、`spiral` 至少 2）。
- 每个素材文件存在，每个框在图内、不是一条线。
- 之后程序算排法；一种都排不出来，会退回这张工单，列出被刷掉的原因和次数，每条后面附改法（改锚点、key_frac、key 或 core 的大小，或换结构）。

做完运行：`python3 -m collage.run next {{run}}`
