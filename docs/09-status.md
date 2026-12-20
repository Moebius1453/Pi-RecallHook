# 09　状态与交接

## 2026-12-08 多向量改造与检索优化交接

已完成多向量基础改造（schema v14 新增 `file_vectors` 表，`index_docs.py` 按 `##` 小节切块算互补向量，`store.py` 联合读取取最高分）与 `hook_inject.py` 的 `cwd` 上下文加权，未改动任何 `memory/*.md` 文件。同时已将嵌入模型正式切换为 `Qwen3-Embedding-0.6B-Q8_0.gguf`（1024 维，CPU 常驻 `8765` 端口），用户实测输入无明显延迟。

| 项目 | 当前结果 |
|---|---|
| 嵌入模型 | `Qwen3-Embedding-0.6B`（1024 维，`desc_vector` 全量重算完成，`file_vectors` 431 条） |
| 旧基线 | valid=true、passed=true，首位 16/18（较 15/18 提升）、包含 16/18、负例 0/24 |
| 新主题诊断 v1 | 0.65 阈值下明确问法 6/6、口语问法首位 2/6、前三 3/6 |
| 阈值配置 | `vector_threshold` 已由 0.70 调整为 0.65（`negative_hits=0/24`） |
| 服务状态 | embed PID 36240 在跑；qwen 与 rerank（8766）均已停 |
| 审计与统计 | `hook_inject.py` 自动追加 `logs/hook_events.jsonl`（终态/候选分数/耗时）；`scripts/hook-stats.py --days 30` 手动按需只读统计（不自启），近 30 天历史注入 196 条次、同会话 Read 采纳 43 次（21.9%） |
| 备份回滚点 | `D:\ClaudecodeMem\备份\20261208-161955-多向量改造前` |

公开仓库 `D:\Tookit\Project\Claudecode-RecallHook` 已同步 `src/` 核心改动（含 `hook_inject.py` 审计日志）、`scripts/hook-stats.py`、`tests/test_hook_logging.py`（已隔离测试写入）及 `README.md` / `README.en.md`（含模型清单与部署指南），`hook_inject.py`、`scripts/hook-stats.py`、`tests/test_hook_logging.py` 待用户亲自 commit/push。

## 2026-12-08 投喂后当前状态

完成增量投喂（含昨日中断的剩余 792 轮），不排水、不补触发词、未落盘 tier。双盘备份与过程见 12-feed-drain-log 本日节，下方旧数量不代表当前。

| 项目 | 当前结果 |
|---|---|
| 索引 | 新增 17、更新 18、未变 128、嵌入 35、待嵌入 0、告警 0 |
| 采集 | 新增 2479 轮、去重 344、坏 JSON 0 |
| 筛选 | 全量完成（待筛 0），共成卡 242、discard 22、失败 0、放弃 0、降级 0 |
| 本批 | 264 张独立卡（id > 2060；22 discard、167 project_state、67 fact、8 rule），242 张非 discard 卡均有向量 |
| 全库 | 2324 张卡，待排 2024（含重复），独立待排 1186，待筛 0 |
| 文件 | 165（缺失 2），always 24、warm 135、resting 0、archived 6，无向量 0 |
| 触发词 | 活跃 249，无触发词文件 83；未补词 |
| 旧基线 | valid=true、passed=true，首位 15/18、包含 16/18、负例 0/24 |
| 新主题诊断 v1 | 明确问法首位 1/6、前三 2/6；口语首位 0/6、前三 0/6（与 11-09 持平，召回弱项未修复） |
| 服务 | embed PID 10452 在跑，qwen 已停 |

档位 dry-run 晋升、挤人、降级均 0（阈值保持 9999），未落盘。缺失仍为 dell-r830-server 和 scripts-go-to-repo。下一步如需排水，可按 card-distribution 中的近期大对话（如 2466ee55、1dd6457a、9a434b0e）挑批处理。

## 2026-11-17 投喂后当前状态

完成增量投喂，不排水。双盘备份与过程见12-feed-drain-log本日节，下方旧数量不代表当前。

| 项目 | 当前结果 |
|---|---|
| 索引 | 新增17、更新7、嵌入24，待嵌入0、告警0 |
| 采集 | 新增1446轮、去重119、坏JSON0 |
| 筛选 | 131批、1358轮，成卡119、discard12、重复0、失败0、放弃0、降级0 |
| 本批 | 143张独立卡（13 discard、92 project_state、8 rule、30 fact），130张非discard卡均有向量 |
| 全库 | 2060张卡，待排1760含重复，独立待排143，待筛0 |
| 文件 | 148（缺失2），always24、warm118、resting0、archived6，无向量0 |
| 触发词 | 活跃249，无触发词文件66；未补词 |
| 旧基线 | valid=true、passed=true，首位15/18、包含16/18、负例0/24 |
| 服务 | embed PID16624在跑（手动启动），qwen已停 |

档位dry-run晋升、挤人、降级均0，未落盘。triggers与hidden已检查，缺失仍为dell-r830-server和scripts-go-to-repo。不补触发词、不排水、不改历史卡和原始轮次。本轮未跑新主题诊断。

## 2026-11-09 投喂后当前状态

完成增量投喂，不排水。双盘备份与过程见12-feed-drain-log本日节，下方旧数量不代表当前。

| 项目 | 当前结果 |
|---|---|
| 索引 | 新增4、更新5、嵌入9，待嵌入0、告警0 |
| 采集 | 新增1410轮、去重78、坏JSON0 |
| 筛选 | 132批、1410轮，成卡117、discard15、重复0、失败0、放弃0、降级0 |
| 本批 | 132张独立卡，117张非discard卡均有向量 |
| 全库 | 1917张卡，待排1617含重复，独立待排779，待筛0 |
| 文件 | 131（缺失2），always24、warm101、archived6，无向量0 |
| 触发词 | 活跃249，无触发词文件49；未补词 |
| 旧基线 | valid=true、passed=true，首位15/18、包含16/18、负例0/24；仅说明旧样例未回归 |
| 新主题诊断v1 | 明确问法首位1/6、前三2/6；口语首位0/6、前三0/6，与11月4日的前三命中持平，召回弱项未修复 |
| 服务 | embed PID2288在跑，qwen已停 |

档位dry-run晋升、挤人、降级均0，未落盘。全库非discard独立待排卡缺向量0。定向查询“手搓8088”首位召回对应项目记忆；未实证该记忆实际hook注入。不补触发词、不排水、不改历史卡和原始轮次。

## 2026-11-04 再投喂当前数量

新增维多利亚3记忆入库，采集91轮，11批成卡11（fact3、project_state8），失败0、放弃0、降级0。全库1785卡、待排1485含重复、独立待排647；文件127，always24/warm97/archived6，缺失2，无触发词45。旧基线15/18、包含16/18、负例0/24。embed PID43940在跑，qwen停。维多利亚3短问法已定向召回，长句仍漏；未实证该条用户输入自动注入。详情与回滚见12运行日志本日节。下方旧数量不代表当前。

## 2026-11-04 集中收尾总表

| 项目 | 状态与证据 |
|---|---|
| 会话隔离与日志选择一致 | 离线回归通过 |
| 四字段schema完整筛选链 | 真实本地qwen+embed、两合成会话、临时库成卡通过 |
| 选择性停止qwen | mock通过，真实停止保持embed PID 43940不变；qwen最终已停 |
| 基线健康及退出码 | 不可用与请求途中失败分支mock均通过；只读正式基线15/18、包含16/18、负例0/24 |
| 保守判重 | 防误归并已加；仍漏两组同义重复，不是完整语义去重 |
| 新数据出口脱敏 | 合成与临时库通过；旧库、原始轮次、备份未清洗 |
| 触发词失败日志与hook主流程 | 新增桩测试通过 |
| 新主题v1 | 明确问法前三2/6，口语0/6；弱项已固定测量，未调词或阈值 |
| 使用效果度量 | verbose有部分数量与终态，无持久化总分母或正确使用证据 |
| 存量修复 | 24轮失败、误摘要和误归簇未改，需逐项列对象确认 |

回滚、文件列表和全部局限见13-repair-change-log.md顶部。下方旧状态按日期保留。

## 2026-11-04 修复交接

后续阶段已为筛选接入显式 JSON schema，并加入 finish_reason 截断诊断；合成测试通过，四字段生产 schema 尚未真实成卡验证。自动判重入口现采取保守防线：仅非空主题和摘要逐字一致（忽略首尾空白）自动指向，相似度只作诊断。语义探针从 4/10 变为 8/10：七组非重复全部保留，两组同义重复漏判，仍有失败，不称为完整语义判重修复。历史数据未重算，独立候选可能增长更快。完整修改、测试与回滚见变更日志。

会话边界切批、注入输出与日志一致性已修改代码并补测试，后续新增 JSON 诊断与字段类型防护。2026-11-04 经用户授权，screen 54/54、hardening 21/21、injection_limit 22/22，以及新增 hook_logging、json_diagnostics 脚本均通过。尚未做真实模型或 hook 端到端验证；test_step3 因含真实语料扫描未运行。变更文件、双盘回滚点、回滚限制及调查记录见 [13-repair-change-log.md](13-repair-change-log.md)。未更改真实数据库、记忆内容或配置；下方投喂数据仍为最近一次运行结果。

## 2026-11-03 投喂后状态

本轮完成增量索引、对话采集和候选筛选，不排水。双盘回滚点见 `12-feed-drain-log.md` 的同日记录，旧备份未删除。

| 项目 | 当前结果 |
|---|---|
| 索引 | 新增 12、更新 9，嵌入 21，待嵌入和告警均为 0 |
| 采集 | 新增 4118 轮，去重 144，坏 JSON 0 |
| 筛选 | 成卡 325、discard 24、重复 231；格式失败 6 次，两批共 24 轮达到重试上限，原始轮次仍保留 |
| 本批 | 349 张卡，独立待排 118，非 discard 的 94 张独立卡均有向量 |
| 全库 | 卡 1774；待排水 1474（含重复），独立待排 636；待筛 0 |
| 文件 | 126（缺失 2）；always 24、warm 96、archived 6 |
| 触发词 | 活跃 249，无触发词文件 44；本轮未补词 |
| 基线 | 首位正确 15/18，候选含目标 16/18，负例误注入 0/24 |
| 服务 | embed 在跑，qwen 已停 |

档位 dry-run 晋升、挤人、降级均为 0，阈值保持 9999，未执行档位落盘。全库非 discard 独立待排卡缺向量为 0。24 轮放弃源于格式错误，不是人工判定无价值，尚未修复或重新入队。下列历史数量不代表当前状态。

## 2026-10-25 投喂后状态

完成一次完整投喂，不排水。修改前双盘备份：
`D:\ClaudecodeMem\备份\20261025-074107-投喂前`、
`E:\Toolkit\claudecode\20261025-074108-投喂前`（UTC）。旧备份未清理。

```
索引    扫描 114（入库 112，跳过 2）｜新增 4｜更新 9｜未变 99｜嵌入 13｜待嵌入 0｜告警 0
采集    新轮次 1673（去重 29）｜123.5 MB｜坏 JSON 0
筛选    142 批｜1673 轮｜成卡 135｜discard 7｜重复 93｜失败 0｜有向量 135／降级 0
本批卡  142 张（id > 1283）｜独立待排 49｜非 discard 的 42 张独立卡均有向量
全库    1425 张卡｜待排水 1125（含重复）｜独立待排 518
文件    114（always 24 / warm 84 / archived 6，缺失 2）
触发词  249 活跃（68 manual + 181 qwen）｜无触发词 32
基线    首位正确 15/18｜候选含目标 16/18｜负例误注入 0/24
服务    embed 在跑｜qwen 已停
```

沿用 2026-10-20 裁定：频率晋升阈值保持 9999，不生成或手工补触发词。
`tier.py --dry-run` 晋升 0、挤人 0、降级 0，未执行档位落盘。
本次只同步索引、采集和筛卡，未写候选卡到记忆文件。详细过程见运行日志的 2026-10-25 节。

以下保留历史记录，当前数量以上节为准。

## 2026-10-20 投喂后状态

完成一次完整投喂（不排水）。备份：`D:\ClaudecodeMem\备份\20261020-110319-投喂前`
＋ 跨盘 `E:\Toolkit\claudecode\20261020-110320-投喂前`。

```
索引    扫描 110（入库 108，跳过 2）｜新增 10｜更新 9｜未变 89｜嵌入 19｜待嵌入 0｜告警 0
采集    新轮次 3518（去重 79）｜149.9 MB｜坏 JSON 0
筛选    337 批｜3518 轮｜成卡 277｜discard 20｜重复 192｜失败 0
本批卡  532 张（独立 222）｜本批 id > 751
文件    110（always 24 / warm 80 / archived 6，缺失 2）
触发词  249 活跃（68 manual + 181 qwen）｜无触发词 28（9 always + 19 warm）
基线    15/18 与 0/24（候选含目标 16/18）—— 未动
```

- 独立待排 222（本批口径）；全库 `status` 口径待排水 983 张（含重复）。
- `tier.py --dry-run` 报 **晋升 9｜挤人 8｜降级 0**，全是频率晋升；**已按要求临时卡死**，
  见下条（落盘会挤掉 8 份现有 always）。
- **临时冻结频率晋升（2026-10-20 用户裁定）**：`promotion_min_injections` 由 5 调为
  **9999**，`tier.py --dry-run` 已确认晋升 0／挤人 0。恢复命令：
  `python src\memctl.py meta promotion_min_injections 5`。
- **暂不补触发词（同日裁定）**：机制能跑就先别加 —— 触发词有概率出问题。
  `gen_triggers` 与手工 `trigger-add` 都先不跑；19 份零触发词 warm 文件维持现状。
- 未排水。
- 详细过程见 [`12-feed-drain-log.md`](12-feed-drain-log.md) 的 2026-10-20 节。

以下保留原交接内容，旧数量以本节为准。

## 2026-10-11 当前核实与同步

主记忆格式整理后已执行 index_docs.py --prune：扫描 93，入库 91，跳过 2；新增 1，更新 89，未变 1；嵌入 90，待嵌入 0，TF-IDF 91，告警 0，标记缺失 0。现有 90 个主记忆索引文件的内容哈希差异为 0。MEMORY.md 和 README.md 未入库属于保留项。

embed 健康，qwen 未运行。数据库 schema v13，文件 93（历史缺失 2），always 24、warm 63、archived 6；触发词 247，无触发词 12。新增的朴素文字偏好已入库并有向量，但本次未生成触发词或修改档位。tier dry-run 显示晋升、挤人和降级均为 0，机器索引 unchanged。

实际检索结果仍是首位正确 15/18、候选含目标 16/18、负例误注入 0/24。此前只读 hook 模拟成功，但当时尚未确认当前会话自动注入。随后用户提交“关键词 r820服务器 现在呢”，当前模型实际收到 UserPromptSubmit hook additional context，含 [记忆索引] 和 memory/dell-r820-server.md 指针，确认本会话自动附加通道可用。这不是手动脚本模拟。未改 hook 配置或限频；单条输入无附加不等于通道失效。

本次只同步文件索引及向量，不运行 capture、screen、排水或自动档位调整。代码说明与记忆维护规范已分别固化为用户级 skills：code-prose-hygiene、memory-file-hygiene；当前会话均已识别。它们是按需技能，不是自动执行 hook。

以下保留原交接内容，旧数量以本节为准。

日期：2026-10-08　代码：`D:\ClaudecodeMem\main`　最新 commit：`6ea84fe`
（最近一次实质改动 10-08：投喂 9-25 以来积压 + 四个发现 —— 见 `08` §43。
10-04 处理「记忆目录被删光重建」事故，见下面「别处别闯的祸」第一条）

**新对话从这里开始读。** 再读 [`10-operations.md`](10-operations.md)（分模块动手）和
[`11-feed-and-drain-runbook.md`](11-feed-and-drain-runbook.md)（**照单投喂/排水**），
设计基线看 [`08-interface-plan.md`](08-interface-plan.md)（它的 §5 起是**偏差记录**，
被推翻的结论都保留原文 + 证据）。

---

## 交接（给下一个接手的人）

用户 2026-09-16 的原话：**「发现问题回来找你们修，所以说交接笔记得写好。」**
所以这一节按"下一个会话能独立判断"来写。**要动手先读这里，要复盘读 `08` 的 §28–§40。**

### 30 秒速览

系统在跑。hook 挂在 `~/.claude/settings.local.json` 的 `UserPromptSubmit`，
每条用户消息自动挂 ≤5 行记忆指针。**当前状态：**

```
schema v13｜文件 87（缺失 2）｜档位 always 25（渲染 24/25）/ warm 58 / resting 0 / archived 4
触发词 235（54 manual + 181 qwen）｜归档区 56 个词｜**无触发词 13 份**（§43-D）
轮次 待筛 0｜已筛 8686｜待排水候选卡 533（`status` 口径，含重复）｜独立待排 286（cards 口径）
检索基线 15/18 与 0/24
```

> **`MEMORY.md` 的机器段已回到"库即真相"**：`always_cap` 21→25、
> 4 条手塞的行为规矩已正式 `tier-set always`（§43-C），机器段 `24/25` 与 DB 一致。
> ⚠️ **但"人格层只能人工加"在代码里没有约束力** —— 频率晋升（30 天 ≥5 次注入）
> 会自动把技术笔记推进 always。**用户 2026-10-08 裁定维持现状**，
> 遇上了再手动降 + `pin`（§43-C-补）。

> **`always` = 人格层**（用户 2026-09-18 的定义：**"是你对我的了解和你自己的"**）。
> 新文件**一律 warm**，always 只能人工 `tier-set` 或按使用频率晋升（§41）。
> **`MEMORY.md` 已拆**：只留人格层 + 机器段（104 行 → 42 行），
> 原来那 58 条手写索引搬到 `docs/memory-index.md`（§41-补）。

### 改了什么（全部已提交）

| # | 改动 | 文档 | 撤回方式 |
|---|---|---|---|
| 1 | 触发词**查询侧具体度**：排序替掉字母序；单个触发词命中不再一律给 high | §28 | 删 `triggers.utterances/cohesion` 列 |
| 2 | 触发词**归档区**：归档 == 删除，永不再生成；`memctl retire/unretire/retired` | §29 §39-补 | `memctl unretire <词>` |
| 3 | 卡片 `snippet` 改成"用户发言拼接" + **凭据抹除**；`src/backfill_snippets.py` | §30 | `备份\mem.db.bak-20260916-snippet回填前` |
| 4 | 注入块措辞改成"**提醒**"（未必相关、去读 md 确认） | §31 | 改 `render.build_header` 一行 |
| 5 | **生成侧**接上同一把查询侧尺子（`memlib/cohesion.py` 两处共用） | §32 | 删 `gen_triggers.gate()` 里 `index is not None` 那段 |
| 6 | ~~复合闸门~~ **实测是亏的，已撤**（7/18 vs 14/18） | §33 §33-补 | 已撤回，只留 `Candidate.routes` |
| 7 | 修 bug：`pin` 对 `cap_eviction` 无效 | §34 | 改回 `regrade.py` 第 ③ 步 |
| 8 | 修 bug：`add_triggers` 加不上被闸门拒的词；归档检查只在冲突时生效 | §37 | —— |
| 9 | 修 bug：**2-gram 在 2 字查询上退化成"撞上就满分"** | §37 | 删 `ngram_min_shared` |
| 10 | 覆盖判断的盲点 → **`memctl hidden`** 清单（归档/沉档/缺失） | §36 | —— |
| 11 | 归档**留在检索之外**，改留清单（推翻 §36 原提案） | §36 | —— |
| 12 | **`always` 档移出 `TRIGGER_TIERS`**（它虚报 high 却注入 0 行） | §40 | 加回 `store.TRIGGER_TIERS` |
| 13 | 新工具 `src/trigger_audit.py`：触发词语义审计 | §39 | 独立脚本，删了不影响别的 |
| 14 | **`kind → tier` 初值映射作废，新文件一律 warm** | §41 | 还原 `frontmatter.tier_for_kind()` 按 kind 返回 |
| 15 | 修 bug：`tier.py --json` 撞 `Change` 不可序列化（**崩在改常驻档位前**） | §41 | 删 `default=asdict` |
| 16 | 新文件 `github-direct-vs-proxy` 入库（`always`，**零触发词**） | §41 | 见 §41-补，已降 warm 并补了 4 个触发词 |
| 17 | **5 份非人格层从 always 降 warm**（shell-setup / update-proxy / github-direct / web-access / scripts-library） | §41-补 | `memctl tier-set <名> always` |
| 18 | **`MEMORY.md` 拆两半**：只留人格层（104 → 42 行），58 条手写索引搬到 `docs/memory-index.md` | §41-补 | 把清单拼回 `MEMORY.md`（机器段不受影响） |
| 19 | 补 4 个触发词：`github`/`直连`/`代理`/`tun` → `github-direct-vs-proxy` | §41-补 | `memctl trigger-rm github-direct-vs-proxy <词>` |
| 20 | **跑完 9-18 以来的积压**：`index_docs --prune` 新增 3 / 更新 10；`capture` +558 轮；`screen` 48 卡 | §42 | 无（纯数据） |
| 21 | 3 份新记忆手补触发词（`dell-r820-server`/`fpga-xiaomeige-board`/`clash-verge-tun-setup`） | §42-A | `memctl trigger-rm <名> <词…>` |
| 22 | ⚠️ **手补的 `openbmc`/`服务器` 抢走两个正例**，基线 15/18→14/18 | §42-A | **已撤**，基线回 15/18 |
| 23 | 补 `r830` → `dell-r820-server`（旧 `dell-r830-server` 行的词是**死的**） | §42-A | `memctl trigger-rm dell-r820-server r830` |
| 24 | **跑完 9-25 以来的积压**：`index_docs --prune` 新增 7 / 更新 3；`capture` +936 轮；`screen` 77 批 72 卡 | §43 | 无（纯数据）——回滚点 `备份\20261007-162625-vector-feed-before` |
| 25 | 新工具 `scripts\card-distribution.py`：候选卡分布体检（**只读**，不排水） | §43 | 删文件即可 |
| 26 | **新增本文档 [`11-feed-and-drain-runbook.md`](11-feed-and-drain-runbook.md)**：投喂/排水的照单操作 | —— | 删文件即可 |
| 27 | **4 条手塞进 MEMORY.md 的行为规矩正式提为 `always`，`always_cap` 21→25**；机器段回到"库即真相" | §43-C | `memctl tier-set <4 个> warm` + `memctl meta always_cap 21` |
| 28 | `github-direct-vs-proxy` **降回 warm 并 `pin`**（它当天被频率自动推回了 always，而它是 09-18 人工降下来的非人格层之一） | §43-C-补 | `memctl unpin github-direct-vs-proxy`（降档本身不用撤） |

DB schema **v12 → v13**（`triggers` 加 `utterances`/`cohesion`）。增量迁移，可回滚。
**本次投喂没有 schema 改动，没有代码改动。**

### 怎么验（跑完对一下数，不对就是回归）

```powershell
python src\services.py status      # ⚠️ 跑基线前先跑这条，**必须看到 embed 在跑**
python src\memctl.py status        # 文件 87、触发词 235、无触发词 13、独立待排与 status 口径分开报
python scripts\card-distribution.py    # 候选卡分布（只读），--all 看全库、--topics 看主题
python tests\test_retrieval_baseline.py   # ← 最重要的一条。**动了触发词/档位必跑**
#   期望：正例首位正确 15/18 ｜ 负例被注入 0/24
#   （"候选含目标"上限 16 不是 18 —— 一个靶子是 always 档不进检索，一个在别项目）
#   ⚠️ 脚本尾部印的那行"基线：14/18"是 **EXPECT_FIRST_HIT 常量**，不是本次结果；
#      看的是上面那行"正例首位正确 N/18"。9-25 就有人被它误导过一次。
#   ⚠️ **embed 不在跑时它会报 16/18 与 2/24** —— 像回归，其实是 TF-IDF 降级态的假数（§43-A）
python tests\test_step3.py         # 80/80
python tests\test_screen.py        # 47/47
python tests\test_trigger_gate.py  # 21/21
python tests\test_injection_limit.py  # 22/22
python src\trigger_audit.py        # 触发词嫌疑名单，应当只剩 openbmc
python src\memctl.py hidden        # 检索之外的记忆，应当 6 份
```

**新文件不再自动进 always**（§41）：`index_docs` 完事后跑 `python src\tier.py --dry-run`，
`升降级` 那行若出现 `晋升 N` 是正常的，**不该出现"因为初值"导致的 always 增加**。
超编（`always 超编 N/21`）说明有人手工加了常驻档，去看 `memctl files --tier always`。

**⚠️ 每处理一批触发词就重跑基线。** 2026-09-17 实测：按审计名单一次处理 16 个词，
**基线从 15/18 掉到 13/18** —— `led`/`会话` 确实区分度低，
但它们同时在少数几条上提供**唯一**入口。判错了 `memctl unretire <词>` 撤回。

### 判据参数（全在 `meta` 表，改它们不用改代码）

```
trigger_cohesion_baseline    0.4833   语料平均两两余弦（每次重算会漂一点）
trigger_cohesion_pseudocount 5        向 baseline 收缩的伪计数（压小样本噪声）
trigger_specific_delta       0.15     delta 到多少算满分
trigger_specific_floor       0.6      单靠触发词命中时给 high 的门槛
inject_gap_high_min          15       注入间隔（分钟），按置信度分档
inject_gap_medium_min        60
inject_gap_low_min           240
always_cap                   25
injection_max_chars          400
```

代码里的常量（改要动代码）：`TRIGGER_TIERS=("warm","resting")`（§40 去掉了 always）、
`ngram_min_shared=2`（§37）。

### 新增的工具

| 脚本 | 干什么 |
|---|---|
| `src/trigger_cohesion.py` | 触发词的查询侧具体度（发言命中数 + 凝聚度），写库 |
| `src/trigger_audit.py` | 语义审计：词的实际指向，**分开"词泛化"和"归属错"** |
| `src/backfill_snippets.py` | 回填候选卡的支撑原文（存量修复用） |
| `src/memlib/cohesion.py` | 前两者的共用实现 —— **生成侧和检索侧必须同一把尺子** |
| `tests/test_retrieval_baseline.py` | 18 正例 / 24 负例的检索质量基线 |

新增的 `memctl` 命令：`card-status`（排水标记）、`hidden`（检索之外的记忆）、
`unretire`（撤归档）、`retired`（归档区）。

### 已知没解决（按优先级，带原因）

| | 事项 | 为什么没解决 |
|---|---|---|
| **1** | **生成闸门还在漏** | §32 实测 `审查`(0.65)/`仓库`(0.99)/`定位`(0.72) 照样过闸。**`仓库` 那个 0.99 是判据的概念边界** —— 凝聚度量"簇内紧密度"，不量"簇间可分性"。一个词可以**既聚焦又没区分度** |
| **2** | **判据会误杀真词** | §32：`flclash`/`splitter`/`setup`/`阈值`/`螺旋`/`niri` 被拒。**同样 4 条发言，`解析` 该拒、`flclash` 不该** —— n 分不开 |
| **3** | **没有能自动判的区分度判据** | §39：三个试错，两个作废（循环论证 / 量错东西），第三个两极分得开中间糊。**只能当筛子**（187→17），剩下靠人 |
| **4** | **语料同质是天花板** | §33：文件两两余弦中位 **0.507**，随便两个不相干的文件本来就相似。信噪间距只有 0.15。任何单信号判别力都有限 |
| **5** | **措辞改过两轮没重验** | §31：08 §23 那次"模型答出只在正文里的细节"是在**最早措辞**下测的。现在还会不会去 Read，**要重测** |
| **6** | **`turns` 里还留着凭据** | §30：抹除只管 snippet → 笔记这条路。原始轮次里那份还在库里 |
| **7** | **`pin` 没有回归测试** | §34 那条 bug 是"同一文件里 frozen 被两处逻辑区别对待"，测试造的是干净场景踩不到 |
| **8** | **`cap_eviction` 近似随机** | 挤人键是 `inject_count`，而 42 个文件从未注入过（hook 上电才几天）—— 那批之间等于按 path 字母序淘汰 |
| **9** | **三个 always 文件现在零触发词** | §40 修完的自然结果（它们本来就注入不出去）。**但万一哪个被降到 warm，会没有入口** |
| **10** | **别项目语料没挂进来** | §36：OpenBMC / 伪3D射击 的记忆在别的项目目录，本语料查不到。挂进来要给 corpus 加 `inject=false` 开关，否则等于把别项目内容往本项目上下文塞 |
| **11** | ~~5 份 always 其实不是人格层~~ **已处理（§41-补）** | 已降 warm 并验证。**遗留**：`web-access-usage` 和 `scripts-library` 的**通用问法召不回**（"网上查一下" / "有没有现成脚本" 都空），只剩窄词命中（`cdp`/`flclash`/`webaccess` 与 `课表`）。可接受（"用时照抄"型），**但要知道**。另 `github-direct-vs-proxy` 那条零触发词陷阱已由补触发词解除 |
| **12** | **cap 挤人是空转的** | §41：刚晋升进 always 的那份 `inject_count` 必然最低 → 同一轮里被立刻挤回 warm，净效果为零。结果对，但审计日志有两条误导行 + `detail` 里的"超编 N"数字把即将离开的算进去了 |
| **13** | **人工补触发词没有闸门** | §42-A：`trigger_add` 直接写库，连 `gen_triggers.gate()` 那道（本来就漏的）闸门都绕过。9-25 实测：手补 `openbmc`/`服务器` **一次抢走两个正例**，基线 15→14。判据暂定"补词前先 `query` 看它命中谁"，**样本只有 2** |
| **14** | **`index_docs --dry-run` 主动误导** | §42-B：计数语句在 `if dry_run: continue` 之后，所以永远报"新增 0"。9-25 差点因此跳过索引（当时真有 3 份没入库）。未定：让它计数，还是**删掉这个 flag** |
| **15** | **`services.py stop --only` 不生效** | §42-C + §43-B（**已两次现形**）：`--only` 只对 `start` 有效。`stop --only qwen` 会把 embed 一起停掉 → 静默降级到 TF-IDF 兜底。**未修**，绕法：停完手动 `start --only embed` |
| **16** | **基线测试不探活嵌入服务** | §43-A：embed 不在跑时它报「正例 16/18、负例 **2/24**」—— 形状像回归，实为 TF-IDF 降级态的假数。**未修**（两条路：让它自己探活并拒绝出结论，或在输出里明写当前嵌入后端） |
| **17** | **3 份 warm 记忆零触发词**（`claude-voice-project` / `keil-cubemx-toolchain` / `python-torch-stack`） | §43-D：§40 警告的形状（零触发词 + warm = 只有向量兜底）。要么跑 `gen_triggers`（要 qwen），要么人工补词（补前先 `query`）。**未处理** |
| **18** | ~~`MEMORY.md` 机器段与 DB 不一致~~ **已处理（§43-C）** | 4 条手塞的规矩已 `tier-set always` + `always_cap` 25，机器段 24/25 与 DB 一致 |
| **19** | **"always = 人格层"在代码里没有约束力** | §43-C-补：`TIER_ORDER` 里 warm 的上一级就是 always（01 §2 的"升级全自动"），所以**频率会自动把技术笔记推进人格层** —— 09-18 人工降下来的 `github-direct-vs-proxy` 20 天后被自动推了回去。**用户 2026-10-08 裁定维持现状**（"出了问题再修"），遇上了手动降 + `pin`。**其余 4 份非人格层（`shell-setup`/`update-proxy`/`web-access`/`scripts-library`）没 pin，同样会被推回去** |

### 排水在哪停的

**暂停中：独立待排 286 张**（`card-distribution.py` 口径；`memctl status` 报 533 含重复）。
已完成第一批（12 簇 → 40 张 `reviewed` + 1 张 `discarded` + 1 篇新笔记 `notes/arch-niri-setup.md`）。

剩下的簇大多是 `high/medium` 置信度的 —— **没验证过是不是真覆盖**。
按 §36 的比例，真缺口大概**个位数**。

**2026-09-18 新增 19 张**（227 轮新对话筛出来的，0 discard / 12 重复）—— **没验过**。
**2026-09-25 新增 48 张**（558 轮，2 discard / 28 重复）—— **也没验过**。
**2026-10-08 新增 39 张独立卡**（936 轮，6 discard / 43 重复）—— **没验过**（§43）。
三批都混在待排池里。

模板 `docs/drain-template.md` 已更新（四选一 + `memctl card-status` + 两个边界）。
**别在一个会话里连排**，按"一会话一批"切。**照单执行看
[`11-feed-and-drain-runbook.md`](11-feed-and-drain-runbook.md) §5。**

### 别处别闯的祸

- ⚠️ **记忆目录曾被整个删光重建。** 2026-10-04 发现
  `C:\Users\Moebius\.claude\projects\C--Users-Moebius\memory\` 被删光重建
  （目录 CreationTime = 10-04 20:44:24，**根因未查明**），74 份记忆只剩 3 个文件。
  恢复来源有两个：`备份\20260925-150808-…\memory\`（74 份）＋
  **jsonl 会话流水里 `Write` 调用原文**（捞回 2 份 —— 写在快照之后、被删之前的，
  任何快照里都没有）。
  **改记忆目录前后先跑 `python src\backup.py --label "…前/后"`**（规矩：`memory-backup-discipline`）。
- ⚠️ **C 盘和 D 盘是同一块物理盘（Disk 0）** —— 所以 `D:\ClaudecodeMem\备份\` **防不了
  硬盘故障**，别把它当安全网。真正的跨盘副本在 **`E:\Toolkit\claudecode\`**（Disk 1），
  已挂每日任务 `ClaudecodeMem-AutoBackup`（12:00，`--keep 14`，日志 `main\logs\backup.log`，
  注册脚本 `scripts\setup-backup-task.ps1`）。`backup.py` 为此加了 `--root` / `--keep`。
- **排水落点** `D:\ClaudecodeMem\notes` 是**资料层**，`memory/` 是**人格层**，别混。
- `D:\ClaudecodeMem\Claudecode的仓库` **已封存**（全是脏 token），别读别写。
- `D:\Tookit\Repository\Moebius的仓库` 是**用户自己的仓库**，别往里写。
- `D:\ClaudecodeMem\参考项目\` —— **`claude-mem/CHANGELOG.md` 有 388 KB，别整读**。
- `D:\Tookit\Project\服务器\`（2026-09-24 建，**用户自己的项目**，别往里乱写）——
  **`_AI工作区\R820-技术档案.md` 84 KB、`dell\catalog_utf8.xml` 20 MB，都别整读**，按节读。
  记忆 `dell-r820-server` 只是它的**索引**，冲突时以档案的实测值为准。
- **服务**：用 `python src\services.py start/stop/status` 起停，**别用 harness 的后台任务机制**
  （会留孤儿任务提示 + 掐断授权通道）。embed 跑 CPU 建议常开；qwen 占 GPU，只在跑
  `capture/screen/gen_triggers` 时需要。

---

## 一句话

**系统已经在跑了。** hook 挂在 `~/.claude/settings.local.json`，
所有会话的每条用户消息都会自动挂记忆指针 —— 端到端验过
（模型答出了只在 md 正文里的细节，说明注入到了**且**读得到）。

**437 张待排水候选卡 / 203 簇** —— **暂停中**，恢复方法见上面「交接」节的「排水在哪停的」。

---

## 坐标

| | |
|---|---|
| 代码 | `D:\ClaudecodeMem\main`（git 仓库，**纯本地无远端**） |
| 语料（内容真相） | `C:\Users\Moebius\.claude\projects\C--Users-Moebius\memory`（87 个 md） |
| **照单操作** | [`11-feed-and-drain-runbook.md`](11-feed-and-drain-runbook.md) —— 投喂/排水逐步命令 + 期望输出 + 坑速查。**隔久了忘了停在哪就读它** |
| **完整记忆清单** | `docs/memory-index.md` —— 58 条人工清单，**2026-09-18 从 `MEMORY.md` 拆出**（§41-补）。不自动加载、不进检索；**召不回某份记忆时来这里按文件名找** |
| ⛔ **已封存** | `D:\ClaudecodeMem\Claudecode的仓库` —— **全是脏 token，别去读也别去写**（§26） |
| 排水落点 | `D:\ClaudecodeMem\notes`（`notes` 语料，priority 20）；原落点仍封存 |
| **用户自己的仓库** | `D:\Tookit\Repository\Moebius的仓库`（162 个 md）—— **别往那儿写** |
| 参考实现 | `D:\ClaudecodeMem\参考项目\`（livingmemory 是重点） |
| 回滚点 | `D:\ClaudecodeMem\备份\`（DB 快照 + `20260915-144022-上电前/` 全量快照） |
| 测试说明 | **`tests/README.md`** —— 那里的 `test_` 前缀不全是回归测试 |

---

## 已完成

| # | 模块 | 状态 | 验收证据 |
|---|---|---|---|
| 1 | `schema.sql` + `init_db.py`（v12 + 迁移器） | ✅ | 迁移链 v2→v12 有测试 |
| 2 | `index_docs.py`（md → 索引 + 向量 + TF-IDF 兜底） | ✅ | 62 文件入库 |
| 3 | `retrieve.py`（五策略 + 加权 RRF） | ✅ | test_step3 78/78 |
| 4 | `render.py` + `hook_inject.py` | ✅ **已上电** | `probe_injection_live.py` 端到端验过 |
| 5 | `gen_triggers.py`（Qwen 生成 + 质量闸） | ✅ | 222 条；新文件的闸门洞见 §22-D50 |
| 6 | `tier.py` + `always.py`（always → MEMORY.md） | ✅ | test_always 34/34 |
| 7 | H1–H4 加固（v10） | ✅ | test_hardening 21/21 |
| 8 | `transcript.py` + `capture.py` + `screen.py`（v11） | ✅ 已跑全量 | 6862 轮 → 606 张卡 |
| 9 | 跨批去重（v12） | ✅ **已换成向量判据** | §19-D37：2-gram 两条都分不开 |
| 10 | `services.py` 服务启停 | ✅ | 修掉了反复出现的孤儿任务提示 |
| 11 | `rededup.py` 重算重复指向 | ✅ | 300 → 291（向量判据） |
| 12 | `regrade.py` + `tier.py --recompute`（第 7 步） | ✅ | test_tier 35/35（种子数据） |
| 13 | `memctl pin/unpin` + `cards` + 分发 | ✅ | 真实库试过并回滚 |
| 14 | `docs/drain-template.md` 排水模板 | ✅ | 04 §7 的落地 |
| 15 | `coverage.py` 召回覆盖度诊断 | ✅ | §21-D48：撤索引会失联 0 个 |
| 16 | `backup.py` 变更前快照 | ✅ | 上电前快照已验证 |
| 17 | `README.md` + `docs/10-operations.md` | ✅ | 入口 + 运维手册 |
| 18 | 触发词闸门补洞（§22-D50） | ✅ | test_trigger_gate 21/21；220 条现存触发词 **0 误杀** |

**全套测试 278/278**（80 + 34 + 21 + 27 + 47 + 35 + 13 + 21）。跑法见 `tests/README.md`。

---

## 现库实况

```
schema v13｜文件 87（缺失 2：用户删的 scripts-go-to-repo ＋ 改名的 dell-r830-server）
档位 {always: 25, warm: 58, resting: 0, archived: 4}
类型 {know-how: 12, profile: 2, project: 44, rule: 29}
触发词 235 {manual/active: 54, qwen/active: 181, qwen/rejected: 536}
        + 归档 56 个（`memctl retired` 看）
        + 检索之外 6 份记忆（`memctl hidden` 看）
        + **无触发词 13 份** —— 10 份是 always（正常，走 MEMORY.md），
          **3 份是 warm（§43-D，只有向量兜底，待补词）**
轮次 待筛 0｜已筛 8686｜丢弃 752
待排水候选卡 533（`status` 口径，含重复）｜独立待排 286（cards 口径）
候选卡总数 833 {new: 533, reviewed: 295, written: 4, discarded: 1}
```

> `always` 的 25 行 = **24 份真人格层 + 1 份已删除的 `scripts-go-to-repo` 行**。
> `MEMORY.md` 渲染时跳过缺失的，所以机器段是 **`24/25` 条 —— 还空 1 位**。
> **加常驻要小心挤人**：`inject_count` 在多数行上仍是 0/低值，并列时按 kind/path 排序
> （不是"最没用的先走"，§11/§34）。**已在用 `pin` 的**：`ask-intent-before-diving`、
> `github-direct-vs-proxy`。

> ⚠️ 两个排水口径数不一样是**历史遗留**：`memctl status` 数的是
> `status='new'` 的全部卡（含重复），文档里一直用的是去掉 `duplicate_of` 的口径。
> 报数时说清是哪个，别混。

**排水可以跑了** —— 落点、模板、卡片的支撑原文三样都齐了（§30）。
模板在 [`drain-template.md`](drain-template.md)，落点是 `D:\ClaudecodeMem\notes`
（新的 `notes` 语料，priority 20）；原落点 `Claudecode的仓库` 仍封存。
`discard` 的卡按 04 §4 保留 30 天可抽查（09-15 那批 10-15 后才能清）。

---

## 今晚做了什么（2026-09-16 夜）

> **这一节是当天的过程记录，结论已收进上面的「交接」节。**
> 要动手看「交接」，要复盘看这里和 08 的 §28–§34。

起因是打算跑一次试点排水，结果**没排成**，反而挖出三个更底层的问题。
三件当晚全部修完。

**① 触发词的查询侧具体度（已修，§28）**
用系统自己的检索量"候选卡是否已被记忆覆盖"，258 个根簇判了 130 个 `high`，
但抽样正确率极低：`铁堡号战列舰NBT解析` → 课表插件（撞 `解析`）、
`WSL网络与GitHub限速` → 纳新PPT（撞 `网络`）。
根因三层：`STOPWORDS` 只有名词、闸门量的是语料内撞车而非**无界的查询空间**、
`search_triggers` 的 `ORDER BY f.tier,f.path` 让**字母序**决定赢家。
修法：新脚本 `src/trigger_cohesion.py`（1469 条真实发言算每个触发词的
`utterances`/`cohesion`），按**相对 baseline 收缩后的具体度**排序 + 降置信度档。
实测 123 次 high 有 40 次降为 medium。

**② 触发词归档（已修，§29）**
用户裁定「归档应该等同于删除」。复用 `status='rejected'` + `归档：` 前缀，
`gen_triggers.gate` 查封禁名单 → 永不再生成。手工归档 27 个纯功能性泛化词
（**没做自动批处理**：按阈值一刀切会误杀 `logisim`/`iverilog`/`flclash`）。
活跃触发词 219 → 190。`memctl retired` / `memctl retire <词> <原因>`。

**③ 排水卡片的 `snippet` 不是证据（已修，§30）**
`src/screen.py:202` 里 `snippet=batch[0]["text"][:500]` —— 它是**12 轮批次第一轮的
原文前 500 字**，而 summary/topic 描述的是整个批次。两者经常无关
（`#40 Imperator Rome` 的 snippet 讲的是 AstrBot t2i）。
**后果**：模板铁律"只读候选卡、永不读 jsonl 原文" 撞上模板要求"命令/路径/数字照抄"
—— 管道里根本没有那些细节，**两个要求互相矛盾**。

**修法**：支撑轮次一直在库里（`turns.card_id` 覆盖全部 6862 轮 / 606 张卡，一张不缺），
**根本不用碰 jsonl**。改成取"批次里用户发言的拼接"（用户的话才是"这件事关于什么"，
也是唯一该当资料看的），存量用 `src\backfill_snippets.py` 回填：**改 542 / 未变 64**。

回填时**捞出了用户随手贴的账号密码**（卡 #1），所以在出口加了凭据抹除
（只抹密码/账号/手机号/token/邮箱，**不抹长串** —— 数模的 MD5 是合法证据）。
边界：不拦 `turns.text`，原始那份还在库里。

顺带补了个断点：`memctl cards --full` 原来**不印 snippet**，改了也白改。
现在印了。30 簇 ≈ 21.7K 字符（约 14K token），单会话排得动。

**顺带修的**
- `tier.py --sync-always` 会跑完整 recompute，把 `ask-intent-before-diving`
  按"注入次数最少"挤出了 always（正是 08 §11 警告的 `inject_count` 全 0 退化为随机淘汰）。
  已还原 + **锁档（pin）**。`always_cap` 20 → 21。
- 注入间隔：high 1→**15**、medium 30→**60**、low 120→**240** 分钟。
- 注入块措辞改成"**提醒**"而不是"事实"（§31）：表头明说这些线索**未必相关**、
  不确定就去读对应的 md。`injection_max_chars` 345→400 腾出空间。
- **生成侧接上查询侧口径**（§32）：抽出 `memlib/cohesion.py`，`gen_triggers.gate`
  和 `trigger_cohesion.py` 共用同一个类。25 文件对照：采纳 91→78。
  **只解决一半** —— 抓到 `关键`/`解析`，漏 `仓库`(具体度 0.99)/`日志`/`审查`，
  误杀 `flclash`/`setup`/`阈值`/`螺旋`（专名但语境分散、样本少）。
- ~~⚠️ **发现一条路被自己的阈值掐死了**：向量阈值 0.70 下，1469 条真实发言只有
  **4.9%** 能召回；连"课表插件"查自己（0.663）都过不了。阈值 0.50 是 86.8%。~~
  **↑ 这条判断已被推翻（同日），保留原文以免重犯。** 口径错了：1469 条发言里
  大量是"好的""继续""再试一次"这类跟进语，它们**本来就不该召回**。
  换成 18 条**独立提问**重测，0.70 是 **7/18 正确、0/24 误触发** ——
  保守，但不是"死"。完整对照见 §33。**阈值仍然没动。**
- 新增记忆 `no-reflexive-rule-parroting`（feedback）：别反射性复述常驻规矩。
  用户原话「很别扭，感觉你突然脑袋死板」。
- 排水落点定为独立的 `notes` 语料（`config.toml`），人格层 `memory/` 保持小而精。


---

## 几个必须知道的决定

**① `always` 档走 MEMORY.md，不走 hook。**
`render.pick()` 里 always 预算 = 0。所以**把一个文件翻成 always，如果 MEMORY.md 那条通路没跟上，它会从两条路同时消失**，比 warm 还差。（08 §14-D17）

**② hook 装在 `settings.local.json`，不是 `settings.json`。**
后者归 cc-switch 管，**它重写时只保留 `env`** —— 2026-09-12 的 `permissions` 就是这么没的，
导致 `AbortError: Stream closed`（写入/提问工具全挂）。装那儿的配置会**某天悄无声息消失**。

**③ `turns` 表偏离了 04 §0。**
04 说"正文不进 SQLite"，但用户 `规划.txt` 明确要 SQL 做缓冲，且 turns 是可重建的中间态。
反悔成本：`DROP TABLE turns` + 重跑 capture。（08 §16-D26）

**④ 服务不归 agent 会话托管。**
用 `src/services.py` 起，别用 harness 的后台任务机制 —— 会留孤儿任务提示并**掐断授权通道**。
（08 §12-D30）

**⑤ 改判据之前先扩样本。**
小样本会给出方向相反的结论，**这套东西上已经踩过三次**
（08 §5-D6、§19-D37、§21-D43）。阈值、权重、判据这类数全部是实测定的。

---

## 下一步

| 顺序 | 内容 | 状态 |
|---|---|---|
| **★** | 给 3 份零触发词的 warm 记忆补入口（§43-D） | **待做**。`claude-voice-project` / `keil-cubemx-toolchain` / `python-torch-stack` |
| **A** | **排水**：独立待排 286 张 → md | **待做**。模板现成 + [`11`](11-feed-and-drain-runbook.md) §5 有照单流程，人开口才起 |
| B | 观察一周注入日志 | 进行中（hook 已上电） |
| C | 用日志调路权重 `1.0/0.8/0.6` 与向量阈值 | 待 B 攒够数据 |
| D | 撤 `MEMORY.md` 手写索引（省 ~2600 token/会话） | **待定**。覆盖度已验（失联 0 个），但用户说"先不撤，先用着" |
| E | 触发词表的两件事：砍泛化的 + 补缺位的 | 待 B。`coverage.py` 两列都给了 |
| F | ~~修 §22-D50 那个闸门洞~~ | ✅ 已修（见 §22-D50） |
| **G** | **复合判据（向量 × 语义 × 触发具体度）** | **已验，待落地**。§33：`[向量≥0.55 且有旁证] 或 [触发具体度≥0.8 且 向量≥0.40]` 在 18 正例/24 负例上拿到 **13 命中 / 0 误触发**，现阈值单独只有 7/0。**+6 召回、零新增误注入**。样本小（18），落地前要扩样本 |
| **H** | **修 §43-A/B 两个工具陷阱** | **待定**。① 基线测试自探活（不给假数）② `services.py stop --only` 真的按 `--only` 停 |

**历史过程不在这份里** —— 每一步的实测数据、被推翻的中间结论、踩过的坑，
全在 [`08-interface-plan.md`](08-interface-plan.md) 的偏差记录（D1–D50，§43 起是 2026-10-08 的）。

---

## 附：历史记录（2026-09-15 当天）

> **下面这一节是当天的过程记录，已被上面的「下一步」取代 —— 保留备查，别当现状读。**
> 其中"跨批去重用 2-gram、刻意不用向量"那条**已被推翻**（真答案见 08 §19-D37）。
> 完整偏差记录在 [`08-interface-plan.md`](08-interface-plan.md)。

**A. screening 质量验证 —— ✅ 已做，结论见下**

```powershell
# 起 Qwen（占 GPU；8GB 显存一次只驻得下一个 GPU 模型，所以嵌入必须留 CPU）
D:\Tookit\llama\llama-server.exe -m D:\Tookit\llama\models\Qwen3-8B-IQ4_XS.gguf -ngl 999 -np 1 -c 8192 --port 8080 --host 127.0.0.1

python src\screen.py --limit-batches 8 --quiet     # 小批验质量
python src\memctl.py status                        # 看待排水候选卡涨没涨
```

### 2026-09-15 实测：screening 跑通了，prompt 调了三版

机制没问题（~2 秒/批，无失败、无畸形 JSON）。**质量靠改 prompt 提上来了**：

| 版本 | 成卡 | discard | 主要毛病 |
|---|---|---|---|
| v1（照抄 livingmemory 的"禁泛化词"） | 4/5 | 1 | 把"用户"当泛化词禁掉——**抄过头了**：那规则是给多人聊天用的（"张三"指代具体人），我们只有一个用户 |
| v2（去掉禁"用户"，改禁"不指明对象"） | 7/9 | 1 | 一次性请求仍被记下；discard 卡却带内容，自相矛盾 |
| **v3（给具体反例 + 允许 discard 带理由）** | **5/8** | **3** | ✅ 一次性请求被正确判掉并给了理由 |

**v3 的 prompt 里两条关键改动**（都在 `screen.py` 顶部 `PROMPT`）：
- 反例要写得**像样本本身**："{{帮我看看这个文件、跑一下那个脚本、对这两个 PDF 评分}}"
  —— 抽象规则（"不要记一次性请求"）模型不执行，具体反例才执行。
- **放弃"discard 必须返回空字段"**：模型不遵守，且**保留理由反而方便事后抽查误判**
  （对应 04 §4 的"discard 不硬删、保留 30 天"）。

### 跨批去重 —— ✅ 已做（08 §17）

实测 v3 的第 7、8 张卡是**同一件事**（CloudCLI 启动），来自相邻两批 —— 批次之间互不知情。

`memlib/dedup.py`：**2-gram Jaccard + 主题重叠系数**，两条信号取或。
**刻意不用稠密向量**：向量的射程是「同义改写」（召回场景），近重复本来就是字面重合，
Jaccard 更准且零依赖（livingmemory 在原子层用的也是 Jaccard）。

被指认的卡**不删不隐藏**，只标 `duplicate_of` 指向**最早**那张（链式指向会退化成 A→B→C）。

**⚠️ 阈值还是小样本暂定值**（主题 0.30 / 全文 0.10）—— 手挑 11 对样本定的，
正是 08 §5-D6 警告过的坑。**跑完真实 pilot 后必须按分布重定**，别信这个数。

**B. 第 7 步：`tier.py` 衰减/晋升 + `drain` 模板**
现在 `tier.py` 只做了初值回填和 always 同步。90/180 天降级、30 天 ≥5 次晋升**还没写**。
证据来源 `injection_log`（H2/H3 已把 session_id 和 route_ranks 铺好）。

**C. 上电**（用户定的顺序：差不多才上电）
1. 挂 `hook_inject.py` 到 settings.json 的 `UserPromptSubmit`（配置见 08 §13）
2. 观察一周注入日志，用 `injection_log.route_ranks` 调路权重
3. 上电之后再撤 MEMORY.md 的手写索引

---

## 已知限制（明确承认，不是 bug）

| 限制 | 原因 | 记录 |
|---|---|---|
| 触发词缺席 + 口语长句召不回 | 精度优先的取舍，等向量阶段接 | 08 §5-D4 |
| TF-IDF 够不着同义改写 | 精度优先的兜底，只在字面强命中出手 | 08 §5-D9 |
| 拉丁前缀不再模糊命中（`timeta`→`timetable`） | 修 `ok` 误命中 `cookie` 的代价 | 08 §15-D23 |
| always 档不再被 hook 注入 | 设计如此（写死了才稳定），代价是少了"当下显著性" | 08 §14-D20 |
| screening 速度 ~1–2 秒/批 | 573 批 ≈ 20 分钟；靠 batch_turns 调 | 08 §16 |
| `已废弃`：08 §11 曾有两张矛盾进度表 | 已合并 | §11 |

---

## 服务

**一条命令启停，别用 harness 的后台任务机制**（会留孤儿提示并掐断授权通道，08 §12-D30）：

```powershell
python src/services.py start | status | stop
```

| 服务 | 端口 | 内存 |
|---|---|---|
| 嵌入（路线 A，默认，CPU） | 8765 | ~410 MB |
| 嵌入（路线 B，备用） | 8766 | — |
| 筛选模型 Qwen3-8B（GPU） | 8080 | ~4.5 GB ⚠️ **未核实** |

> ⚠️ **那个 4.5 GB 是估的，别当数用。** 2026-09-17 实测 `nvidia-smi` 在本机对**所有进程**
> 的显存都报 `N/A`（WDDM 限制），**无法按进程归因**。当时总量 1904/8151 MiB ——
> 和"qwen 独占 4.5 GB"对不上。进程工作集（`tasklist`）qwen ≈ 12.9 GB / embed ≈ 0.44 GB
> 是能读到的，但那是**内存**不是显存。
>
> **`llama-server` 不会自动退出**（`--help` 里有 `--sleep-idle-seconds`，默认 -1 = 禁用，
> 我们没配；它到底卸不卸显存**没验过**）。所以停服务只能靠
> `services.py stop` / 重启 / 手动结束进程。

**三条互不冲突**：两条嵌入都在 CPU（`-ngl 0`），Qwen 独占 GPU。
嵌入服务不起时全系统照常，只是向量/ TF-IDF 通路降级 —— 这是刻意的（08 §2-I2）。

---

## 可复用的实验脚手架

| 脚本 | 用途 |
|---|---|
| `tests/probe_hook_payload.py` | 挂临时 hook 抄真实 stdin。**验任何 hook 契约先跑它**，别 grep 二进制猜字段名 |
| `tests/probe_trigger_fanout.py` | 触发词扇出分析 |
| `tests/test_cache_experiment.py` | 注入是否破坏前缀缓存（已验证：不破坏） |

---

## 以后可能做的（用户 2026-09-15 提出，未排期）

### 出一份「可外发版」：去掉个人信息 + 去掉注释

用户原话：

> 以后可能去掉所有个人信息和所有注释，塞进我已经创建好的仓库

**为什么这两个都要去**：这套系统的注释里写满了**具体的人、事、路径、事故**
（`D:\Tookit\...`、某次 `AbortError`、某个中转站、用户的情绪模式……）。
注释是这套东西最有价值的部分，也是**最不能外发**的部分 —— 它们全是个人信息。

**要做的事**（真要动手时）：

| # | 做什么 | 注意 |
|---|---|---|
| 1 | 删/改写注释里的**具体路径与项目名** | `config.toml` 里就有真实语料路径 |
| 2 | 删 `docs/` 里带个人经历的案例（`06` 中转站、`07` 技能灌爆上下文） | 那两份是**诊断报告**，全是个人环境细节 |
| 3 | `08` 的偏差记录**整份要重写** | 它的价值就在于"带证据"，而证据全是私事 |
| 4 | `05`/`09`/`10` 里的用户名、目录、事故细节 | |
| 5 | 确认没有把 `data/mem.db` 或 `memory/` 带出去 | 那里面是**真的记忆** |

**目标仓库已确认**：`D:\ClaudecodeMem\Claudecode-SQL-Mem`
（remote = `github.com/Moebius1453/Claudecode-SQL-Mem`，branch `main`）。
现在是**空骨架**（只有 LICENSE / README / .gitignore）。

**用户明确说"不打算现在就塞进去发布"** ⇒ 这是以后的事，**别主动动它**。

**别做的事**：不要为了"能外发"而**现在就开始改注释**。
当前注释密度是这套东西能维护下去的原因（每处坑都留着证据与由来）。
外发是**一次性导出动作**，不是日常写作规范。
