# 工单 1：读懂文字，写意象卡

- 原文：`{{input}}`（{{units}} 个字/词，长度档 **{{tier}}**。长度档按字数定：word ≤3、sentence ≤30、short ≤300、medium ≤10000、long ≤25000，更长是 book；中文一个字算一个，英文一个词算一个）
- 写到：`{{run}}/card.json`
- 样例：`examples/zh-01.card.json`（单字「空」）

把原文读成一张意象核心卡。后面的画面和素材都只看这张卡，所以要抓住原文**真正在说什么**，不是它讲的话题。

```json
{
  "tier": "{{tier}}",
  "core": "一句话：原文真正在说什么",
  "tension": "两样东西的对立或拉扯",
  "movement": "从什么到什么",
  "seeds": [
    {"image": "一个画得出来的具体东西", "meaning": "它代表什么", "source": "原文里的原句，逐字照抄", "distance": "literal | metaphor | far"}
  ],
  "avoid": ["这段文字最容易落入的套路图：灯泡、握手、发光电路大脑这一类，按这段文字具体列"],
  "energy": {"level": "静 | 张 | 野", "evidence": ["决定档位的原句，逐字照抄"], "why": "为什么是这一档，为什么不是上一档或下一档"}
}
```

{{doc:docs/CARD.md#字段}}

{{doc:docs/CARD.md#不同长度怎么做}}

{{doc:docs/GRAMMARS.md#张力档位}}

## 验收员会查

- 字段齐全；种子 3–5 个，至少一个不是 literal；`distance` 只能是 literal / metaphor / far；档位只能是 静 / 张 / 野。
- 长度档是 word / sentence 时，`source` 写它来自哪一层含义；其他长度档，每个 `source` 和 `energy.evidence` 都必须在原文里**一字不差**找得到（空格和引号的差别不算）。原句太长可以用「……」省略中间，每一段都要找得到。
- 原文长到能切出 3 块（每块约 3000 字）时，种子至少来自 3 块。

做完运行：`python3 -m collage.run next {{run}}`
