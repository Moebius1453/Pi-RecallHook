# 12　投喂 / 排水　运行日志

## 2026-12-08 续完投喂（不排水）

接续 2026-12-07 中断的剩余 792 轮：显存空闲约 5.6 GB，直接起 qwen 单段跑完 68 批（792 轮、成卡 63、discard 5、失败 0、有向量 63、降级 0）并停止 qwen。

整轮投喂（id > 2060）最终合计：索引新增 17、更新 18、嵌入 35；采集新增 2479 轮、去重 344；筛选累计产出 264 张独立卡（fact 67、project_state 167、rule 8、discard 22），242 张非 discard 卡均有向量。全库 2324 张卡，待排水 2024（含重复），独立待排 1186，待筛 0、已筛 24147、丢弃 1782。文件 165（缺失 2），always 24、warm 135、resting 0、archived 6，无向量 0，无触发词 83，活跃触发词 249。

旧基线 valid=true、passed=true、backend=bge-small-zh-v1.5，首位 15/18、包含 16/18、负例 0/24。新主题诊断 v1（limit 3，bge-small-zh-v1.5）：明确问法首位 1/6、前三 2/6（Datasheets 首位命中、WSL 维护边界第三位命中）；口语问法首位 0/6、前三 0/6，与 11-09 持平。最终 embed 在跑（PID 10452）、qwen 已停。不补触发词、不调档位、不排水。

## 2026-12-07 投喂（中断暂停，待续）

投喂前最大卡 id 2060，共 2060 张。双盘备份为 D:\ClaudecodeMem\备份\20261207-070411-投喂前、E:\Toolkit\claudecode\20261207-070411-投喂前（UTC），均用 --keep 0；含 mem.db 41.7 MB、memory 258 文件、配置与代码快照。

索引扫描 165、入库 163、跳过 2，新增 17、更新 18、未变 128、标记缺失 0、已嵌入 35、待嵌入 0、TF-IDF 163、告警 0。采集预览 2823 轮，实际新增 2479 轮、哈希去重 344、读入 338.8 MB、坏 JSON 0。

筛选分段执行 5 批试筛（21 轮、成卡 3、discard 2、失败 0）+ 80 批（651 轮、成卡 70、discard 10、失败 0）+ 100 批（902 轮、成卡 96、discard 4、失败 0），第四段运行中途用户要求暂停并已停止 qwen（PID 33164）；中断前已累计产出 196 张独立卡（id > 2060：fact 43、project_state 129、rule 7、discard 17），179 张非 discard 卡均有向量，当前仍余待筛 792 轮。

全库 2256 张卡，待排 1956（含重复），独立待排 1118（非 discard 1007 均有向量）。文件 165（缺失 2），always 24、warm 135、resting 0、archived 6，无向量 0，无触发词 83，活跃触发词 249。tier dry-run 晋升、挤人、降级均 0（阈值 9999），未落盘；hidden 缺失仍为 dell-r830-server 与 scripts-go-to-repo。只读基线 valid=true、passed=true、backend=bge-small-zh-v1.5，首位 15/18、包含 16/18、负例 0/24。最终 embed 在跑（PID 27128）、qwen 已停。不排水、不补触发词、不改历史卡和原始轮次；待续接剩余 792 轮。

## 2026-11-17 投喂（不排水）

投喂前最大卡 id 1917，共 1917 张。双盘备份为 D:\ClaudecodeMem\备份\20261117-123252-投喂前、E:\Toolkit\claudecode\20261117-123253-投喂前；E 盘用 --keep 14，轮换删除了一份 20261104-040003-auto。备份含 mem.db 38.0 MB、memory 223 个文件、客户端配置和代码快照。

索引扫描 148、入库 146、跳过 2，新增 17、更新 7、未变 122、标记缺失 0、已嵌入 24、待嵌入 0、TF-IDF 146、告警 0。采集预览 1564 轮，实际新增 1446 轮、哈希去重 119、读入 127.3 MB、坏 JSON 0。

筛选先跑 5 批验证：21 轮、成卡 3、discard 2、重复 0、失败 0；确认质量后单段跑 126 批：1337 轮、成卡 116、discard 10、重复 0、失败 0、空回复 0、畸形 0、放弃 0、有向量 116、降级 0。合计 131 批、1358 轮、成卡 119、discard 12。

本批 143 张卡全部独立：discard 13、project_state 92、rule 8、fact 30；13 张 discard 不生成向量，非 discard 的 130 张均有向量。全库 2060 张卡，待排水 1760（含重复），独立待排 143，待筛 0、已筛 21859、丢弃 1591。文件 148（缺失 2），always 24、warm 118、resting 0、archived 6；无 description 0、无向量 0、无触发词 66、活跃触发词 249（manual/active 68、qwen/active 181、qwen/rejected 536）。

基线 valid=true、passed=true、backend=bge-small-zh-v1.5，首位 15/18、包含 16/18、负例 0/24，与旧基线一致。tier dry-run 初值回填 0、晋升 0、挤人 0、降级 0，未落盘；triggers 与 hidden 已检查，缺失仍为 dell-r830-server 和 scripts-go-to-repo 两条。最终 embed 在跑（PID 16624，手动启动）、qwen 已停。不补触发词、不调档位、不排水、不改历史卡和原始轮次。

## 2026-11-09 补跑新主题诊断v1

用户要求补跑遗漏的新主题检查。运行 tests/probe_new_topics.py，模型bge-small-zh-v1.5，limit3。明确问法首位1/6、前三包含2/6；口语问法首位0/6、前三包含0/6。明确问法中Datasheets首位命中、WSL维护边界第三位命中；实验三工程、插件代言边界、远行星号、线代均漏。口语“后台任务完成以后应该让谁开口”返回background-task-discipline而非目标；WSL口语返回另外两份WSL记忆，不含目标；其余口语为空。与11月4日记录相比，明确问法前三2/6、口语0/6未改善；上次未记录首位，不推断首位变化。

旧基线通过仅说明旧样例未回归，不能代表新主题召回正常。本次只补诊断和运行记录，未修复召回、未补词或调阈值。index_metadata_sha256=edeb34662e71e691cb05864788473cd68c8b007870a9334cc1f670df0a5d8e9b；config_sha256=e17438f3003434115e0312a344e79c19854be7e101630d1c7d76b87b228aa9c6。补记前快照D:\ClaudecodeMem\备份\20261109-141411-新主题诊断补记前。

## 2026-11-09 投喂（不排水）

投喂前最大卡 id 1785。双盘备份为 D:\ClaudecodeMem\备份\20261109-140226-投喂前、E:\Toolkit\claudecode\20261109-140227-投喂前，目录时间为 UTC；均使用 --keep 0，未删除旧备份。备份包含本次修改前的运行日志与状态文档。

索引扫描131、入库129、跳过2，新增4、更新5、未变120、标记缺失0，已嵌入9、待嵌入0、告警0。采集预览1488轮，实际新增1410轮、去重78、读入87.1MB、坏JSON0。

筛选按5、30、30、30、30、7批前台分段执行，每段finally停止qwen；共132批、1410轮，成卡117、discard15、重复0、失败0、放弃0、向量117、降级0。本批132张卡全部独立：rule7、fact29、project_state81、discard15；15张discard不生成向量，非discard卡无缺向量。保守判重未产生重复指向，不代表没有语义重复。

全库1917张卡，待排1617（含重复），独立待排779，待筛0、已筛20525、丢弃1479。文件131（缺失2），always24、warm101、archived6；无description0、无向量0、无触发词49、活跃触发词249。triggers与hidden均已检查，未新增缺失；档位dry-run晋升、挤人、降级均0，未落盘。

基线valid=true、passed=true、backend=bge-small-zh-v1.5，首位15/18、包含16/18、负例0/24，保持原基线。定向查询“手搓8088”通过ngram1.00首位召回retro-8088-computer-project；本次未获得该记忆实际hook注入的附加块证据，不将定向查询等同自动注入。最终embed PID2288持续在跑、qwen已停。不补触发词、不调档位、不排水、不改历史卡或原始轮次。

## 2026-11-04 修复后重新投喂与维多利亚3定向检查

回滚点：D:\ClaudecodeMem\备份\20261103-171551-再投喂前、E:\Toolkit\claudecode\20261103-171552-再投喂前（UTC），--keep 0。投喂前卡最大id1774，共1774张。

索引新增1、更新0、未变124，入库125，嵌入1、待嵌入0、告警0；新增victoria3-learning-project。采集预览100轮，实际91轮、去重9、6.6MB、坏JSON0。筛选5+6批，共91轮、成卡11、discard0、重复0、失败0、放弃0、向量11、降级0。本批11张全部独立：fact3、project_state8。低重复率受新保守判重影响，不能与旧版本直接比较。

全库卡1785，status口径待排1485，独立待排647；待筛0、已筛19202、丢弃1392。文件127（缺失2），always24/warm97/archived6；无触发词45，活跃249；档位dry-run升降与挤人均0，未落盘。基线valid=true、passed=true，首位15/18、包含16/18、负例0/24。最终embed PID43940在跑、qwen已停。

维多利亚3：投喂前DB无该文件，两个明确问法均无候选；投喂后“维多利亚3”以ngram1.0首位命中，“维多利亚3机制教学”以ngram1.0+vector0.7412首位命中。长句“维多利亚3下一档结合游戏和Mod代码教我”仍无候选。仅确认定向检索成功，不声称当前用户消息已实际hook注入。

操作单正本与mem-feed技能新增当前执行入口，保留旧命令为历史；不补触发词、不调门槛、不排水、不恢复24轮。本次未运行完整triggers/hidden文字清单，status和只读SQL核实归档计数，未发现新增缺失；未补词。

**每次跑完投喂或排水，往这里加一条。** 目的是回答"上次是什么时候跑的、跑了多少、
基线动没动"——`09-status.md` 是**当前**状态，本文件是**历史**。

| 你要干什么 | 去哪 |
|---|---|
| 照单执行投喂/排水（命令怎么敲） | [`11-feed-and-drain-runbook.md`](11-feed-and-drain-runbook.md) |
| 系统**现在**是什么状态 | [`09-status.md`](09-status.md) |
| 某个模块出问题 | [`10-operations.md`](10-operations.md) |
| 为什么这么设计（偏差记录） | [`08-interface-plan.md`](08-interface-plan.md) |

> ⚠️ **`backup.py` 的时间戳是 UTC**，不是本地时间。目录名比北京时间**小 8 小时**
> ——`20261010-112107` 指的是北京时间 10-10 19:21。别按目录名找"下午的备份"。

---

## 2026-10-11 记忆格式整理后的索引同步

类型：只同步 Markdown 索引和向量，不捕获对话、不筛卡、不排水。

修改前备份：D:\ClaudecodeMem\备份\20261010-161307-格式改造后索引前；跨盘副本 E:\Mechanomania-ai\_AI工作区\_备份\memory-system\20261010-161309-格式改造后索引前。目录时间为 UTC。

执行 index_docs.py --prune：新增 1，更新 89，未变 1；已嵌入 90，待嵌入 0，TF-IDF 91，告警 0，标记缺失 0。现存已索引主记忆哈希差异 0。基线 15/18 与 0/24，候选含目标 16/18。embed 健康，tier dry-run 无晋升、挤人或降级。无触发词文件 12，本次未运行生成触发词。

创建 code-prose-hygiene 和 memory-file-hygiene 两份独立用户技能，并被当前会话识别。此前仅模拟能输出相关记忆指针。随后用户输入“关键词 r820服务器 现在呢”，模型实际收到 UserPromptSubmit hook additional context，命中 dell-r820-server.md；当前会话自动附加已实证确认。

## 2026-10-20 投喂（不排水）

**回滚点**：`D:\ClaudecodeMem\备份\20261020-110319-投喂前`（UTC）
＋ 跨盘 `E:\Toolkit\claudecode\20261020-110320-投喂前`

| 步 | 命令 | 结果 |
|---|---|---|
| ① 备份 | `backup.py --label 投喂前` ×2（D + E） | mem.db 21.4 MB｜memory/ 118 文件 672 KB |
| ② 索引 | `index_docs.py --prune` | 扫描 110（入库 108，跳过 2）｜**新增 10｜更新 9**｜未变 89｜已嵌入 19｜待嵌入 0｜TF-IDF 108｜告警 0｜缺失 0 |
| ③ 采集 | `capture.py` | **新轮次 3518**｜哈希去重 79｜读入 149.9 MB｜坏 JSON 行 0（dry-run 3596 / 去重 0） |
| ④ 筛选 | `screen.py` 分段 | **337 批｜3518 轮｜成卡 277**｜discard 20｜重复 192｜失败 0（空回复 0 / 畸形 0）｜有向量 277 / 降级 0 |
| ⑤ 收尾 | `services.py stop` → `start --only embed` | embed 补回 OK；**基线 15/18 与 0/24**（候选含目标 16/18） |

`stop` 照旧把 embed 一起停了，已手动 `start --only embed` 并确认在跑才跑基线。

### 池子

```
本批 532 张（id > 751）
  重复指向 310｜独立 222 ← 这才是要排的
  classification {'discard': 29, 'fact': 62, 'rule': 11, 'project_state': 120}
  有向量 193/222（缺的 29 张全是 discard，属正常）
```

覆盖 2026-09-25 ~ 2026-10-19 的对话，10-09/10-10 两天贡献最多（40 + 42 张）。
本次按用户要求只投喂，未排水、未跑 `tier.py` 落盘、未补触发词。

**同日后续裁定**：临时冻结频率晋升 —— `promotion_min_injections` 5 → 9999
（恢复：`memctl meta promotion_min_injections 5`），dry-run 已确认晋升 0／挤人 0。
触发词暂不补（机制能跑就先别加，触发词有概率出问题）。

### 收尾检查

- `tier.py --dry-run`：**晋升 9｜挤人 8｜降级 0**，全部因频率（30 天注入 ≥5 次）触发，
  未应用。待晋升：`astrbot-v2-deploy`、`avoid-token-heavy-dumps`、`dell-r820-server`、
  `fpga-quartus-setup`、`fpga-xiaomeige-board`、`logisim-learning`、`mechanomania-mc-project`、
  `memory-backup-discipline`、`minecraft-modpack-journey`。
  若落盘，超编 33/25 会挤掉 8 份现有 always（`astrbot-text-in-image-issue`、
  `cumcm2026-b-project`、`scripts-library`、`claude-code-shell-setup`、`clawhunt-workspace` 等）。
  —— 与 2026-10-08 同型的频率晋升问题，需用户裁定后再跑。
- `memctl triggers`：无触发词 **28 份**（9 份 always 属正常 + **19 份 warm 静默隐形**）。
- `memctl hidden`：归档 4 份、缺失 2 份（`dell-r830-server`、`scripts-go-to-repo`），无变化。
- 最终 `memctl status`：文件 110（缺失 2）｜always 24 / warm 80 / archived 6｜
  已筛 13694｜待排水候选卡 983（`status` 口径，含重复）。

## 2026-10-25 投喂（不排水）

修改前备份：`D:\ClaudecodeMem\备份\20261025-074107-投喂前` 与
`E:\Toolkit\claudecode\20261025-074108-投喂前`（UTC）。快照数据库 26.6 MB，
记忆目录 125 文件、730 KB，代码快照 90 文件。为避免自动删除旧备份，跨盘备份使用 `--keep 0`。

| 项目 | 结果 |
|---|---|
| 索引 | 扫描 114，入库 112，跳过 2；新增 4，更新 9，未变 99；已嵌入 13，待嵌入 0，告警 0，缺失 0 |
| 采集预览 | 新轮次 1701，扫描 27 文件，跳过 127，坏 JSON 0 |
| 实际采集 | 新轮次 1673，哈希去重 29，读入 123.5 MB，坏 JSON 0 |
| 筛选 | 前台分段 5+15+35+35+35+17，共 142 批、1673 轮；成卡 135、discard 7、重复 93、失败 0、放弃 0；有向量 135、降级 0 |
| 本批候选卡 | id > 1283，共 142 张；独立待排 49，重复指向 93；独立卡 project_state 28、fact 11、rule 3、discard 7 |
| 本批独立卡向量 | 42/49，缺向量的 7 张全为 discard |
| 全库 | 1425 张卡；待排水 1125（含重复），独立待排 518；待筛 0、已筛 15283、丢弃轮次 1102 |
| 文件与档位 | 114 文件，缺失 2；always 24、warm 84、archived 6；无向量 0、无 description 0 |
| 触发词 | 活跃 249（manual 68、qwen 181），无触发词文件 32 |
| 档位预览 | 晋升 0、挤人 0、降级 0，频率晋升阈值仍为 9999，未执行落盘 |
| 检索基线 | 首位正确 15/18，候选含目标 16/18，负例误注入 0/24，未回归 |
| 最终服务 | 停止 qwen 后重新启动 embed，并确认 embed 在跑 |

沿用 2026-10-20 的裁定，不补触发词、不调整档位、不排水。
历史缺失和归档列表未变。本批独立卡来源日期为 2026-10-20 至 2026-10-25。

## 2026-11-03 投喂（不排水）

修改前双盘备份：`D:\ClaudecodeMem\备份\20261103-152823-投喂前` 与 `E:\Toolkit\claudecode\20261103-152824-投喂前`（UTC）。使用 --keep 0，不删除旧备份。数据库 29.0 MB，记忆目录快照 175 文件、1361 KB。

| 项目 | 结果 |
|---|---|
| 索引 | 扫描 126，入库 124，跳过 2；新增 12，更新 9，未变 103；嵌入 21，待嵌入 0，告警 0，缺失 0 |
| 采集 | dry-run 4262 轮；实际新增 4118，去重 144，读入 208.4 MB，坏 JSON 0 |
| 筛选 | 前台分段，共 355 次批次尝试；成卡 325，discard 24，重复 231；格式失败 6 次，最终两批共 24 轮达到三次上限，被管道标为放弃；向量 325，降级 0 |
| 本批卡 | id > 1425，共 349 张；重复 231，独立待排 118（fact 33、project_state 53、rule 8、discard 24）；非 discard 独立卡 94 张均有向量 |
| 全库 | 1774 张卡；待排水 1474（含重复），独立待排 636；待筛 0，已筛 19111，丢弃轮次 1392；全库非 discard 独立待排卡缺向量 0 |
| 文件与档位 | 文件 126，缺失 2；always 24、warm 96、archived 6；无 description 0、无向量 0 |
| 触发词 | 活跃 249，无触发词文件 44；不生成、不手补 |
| 档位 | dry-run 晋升 0、挤人 0、降级 0；频率阈值仍 9999，未落盘 |
| 基线 | 首位正确 15/18，候选含目标 16/18，负例误注入 0/24，未回归 |
| 最终服务 | qwen 已停，embed 已重新启动并确认在跑 |

放弃不等于人工判定不值得记：两批均为 malformed 回复，摘要包含 Windows 路径；是否因 JSON 反斜杠转义不合法仍需独立核查。本次未改解析器、未重置失败轮次。涉及资料整理的两会话合计 12 轮，另插件部署会话 12 轮。原始轮次仍保留于数据库。沿用此前裁定：不排水、不补触发词、不调整档位。投喂后按用户要求另开子代理只读评估系统效果。

## 速览表

| 日期 | 类型 | 新增/更新记忆 | 新轮次 | 成卡 | 本批独立待排 | 基线 | 详见 |
|---|---|---|---|---|---|---|---|
| 2026-10-08 | 投喂 | 7 / 3 | 936 | 72 | 39 | 15/18 与 0/24 | `08` §43 |
| **2026-10-10** | **投喂** | **5 / 7** | **1756** | **145** | **117** | **15/18 与 0/24** | 下面 §A |
| **2026-10-20** | **投喂** | **10 / 9** | **3518** | **277** | **222** | **15/18 与 0/24** | 上面 2026-10-20 节 |

---

## §A　2026-10-10 投喂

**回滚点**：`D:\ClaudecodeMem\备份\20261010-112107-投喂前`（UTC）
＋ 跨盘 `E:\Toolkit\claudecode\20261010-112112-投喂前`

### 五步

| 步 | 命令 | 结果 |
|---|---|---|
| ① 备份 | `backup.py --label 投喂前` ×2（D + E） | mem.db 18.1 MB｜memory/ 91 文件 533 KB |
| ② 索引 | `index_docs.py --prune` | 扫描 92（入库 90，跳过 2）｜**新增 5｜更新 7**｜未变 78｜已嵌入 12｜待嵌入 0｜告警 0 |
| ③ 采集 | `capture.py` | **新轮次 1756**｜哈希去重 36｜读入 47.6 MB｜坏 JSON 行 0（dry-run 1756 / 去重 0） |
| ④ 筛选 | `screen.py` | **148 批｜1703 轮｜成卡 145**｜discard 3｜重复 73｜失败 0（空回复 0 / 畸形 0）｜有向量 145 |
| ⑤ 收尾 | `services.py stop` → `start --only embed` | embed 补回 OK；**基线 15/18 与 0/24** |

**`stop` 又把 embed 一起停了**（§42-C 的坑照旧），已手动 `start --only embed` 补回。
跑基线前 `services.py status` 确认过 embed 在跑。

### 池子

```
本批 235 张（id > 751）
  重复指向 118｜独立 117 ← 这才是要排的
  classification {'discard': 9, 'fact': 37, 'rule': 5, 'project_state': 66}
  有向量 108/117（缺的 9 张全是 discard，正常）
  status 口径候选卡（含重复）686
```

单一天会话 `7af2696f` 贡献 **53 张**（MC 插件长会话）；日期集中在 10-09（40 张）。

### 本轮撞到的两件事

**1. 频率晋升又想往人格层塞人（已拦）**

`tier.py --dry-run` 原计划：晋升 4（`docker-setup`、`eu5-dlc-unlock`、
`handover-notes-must-stand-alone`、`claudecode-mem-project`，理由全是
"30 天内注入 5–7 次"）→ 挤掉 3。**用户裁定先拦下**，`memctl pin` 了这 4 份
（`regrade.py:107` 把 pinned 行整个冻结）。重跑：**晋升 0｜挤人 0｜降级 0｜pinned 6**。

**2. §43-C 又踩了一次 —— 手打进 MEMORY.md 的行被同步抹掉**

`cc-switch-overwrites-settings`、`no-gui-simulation-use-params` 两条**被直接从
MEMORY.md 常驻区删掉**。查库：两条 `tier` 都是 `warm`、`tier_events` **一条记录都没有**
→ 说明**从来没被 `tier-set` 过，是手打进 MEMORY.md 的**。`tier.py` 按"库即真相"
重写那一段时把它们当多余内容丢了。

> **用户裁定：留在 warm，不提常驻。** 已给它们补触发词走检索路
> （`cc-switch`；`xdotool` + `vnc`）。
> **教训还是 §43-C 那条：手改 MEMORY.md 机器段 = 下次 `tier.py` 静默抹掉，一律走 `memctl tier-set`。**

### 补触发词

12 个词、7 份文件，**全部先 `query` 验证**（并用 `niri` 做对照确认 query 没坏）：

| 文件 | 新增词 |
|---|---|
| `keil-cubemx-toolchain` | keil, cubemx, stm32 |
| `ltspice-simulation-skill` | ltspice |
| `python-torch-stack` | torch, pytorch |
| `claude-voice-project` | voicevox |
| `mechanomania-mc-project` | mechanomania, 女仆 |
| `cc-switch-overwrites-settings` | cc-switch |
| `no-gui-simulation-use-params` | xdotool, vnc |

补完**基线未动**（仍 15/18 与 0/24），没抢正例。
无触发词文件 **18 → 11**｜触发词 **235 → 247**。

### 顺带清掉一条作废记忆

`scripts-go-to-repo` 曾占着一个 `always` 名额，**但它的 md 文件早已不存在**
（在 `memctl hidden` 的"缺失"里）。查证：该文件只存在于 `20260915-144022-上电前`
那一份备份里，09-16 起就没了；而它指向的 `D:\Tookit\Repository\Claudecode的仓库`
**也已不存在**（后来变成 `D:\ClaudecodeMem\Claudecode的仓库`，已封存）。
→ **用户裁定归档**：`memctl tier-set scripts-go-to-repo archived`（manual/user）。
`always 25 → 24`、`archived 4 → 5`，**常驻名额腾出 1 个**；MEMORY.md 不变（它本来就渲染不出）。
撤销：`memctl tier-set scripts-go-to-repo always`。

> ⚠️ 那条是指向**脏 token 仓库**的旧安排（用户尚未处理），**别顺着它去读那个目录**。

**同批归档**：`dell-r830-server`（md 自 2026-09-25 起缺失）。它已被 `dell-r820-server`
取代（后者描述里明写"非 R830"）→ `memctl tier-set dell-r830-server archived`。
`warm 63 → 62`、`archived 5 → 6`。

### 这一轮的净变化

```
文件 87 → 92（缺失 2）｜always 24 / warm 62 / resting 0 / archived 6
触发词 235 → 247｜无触发词 13 → 11
已筛轮次 8686 → 10406｜status 口径候选卡 533 → 686
基线 15/18 与 0/24（不变）
pinned 2 → 6
```
