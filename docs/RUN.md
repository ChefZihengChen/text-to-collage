# collage run：一段文字到一张封面 v0.2

2026-12-06 按 `spec/SPEC.md` v0.3 改（⑤ ⑥ ⑦）。程序管流程和机械活，要判断的事一件件交给 Agent，Agent 做完由程序验收，合格才往下走。

```bash
python3 -m collage.run start <文字文件> --id <名字>      # 或 start --text "原文" --id <名字>
python3 -m collage.run next work/<名字>                 # 验收当前工单，通过就做程序那部分，给下一张
python3 -m collage.run next work/<名字>/c/A             # 某个构思的
python3 -m collage.run status work/<名字>
python3 -m collage.run redo work/<名字> <1|2|8>          # 或 redo work/<名字>/c/A <3-6>
python3 -m collage.run gate                             # 「做完了」钩子用（.claude/settings.json）
python3 -m collage.run check-docs                       # 工单里的 {{doc:...}} 引用都找得到
python3 tools/clean_run.py <文字文件> --id <名字>         # 干净环境里跑一次（试跑、考试用）
```

这是「细做」流程（约 20 分钟）。默认的快流程见 `.claude/skills/collage-cover/SKILL.md`。细做流程的规矩在本页末尾「给 Agent 的规矩」。

## 零件

| 零件 | 文件 | 做什么 |
|---|---|---|
| 进度本 | 每个文件夹的 `run.json` | 做到第几张工单、被拦了几次、硬门槛改了几次、自查退回几次、警告、停下的原因、每一步的时间 |
| 工单 | `collage/tickets/t1–t8_*.md` | 每步要做什么、看哪些图、写到哪。质量标准用 `{{doc:spec/SPEC.md#小节|行}}` 把 ② 的原文嵌进来，规格书改了工单跟着变 |
| 验收员 | `collage/checks.py` | `hard`：格式不对，改了才能往下；`gate`：9 条硬门槛之一，拦住，改 3 次还过不了就停下（D-051）；`rule`：项目规则，同一步拦两次以后放行，记为警告 |
| 「做完了」钩子 | `.claude/settings.json` → `run gate` | Agent 要结束时，`work/.active` 里列的运行没做完也没停下，就不让结束（D-061） |

## 流程

| 工单 | 谁做 | 写什么 | 验收员查什么 | 之后程序做什么 |
|---|---|---|---|---|
| 1 读懂文字 | 主 Agent | `card.json` | 字段、种子、档位；原句逐字找得到 | — |
| 2 想三个画面 | 主 Agent | `plan.json` 的 concepts（每个带自己的素材清单） | 三个、语法不重复；每个 2–5 件素材（H7），单件要写 2.1 的两条理由（H9） | 建 `c/A`、`c/B`、`c/C` 三个文件夹 |
| 7 分派 | 主 Agent | 同时开三个子 Agent | 三个都做完或停下 | 都停下就整个停下；否则给工单 8 |
| 3 挑素材 | 构思 Agent | picks，或 `more` 再搜一轮 | 授权是公有领域 / CC0 / CC BY、有来源和作者（H1）；块数（H7、H9）；最多搜 6 轮 | 第一次 next 先搜；`more` 就再搜一轮；下载、记授权和署名、量原图分辨率（不到 2000px 记警告）、裁切抠图、网格图 |
| 4 框重点 | 构思 Agent | layout | 结构、场数、框 | 算排版候选（只收主体不被切、够大的：H3、H6） |
| 5 写合成 | 构思 Agent | layout.pick、render、style | 点睛色一处（H8） | 出主图和 8 个尺寸 |
| 6 自查 | 构思 Agent | review：H2、H5、7 个句子、S1–S7、verdict | 程序按 2.5 算合格线，没过不能 pass；最多退回 3 次；退满 H2 / H5 还不过就停下这个构思 | 写这个构思的报告页 |
| 8 终审 | 新的子 Agent | `final.json`：每张的 H2、H5、S1–S7，挑一张 | 有过线的只能挑过线的 | 选中那张拷进 `out/`，写总报告（三个构思并排、两份判断、用时、警告） |

交付在 `work/<名字>/out/`：`master.png`、`crops/`、`CREDITS.md`（CC BY 署名在这里）、`report.html`。没选中的两个构思留在 `c/` 里存档。

## 查不了的

验收员只查格式和数得出来的门槛。画面有没有意思、好不好看，靠工单 6 的自查和工单 8 的终审（两者都对照 ② 原文和教学图），最后由用户看报告页。

## 试跑（2026-12-05）

5 个只拿到 skill 说明书的新 Agent（4 个 Opus、1 个 Sonnet），做了 zh-03、en-04（和旧图比）和 zh-10、en-11（新文字），都交付了；结果页 `work/run_test/report.html`。流程和程序没出质量问题；能对比的两张新图都不如旧图，差在挑画面和挑素材这两步判断。暴露的程序和工单问题已修：素材库限流的识别和重试、重搜保留没改的素材、素材可以不用、排版失败的中文说明、工单里删掉 Agent 用不了的开发材料（`run.scrub`）、补上长度档、场的编号、分享卡方块、颜色值、`autocontrast` 改色、自查轮次的说明；出图引擎加了 `at_y` 点和 `map` 框。

## 以后

- 用 API 答工单（无人值守、批量）：工单和验收员不变，换一个答题的。
- 防重复检查（`eval/check_variety.py`）还没接进来；接缝打分（`collage/seam_pick.py`）还不在工单里。
- 工单和文档目前是中文；开源前要出英文版。
- 还不能单独调某个平台尺寸的裁切窗口。
- 大都会博物馆的接口偶尔返回 403，单个物件查不到时没有报出来。

## 给 Agent 的规矩

在仓库根目录运行（Python 不要加 `-I`）：

1. 开始：`python3 -m collage.run start <文字文件> --id <名字>`，或者 `python3 -m collage.run start --text "原文" --id <名字>`。程序打印工单 1。
2. 工单 1（读懂文字）、工单 2（想三个画面）你自己做。每张做完运行 `python3 -m collage.run next work/<名字>`：没通过就按列出的问题改，再运行 `next`；通过了程序打印下一张。
3. 工单 7：三个画面都要做成成品。照工单用开子 Agent 的工具在同一条消息里同时开三个子 Agent（`model` 写 `opus`），提示词照抄工单里的。它们各自在 `work/<名字>/c/A`、`c/B`、`c/C` 里做工单 3–6。
4. 三个都回报以后运行 `next`，程序打印工单 8（终审）。照工单另开一个新的子 Agent 做终审，你自己不做、也不替它挑。
5. 终审写完再运行 `next`，打印「做完了」。把 `work/<名字>/out/report.html` 给用户看。

其他命令：`status work/<名字>`；`redo work/<名字> <1|2|8>` 或 `redo work/<名字>/c/A <3-6>`。

- 质量标准只有一份：`spec/SPEC.md` 的 ②。工单在用得上的地方把原文嵌进来；要判断好不好时读原文，不凭印象。
- 判断是你的事：意象、构思、挑素材、框重点、挑排版、合成方式、自查。理由要具体，指向原文或素材。
- 工单让你看图，就真的打开图看，不要凭文件名或标题猜。
- 只写工单指定的文件。不改 `collage/`、`docs/`、`spec/`、`examples/`、`eval/`，不看 `work/` 里别的运行，不自己写 Python 去合成或修图。
- 9 条硬门槛程序全部拦住：没过就改，改 3 次还过不了，程序会自己停下并说明卡在哪。停下了就把那段说明原样告诉用户，不要绕过。
- 自查没过合格线就退回重做，最多退回 3 次；退满还没过，照实写，图照样交给终审。
- 不接任何图像生成模型，不需要 API key。
