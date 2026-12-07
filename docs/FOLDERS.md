# 文件夹

仓库里每个位置是什么。

| 位置 | 是什么 |
|---|---|
| `collage/make.py` | 流程：三张工单（读和列候选构图、看素材做一张、退后看），出一张图 |
| `collage/skeletons/` | 构图库：每个原型一个文件，只有文字（它摆得出的几种关系、一层一层的布局、要小心什么）。原型只定布局：有几层、每层上有哪几个区域（A、B、C）、谁压着谁；不定哪个区域用什么做。每个原型的布局图在 `docs/compositions/`，由 `collage/diagram.py` 画。自己加原型：在这里加一个文件，把布局图的原稿（写法见 `collage/diagram.py` 开头）放进一个文件夹，运行 `python3 -m collage.make skeletons --sketches <文件夹>`，重新生成布局图和 `docs/COMPOSITIONS.md` |
| `collage/diagram.py` | 画原型的布局图：各层叠在一起的样子，加每一层单独的样子 |
| `collage/abstract/` | 画图：表面（`surfaces.py`）、合成（`compose.py`）、清晰度检查（`quality.py`） |
| `collage/tickets/` | 程序交给 Agent 的工单 |
| `docs/ABSTRACT.md` | 设计语言：怎么想、设计怎么写 |
| `docs/COMPOSITIONS.md` | 构图库的说明，给 Agent 读的：每个原型说的关系和它一层一层的布局。`docs/compositions/<编号>.jpg` 是各个原型的布局图，`docs/compositions.jpg` 是总览 |
| `examples/abstract/` | 4 份示例设计 |
| `spec/SPEC.md` | 规格书 |
