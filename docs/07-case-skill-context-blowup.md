# 07 案例：一个技能如何把 16.9 万 token 灌进上下文

日期：2026-09-15　会话：`00eb4a8b-4c79-4fe0-9da9-e6d4f3bbcc0b`（工作区 `D:\ClaudecodeMem`）

## 一句话

**不是模型的问题，也不是中转站的问题。** 你的会话里被调用了一个
**Claude Code 自带的、867 KB 的技能 `claude-api`**，
它把 **709,338 字符（≈ 16.9 万 token）** 作为**一条 user 消息**塞进了上下文，
从此每轮请求都要重放这 19 万 token。

---

## 证据

### 1. 上下文在一步之内从 3.1 万涨到 19.9 万

会话 `00eb4a8b` 的 `input_tokens` 轨迹：

| 时间 | entry | input_tokens |
|---|---|---|
| 00:09:52 | line 9 | 30,766 |
| 00:10:13 | line 11 | 31,232 |
| **00:10:19** | **line 13** | **一条 709,338 字符的 user 消息** |
| 00:10:55 | line 17 | **199,059** |
| 00:11:23 | line 19 | 201,671 |
| 00:12:47 | line 27 | 209,202 |
| 00:25:47 | line 44 | 212,500 |

**+168,000 token，一步到位。**

### 2. 那条消息是什么

```
Base directory for this skill: ...\bundled-skills\2.1.232\9c0dc16e…\claude-api

# Building LLM-Powered Applications with Claude
This skill helps you build LLM-powered applications with Claude.
...
```

- 触发者：`Skill` 工具调用，参数 `{"skill": "claude-api"}`
- 技能本体：`%LOCALAPPDATA%\Temp\claude\bundled-skills\2.1.232\<一个随机hex>\claude-api`
  —— **867,522 字节 / 65 个文件**
- 注入的那条消息：**709,338 字符**
  （里面的 `shared/model-migration.md` 单文件就 176,355 字节）

### 3. 主会话和子 agent 各中一次

| 会话 | `Skill(claude-api)` 调用 | 超大注入 | 累计 output | 累计 cache_read |
|---|---|---|---|---|
| `00eb4a8b`（主） | 1 次 | 709,338 字符 | 2,480 token / 45 轮 | 4,713,344 |
| `agent-ae52f1f1…`（子） | 1 次 | 709,338 字符 | **444 token / 26 条** | **1,750,528** |

子 agent 只产出了 **444 token** 的实际内容，却携带了 **175 万 token** 的缓存读取——
它做的全部事情是 `Glob ×7 + Read ×3 + Skill ×1`。

### 4. 模型完全不"墨迹"——输出少得反常

主会话 45 轮里，可见文本总共 **2,480 token**，单条 49–225 字符，全是这种：

```
'我只读必要的记忆和 D:\ClaudecodeMem\main 里的现有讨论，不进入 D:\ClaudecodeMem\Claudecode的仓库…'
'我会只读取与外挂记忆有关的记录和 D:\ClaudecodeMem\main 的设计材料…'
```

**10–48 秒的延迟和上百万 token，全部来自"搬运那 19 万 token 的前缀"，不是来自模型写字。**

---

## 为什么会触发

`claude-api` 的技能定义里有一条自检规则：

> Scan the target file (or, if no target file, the prompt and project) for
> non-Anthropic provider markers — `import openai`, `from openai`, `langchain_openai`,
> `OpenAI(`, `gpt-4`, `gpt-5` …

而你这台机器上：

- `~/.claude/settings.json` 里有 `"ANTHROPIC_DEFAULT_*_MODEL_NAME": "gpt-6-astra"`
- 当前供应商（moyuu）整条链路都是 `gpt-6-astra`

⇒ 一个自带技能里写着"看到 gpt-4/gpt-5 就按 OpenAI 处理"的规则，
**在一个满屏 `gpt-6` 的环境里自己把自己点着了**。

这是一个真实的环境自污染循环：**换模型 → 命中技能触发条件 → 技能灌 17 万 token →
每轮重放 → 看起来像"模型变笨变慢"。**

---

## 教训（给记忆系统的输入）

1. **技能是上下文的第一大单项，且可以一次+17 万。** 之前测出 MCP 工具是 550 token/个，
   而**一个技能就能顶 300 个 MCP 工具**。
2. **技能注入的位置是"对话历史"（user 消息），不是系统提示。**
   所以它不可撤销、每轮重放，代价 = 轮数 × 17 万。
   → `04-technical-spec.md` §5 里"注入挂当轮 user 消息、只给指针不给正文"的设计，
   反过来证明了它的必要性：**正文一旦进了历史就再也出不来。**
3. **`bundled-skills` 目录每次启动用新的随机 hex 重建**（`_6o()` 用
   `randomBytes(16).toString("hex")`），所以它不在用户 skills 目录里，
   也**没有 settings 开关可以关掉**——`~/.claude/skills/` 里没有 `claude-api`。
4. 复盘时别只看 `output_tokens`：这个案例里输出只有 2,480 token，
   但账单和延迟由 470 万缓存读取决定。

---

## 处置建议

| 方案 | 代价 | 效果 |
|---|---|---|
| **开新会话**（推荐） | 丢掉当前上下文 | 立竿见影，17 万一步清零 |
| `/compact` | 先全价整读一遍 21 万 token 才压缩 | 能压，但要先付一次钱 |
| 继续这个会话 | 每轮 ≈ 20 万 token、10–48 秒 | 越往后越贵越慢 |
| 删 bundled-skills 目录 | 无效 | 下次启动用新 hex 重建 |

预防（都不是硬开关，只能靠提示词约束）：

- 在该工作区的 `CLAUDE.md` 里写一句：**"除非明确要求写 Claude API 应用，不要调用
  `claude-api` 技能"**
- 或者在每次任务开头说明：**"这是本地架构设计任务，不需要 API 文档"**
