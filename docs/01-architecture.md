# ClaudecodeMem 架构设计（v1 草案）

> ⛔ **2026-09-16 状态变更**：本文描述的「`Claudecode的仓库` = 排水落点」**已作废** ——
> 那个仓库被用户**封存**（全是脏 token）。当前状态见 `08-interface-plan.md` §26 与 `09-status.md`。
> **原文保留不改**（规矩：被推翻的结论保留原文 + 标注）。


状态：草案 — 2026-09-13 与 Moebius 讨论五轮后定稿待实现
工作区根：`D:\ClaudecodeMem`（2026-09-13 整体迁入）——`main`=代码实现、`Claudecode的仓库`=语料、`Claudecode-SQL-Mem`=共享 git 仓库（另说）、`参考项目`=外部参考实现
代码位置：`D:\ClaudecodeMem\main`

## 0. 问题陈述

1. 记忆 md 随使用指数增长：62 文件 / 278KB / 约 10.7 万 token（≈ 单次上下文上限），且增速在加快（数模四天 ≈ 过去两个月用量）。
2. 软约束失效：上个月靠"写文件时加时间戳"等规范约束 agent，四天高强度使用即被冲烂 → 结论：机制必须外置（hook/脚本由 harness 执行），不依赖 agent 自觉。
3. 上下文污染：`D:\ClaudecodeMem\Claudecode的仓库` 内容对云端模型是脏 token，整读会明显拖垮输出质量。**永不整读，只按指针取单文件。**
4. token 成本敏感：Read 是复利债务（全文进上下文 → 每轮携带 → 文件越多思考越多 → 输出更贵）。注入必须按指针、限量。

## 1. 真相分工

| 层 | 位置 | 真相 | 谁写 |
|---|---|---|---|
| md 内容 | memory 目录 + repo | **内容真相** | 手动 / 排水会话 |
| SQLite | `main\data\mem.db` | **状态真相**（档位、队列、进度、审计） | 脚本 |
| jsonl | `~/.claude/projects/**/*.jsonl` | 原始原料（220MB） | harness |

- **memory 目录**（`C:\Users\Moebius\.claude\projects\C--Users-Moebius\memory`）= 人格层/塑造层：排水永不自动写这里；改动只在排水会话（有人值守）进行。
- **repo**（`D:\ClaudecodeMem\Claudecode的仓库`）= 排水静默写入区：膨胀无妨，注入优先级最低。
- **正文永不进 DB**。DB 存向量、指针、状态；正文永远在 md/jsonl。

## 2. 档位系统（tier）

档位定义"如何被注入"，不定义"文件放哪"。物理位置不变（除归档外），档位只改 DB 元数据。

| 档 | 键名 | 注入方式 | 成本 |
|---|---|---|---|
| 常驻 | `always` | 会话启动注入指针/摘要 | 贵，硬顶 15 个文件 |
| 热 | `warm` | 触发词精确命中 或 向量 top-k → 注入指针 | ~10 token/次 |
| 沉 | `resting` | 仅触发词精确命中（救生索，向量不召回） | ~0 |
| 归档 | `archived` | 不自动注入；仅 see_also 带出或手动捞 | 0 |

升降级规则（脚本实现，不花云端 token）：

- **降级全自动**（会话启动批量跑）：上次被注入距今 90 天 → 降一档；180 天 → 降两档。`always` 永不自动降，只在大清洗时处理。
- **升级全自动**（同批次）：30 天滚动窗口内被注入 ≥5 次 → 升一档；受 always 硬顶约束，超编挤掉命中最低者。
- **撤销口**：`memctl pin/unpin` 手动锁档，覆盖自动逻辑。
- 每次变更写 `tier_events`（时间、旧档、新档、原因、执行者），可审计、可回放。
- 注入去重：同一文件在一个时间窗口内（默认 6h）不重复注入，由 `injection_log` 聚合判定。

## 3. 管线（七段，各自独立）

```
jsonl ──①capture──▶ 文本轮 ──②screen──▶ 候选卡 ──③embed──▶ card_vectors
md ───────③index_docs（hash 重嵌 + 漂移挂旗）──▶ doc_vectors
候选卡 ──④drain（云端会话，人触发）──▶ 写 repo md / 改 memory md
用户输入 ──⑤hook_inject（UserPromptSubmit）──▶ 注入 ≤5 条指针
⑥tier（会话启动批量）：读 injection_log → 升降级 → 写 tier_events
⑦memctl：pin/unpin、查日志、查变更 —— 云端 agent 的干涉接口
```

1. **capture.py** — 扫 jsonl 按字节增量（`capture_state` 记 offset，可中断续扫），抽用户+助手纯文本轮，剥掉工具输出/大 dump（污染 token 在此隔离）。只和本地模型打交道。
2. **screen.py** — qwen3-8B（已有 llama.cpp worker，HTTP server）批量筛选：一张候选卡 = 主题 / 一句话内容 / 截断原文片段 / 为什么值得记 / 分类（丢弃/事实/规矩/项目状态）。**质量闸门。** 筛掉的不硬删，`discarded` 状态保留 30 天可抽查。
3. **index_docs.py** — md 按 content_hash 重嵌变化文件；漂移检测：新内容向量与 description 向量距离超阈值 → 挂旗给排水会话（摘要腐烂预警）。
4. **drain（排水）** — 云端会话，你开口才起（模板提示词 + headless 会话）。**只读候选卡，永不读 jsonl 原文。** 静默写 repo；memory 目录改动只在此会话进行。写 md 时遵守既有规矩（删除先告知、被推翻结论保留+标注）。
5. **hook_inject.py** — UserPromptSubmit：**先触发词精确命中（SQLite + trigram，微秒级），无命中才走嵌入兜底** → top-k + tier 规则 + 去重窗口 → 注入 ≤5 行指针（`memory/xxx.md — 一句话`）。会话启动注入 always 档。
   ⚠️ 2026-09-14 修订：注入策略见 `04-technical-spec.md` §5。**禁止把注入内容放进系统提示/前缀**（会整条毁灭 DeepSeek 前缀缓存）；只挂在当轮 user 消息尾部，块内不得含时间戳或随机顺序。
6. **tier.py** — 会话启动批量：按 §2 规则重算，写 tier_events。
7. **memctl.py** — CLI：pin/unpin、pending 计数、tier 变更列表、注入日志查询。agent 可调用。

## 4. 模型分工

| 模型 | 运行方式 | 职责 |
|---|---|---|
| bge 嵌入（bge-small-zh-v1.5 起步，不够换 bge-m3） | onnxruntime 进程内 CPU | 向量化：md description、候选卡、hook 查询 |
| Qwen3-8B | llama.cpp HTTP（已有） | 筛选/蒸馏候选卡 |
| 云端（我） | 排水会话 | 语义终审、写 md、档位干涉 |

**无实时模型协作**：全部离线批处理 + 一个同步 hook。这是系统简单的原因。

## 5. 预算与延迟

- hook 延迟 < 200ms（本地嵌入查询 + SQLite 单机读）。
- 每次注入 ≤ 5 条指针（约 60–100 token）。
- always 档硬顶 15 文件。
- 排水触发：pending 卡 > 30 或每周一次（cron 只提醒，人决定何时排）。
- 首批向量规模 ≤ 数百文件：numpy 暴力余弦足够，不引 faiss。

## 6. 系统自身的纪律

- 仓库永不整读，只按指针取单文件。
- memory 目录对自动写入关闭。
- 删除类操作先告知（沿用现有规矩 direct-action-over-verification）。
- 被推翻的结论保留原文+标注（沿用 preserve-refuted-conclusions）。
- 系统自身输出同样截断：不把表整页贴进对话（avoid-token-heavy-dumps 适用于系统本身）。

## 7. 路线

- **v1 最小闭环**：schema 冻结 + capture + screen + index_docs + hook_inject + tier + memctl + 排水模板。先只挂 memory 目录跑通。
- **v2**：repo 并入 corpus（跨目录指路已支持，只是建索引）、WSL 共享、升级阈值调参、git 仓库化（并入 Moebius 已有仓库，WSL 侧复用 —— 另说）。

## 8. 风险与对策

| 风险 | 对策 |
|---|---|
| qwen 误筛丢信息 | discarded 保留 30 天可抽查 |
| always 膨胀 | 硬顶 + 命中挤兑 + pin 手动干预 |
| 摘要腐烂（向量指向过时描述） | hash 重嵌 + 漂移挂旗 |
| 排水不执行，buffer 变新垃圾场 | pending 计数在会话启动报数；cron 提醒 |
| DB 损坏 | md 是内容真相，DB 可全量重建 |
