# 工单 2：想三个画面，各列素材清单

- 看：`{{run}}/card.json`（你的意象卡），原文 `{{input}}`
- 写到：`{{run}}/plan.json` 的 `concepts`
- 样例：`examples/zh-04.plan.json`（G2）、`examples/zh-03.plan.json`（G1）、`examples/en-03.plan.json`（G3）。样例是旧格式（只有一个概念、素材清单在外面），只看思路

从卡里的种子出发，想 **三个画面，各用一种不同的构图语法**（G1–G4 里选三个）。**三个都会做成成品**：程序给每个画面建一个文件夹，三个 Agent 同时各做一张，最后由一个新的 Agent 挑一张交付。所以三个都要是你愿意交出去的画面，不要凑一个陪衬。档位决定特效强度，不决定语法。每个画面列自己的素材清单：程序会拿搜索词去 5 个免费素材库搜。

```json
{
  "concepts": [
    {"id": "A", "grammar": "G2 分场", "uses": ["用到卡里哪些种子"], "method": "怎么做：对素材动什么手", "picture": "画面一句话：看的人看到什么",
     "sum": "X + Y = 新意思（这两块组合出了什么，单看哪一块都没有）",
     "boundaries": ["有接缝时，每道接缝一句：这道边界在意思上是什么（不提接缝材质）"],
     "materials": [
       {"slot": "door", "role": "这件素材在画面里是什么、要什么样的", "queries": ["英文搜索词 1", "搜索词 2", "搜索词 3"],
        "sources": ["met", "aic", "cleveland", "openverse", "wikimedia"], "per_source": 4},
       {"slot": "ledger", "role": "", "queries": ["", ""]}
     ]},
    {"id": "B", "grammar": "G1 截取", "picture": "", "sum": "", "materials": []},
    {"id": "C", "grammar": "G3 剪破", "picture": "", "sum": "", "materials": []}
  ]
}
```

- `id` 就用 A、B、C。
- 每个画面 2–5 件素材。只用 1 件时，在这个画面里加 `"single": {"complete": "这块素材为什么自己就把论点说完了", "reshape": "对它做什么改变形状的加工"}`，两条都要成立（见下面 2.1）。
- `slot` 用小写英文和下划线，它会成为素材的文件名；同一个画面里不重名。一件东西一个 slot：想多要几张候选，就在同一个 slot 里多写搜索词。
- 搜索词用英文，至少 2 个，从具体到宽泛：作品名和作者最准（如 `Hoogstraten The Slippers`），再加描述性的词（`Dutch interior doorway painting`）。`sources` 可省，省了就 5 个库都搜。
- 卡里 `avoid` 列的套路图一律不用：{{avoid}}

## 质量标准里和这一步有关的两条（原文）

{{doc:spec/SPEC.md#2.1 什么算拼贴}}

{{doc:spec/SPEC.md#2.4 打分项|S4}}

## 构图语法

{{doc:docs/GRAMMARS.md#四种语法}}

{{doc:docs/GRAMMARS.md#接口材质和画面结构}}

## 验收员会查

- 正好三个画面，id 不重复，三种语法不重复，每个都有 `picture`。
- 每个画面的素材 2–5 件（只有 1 件就要写 `single` 的两条），`slot` 不重名，每件至少 2 个搜索词，`sources` 只用上面 5 个库。
- 通过以后程序建三个文件夹，下一张工单告诉你怎么同时开三个 Agent。

做完运行：`python3 -m collage.run next {{run}}`
