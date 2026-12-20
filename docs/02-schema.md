# Schema v1 + SQL 学习卡片

> **v2 增补（2026-09-14）** — 不改已有表语义，只加三类东西。定义与理由见 `04-technical-spec.md` §5。
>
> | 增补 | 内容 | 解决什么 |
> |---|---|---|
> | ① 注入预算字段 | `files.inject_mode`、`files.est_tokens` | 让"哪些文件该进注入块、多大"可查询、可断言 |
> | ② 缓存安全字段 | `files.body_frozen`；**取消**原计划的 per-event 缓存审计 | 挂在当轮 user 消息上后，前缀缓存不再受影响，审计表不需要了 |
> | ③ 采集噪声规则 | `candidate_cards.source_kind`、`noise_flags` | 实测单条图片 tool_result 达 1.37 MB，必须可追溯是否被滤掉 |
>
> **v1 里保持不变**：`files` / `triggers` / `see_also` / `injection_log` / `tier_events` /
> `capture_state` / `candidate_cards` / `meta` 的既有列全部保留，`injection_log` 仍是去重与升级的唯一原料。

每张表附"核心查询卡片"：表是干嘛的 + 2–4 条真实会跑的查询，用说人话的方式解释。这是学 SQL 的载体——每条查询都有实际用途，不是教程假例子。

SQLite 设定：`PRAGMA journal_mode=WAL`（hook 高频写日志与维护脚本读不互锁）、`busy_timeout=5000`、正文不进库、向量以 float32 BLOB 存。

## files — md 注册表（内容索引）

```sql
CREATE TABLE files (
  id INTEGER PRIMARY KEY,
  path TEXT UNIQUE NOT NULL,          -- 绝对路径；跨目录（memory/repo）都指得到
  name TEXT NOT NULL,                 -- frontmatter name
  kind TEXT NOT NULL DEFAULT 'know-how'
    CHECK(kind IN ('rule','profile','project','know-how')),
  status TEXT NOT NULL DEFAULT 'active'   -- 人写的生命周期
    CHECK(status IN ('active','waiting','resting','archived','deprecated')),
  tier TEXT NOT NULL DEFAULT 'warm'       -- 系统写的注入档位
    CHECK(tier IN ('always','warm','resting','archived')),
  description TEXT,                   -- 一句话，向量的原料
  desc_vector BLOB,                   -- description 的嵌入（float32）
  content_hash TEXT,                  -- 全文 hash，变了就重嵌
  pinned INTEGER NOT NULL DEFAULT 0,  -- memctl pin/unpin
  last_injected_at TEXT,              -- tier.py 降级的原料
  inject_count INTEGER NOT NULL DEFAULT 0,  -- 30 天滚动计数，tier.py 维护
  verified_at TEXT                    -- frontmatter verified
);
```

**查询卡片**
- "哪些 warm 文件 90 天没人想起，该降级" → `SELECT name FROM files WHERE tier='warm' AND last_injected_at < datetime('now','-90 days');` —— tier.py 每天跑的就是这条。
- "always 档有没有超编" → `SELECT COUNT(*) FROM files WHERE tier='always';` —— 对比硬顶 15。
- "找出没有描述的文件（不能参与向量召回）" → `SELECT name FROM files WHERE description IS NULL OR description='';` —— 孤岛检测。

## triggers — 口语词 → 文件（精确召回）

```sql
CREATE TABLE triggers (
  file_id INTEGER NOT NULL REFERENCES files(id),
  keyword TEXT NOT NULL,              -- 用户嘴里会说的词："画板" 而非 "硬件"
  PRIMARY KEY (file_id, keyword)
);
CREATE INDEX idx_triggers_keyword ON triggers(keyword);
```

**查询卡片**
- "我说了'PCB'该想起谁" → `SELECT f.name FROM files f JOIN triggers t ON t.file_id=f.id WHERE t.keyword='PCB';` —— 这就是 hook 精确命中路径。
- "哪些文件一个触发词都没有（向量召回失灵就失联）" → `SELECT f.name FROM files f LEFT JOIN triggers t ON t.file_id=f.id WHERE t.keyword IS NULL;` —— 用 LEFT JOIN + IS NULL 找"没有对应行的"，SQL 经典招式。

## see_also — 文件互链（跟着别的文件一起被想起）

```sql
CREATE TABLE see_also (
  from_file_id INTEGER NOT NULL REFERENCES files(id),
  to_file_id   INTEGER NOT NULL REFERENCES files(id),
  PRIMARY KEY (from_file_id, to_file_id)
);
```

**查询卡片**
- "读到 A 时把谁一起带来" → `SELECT f.name FROM files f JOIN see_also s ON s.to_file_id=f.id WHERE s.from_file_id=?;`

## injection_log — 注入审计（去重 + 升级的原料）

```sql
CREATE TABLE injection_log (
  id INTEGER PRIMARY KEY,
  ts TEXT NOT NULL DEFAULT (datetime('now','localtime')),
  prompt_hash TEXT NOT NULL,          -- 用户原话 hash，不存原文
  file_id INTEGER REFERENCES files(id),
  source TEXT CHECK(source IN ('always','trigger','vector','see_also','manual')),
  tier_at_inject TEXT
);
CREATE INDEX idx_injlog_file_ts ON injection_log(file_id, ts);
```

**查询卡片**
- "30 天内被注入 ≥5 次（该升级）" → `SELECT file_id, COUNT(*) c FROM injection_log WHERE ts > datetime('now','-30 days') GROUP BY file_id HAVING c>=5;` —— GROUP BY + HAVING 过滤聚合结果，升级判定就是它。
- "这个文件 6 小时内是否已注入（去重）" → `SELECT 1 FROM injection_log WHERE file_id=? AND ts > datetime('now','-6 hours') LIMIT 1;` —— hook 每次注入前查。

## tier_events — 档位变更审计（agent 的干涉接口）

```sql
CREATE TABLE tier_events (
  id INTEGER PRIMARY KEY,
  ts TEXT NOT NULL DEFAULT (datetime('now','localtime')),
  file_id INTEGER NOT NULL REFERENCES files(id),
  old_tier TEXT, new_tier TEXT NOT NULL,
  reason TEXT CHECK(reason IN ('time','frequency','pin','unpin','manual','cap_eviction')),
  actor TEXT NOT NULL CHECK(actor IN ('auto','user','agent'))
);
```

**查询卡片**
- "系统最近自动动了什么" → `SELECT ts, f.name, old_tier, new_tier, reason FROM tier_events e JOIN files f ON f.id=e.file_id ORDER BY e.id DESC LIMIT 20;` —— 排水会话开场展示，云端 agent 据此判断要不要干涉。

## capture_state — 扫描进度账本（可中断续扫）

```sql
CREATE TABLE capture_state (
  source_path TEXT PRIMARY KEY,       -- 哪个 jsonl
  bytes_consumed INTEGER NOT NULL DEFAULT 0,
  last_run TEXT
);
```

**查询卡片**
- "上次扫到哪了" → `SELECT bytes_consumed FROM capture_state WHERE source_path=?;` —— capture.py 增量续扫的起点。

## candidate_cards — 排水队列（缓冲核心）

```sql
CREATE TABLE candidate_cards (
  id INTEGER PRIMARY KEY,
  source_session TEXT NOT NULL,       -- 来自哪个会话（路径）
  ts TEXT,
  topic TEXT NOT NULL,                -- 一句话主题
  summary TEXT NOT NULL,              -- 蒸馏内容（云端排水读的就是这个，不是原文）
  snippet TEXT,                       -- 截断原文片段
  why TEXT,                           -- 为什么值得记（qwen 给的理由）
  classification TEXT NOT NULL
    CHECK(classification IN ('fact','rule','project_state','discard')),
  status TEXT NOT NULL DEFAULT 'new'
    CHECK(status IN ('new','reviewed','written','discarded')),
  discarded_until TEXT,               -- discarded 保留期，过后才可清理
  card_vector BLOB                    -- topic+summary 的嵌入
);
CREATE INDEX idx_cards_status ON candidate_cards(status);
```

**查询卡片**
- "现在有多少张卡等我排水" → `SELECT COUNT(*) FROM candidate_cards WHERE status='new';` —— 会话启动报数。
- "抽查小模型最近筛掉的东西（防误筛）" → `SELECT topic, snippet FROM candidate_cards WHERE status='discarded' AND discarded_until > datetime('now') ORDER BY id DESC LIMIT 10;`
- "这周排了多少" → `SELECT date(ts) d, COUNT(*) FROM candidate_cards WHERE status='written' AND ts > datetime('now','-7 days') GROUP BY d;`

## meta — 系统自身状态

```sql
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
-- schema_version、各阈值（90/180 天、升级 ≥5 次、always 硬顶 15、去重窗口 6h、注入上限 5、discarded 保留 30 天）
```

**查询卡片**
- "阈值都是什么" → `SELECT * FROM meta;` —— 调参只改这里，不动代码。

## FTS5 兜底检索（向量不可用时的救生索）

```sql
CREATE VIRTUAL TABLE files_fts USING fts5(name, description, tokenize='trigram');
CREATE VIRTUAL TABLE cards_fts USING fts5(topic, summary, tokenize='trigram');
```

注意：**必须用 trigram 分词器**——默认分词器搜不到中文子串，这是踩坑重灾区。

## 前端 frontmatter v1（冻结，排水写 md 的依据）

```yaml
---
name: xxx                       # kebab-case，全库唯一
description: 一句话（≤50 字）    # 向量的原料，必须与内容同步
kind: rule|profile|project|know-how
status: active|waiting|resting|archived|deprecated
triggers: [PCB, 画板, EDA]      # 3–8 个口语词
see_also: [related-name]
verified: 2026-09-13
---
```

触发词守则：机器生成候选、人审一遍；写用户嘴里会说的词（"画板"有效，"硬件"无效）。
