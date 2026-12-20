# 10 运维手册

## 2026-12-09 Hook 审计日志与实用性统计

`src/hook_inject.py` 在每次非 `--no-log` 的对话触发时，除写入 `mem.db` 的 `injection_log` 外，会自动往 `logs/hook_events.jsonl` 追加一行只含摘要指标的事件（不记录原始提问正文），包括终态（emitted、dedup_empty、rate_limited、render_empty、short_prompt、error）、会话 ID、工作目录 `cwd`、耗时（ms）、前 5 名候选的通路与原始分数，以及选中名单。`tests/test_hook_logging.py` 已打桩隔离，不会污染线上日志。

统计脚本 `scripts/hook-stats.py` 为手动按需执行的只读 CLI 工具（不自启、不常驻、不依赖 embed 或 qwen 服务），运行方式：

```powershell
cd D:\ClaudecodeMem\main
python scripts/hook-stats.py --days 30
```

它会合并输出三部分数据：`mem.db` 近 N 天注入总量与通路分布、对照会话 `.jsonl` 中模型实际调用 `Read` 的采纳率与高频未读列表，以及 `logs/hook_events.jsonl` 的全量终态漏斗与延迟统计。

## 2026-11-04 当前操作修正

停止筛选模型使用 `python src/services.py stop --only qwen`，会保留 embed；--all 和 --only 不能同用。停止失败会保留PID并非零退出。随后 status 确认服务，勿把退出0当成健康探测。

检索基线现为正式索引只读运行，检查embed健康及请求失败，0=通过、1=质量回归、2=环境或执行无效。旧14/18常量及永远退出0的描述已废弃。新主题另跑 tests/probe_new_topics.py，不能用旧42例代替新记忆覆盖评估。

hook --verbose 增加候选去重前后数、渲染选择数、限频/空渲染/输出终态；仅stderr，不持久化正文。没有自动汇总自然使用分母，也不能据此断言模型读过文件或答对。

详细验证与回滚见 13-repair-change-log.md，下方旧故障说明保留备查。

**要动手的时候看这份。** 概念与设计看 [`08-interface-plan.md`](08-interface-plan.md)，
当前进度看 [`09-status.md`](09-status.md)。

所有命令都在 `D:\ClaudecodeMem\main` 下执行。

---

## 0　服务

```powershell
python src\services.py start      # 起 embed(8765) + qwen(8080)，已在跑的不重起
python src\services.py start --only embed   # 只起嵌入（launcher 用这条）
python src\services.py status     # 探活 + 提示"端口有服务但不是本脚本起的"
python src\services.py stop       # 只停本脚本起过的
python src\services.py stop --all # 按进程名停掉所有 llama-server
```

**`claudecli.bat`（桌面那个 CloudCLI 启动器）已经自动拉 embed**（2026-09-18 加）。
它在脚本开头无条件跑一次：

```bat
"%PY%" "%MEMDIR%\src\services.py" start --only embed --wait 20
```

三条设计取舍：

- **只拉 embed，不拉 qwen。** embed 跑 CPU（`-ngl 0`）、~300 MB，常驻没代价；
  qwen 占 GPU、~12 GB 工作集，只在跑 `screen` / `gen_triggers` 时才要。
  **别把 `--only embed` 去掉** —— 那等于每次开机就顶一个 GPU 模型上去。
- **幂等**，`services.py` 自带探活，已在跑就打印"已在跑，跳过"（实测两次连跑验证过）。
- **放在最前面、无条件执行** —— 包括"检测到已有实例就 SKIP"那条分支之前，
  这样重复双击也不会漏掉 embed。失败不阻塞启动（记忆系统降级到 TF-IDF 而已）。

**为什么不能直接跑 llama-server.exe**：服务器不是"任务"，是常驻进程。
用 harness 的后台任务机制起会留孤儿任务提示，并**掐断授权通道**（`AbortError: Stream closed`）。
`services.py` 里 `creationflags` 那三个标志是关键，尤其 `CREATE_BREAKAWAY_FROM_JOB`。

| 服务 | 端口 | 内存 | 不在时会怎样 |
|---|---|---|---|
| embed | 8765 | ~300 MB（CPU） | 向量路降级到 TF-IDF；去重降级到 2-gram。**系统照常工作** |
| qwen | 8080 | ~4.5 GB（GPU）⚠️ 未核实 | `screen.py` 拒绝启动，轮次堆着不丢 |

**8 GB 显存一次只驻得下一个 GPU 模型** —— 所以嵌入必须留在 CPU（`-ngl 0`）。

**`llama-server` 不会自动退出。** 它没有空闲超时（`--help` 里有
`--sleep-idle-seconds`，默认 -1 = 禁用，**我们没配**；配了到底卸不卸显存**没验过**）。
所以停服务只有三条路：`services.py stop` / 重启 / 手动结束进程。
**改用完就停的批次任务（`screen` / `gen_triggers`）之后记得 `stop`，不然 GPU 一直被占。**

> ⚠️ **表里那个 "~4.5 GB" 是估的，别引用。** 2026-09-17 实测本机 `nvidia-smi` 对
> **所有进程**的显存都报 `N/A`（WDDM 限制），**无法按进程归因**；当时总量
> 1904/8151 MiB，和 4.5 GB 对不上。`tasklist` 能读到工作集（qwen ≈ 12.9 GB），
> 但那是**内存**不是显存。

---

## 1　日常循环

```
jsonl ──capture──▶ turns ──screen──▶ 候选卡 ──排水会话──▶ md ──index_docs──▶ 索引
```

> **要照单跑一次完整的投喂/排水，看
> [`11-feed-and-drain-runbook.md`](11-feed-and-drain-runbook.md)** ——
> 那里有逐步命令、每步的期望输出、以及坑速查。本节是**按模块**查的参考。

### ① 抓取（随时可跑，纯本地）

```powershell
python src\capture.py --dry-run        # 先看会抓多少
python src\capture.py                  # 落盘
```

按字节偏移续扫，**幂等**（重跑不重复入库）。两条纪律写在脚本注释里：
写轮次与推进偏移**同一个事务**；文件缩水时偏移作废重扫。

### ② 筛选（要 Qwen）

```powershell
python src\screen.py --limit-batches 5   # 小批试
python src\screen.py                     # 全量
```

日志在 `logs/screen.log`，每张卡一行。**速度约 3–4 秒/批**，12 轮一批。

### ③ 排水（人开口才起）

把 [`drain-template.md`](drain-template.md) 整段贴进一个新会话。
**不要自动化** —— 写 `memory/` 目录必须有人值守。

**实测（2026-09-17 第一批）**：12 簇里 **11 簇已有记忆覆盖**，
产出是 **0 篇新笔记**。原因是结构性的 —— 候选卡是从**同期**的会话里提炼的，
而那些会话自己就写了记忆文件。**别指望排水产出大量新笔记**（§37）。

标记一律走命令，别裸写 SQL（I1 规矩 + 手打 id 容易错）：

```powershell
python src\memctl.py cards --limit 30 --full     # 口粮（含支撑原文）
python src\memctl.py card-status --status reviewed <id…>   # 已有记忆覆盖（最常用）
python src\memctl.py card-status --status written  <id…>   # 这次写出了新笔记
python src\memctl.py card-status --status discarded <id…>  # 不值得记
```

**四选一，不是三选一** —— "已有记忆覆盖"实测占九成以上，是**默认档**。

排水完：

```powershell
python src\index_docs.py    # 新写的 md 收进索引
python src\gen_triggers.py  # 新文件生成触发词（**只处理没触发词的**）
python src\tier.py          # 新文件定初值档位
```

**顺序不能反**：`index_docs` 按 frontmatter 的 `metadata.type` 映射 kind，
`tier.py` 再按 kind 给档位初值。

**新写的笔记要检查触发词**（§37 实测踩到）：`niri` 被查询侧具体度误判成泛化词拒掉，
而它是那份笔记唯一的精准入口 —— 笔记写对了但召不回来。补：
`python src\memctl.py trigger-add <文件名> <词…>`。

---

## 2　索引维护

```powershell
python src\index_docs.py                # 增量（按 content_hash）
python src\index_docs.py --prune        # 标记消失的文件（**不删行**）
python src\index_docs.py --reembed      # 换嵌入模型后全量重算向量
python src\index_docs.py --dry-run
```

**`--prune` 只标 `missing_since`，永不删行** —— 删除类操作先告知（规矩）。

**换了嵌入后端必须 `--reembed`**：实测两条路线（llama.cpp / onnxruntime）的向量
余弦只有 0.883–1.000，**不等价**。混着用排序会静默漂移。`index_docs` 有守卫会告警。

---

## 3　检索与调参

```powershell
python src\memctl.py query 课表插件     # 手动检索，看命中了什么、走的哪条路
python src\memctl.py query 水印 --order trigger,vector   # 指定策略顺序
python src\memctl.py query xxx --json
```

**调阈值不改代码**（`config.toml` 管机器相关的，`meta` 表管阈值）：

```powershell
python src\memctl.py meta                          # 列全部
python src\memctl.py meta vector_threshold         # 查一个
python src\memctl.py meta vector_threshold 0.55    # 改
```

| 键 | 现值 | 管什么 |
|---|---|---|
| `vector_threshold` | 0.50 | 向量召回的余弦门槛 |
| `injection_max_lines` / `_chars` | 5 / 345 | 注入块预算 |
| `always_cap` | 20 | always 档硬顶 |
| `dedup_window_hours` | 6 | 跨会话去重窗口 |
| `warm_demotion_days` / `resting_demotion_days` | 90 / 180 | 降级 |
| `promotion_window_days` / `promotion_min_injections` | 30 / 5 | 晋升 |

`config.toml` 管的是**策略选择**：`[retrieval].order`（跑哪几路）、
`[screen].dedup_method`（去重判据）、`[embed].endpoint`（嵌入后端）。

---

## 4　档位维护

```powershell
python src\tier.py                    # SessionStart 的默认流程（三件事都跑）
python src\tier.py --dry-run          # 只算不写
python src\tier.py --recompute        # 只跑升降级
python src\tier.py --sync-always      # 只同步 MEMORY.md 的 always 区块
python src\tier.py --show-section     # 打印将要写进 MEMORY.md 的那一段
```

**升降级是空转的，这是正常的** —— 判据来自 `injection_log`，只有真实使用才攒得出数据。

```powershell
python src\memctl.py pin <文件名>      # 锁档：升降级跳过它（人工覆盖自动逻辑）
python src\memctl.py unpin <文件名>
python src\memctl.py tier-set <文件名> <档> --reason manual --actor user
python src\memctl.py files --tier always   # 看某档有哪些
```

**三类永不自动动的行**：`always` 档 / `pinned` / **从未被注入过的**。
最后一条是安全默认 —— 没证据就降级，等于把"hook 没上电"误判成"这些东西没人要"。

### 新文件不会自动进 always（§41，2026-09-18 起）

**`always` = 人格层** —— 用户 2026-09-18 的定义：**"是你对我的了解和你自己的"**，
即"我对用户的了解"+"我自己的行为方式"。**它不是"新规矩的默认落点"。**

原来的 `KIND_TO_TIER = {rule: always, profile: always, ...}` 已**整个作废**，
`tier_for_kind()` 现在一律返回 `warm`。原因是 kind 是**内容分类**、
always 是**人格层**，两者不同轴：一条 `rule` 完全可以是纯技术事实
（`github-direct-vs-proxy` 讲代理链路），一条 `profile` 也可以只是工具偏好。
按 kind 映射的后果是**每写一条新规矩就自动顶掉一个常驻名额**（实测顶到 23/21）。

所以新文件入库后：

```powershell
python src\tier.py --dry-run      # 看有没有意外晋升
python src\memctl.py files --tier always   # 复核常驻档名单
```

要进常驻，两条路：**人显式** `memctl tier-set <名> always --reason manual --actor user`，
或 `regrade` 按使用频率晋升（30 天 ≥5 次）再由 `always_cap` 约束。

### ⚠️ 降 always 之前先看它有没有触发词

**always 档走 `MEMORY.md`（每会话必在），hook 注入预算 = 0；warm 靠触发词/向量召回。**
所以一份**零触发词的 always 文件降到 warm = 静默删掉它** —— 没有任何入口碰得到。
（§41 实测：`github-direct-vs-proxy` 零触发词。）

```powershell
python src\memctl.py triggers              # "无触发词的文件"那一列
python src\memctl.py trigger-add <名> <词>  # 先补入口
python src\memctl.py tier-set <名> warm --reason manual --actor user
```

### ⚠️ 改档位前想清楚

`render.pick()` 里 **always 档的 hook 预算 = 0**（它走 `MEMORY.md`，不走 hook）。
所以**把一个文件翻成 always，如果 `MEMORY.md` 那条通路没跟上，它会从两条路同时消失**，
比 warm 还差。映射和写入器必须同批落地。

### `MEMORY.md` 现在由三部分组成（§41-补，2026-09-18 拆过）

```
# 行为规矩（强制生效）        ← 手写，人格层
<!-- always:begin ... end -->  ← tier.py 机器段，勿手改；改档位用 memctl tier-set
> 📋 完整记忆清单已移出本文件 → docs/memory-index.md
## 其他项目记忆位置             ← 手写，跨项目指路
```

**104 行 → 42 行。** 原来下半部分那份 58 条的 `# 记忆索引` 手工清单已搬到
[`memory-index.md`](memory-index.md)（**不自动加载、不进检索**）。

- **别把清单搬回来** —— 那 58 条里 30 多条是 warm/资料，每会话白烧 ~2.6K token，
  而且和机器段重复 18 条。
- **别删 `MEMORY.md` 里那两行指路** —— 清单搬走后它是唯一的兜底：
  检索召不回某份记忆时，去 `memory-index.md` 按文件名找。
- **机器段以外是用户的**。`tier.py` 只碰 `always:begin/end` 之间，区外逐字节不动
  （`test_always.py` 的 T2/T4 就是在守这条）。

---

## 5　触发词维护

**触发词是检索的主力通路**，精度远高于向量。它少了，召回立刻塌。

```powershell
python src\memctl.py triggers                        # 总览（含无触发词的文件）
python src\memctl.py triggers <文件名>                # 单文件明细
python src\memctl.py triggers --rejected             # 被质量闸拒掉的候选（复查用）
python src\memctl.py trigger-add <文件名> <词> [词…]   # 能覆盖闸门的拒绝（但盖不过归档）
python src\memctl.py trigger-rm  <文件名> <词> [词…]

python src\memctl.py retired                         # 归档区（不再检索、不再生成）
python src\memctl.py retire  <词> <原因…>             # 归档：**等同于删除**
python src\memctl.py unretire <词>                    # 撤归档（§39-补 补的口子）
```

**手工加的词不会被索引清空**（`source='manual'`）——
`index_docs` 只删 `source='frontmatter'` 的行。修这个之前踩过：
加完触发词跑一次索引就全没了，而且静默。

**归档 vs 闸门拒绝**：闸门拒掉的每轮会重新判，归档的是**永久封禁**。
所以归档只用在一个词**确定是泛化词**时（依据：`trigger_audit.py` 或人工判断）。
**归档等同于删除**（§29），但**留行**：`memctl retired` 查得到曾属于哪个文件、为什么。

自动生成（要 Qwen）：

```powershell
python src\gen_triggers.py --limit 10     # 小批试
python src\gen_triggers.py                # 全量（已有 qwen 触发词的会跳过）
python src\gen_triggers.py --force        # 重新生成（**慎用**，见下）
```

生成器有多道闸（归档名单 / 撞车 / 归属 / 包含关系 / 词序 / 长度 / **查询侧具体度**），
**被拒的也入库**（`status='rejected'`）可复查。

**`--force` 要慎用**：实测它**会引入新的泛化词**（`审查`/`关键`/`字段`/`仓库`/`日志`…），
而它拒掉的那批本来就已经是 inactive。**净账是变差**。要跑先 `--dry-run` 看。

### 诊断：三个口径，按代价从低到高

```powershell
python src\coverage.py            # ① 覆盖度：哪些文件召不回来（秒级，零依赖）
python src\coverage.py --full     #    加上模糊兜底（要嵌入服务）
python src\trigger_cohesion.py    # ② 具体度：哪些词命中面太宽（要嵌入服务）
python src\trigger_audit.py       # ③ 语义审计：词**实际指向谁**（要嵌入服务）
```

| 口径 | 回答什么 | 局限 |
|---|---|---|
| `coverage.py` | 某文件在真实发言里召得回来吗 | 只量覆盖，不量误召回 |
| `trigger_cohesion.py` | 命中该词的发言彼此像不像 | **簇内紧密度，不量簇间可分性** —— `仓库` 0.99 也漏 |
| `trigger_audit.py` | 词的发言**语义上**指向哪个文件 | 两极分得开中间糊，**只能当筛子**（§39） |

**`trigger_audit.py` 最有用的是那一列"实际指向"** —— 它分开两种处置**相反**的病：

```
数学   挂在 scripts-go-to-repo，发言实际指向 math-modeling  ⇒ 归属错，改归属
空格   挂在 iverilog-setup，发言散乱                        ⇒ 词泛化，归档
```

### ⚠️ 处理完一批触发词，**立刻跑基线**

```powershell
python src\services.py status              # ⚠️ 先确认 embed 在跑，否则基线是假数（§43-A）
python tests\test_retrieval_baseline.py
# 期望：正例首位 15/18 ｜ 负例被注入 0/24
```

2026-09-17 实测：按审计名单一次处理 16 个词，**基线 15/18 → 13/18** ——
`led` / `会话` 确实区分度低，**但它们同时在少数几条上提供着唯一入口**
（"姿态检测的 led 灯" / "长会话是不是会变笨"）。

**"有噪声"不等于"该删"。** 判错了 `memctl unretire <词>` 撤回。

---

## 6　去重维护

```powershell
python src\rededup.py --compare          # 两种判据各跑一遍看分歧 ← 换判据前先看这个
python src\rededup.py --dry-run
python src\rededup.py                    # 按 config 的判据重算（幂等）
python src\rededup.py --method ngram     # 不改配置，跑一次旧判据
```

判据在 `config.toml [screen].dedup_method`（`vector` | `ngram`）。
**翻回 `ngram` 再跑 `rededup.py` 就是撤回** —— 它从零重建，不留旧痕迹。

**只动 `duplicate_of` 一个字段**，卡的正文/分类/关联全不变。反悔成本 = 再跑一次。

---

## 7　排水队列

```powershell
python src\memctl.py cards --limit 20 --full   # 前 20 簇（**按簇看，不逐条看**）
python src\memctl.py cards --all               # 展开每簇成员
python src\memctl.py cards --discard           # 含模型判为 discard 的（抽查误判）
```

`duplicate_of` 已经把"同一件事被多个批次各提炼一次"连起来了 —— **一簇 = 一条记忆**。

积压数在 `memctl status` 第一屏（`待排水候选卡 N`）。
04 §7 定的排水判据是 **`pending > 30` 或每周一次**。不排也不阻塞任何东西。

---

## 8　备份与回滚

```powershell
python src\backup.py --label 上电前
```

产出一个自包含目录 + `MANIFEST.md`。**记忆有三样东西不在 git 里**
（`data/` 在 `.gitignore`）：

| 什么 | 丢了会怎样 |
|---|---|
| `data/mem.db` | 候选卡、档位、触发词、向量全没 |
| **`memory/` 目录** | **内容真相 —— 最要命的** |
| `~/.claude/settings*.json` | 客户端配置，改坏过工具链 |

DB 用 SQLite **backup API** 而非文件拷贝 —— WAL 模式下直接拷 `.db` 会丢还没落盘的事务。

**何时该备份**：改 `settings.json` / 换判据 / 批量改档位 / 动 `memory/` 目录之前。

回滚点都在 `D:\ClaudecodeMem\备份\`，命名带时间戳和事由。

---

## 9　排障

| 症状 | 先查什么 |
|---|---|
| **注入没生效** | ① `python src\hook_inject.py --prompt "课表" --raw --no-log` 有没有输出<br>② `settings.local.json` 的 `hooks` 还在不在（**cc-switch 会重写 `settings.json`，所以 hook 装在 `local` 里**）<br>③ 记忆目录在不在 `additionalDirectories`（注入了读不到 = 没注入） |
| **工具调用全挂**（`AbortError: Stream closed`） | 权限通道断了。看 `settings.local.json` 的 `permissions` 还在不在。**重启 UI 只能临时缓解** |
| **注入块变空** | 检索没命中是正常的（沉默优于噪声）。要确认的话看 `--verbose` 的 stderr |
| **忘了挂 hook** | `python tests\probe_injection_live.py --global` —— 端到端验一遍 |
| **服务莫名消失** | `services.py status`；再查有没有**重复实例**（8 GB 显存住不下两个 4.5 GB 的模型） |
| **`stop --only qwen` 之后 embed 也没了** | 已知行为：`--only` **只对 `start` 生效**。手动 `start --only embed` 拉回（§42-C / §43-B） |
| **基线报「负例被注入 2/24」** | 先查 embed 在不在跑。降级到 TF-IDF 时它会给这种**假数**（§43-A）。**跑基线前永远先 `status`** |
| **Qwen 的 `/health` 通但跑不动** | 看 `logs/qwen.log` 尾部。上下文 `-c` 要配得上 `batch_max_chars`（中文约 1 token/字） |
| **改了配置没生效** | 服务端点这类要重启客户端进程；`meta` 表的阈值当场生效 |

**排查顺序**：先看**有没有数据**（日志、DB 行数），再看**数据对不对**。
别一上来就怀疑模型。

---

## 10　测试

```powershell
python tests\test_step3.py       # 78 项
python tests\test_always.py      # 34 项
python tests\test_hardening.py   # 21 项
python tests\test_transcript.py  # 27 项
python tests\test_screen.py      # 47 项
python tests\test_tier.py        # 35 项
python tests\test_coverage.py    # 13 项
```

**全部用临时库/临时语料，不碰 `data/mem.db`，不需要任何服务。**

`tests/` 里还有一批**实验与探针**（`probe_*` / `test_embed_*`），
它们**只打印结论、不 assert**，有些要起真实会话或模型服务 ——
**动手前先读 [`../tests/README.md`](../tests/README.md)**，那里的 `test_` 前缀不全是回归测试。
