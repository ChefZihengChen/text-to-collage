# 给 Agent 的入口

这个仓库是一个工具：根据一段文字生成一张抽象拼贴封面。

用户让你「给这段文字做封面 / 配图 / 拼贴」时，照 `.claude/skills/collage-cover/SKILL.md` 做。你需要能运行 `python3`、读写文件、看图片。

不做封面、只是改这个工具的代码时：规则在 `spec/SPEC.md`，设计语言在 `docs/ABSTRACT.md`，快流程在 `collage/make.py`，画图在 `collage/abstract/`。
