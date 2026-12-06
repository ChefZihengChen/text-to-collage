# 工单 1：读文字，出去找素材

运行：`{{run}}`。整张图从现在到出成品要在 {{limit}} 分钟以内，每张工单一次写完。

## 原文

<<<
{{text}}
>>>

## 你要做的

1. 读 `docs/ABSTRACT.md` 的第一部分（怎么做）。做拼贴的人先翻东西、后构图：这张工单只做「读」和「找」，不要现在就想好画面。
2. 写 `{{dir}}/brief.json`：

```json
{
  "card": {
    "type": "argument | news | word",
    "aim": "一句话：画面对准原文的哪一点",
    "process": ["这一点里的那件事的状态 1", "状态 2", "状态 3"],
    "mood": "原文的语气，两三个词",
    "energy": "calm | tense | wild"
  },
  "searches": [
    {"id": "s1", "query": "英文检索词，一到三个词", "why": "为什么想看它"},
    {"id": "s2", "query": "…", "why": "…"}
  ]
}
```

- `searches` 写 6–10 条，撒得开：原文里的东西本身；和这件事做着同一个动作的别的东西；质地和气氛；说不出形状的真实素材。翻到的会比用到的多，这是对的。
- 检索词写东西或题材的名字（`"storm at sea"`、`"balance scale"`、`"tree rings"`、`"locomotive"`、`"nebula"`），不要写抽象概念（`"trust"`、`"efficiency"` 搜不到好图）。
- 程序每条都去所有开放素材库里找（三家艺术馆藏和两个图库，只留公有领域、CC0、CC BY、长边 ≥2000px 的），每条给你一张候选表。某一条只想看某几家，可以加 `"sources": ["met", "aic", "cleveland", "wikimedia", "openverse"]` 里的几个。

3. 写完运行 `python3 -m collage.make next {{run}}`。程序去找，然后给你工单 2（看素材、做三个方案）。

只写 `{{dir}}/brief.json` 这一个文件。
