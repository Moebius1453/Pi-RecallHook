# 04 技术设计定稿（v1 实现基线）

> ⛔ **2026-09-16 状态变更**：本文描述的「`Claudecode的仓库` = 排水落点」**已作废** ——
> 那个仓库被用户**封存**（全是脏 token）。当前状态见 `08-interface-plan.md` §26 与 `09-status.md`。
> **原文保留不改**（规矩：被推翻的结论保留原文 + 标注）。


状态：**可实施**。本文取代 `01-architecture.md` 中与注入策略冲突的部分。
日期：2026-09-14　工作区根：`D:\ClaudecodeMem`　代码：`D:\ClaudecodeMem\main`

> 阅读顺序：本文 → `02-schema.md`（表结构）→ `01-architecture.md`（背景与讨论记录）。
> `03-classification-draft.md` 是待圈改的人工草表，不是规范。

---

## §0 范围

**做**：把 `memory/` 和 `Claudecode的仓库/` 的 md 建成可检索索引；在**用户每轮输入**上挂 ≤5 行指针；
用本地小模型离线筛选会话内容生成候选卡；档位（tier）自动升降级。

**不做**（明确排除，防止范围蔓延）：

| 不做 | 原因 |
|---|---|
| 改系统提示 / 前缀做注入 | 会毁灭 DeepSeek 前缀缓存，20万–78万 token 全价重算 |
| 正文进 SQLite | 正文真相在 md；DB 必须可全量重建 |
| 实时模型协作 | 一个同步 hook + 离线批处理，是这系统能做出来的根本原因 |
| 每轮调嵌入模型 | 冷启动 1–3 s，达不到 <200 ms；改为触发词优先、嵌入兜底 |
| 自动写 `memory/` 目录 | 人格层，只在有人值守的排水会话里改 |
| 引 faiss / 向量数据库 | 数百个 512 维 float32 ≈ 1 MB，numpy 暴力余弦足够 |

---

## §1 目录与进程

```
D:\ClaudecodeMem\
├─ main\                    代码（git 仓库）
│  ├─ docs\                 本文档
│  ├─ src\                  见 §2 模块表
│  ├─ data\mem.db           SQLite（WAL）
│  └─ logs\
├─ Claudecode的仓库\         语料：排水静默写入区，膨胀无妨，注入优先级最低
├─ 参考项目\                 外部参考实现，只读
└─ 备份\                    配置与 DB 快照
```

**两个常驻进程**（缺一不可，否则延迟不可接受）：

| 进程 | 端口 | 作用 |
|---|---|---|
| `llama-server` | 8080 | Qwen3-8B-IQ4_XS 筛选；权重在 `D:\Tookit\llama\models\Qwen3-8B-IQ4_XS.gguf` |
| `embed-serve` | 8765 | bge-small-zh-v1.5，ONNX Runtime CPU，常驻加载，提供 `POST /embed {"texts":[...]}` |

hook 只做一次 HTTP 调用，**绝不在 hook 里 import onnxruntime**。

---

## §2 模块

| 文件 | 触发方式 | 输入 | 输出 | 依赖 |
|---|---|---|---|---|
| `capture.py` | 手动 / cron | `~/.claude/projects/**/*.jsonl` | 文本轮 → 候选卡原料 | 无（纯 py） |
| `screen.py` | 手动 / cron | 候选卡原料 | `candidate_cards` | llama-server |
| `index_docs.py` | 手动 / cron | md 文件 | `files` + 向量 | embed-serve |
| `hook_inject.py` | UserPromptSubmit | 用户原话 | 注入块（stdout） | SQLite (+ embed-serve 兜底) |
| `tier.py` | 会话启动 | `injection_log` | `tier_events`、tier 变更 | SQLite |
| `drain` | **人开口才起** | 候选卡 | 写 md（repo / memory） | 云端会话 |
| `memctl.py` | agent 手动 | — | pin/unpin/查日志/查变更 | SQLite |

进程间只通过 SQLite 和 HTTP 通信。**没有共享内存、没有队列服务。**

---

## §3 语料采集（`capture.py`）——噪声过滤是硬要求

jsonl 里有大量有毒内容，实测最坏情况：

| 噪声 | 实测值 | 处理 |
|---|---|---|
| base64 图片 tool_result | **单条 1,368,895 字符**（1.37 MB） | 按 `type` 丢弃，只记 `[image]` 占位 |
| 巨型工具输出 | 多条 > 500 KB | 单条文本 > 8 KB 即截断，只留头尾各 2 KB |
| 被中断的轮次 | `Request interrupted by user for tool use` | 跳过 |
| `isSidechain` / 子 agent 轮 | — | 默认跳过，可配置纳入 |

规则：

1. **只取 `type=user` 与 `type=assistant` 的纯文本块**，`tool_use` / `tool_result` / `thinking` 全部剥离。
2. 按 `capture_state.bytes_consumed` 字节增量续扫，可中断。
3. `sha256(文本) -> 跳过`去重（同一句话在多个会话重复出现很常见）。

---

## §4 筛选（`screen.py`）

一张候选卡 = `topic` / `summary` / `snippet` / `why` / `classification`。

- **模型**：Qwen3-8B，温度 0，单轮 JSON 输出，schema 固定。
- **分类**：`fact` / `rule` / `project_state` / `discard`。
- **质量闸门**：`discard` 不硬删，`discarded_until = now + 30 天` 可抽查。
- **批处理**：一次请求塞 5–10 轮，省时间；单卡失败不影响整批。
- **预算**：`summary` ≤ 200 字，`snippet` ≤ 500 字，`why` ≤ 50 字。超长直接本地截断，不问模型。

---

## §5 注入（`hook_inject.py`）——本系统的核心约束

### §5.1 挂载位置

注入内容写进 **UserPromptSubmit hook 的 stdout**（作为附加内容挂在当轮 user 消息上）。

**绝对不可以**放进系统提示、CLAUDE.md、或任何每轮重复发送且位置靠前的地方。
理由：DeepSeek 按前缀匹配缓存。实测该用户会话每轮 `cache_read` 稳定在 **20 万–78 万 token**；
前缀一变，这些全部按全价重算（约贵 10–20 倍）。挂在**当轮新消息**上则搭便车——新消息本来就不命中缓存。

### §5.2 检索顺序（必须先关键词，后向量）

```
用户原话
  ├─ ① 归一化（全角→半角、去空白）→ 中文 2-gram 切分
  ├─ ② triggers 表精确命中（JOIN files，按 tier 排序）
  │     └─ 命中数 ≥1 → 直接用，不进 ③        ← 绝大多数轮次走这里
  ├─ ③ 无命中 → embed-serve 编码 → 暴力余弦 top-k
  ├─ ④ see_also 带出（每命中文件最多 1 个）
  ├─ ⑤ 去重：6h 窗口内已注入过的 file 跳过（查 injection_log）
  └─ ⑥ 按 tier 排序截断至 ≤5 行 → 输出
```

②走 SQLite + trigram 索引，微秒级；③才需要 HTTP。

### §5.3 输出格式（冻结，字节级确定性）

```
[记忆索引] 相关记忆在 D:\ClaudecodeMem\Claudecode的仓库 与 memory 目录，按需读取：
memory/eda-mcp-pitfalls.md — EDA 坐标/单位/ID 陷阱与正确工作流
memory/ai-eda-jlceda-notes.md — EasyEDA MCP 版本与 E2E 结论
```

硬约束：

| 约束 | 值 | 理由 |
|---|---|---|
| 行数 | ≤ 5 | 每行都要在后续每轮重放 |
| 单行字数 | ≤ 40（path + 描述） | 同上 |
| 整块字数 | ≤ 120 | ≈150 token |
| 时间戳 | **禁止** | 会被历史重放成噪声，且破坏确定性 |
| 排序键 | `(tier, score, path)` 稳定排序 | 同输入必须同输出，便于调试与复现 |
| 失败行为 | **任何异常 → 输出空**，退出码 0 | hook 报错绝不能阻塞用户输入 |

### §5.4 注入频率

不设"每 N 轮一次"这类计时器（不确定性来源）。触发条件只有三种：

1. 会话开头（always 档，由 `tier.py` 一次性写进 `MEMORY.md`，**不走 hook**）
2. 触发词 / 向量命中（天然稀疏）
3. `memctl` 手动指定

若一轮既没关键词命中、向量最高分又低于阈值（建议 0.55），**就不注入**。沉默比注入噪声好。

---

## §6 档位（`tier.py`）

沿用 `01-architecture.md` §2 的四档定义与 90/180 天降级、30 天 ≥5 次升级规则。补充三条：

1. `always` 档**写入 `MEMORY.md` 文件本体**，不由 hook 动态拼——写死了才稳定，稳了才永远命中缓存。
2. `always` 硬顶 15 个文件；超编按 30 天注入次数挤掉最低者，并写 `tier_events(reason='cap_eviction')`。
3. `tier.py` 只在**会话启动**跑一次，不在 hook 里跑（会话启动的改动同样是免费的，因为此时还没缓存）。

---

## §7 排水（`drain`）

- **只读候选卡，永不读 jsonl 原文。**
- 写 `Claudecode的仓库/`：静默、无值守。
- 改 `memory/`：**只在有人值守的会话里**，遵守既有规矩（删除先告知、被推翻结论保留+标注）。
- 触发：`pending > 30` 或每周一次；`pending` 计数在会话开头报数（写进注入块或 `MEMORY.md`）。
- 兜底：`pending` 只涨不排时不阻塞任何东西，只是新记忆进不了索引。

---

## §8 失败模式与对策

| 失败模式 | 症状 | 对策 |
|---|---|---|
| hook 抛异常 | 用户输入被卡住 / 报错 | try/except 全包，异常输出空串，exit 0 |
| embed-serve 没起 | 向量兜底失效 | 只降级到关键词路径，不报错 |
| llama-server 没起 | 候选卡不生成 | capture 仍跑，卡堆在 `pending` |
| DB 损坏 | — | md 是内容真相，删 DB 从 md 重建 |
| 注入块变肥 | 每轮白烧 token | 单测断言：块字符数 ≤120、行数 ≤5 |
| 触发词误命中 | 注入无关记忆 | `03-classification-draft.md` 的备注已标（如"白/黑"单字禁用） |

---

## §9 验证（每条都可自动跑）

1. `hook_inject.py` 同输入跑两次 → 输出**逐字节相同**。
2. 注入块长度断言：≤5 行、≤120 字符。
3. `capture.py` 对含 1.37 MB 图片的 jsonl → 输出中无 `base64` 字样。
4. `index_docs.py` 改一个 md 的正文 → 只有该文件的 `content_hash` 变化并重嵌。
5. `tier.py` 用种子数据跑 90 天降级 / 30 天 5 次升级 → `tier_events` 记录可复核。
6. `hook_inject.py` 冷运行耗时 < 200 ms（无向量路径）/< 400 ms（向量路径）。

---

## §10 实施顺序（每步可独立验收）

| 步 | 内容 | 依赖 | 阻塞后续？ |
|---|---|---|---|
| 0 | 收紧 MCP 与 effort 配置，把会话基线从 94.5K 降下来 | 无 | 否，但强烈建议先做 |
| 1 | `02-schema.md` 表结构落地为 `schema.sql` + `init_db.py` | 无 | **是** |
| 2 | `embed-serve` 常驻服务 + 自测 | 无 | 否（可后补） |
| 3 | `index_docs.py` + `memctl.py query` | 步骤 1 | **是** |
| 4 | `hook_inject.py`（先只做关键词路径） | 步骤 3 | **是** |
| 5 | 接入 UserPromptSubmit，观察一周注入日志 | 步骤 4 | 否 |
| 6 | `capture.py` + `screen.py`（llama-server） | 步骤 2 | 否 |
| 7 | `drain` 模板 + `tier.py` | 步骤 1、6 | 否 |

步骤 1–4 不依赖任何模型，纯确定性代码，可以离线一次写完。
