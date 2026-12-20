# 11　投喂与排水　操作单

## 当前执行入口（2026-11-04）

实际执行只按本节；后续旧命令属于历史记录，不再照抄。更新后同步 mem-feed 技能同名小节。

```powershell
python src/backup.py --label 投喂前 --keep 0
python src/backup.py --root 'E:\Toolkit\claudecode' --label 投喂前 --keep 0
python src/services.py status
python src/index_docs.py --prune
python src/capture.py --dry-run
python src/capture.py
python src/services.py start --only qwen
python src/screen.py --limit-batches 5
python src/screen.py --limit-batches 30 --quiet
# 重复短段直至待筛为0；服务收尾放进finally，失败也要停qwen。
python src/services.py stop --only qwen
python src/services.py status
python tests/test_retrieval_baseline.py --json
python src/tier.py --dry-run
python src/memctl.py status
python src/memctl.py triggers
python src/memctl.py hidden
# 起始id应在投喂前只读核实，不照抄旧默认751。
python scripts/card-distribution.py --since-id <投喂前最大卡id>
```

若embed不在，先start --only embed再索引或基线。不自动删旧备份、不补词、不运行tier落盘、不排水。记录本轮起始id、索引/采集/筛选汇总、基线、服务和定向召回到12-feed-drain-log与09-status。新增记忆先同步索引再测召回；文件在MEMORY索引可见不等于已进入外挂DB。定向检索成功不等于实际hook已注入，后者只以模型收到附加块为证据。

## 2026-11-04 当前操作修正

本节优先于下方历史操作说明；旧结论保留备查。

- 已修复选择性停止：收尾使用 `python src/services.py stop --only qwen`，随后 `python src/services.py status` 确认 embed 在跑。只有 embed 确实不在时才 `start --only embed`。不加 --all；--all 与 --only 互斥。
- 基线现在要求健康的嵌入请求，并只读打开正式库。退出码 0 表示首位至少15、候选包含至少16、负例0；1 表示质量回归；2 表示环境或执行无效。JSON 输出带 valid、passed、backend，不能把无效环境结果当基线。
- 新卡按会话边界切批，筛选请求带四字段 JSON schema。自动判重仅接受非空主题与摘要逐字一致（首尾空白忽略），相似度仅诊断；所以独立卡数量可能增长更快。不得直接与旧筛选比例比较。
- 新卡正文和嵌入出口使用现有脱敏规则；旧库、原始轮次和备份未清洗。
- 频率晋升保持冻结，不补触发词，不自动排水。测试和回滚见 13-repair-change-log.md。

**这份是"照单执行"用的。** 隔了两周没动系统、或者忘了上次停在哪的时候，看这份，
不用回头读设计。

| 你要干什么 | 去哪 |
|---|---|
| **跑一次完整的投喂**（新记忆 + 新对话 → 索引/卡） | 本文件 §2 |
| **看池子里现在是什么**（不排水） | 本文件 §4 |
| **排一批水**（候选卡 → 笔记） | 本文件 §5 |
| 某个模块出问题了（服务/触发词/档位/去重） | [`10-operations.md`](10-operations.md) |
| 为什么这么设计 | [`08-interface-plan.md`](08-interface-plan.md) |
| 现在系统是什么状态 | [`09-status.md`](09-status.md) |

所有命令都在 `D:\ClaudecodeMem\main` 下跑。**`docs/09-status.md` 是状态，本文件是动作。**

---

## §0　一页速查

**投喂 = 五步，顺序不能乱**（数据流：`md/jsonl → turns → 卡 → 索引`）：

```powershell
# ① 先备份（改了 DB 就回不去了）
python src\backup.py --label 投喂前
python src\backup.py --root 'E:\Toolkit\claudecode' --label 投喂前 --keep 14   # 跨盘第二份

# ② 新记忆 md → 索引 + 向量
python src\index_docs.py --prune

# ③ 新对话 jsonl → turns
python src\capture.py --dry-run
python src\capture.py

# ④ 起 qwen（占 GPU，只在这一步要）→ turns → 候选卡
python src\services.py start --only qwen
python src\screen.py --limit-batches 5      # 先小批验质量
python src\screen.py                        # 全量

# ⑤ 收尾：停 qwen（**会把 embed 一起停掉**）→ 补回 embed → 验基线 → 看分布
python src\services.py stop                 # 别用 stop --only qwen，它不生效
python src\services.py start --only embed
python src\services.py status               # ⚠ 必须看到 "embed 在跑" 才能跑下一步
python tests\test_retrieval_baseline.py     # 期望：正例 15/18 ｜ 负例 0/24
python scripts\card-distribution.py --topics
```

**三条最容易忘的**：

1. **`stop --only qwen` 会把 embed 也停掉**（`--only` 只对 `start` 生效）。停完必须
   手动 `start --only embed`，否则全系统静默降级到 TF-IDF。
2. **基线测试必须在 embed 在跑时跑**。降级态下它会报出"正例 16/18、负例 **2/24**"——
   形状极像回归，其实是假数（§43-A）。
3. **新记忆文件默认零触发词**（§41 之后新文件一律 warm），投完要单独看一眼
   有没有该补词的（§3）。

---

## §1　前提

| 检查 | 命令 | 期望 |
|---|---|---|
| 在正确目录 | `cd D:\ClaudecodeMem\main` | — |
| 嵌入服务 | `python src\services.py status` | `embed 在跑` |
| qwen（只在投喂时要） | 同上 | 投喂时**没跑是正常的**，第 ④ 步会起 |
| 备份 | `ls ..\备份\` | 最近一份是今天 |

**服务是常驻进程，别用 harness 的后台任务机制起** —— 会留孤儿任务提示、
并掐断授权通道（`AbortError: Stream closed`）。一律 `src\services.py`。

**别在会话里连跑长任务** —— 按用户的规矩，所有命令走前台、长任务切短段。
`screen` 全量约 5–8 分钟（77 批 × 3–4 秒），能一口气跑完；超过 8 分钟就切段。

---

## §2　投喂（逐步）

### ① 备份

```powershell
python src\backup.py --label 投喂前
python src\backup.py --root 'E:\Toolkit\claudecode' --label 投喂前 --keep 14
```

D 盘那份是**回滚点**（覆盖 `mem.db` 即可退回去）；E 盘那份**防硬盘故障**
——**C 盘和 D 盘是同一块物理盘**，只存 D 等于没备。

期望输出（每条以 `| ` 开头的是摘要行）：

```
快照已存：D:\ClaudecodeMem\备份\<时间戳>-投喂前
  | `mem.db` | 状态真相（16.5 MB，候选卡 751 张） |
  | `memory/` | **内容真相**：86 个文件 / 396 KB |
  | `main/` | 代码快照 87 个文件（models/data/logs/.git 已跳过） |
```

**看一眼 `memory/` 的文件数**——它是"内容真相"，数字没涨说明这段时间没人写记忆。

### ② 新记忆入库

```powershell
python src\index_docs.py --prune
```

期望（2026-10-08 样例）：

```
扫描 87（入库 85，跳过 2）｜新增 7｜更新 3｜未变 75｜标记缺失 0｜已嵌入 10｜待嵌入 0｜告警 0
```

判读：

| 字段 | 意思 | 注意 |
|---|---|---|
| `新增 N` | 新写的记忆文件 | **N > 0 说明有记忆没进检索**，这次补上了 |
| `更新 N` | 正文变了（改了记忆文件） | 会重嵌向量 |
| `标记缺失 N` | 文件没了 → 标 `missing_since` | **永不删行**（规矩） |
| `已嵌入 N` | 这次算了几个向量 | 必须有 embed 服务，否则全是 0 |
| `告警 N` | frontmatter 有问题 | 非 0 要看输出里的 `[warn]` |

⚠️ **不要用 `--dry-run` 来判断"有没有变化"** —— 它永远报 `新增 0｜更新 0｜未变 0`
（计数语句在 `if dry_run: continue` 之后），是**主动误导**。见 §42-B。

### ③ 新对话入库

```powershell
python src\capture.py --dry-run     # 先看会抓多少
python src\capture.py               # 落盘
```

期望（2026-10-08 样例）：

```
扫描文件 18（无变化跳过 94）｜新轮次 962｜哈希去重 0｜读入 0.0 MB｜坏 JSON 行 0（dry-run 未落盘）
...
扫描文件 18（无变化跳过 94）｜新轮次 936｜哈希去重 27｜读入 34.7 MB｜坏 JSON 行 0
```

- **幂等**：按字节偏移续扫，重跑不会重复入库。dry-run 与真跑的差 = 去重量。
- **看"扫描文件 18 / 跳过 94"** —— 只看最近动过的 jsonl，不会全量重扫。
- 轮次会**堆着不丢**：这一秒不跑，下次跑照样抓得到。

### ④ 筛选成候选卡

```powershell
python src\services.py start --only qwen    # 要 GPU；start --only 是好使的
python src\screen.py --limit-batches 5      # 小批先验质量
python src\screen.py                        # 全量
```

小批期望（5 批）：`批次 5｜轮次 60｜成卡 4｜discard 1｜重复 3｜失败 0`
全量期望（77 批）：`批次 77｜轮次 876｜成卡 72｜discard 5｜重复 40｜失败 0`

**质量判读**（`--limit-batches 5` 就是为这个）：

| 症状 | 说明 |
|---|---|
| `discard` 占 1/5 左右 | **正常**。模型在正确判掉"一次性请求" |
| `失败 0` | 必须。非 0 看 `logs/screen.log` |
| `重复` 比例高（本次 40/117） | 正常，说明跨批去重在干活 |
| 全是 `project_state` 没有 `rule`/`fact` | 可疑，可能 prompt 退化了 |

**qwen 与 embed 抢不了显存也没关系** —— embed 跑 CPU（`-ngl 0`），qwen 独占 GPU。
**8 GB 显存一次只驻得下一个 GPU 模型**，所以别同时起第二个大模型。

### ⑤ 收尾 + 验

```powershell
python src\services.py stop               # ⚠ 会把 embed 一起停
python src\services.py start --only embed # 手动补回，别省
python src\services.py status             # 确认 embed 在跑
python tests\test_retrieval_baseline.py
```

基线判读（**这是全流程最重要的一条**）：

```
正例首位正确 15/18（候选含目标 16/18）
负例被注入 0/24
```

- **只看这两行**。脚本尾巴那行"基线：14/18 与 0/24"是**写死的常量**，不是本次结果
  —— 已经有人被它误导过一次。
- **负例被注入 ≠ 0 就是回归**，先查 embed 在不在（§43-A）。
- 正例掉到 14 以下：大概率是刚补的触发词抢走了别的正例（§42-A），
  `memctl trigger-rm <文件> <词>` 撤掉。

---

## §3　投喂后的三件收尾（都容易被忘）

```powershell
python src\tier.py --dry-run        # 看有没有"意外晋升"（不该出现"因为初值"导致的增加）
python src\memctl.py triggers       # 看"无触发词的文件"名单有没有变长
python src\memctl.py hidden         # 看检索之外的记忆（归档 / 沉档 / 缺失）
```

**新文件默认零触发词**（§41：新文件一律 warm，且 `gen_triggers` 要单独跑）。
零触发词的 **warm** 文件 = 只有向量兜底 = 静默隐形（§40）。要补词：

```powershell
python src\memctl.py query <词>                       # 先看这个词现在命中谁
python src\memctl.py trigger-add <文件名> <词> [词…]   # 专名起步，能盖闸门但盖不过归档
```

**补词前必须 `query` 一下** —— 人工补词没有闸门（§42-A 实测：手补
`openbmc`/`服务器` 一次抢走两个正例，基线 15→14）。判据：**已命中别的文件就默认不加**。

自动生成（要 qwen，别为两三个文件起它）：

```powershell
python src\gen_triggers.py --limit 10    # 小批试；全部在跑完 screen 后顺手跑更省事
```

---

## §4　读分布（不排水）

```powershell
python scripts\card-distribution.py --topics    # 本批：独立待排 / 分类 / 会话 / 日期 / 主题
python scripts\card-distribution.py --all       # 加上全库分布（不含主题，省 token）
```

**两个口径必须分清**（报数时说清是哪个，历史遗留）：

| 口径 | 含义 | 2026-10-08 实测 |
|---|---|---|
| `memctl status` 的"待排水候选卡" | `status='new'` 全部，**含重复** | 533 |
| `card-distribution.py` 的"独立待排" | `duplicate_of` 为空，**这才是要排的** | 286（全库） |

样例输出（本批 = 2026-10-08 那次投喂）：

```
本批 —— 82 张
  status         {'new': 82}
  重复指向       43 张｜独立 39 张
  池中独立待排   39 张
  classification {'discard': 6, 'fact': 9, 'rule': 3, 'project_state': 21}
  有向量         33/39   ← 缺向量的卡去重判据会退化
```

**"有向量 33/39"不是故障**：那 6 张全是 `discard` 卡，筛选时就不给 discard 算向量。
**只有非 discard 的卡缺向量才要处理。**

怎么看：

- **`project_state` 占大头是正常的**（项目进展类对话最多）；`rule`/`fact` 少但更值钱。
- **看"来源会话"**：某一两个会话贡献了绝大多数卡，说明那几天在猛干一个项目
  —— 排水时**按主题成簇排**比按 id 顺排有效率。
- **看"日期"**：某天的卡特别多 → 那天有大事故或大变更，往往是新记忆的高产区。

---

## §5　排水（人开口才起）

**排水 = 把候选卡变成记忆笔记。写 `memory/` 目录必须有人值守，不要自动化。**

### 规矩（先读，再动手）

1. **一会话一批**，别在一个会话里连排（上下文会烧光，见 `long-session-degradation`）。
2. **按簇看，不逐条看** —— `duplicate_of` 已经把"同一件事被多个批次各提炼一次"连好了，
   一簇 = 一条记忆。
3. **只读候选卡，别去翻 jsonl 原文** —— 卡片的 `snippet` 已经是用户发言的拼接（§30），
   管道里没有的细节就是没有，不要自己补。
4. **别指望大量产出** —— §37 实测：12 簇里 11 簇已有记忆覆盖，产出 **0 篇新笔记**。
   原因是结构性的（候选卡和记忆文件是从同期的会话里生出来的）。

### 怎么做

```powershell
python src\memctl.py cards --limit 30 --full    # 口粮：前 30 簇 + 支撑原文（约 20K 字符）
```

找一个**新会话**，把 [`drain-template.md`](drain-template.md) **整段贴进去**，
再附上上面那条命令的输出。模板里是四选一：

| 判定 | 命令 | 什么时候用 |
|---|---|---|
| **已有记忆覆盖** | `card-status --status reviewed <id…>` | **默认档，实测占九成以上** |
| 这次写出了新笔记 | `card-status --status written <id…>` | 真的补了缺口（个位数） |
| 不值得记 | `card-status --status discarded <id…>` | 一次性请求、闲聊 |
| 留到以后再说 | 不动 | 拿不准就别动 |

**`discard` 不硬删**，保留 30 天可抽查（04 §4）。

### 排水完的三件事（顺序不能反）

```powershell
python src\index_docs.py    # ① 新写的 md 收进索引（按 frontmatter 的 metadata.type 映射 kind）
python src\gen_triggers.py  # ② 新文件生成触发词（只处理没触发词的；要 qwen）
python src\tier.py          # ③ 新文件定初值档位
```

**新写的笔记要单独查触发词**：§37 实测 `niri` 被查询侧具体度误判成泛化词拒掉，
而它是那份笔记唯一的精准入口 —— **笔记写对了但召不回来**。补：

```powershell
python src\memctl.py trigger-add <文件名> <词…>
```

**别往 `memory/` 里写资料型内容** —— `D:\ClaudecodeMem\notes` 才是资料层，
`memory/` 是人格层（用户 2026-09-18 的定义："是你对我的了解和你自己的"）。

---

## §6　每次投喂记这几个数

**两张都要写**：**历史**填 [`12-feed-drain-log.md`](12-feed-drain-log.md)（一次一条，
回答"上次什么时候跑的、基线动没动"），**当前**状态刷新 [`09-status.md`](09-status.md)。
（`12` 是 2026-10-10 起的运行日志；`09` 只放"现在是什么样"。）

| 项 | 从哪来 | 2026-10-08 实测 |
|---|---|---|
| 新增 / 更新记忆 | `index_docs` 输出 | 7 / 3 |
| 新轮次 | `capture` 输出 | 936（去重 27） |
| 成卡 / discard / 重复 | `screen` 输出 | 72 / 5 / 40 |
| 独立待排（本批） | `card-distribution.py` | 39 |
| 待排水候选卡（全库） | `memctl status` | 533 |
| 文件 / 档位 | `memctl status` | 87｜always 21 / warm 62 |
| 无触发词文件数 | `memctl triggers` | 13 |
| **基线** | `test_retrieval_baseline.py` | **15/18 与 0/24** |

**基线掉一格就要停下来查** —— 它是唯一一个"整个系统有没有变差"的单一指标。

---

## §7　坑速查（都踩过）

| 坑 | 症状 | 处置 |
|---|---|---|
| `stop --only qwen` 停掉 embed | 全系统静默降级 TF-IDF | 手动 `start --only embed`（§42-C） |
| 降级态下跑基线 | 报 16/18 与 **2/24**，像回归 | 跑基线前先 `status` 确认 embed（§43-A） |
| `index_docs --dry-run` | 永远报"新增 0/更新 0" | 别信，直接跑真的（§42-B） |
| 人工补触发词抢正例 | 基线 15→14 | 补词前 `memctl query <词>`（§42-A） |
| 手改 MEMORY.md 机器段 | 下次 `tier.py` 静默抹掉 | 一律 `memctl tier-set`（§43-C） |
| `mcctl cards` 报数含重复 | 以为有 533 张要排 | 独立待排只有 286（§4） |
| 新文件零触发词 | 记忆写了但召不回 | §3 的收尾三件 |
| 大列表整页贴出来 | 烧 token | 脚本内截断，只报结论 |
