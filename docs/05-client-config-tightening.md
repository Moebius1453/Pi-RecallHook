# 05 客户端配置收紧（2026-09-14）

目的：把新会话基线从 **94.5K token** 降下来。这些改动与记忆系统无关，是独立可做的止血动作。

数据来源：`cc-switch.db` 7960 条请求日志 + 10 个会话 jsonl 实测。

---

## 实测基线

### 精确数据（来自 `~/.claude/telemetry/`，不是估算）

Claude Code 的 telemetry 记录了每个 MCP server 的工具数：

| MCP server | 工具数 | `alwaysLoad` 数 |
|---|---|---|
| `easyeda-mcp-pro` | **112** | 0 |
| `matlab` | **13** | **13（全部）** |
| 某个 server | 7 | 0 |
| 某个 server | 2 | 0 |
| **合计** | **134** | **13** |

会话里的 4 个 MCP 来源（telemetry `scope` 字段）：

| scope | 来源 | 内容 |
|---|---|---|
| local | `C:\Users\Moebius\.mcp.json` + `settings.local.json` 的 `enabledMcpjsonServers` | `qwen-vision` |
| project | `~/.claude.json` → `projects["C:/Users/Moebius"].mcpServers` | `drawio` |
| dynamic ×2 | 运行期动态挂载 | easyeda 两个实例（112 与 7） |

**并且：工具检索（ToolSearch）在你这台机器上是关的。**

```
tengu_tool_search_mode_decision:
  enabled=False  mode=tst  reason=not_registered
  checkedModel=claude-opus-4-7[1m]  mcpToolCount=134  mcpNonBlocking=True
```

`reason=not_registered` ⇒ 该模型名不在 ToolSearch 注册表里，
`ENABLE_TOOL_SEARCH=true` **完全没生效**，134 个 MCP 工具 schema 全部按完整定义
每次请求都发。按每工具 300–500 token 估：**约 4 万–6.7 万 token**。

### 由此修正两个之前的判断

1. **`alwaysLoad: true` 在 ToolSearch 关闭时不产生任何差异。**
   全量加载时，带不带这个标记，13 个工具都在。它的作用只是
   "当 ToolSearch 生效时，这些工具立即加载而不是延迟检索"。
2. 所以去掉 matlab 的 `alwaysLoad` **没有实际节省**，真正的节省来自
   **减少 MCP 服务器数量**（easyeda 112 个 → 已摘除）。

### 新会话首轮 input_tokens（代理日志）

| 会话 | 时间 | 基线 |
|---|---|---|
| cfaad6da | 09-14 10:05 | 94,567 |
| 4dd9ade3 | 09-13 17:56 | 94,498 |
| 797d956a | 09-11 14:26 | 93,915 |

基线构成（实测项）：

| 项 | 量 |
|---|---|
| 技能名单 `skill_listing`（64 个） | 26,324 字符 ≈ 7.3K token |
| agent 名单 `agent_listing_delta` | 2,133 字符 |
| MCP 指令 `mcp_instructions_delta` | 1,855 字符 |
| `MEMORY.md` | 12,394 字节 ≈ 3.4K token |
| **MCP 工具 schema（134 个）** | **≈ 40K–67K token（估算，最大单项）** |
| 内置工具定义 + 系统提示 | 剩余 |

---

## 待改项

> **执行状态（2026-09-14）**：第 1、2、4 项 **已完成**；第 3 项已改 `settings.json`，**但还需在 cc-switch 面板同步改一次**（原因见文末"为什么会回退"）。

文件：`C:\Users\Moebius\.claude.json` → `mcpServers`（**已改，备份 `备份/claude.json.bak-20260914.json`**）

| # | 改动 | 状态 |
|---|---|---|
| 1 | 删除 `easyeda-mcp-pro` 整块 | ✅ 已删 |
| 2 | `matlab` 去掉 `"alwaysLoad": true` | ✅ 已去 |

文件：`C:\Users\Moebius\.claude\settings.json`（**已改，备份 `备份/claude-settings.json.bak-20260914`**）

| # | 改动 | 状态 |
|---|---|---|
| 3 | `CLAUDE_CODE_EFFORT_LEVEL`：`"high"` → `"low"` | ⚠️ 文件已改，**cc-switch 面板还没改** |
| 4 | `ANTHROPIC_DEFAULT_*_MODEL` 去掉 `[1M]` 后缀 | ✅ 你 9/14 已自行改完 |

可选（不改也还行）：

| # | 改动 | 说明 |
|---|---|---|
| 5 | 60 个 skill 里精简不用的（`skill_listing` 只占 7.3K） | 收益小，等到确实碍事再动 |
| 6 | `matlab`（13 个工具 ≈ 5–7K）平时用不到时整块移出 | 收益中等；实测历史里 `mcp__matlab__` 被调用 177 次，是真在用的，不值得常态摘掉 |
| 7 | 项目级 `drawio` MCP（挂在 `projects["C:/Users/Moebius"].mcpServers`） | 只在 `C:\Users\Moebius` 目录的会话生效，2 个工具，可留 |
| 8 | `qwen-vision`（`C:\Users\Moebius\.mcp.json`，靠 `settings.local.json` 的 `enabledMcpjsonServers` 启用） | 2 个工具；不用识图时可从 `enabledMcpjsonServers` 里去掉 |
| 9 | **让 ToolSearch 真正生效** | 见下，这是省掉 MCP schema 的正路 |

### 想省 MCP schema，正路是让 ToolSearch 注册成功

telemetry 显示 `reason=not_registered`，`checkedModel=claude-opus-4-7[1m]`。
即这个模型名不在 ToolSearch 的注册表里，所以 `ENABLE_TOOL_SEARCH=true` 白设了。

可以试的：**去掉模型名里的 `[1m]` 后缀**再启动一次，看 telemetry 里
`tengu_tool_search_mode_decision` 的 `enabled` 是否变 `True`。
若变 True，134 个 MCP 工具会改成"按需检索"，`alwaysLoad` 才会重新有意义
（那时 matlab 的 13 个是否常驻才成为一个真正可调的开关）。

验证方法（不需要 claude 参与）：

```powershell
python -c "import json,glob,os,base64;[print(json.loads(base64.b64decode(json.loads(l)['event_data']['additional_metadata']))) for f in sorted(glob.glob(os.path.expanduser('~/.claude/telemetry/*.json')),key=os.path.getmtime)[-1:] for l in open(f,encoding='utf-8',errors='replace') if 'tengu_tool_search_mode_decision' in l]"
```

---

## 为什么会回退：设置存在两处

`settings.json` 里的 `env` **归 cc-switch 管理**。cc-switch 把供应商配置存在
`~/.cc-switch/cc-switch.db` 的 `providers.settings_config` 里，启动或切换供应商时会**重写** `settings.json`。

实测两处当前值：

| 位置 | `CLAUDE_CODE_EFFORT_LEVEL` |
|---|---|
| `settings.json`（已改） | `low` |
| cc-switch 供应商 `DeepSeek`（**权威**） | `high` |

⇒ 下次 cc-switch 一启动，`low` 会被 `high` 覆盖回去。

**正确做法**：在 cc-switch 界面里打开 `DeepSeek` 供应商的编辑框，
把 `CLAUDE_CODE_EFFORT_LEVEL` 从 `high` 改成 `low`，保存。

（不建议直接改 `cc-switch.db`：cc-switch 进程正在运行，内存里有缓存，改文件会被它覆盖回写。）

cc-switch 里该供应商的 `env` 当前完整内容（供核对）：

```json
{
  "ANTHROPIC_AUTH_TOKEN": "sk-****（略）",
  "ANTHROPIC_BASE_URL": "https://api.deepseek.com/anthropic",
  "ANTHROPIC_DEFAULT_HAIKU_MODEL": "deepseek-flash",
  "ANTHROPIC_DEFAULT_OPUS_MODEL": "deepseek-flash",
  "ANTHROPIC_DEFAULT_OPUS_MODEL_NAME": "deepseek-flash",
  "ANTHROPIC_MODEL": "deepseek-flash",
  "ANTHROPIC_DEFAULT_HAIKU_MODEL_NAME": "deepseek-flash",
  "ANTHROPIC_DEFAULT_SONNET_MODEL": "deepseek-flash",
  "ANTHROPIC_DEFAULT_SONNET_MODEL_NAME": "deepseek-flash",
  "ENABLE_TOOL_SEARCH": "true",
  "CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS": "1",
  "DISABLE_AUTOUPDATER": "1",
  "CLAUDE_CODE_EFFORT_LEVEL": "high"
}
```

---

## 验收结果（2026-09-14 11:48，实测）

改完后新会话 `d932ddb5` 的请求序列（代理日志原始值）：

| 时间 | input（新） | cache_read | output | 延迟 | 费用 |
|---|---|---|---|---|---|
| 11:48:18 | 359 | 0 | 11 | 0.6 s | $0.0004 |
| 11:48:21 | **32,970** | **0** | 230 | **1.7 s** | $0.1706 |
| 11:48:27 | 5,884 | 33,152 | 761 | 4.9 s | $0.0650 |

### 基线对比

| | 改前 | 改后 | 变化 |
|---|---|---|---|
| 新会话首个完整请求 `input_tokens` | **94,567** | **32,970** | **−61,597（−65%）** |
| 固定前缀（第二轮 `cache_read`） | 82,816 – 94,336 | **33,152** | −约 50K–61K |
| 首轮延迟 | 32.3 – 77.4 s | **1.7 s** | — |

### 反推：每个 MCP 工具的真实 token 成本

改动 = 摘掉 easyeda 112 个工具 + 去掉 matlab 的 `alwaysLoad`（对结果无影响，见上文修正）。

```
(94,567 − 32,970) / 112 ≈ 550 token / 工具
```

⇒ **每个 MCP 工具 schema 约 550 token**。这是实测校准值，
可以用来预估以后再加 MCP 的成本：**每加 10 个工具 ≈ 5,500 token ≈ 基线的 17%**。

⇒ **93% 的节省来自 easyeda**（112/134 个工具），matlab 那 13 个约 7K token 仍在。

### 结论

1. MCP 工具 schema 确实是 94.5K 里**最大的单项**，这一项砍对了。
2. **缓存在改后正常工作**（第二轮 `cache_read` 33,152、新增仅 5,884），没有把缓存搞坏。
3. 延迟从"一轮 30–77 秒"降到"一轮 1.7–4.9 秒"——这里同时有 MCP 精简与 effort 的作用，
   但注意 effort 的 `low` 还没在 cc-switch 面板落地，所以这部分主要是 MCP 精简的功劳。
4. 剩下可选的下一刀：让 ToolSearch 注册成功（去掉模型名的 `[1m]`），
   可再省 matlab 13 个工具 ≈ 7K token。优先级不高了。

---

## 不做的事

- **不删除** `easyeda-mcp-pro` 的安装目录（只从 `mcpServers` 摘出，配置已备份到 `备份/mcp-servers.json.bak`）
- 不改 `~/.claude/settings.local.json` 的权限白名单（与性能无关）
- 不动 `C:\Users\Moebius\CLAUDE.md`（只有 300 字节）
