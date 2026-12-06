# 工单 1：读文字，选一个构图，列出要找的素材

运行：`{{run}}`。整张图从现在到出成品要在 {{limit}} 分钟以内，每张工单一次写完。

## 原文

<<<
{{text}}
>>>

## 你要做的

1. 读 `docs/ABSTRACT.md` 的第一部分（怎么做），读 `docs/COMPOSITIONS.md`（构图库）。
2. 写 `{{dir}}/brief.json`：

```json
{
  "card": {
    "type": "argument | news | word",
    "aim": "一句话：画面对准原文的哪一点",
    "relation": "这一点里的关系，一句话：什么和什么，谁在变、怎么变",
    "mood": "原文的语气，两三个词",
    "energy": "calm | tense | wild"
  },
  "skeleton": {"id": "k02", "why": "它说的关系和上面那句怎么对上；哪里不贴切也照实写"},
  "searches": [
    {"id": "s1", "query": "英文检索词，一到三个词", "why": "给哪个角色，为什么想看它"},
    {"id": "s2", "query": "…", "why": "…"}
  ]
}
```

- 先写 `relation`，再去构图库里找说这种关系的原型。按关系选，不按样子选；不要因为哪个好做就选它。
- 原型不是成品的构图：现在只定画面里要有哪几个角色，怎么摆等看完素材再定。看完素材，也允许换一次原型。
- `searches` 写 6–10 条，是给这个原型的各个角色找东西。每个可能用真实素材的角色，想两三种不同的找法：原文里的东西本身；和这件事做着同一个动作的别的东西；质地和气氛；说不出形状的真实素材。翻到的会比用到的多，这是对的。
- 检索词写东西或题材的名字（`"storm at sea"`、`"balance scale"`、`"tree rings"`、`"locomotive"`、`"nebula"`），不要写抽象概念（`"trust"`、`"efficiency"` 搜不到好图）。
- 程序每条都去所有开放素材库里找（三家艺术馆藏和两个图库，只留公有领域、CC0、CC BY、长边 ≥2000px 的），每条给你一张候选表。某一条只想看某几家，可以加 `"sources": ["met", "aic", "cleveland", "wikimedia", "openverse"]` 里的几个。

3. 写完运行 `python3 -m collage.make next {{run}}`。程序去找，然后给你工单 2（看素材、做一张图）。

只写 `{{dir}}/brief.json` 这一个文件。
