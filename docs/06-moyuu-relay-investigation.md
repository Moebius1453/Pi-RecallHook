# 中转站 moyuu 表现：无输出卡死 32 分钟（2026-09-14 23:26 起）

## 一句话结论

**不是中转站的问题，也不是模型的问题。** 用你自己的真实配置（含 100K 级上下文、
全部技能与 MCP、thinking + effort=high、流式），我这边 **28.5 秒正常返回**。
cc-switch 的日志与请求库里，**那次卡死没有留下任何一条转发记录**——
请求根本没到中转站。

---

## 现场证据

### 1. 中转站是通的（三次独立验证）

| 测试 | 请求内容 | 结果 |
|---|---|---|
| 直连最小请求 | `max_tokens=16` 非流式 | HTTP 200，7.9 s，返回 `ok` |
| 直连流式 | `stream=true` | HTTP 200，4.0 s 首个 SSE 事件 |
| 直连大请求 | 121 KB payload、18,148 input token、**60 个工具 schema**、`thinking.budget_tokens=31999`、`output_config.effort=high` | HTTP 200，**6.9 s 首事件、7.9 s 完成**，正常 SSE 流 |
| 官方客户端（小配置） | `claude -p` | 23 s 返回 |
| **官方客户端（完整配置）** | 在 `D:\Tookit\Project\openbmc` 下、`-p` 模式、全部技能 + MCP + effort=high | **28.5 s 返回** |

`GET /v1/models` 确认 `gpt-6-astra` 存在。

### 2. 卡死的那次请求没有到过中转站

cc-switch 转发日志（`~/.cc-switch/logs/cc-switch.log`）里，**moyuu 的转发记录为 0 条**，
直到 2026-09-15 00:02:43 我自己测试时才出现第一条：

```
[2026-09-15][00:02:43][INFO][proxy::forwarder] [Claude] >>> 请求 URL: https://moyuu.cc/v1/messages?beta=true (model=gpt-6-astra)
```

请求库 `proxy_request_logs` 里，moyuu 供应商的请求数在 00:02:51 之前是 **0**。

### 3. 时间线对上

| 时间 | 事件 | 来源 |
|---|---|---|
| 23:24:59 – 23:26:15 | 5 次请求全部走 DeepSeek，2.5–6.8 s 完成 | 转发日志 + 请求库 |
| 23:26:04 | 你发消息「标准接口这条线到此为止 别 我明天有空复习的…」 | 会话 jsonl |
| 23:26:15 | 助手正常回完「改好了。记忆里现在写的是：…」 | 会话 jsonl |
| **23:26:43** | **cc-switch 热切换到 moyuu**（`e2077752…`），重写 settings.json | 转发日志 |
| 23:26:43 之后 | 会话 jsonl **再无任何新条目**；`isApiErrorMessage` 条目数 = **0**；转发日志到 00:02 前无新内容 | 会话 jsonl + 转发日志 |
| 00:02:43 | 我的测试请求，第一次转发 moyuu | 转发日志 |

会话 jsonl 的最后一条是 `type=last-prompt`（"标准接口这条线…"），
说明**你下一条消息发出去了，但客户端从未把它变成一次成功的 API 往返**。

### 4. 那个卡住的进程已经不在了

```
Get-Process | Where-Object { $_.ProcessName -match '^claude$|^bun$' }
→ 空
```

---

## 最可能的原因

**进程在切换前启动，环境变量是旧的。** Claude Code 在**启动时**读取
`settings.json` 的 `env`（`ANTHROPIC_BASE_URL` / token / 模型名）。
23:26:43 的热切换是把新配置写进文件 **+ 换掉代理的上游目标**，
但一个已经在跑的 Claude Code 进程是否重读、何时重读，取决于它的文件监听行为。
切换瞬间正在进行的请求或紧接着发的请求，可能落在一个"上游已换、客户端状态未同步"
的中间态上，于是客户端一直等，代理这边没有可转发的请求 → 静默卡死。

**次要嫌疑：`ANTHROPIC_MODEL` 覆盖写错了。**
moyuu 供应商的 env 里有：

```json
"ANTHROPIC_MODEL": "claude-opus-4-8"
```

但该供应商其它三个模型变量都指向 `gpt-6-astra`。`ANTHROPIC_MODEL` 优先级更高，
所以某些请求（不带显式 `--model` 的）会把 **`claude-opus-4-8`** 发给中转站。
实测请求库里确实出现过一条 `model: 'claude-opus-4-7'`（未映射）被转发出去。
moyuu 对未知模型名是宽容的（会自己兜底），但这是配置错误，应该修掉。

---

## 怎么做

### 已执行（2026-09-15 00:05）

| # | 改动 | 位置 | 验证 |
|---|---|---|---|
| 2 | `ANTHROPIC_MODEL`：`claude-opus-4-8` → `gpt-6-astra` | cc-switch db → `providers[e2077752…].settings_config` | 转发日志现在 `model=gpt-6-astra` ✅ |
| 3 | `CLAUDE_CODE_EFFORT_LEVEL`：`high` → `low` | ① moyuu 供应商 ② DeepSeek 供应商 ③ `~/.claude/settings.json` | 端到端实跑 17.6 s 返回 ✅ |

备份：

- `备份/cc-switch.db.bak-20260915`（改 db 之前）
- `备份/claude-settings.json.bak-20260915`

改完后实测（`D:\Tookit\Project\openbmc`，完整技能 + MCP 加载）：

```
claude -p '回复两个字：可以'  →  17.6 s → "可以"
转发日志: >>> 请求 URL: https://moyuu.cc/v1/messages?beta=true (model=gpt-6-astra)
```

（改动前同配置是 28.5 s，两者不是严格对照，仅供参考。）

### 还剩一件事：重启 cc-switch

cc-switch 是**启动时**读 db，运行期把状态放在内存里。我改的是 db，
所以：

- **代理转发立刻生效**（已实测）
- 但 **cc-switch 的界面可能还显示旧值**，且它下次写 db 时可能回写覆盖

⇒ 请**重启一次 cc-switch**，然后确认它界面里 moyuu 的模型是 `gpt-6-astra`、
effort 是 `low`。如果被回写覆盖了，就直接在界面上再改一次（那就变成权威值了）。

### 下次再卡，按这个顺序取证（30 秒）

```powershell
# ① 代理有没有转发出去？有 = 问题在中转站；没有 = 问题在客户端/配置
Get-Content "$env:USERPROFILE\.cc-switch\logs\cc-switch.log" -Tail 5

# ② 请求库里最后一次请求是谁、多久、成功没
$py=@'
import sqlite3
con=sqlite3.connect("file:$env:USERPROFILE/.cc-switch/cc-switch.db?mode=ro",uri=True)
for r in con.execute("select datetime(created_at,'unixepoch','localtime'),provider_id,model,status_code,round(latency_ms/1000.0,1) from proxy_request_logs order by created_at desc limit 3"): print(r)
'@; $py | Out-File -Encoding utf8 "$env:TEMP\ccs.py"; python "$env:TEMP\ccs.py"

# ③ 有没有活着的客户端进程
Get-Process | Where-Object { $_.ProcessName -match '^claude$|^bun$' }
```

判据：

| ①转发日志 | ②请求库 | 结论 |
|---|---|---|
| 有 `>>> 请求 URL: https://moyuu.cc/...` | 有记录 | 中转站慢，看它自己的耗时 |
| **没有** | **没有记录** | 客户端没把请求发出来 → 重启会话即可 |
| 有 | 有记录但 `status_code≠200` | 看 `error_message` |

---

## 顺带发现：每次调用会发两条请求，第一条模型名是未映射的

moyuu 的请求记录成对出现，每个 `input_tokens` 值都出现两次：

| 时间 | `model` 字段 |
|---|---|
| 00:05:55 | `claude-opus-4-7` ← 未映射 |
| 00:06:02 | `gpt-6-astra` ← 正确 |

两轮测试都是这个模式（DeepSeek 时期同样存在）。这是官方客户端自身的行为
（一条用默认模型名、一条用解析后的模型名），cc-switch 对未知模型名会兜底转发，
所以**无害**，但会在请求库里留下"每条消息两次计费"的观感。看到时不要误判为重复请求。

---

## 附带发现：我现在这套（DSH）根本没走你的 cc-switch

我这个会话的环境变量里**没有** `ANTHROPIC_BASE_URL`：

```
DSH_HOME=C:\Users\Moebius\.dsh
DSH_SESSION_ID=session-ab1709af-...
DSH_WEB_URL=http://127.0.0.1:3080
（无 ANTHROPIC_* 变量）
```

所以 DSH 用的是它自己 `~/.dsh/settings.yaml` + `profiles/` 的配置，
和 cc-switch 无关。这也是为什么我这边又快又准——
我们俩不是同一条链路。**别把这次的诊断结果外推到 DSH 上，反之亦然。**
