# 工单 5：挑排版，写合成（构思 {{concept}}）

- 你做的画面：{{concept_line}}

- 看：排版候选（黄框 key，细框 core，白线是接缝或洞，彩色细框是各平台的裁切）
{{cands}}
- 每个候选的放大倍数等数字在 `{{run}}/layout/candidates.json`；`cand<k>_detail.jpg` 是主体附近 1:1 的局部，看放大以后糊不糊。
- 写到：`{{run}}/plan.json` 的 `layout.pick`、`layout.why`、`render`、`style`
- 样例：`examples/zh-04.plan.json`（G2 撕纸 + 线 + 点）、`examples/zh-03.plan.json`（G1）、`examples/en-03.plan.json`（G3 + 张）、`examples/en-05.plan.json`（铰链）、`examples/en-01.plan.json`（野）

1. 挑一个候选：`layout.pick` 写编号，`layout.why` 写一句理由（指向原文或素材）。
2. 写 `render`：画面怎么合成。位置一律从排版里取（`{"field": i}`、`{"map": [i, [x, y]]}`、`{"seam": 0}`、`{"hole": true}`……），不要自己算画布坐标。你要决定的是：接缝用什么材质、光从哪来、线怎么走、黄点放哪、档位对应哪些特效。
3. 写 `style`：这张图的构图记录和每个风格选择的理由（格式见下面「第 3 层：防重复」里的 `style` 样例）。单张跑时看不到同一批的其他图，`style` 照写就行，防重复由程序事后整批查。

这张卡的档位是 **{{energy}}**。

这套风格的颜色名对应的值：{{colours}}。想用别的颜色就直接写 `"#rrggbb"`；点睛色在颜料色里选，不用荧光、数码感的颜色。

只想处理素材的某一块（局部模糊、压暗、打光），框用 `{"map": [i, [x0, y0, x1, y1]]}`：坐标是素材 i 自己的像素，程序换算到画布。线和横接缝的交点用 `{"at_y": [P, P, {"seam": 0}]}`，竖接缝用 `at_x`。

{{doc:docs/RENDER.md#分工}}

{{doc:docs/RENDER.md#结构}}

{{doc:docs/GRAMMARS.md#张力档位}}

{{doc:docs/STYLE.md#第 2 层：看图判断}}

{{doc:docs/STYLE.md#第 3 层：防重复}}

## 验收员会查

- `pick` 在候选里，`why` 不空；`render` 有 `steps`；`style` 有 grammar、structure、seams、energy_fx、choices。
- 硬门槛 H8：强调点（`point`）最多一个（点睛色只出现在一处）；改 3 次还过不了，这个构思就停下。档位「静」不用光效（`punch`、`vignette` 之外的 `fx` 都算）。
- 之后程序出图；出图报错会退回这张工单，附上错误。

做完运行：`python3 -m collage.run next {{run}}`
