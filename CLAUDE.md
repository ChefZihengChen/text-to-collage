# 给 Agent 的入口

这个仓库是一个 Agent skill：根据一段文字生成一张抽象拼贴封面。skill 在 `skills/text-to-collage/`。

用户让你「给这段文字做封面 / 配图 / 拼贴」时，照 `skills/text-to-collage/SKILL.md` 做（里面的 `<skill>` 就是 `skills/text-to-collage`）。你需要能运行 `python3`、读写文件、看图片。

不做封面、只是改这个工具的代码时：设计语言在 `skills/text-to-collage/references/ABSTRACT.md`，流程在 `skills/text-to-collage/scripts/collage/make.py`，画图在 `skills/text-to-collage/scripts/collage/abstract/`，各个文件夹是什么见 `docs/FOLDERS.md`。
