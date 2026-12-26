# Pi-RecallHook

`Pi-RecallHook` 是 [Claudecode-RecallHook](https://github.com/Moebius1453/Claudecode-RecallHook) 的 Pi 适配版本仓库。

本项目保留原版基于 SQLite（WAL 只读查询 + TF-IDF / 向量多路召回 + RRF 融合 + 去重限频）的记忆检索与采集核心，针对 Pi（`@earendil-works/pi-coding-agent`）完成了 Extension 注入层与树形会话采集层适配，实现与 Claude Code 共用同一套长期记忆库。

## 与原仓库的关系

- 上游原版：`Moebius1453/Claudecode-RecallHook`（面向 Claude Code 的 `UserPromptSubmit` hook 与 `~/.claude/projects/*.jsonl` 平面会话记录）
- 当前仓库：`Moebius1453/Pi-RecallHook`（面向 Pi Extension 与 `~/.pi/agent/sessions/**/*.jsonl` 树形会话记录）
- 共享数据：两套版本共用同一份记忆正文目录（`C:\Users\Moebius\.claude\projects\C--Users-Moebius\memory\`）与 SQLite 数据库（`D:\ClaudecodeMem\main\data\mem.db`），无需改表结构。

## 已完成适配

1. **注入端 Extension（`extensions/recall-hook.ts`）**：
   - `before_agent_start` 常驻注入：读取共享 `MEMORY.md` 并在 `## 近期项目` 处截断（仅注入行为规矩与 `always` 档，保持轻量；近期项目清单独立拆分至 `memory/recent-projects.md`），通过 `event.systemPromptOptions.sections["shared-memory"]` 写入以保护 Prompt Cache。
   - 每轮动态召回：针对真实用户输入，通过 Node `child_process` 向 `src/hook_inject.py` 的 `stdin` 传入 `{ prompt, session_id, cwd }`，命中后以 `display: false` 的自定义消息注入上下文；内置 **3.5 秒硬超时**与异常静默兜底，绝不阻塞对话。
   - 主动检索工具：注册 `recall_memory` Tool，支持模型按关键词主动检索 `mem.db`。
2. **采集端适配（`src/memlib/transcript.py` & `src/capture.py`）**：
   - 在 `src/memlib/transcript.py` 新增 `scan_pi()`：从最后一个带 `id` 的节点沿 `parentId` 回溯出当前活跃主干（自动忽略 `/tree` 废弃分支），只抽取 `user`/`assistant` 纯文本轮次，过滤 `system`、`toolResult`、`custom_message` 等噪声。
   - 在 `src/capture.py` 新增 `--pi-sessions-root`（默认 `~/.pi/agent/sessions`），支持增量扫描 Pi 历史会话入库。

## 快速挂载到 Pi

```powershell
New-Item -ItemType SymbolicLink -Path "$env:USERPROFILE\.pi\agent\extensions\recall-hook.ts" -Target "D:\Tookit\Project\Pi-RecallHook\extensions\recall-hook.ts" -Force
```

挂载后在 Pi 中执行 `/reload` 即可生效。

## 常用命令

只读预演采集 Pi 会话：

```powershell
python "D:\Tookit\Project\Pi-RecallHook\src\capture.py" --config "D:\Tookit\Project\Pi-RecallHook\config.toml" --db "D:\ClaudecodeMem\main\data\mem.db" --dry-run --projects-root "N:\__nonexistent__"
```

正式采集 Claude + Pi 会话入库：

```powershell
python "D:\Tookit\Project\Pi-RecallHook\src\capture.py" --config "D:\Tookit\Project\Pi-RecallHook\config.toml" --db "D:\ClaudecodeMem\main\data\mem.db"
```

## 目录说明

- `extensions/recall-hook.ts`：Pi Extension 入口（含 `/embed [status|start]` 状态检查与拉起命令）
- `src/`：记忆检索、注入、采集与管理核心（含 `hook_inject.py`、`capture.py`、`memlib/transcript.py`）
- `scripts/`、`tests/`、`docs/`：辅助脚本、测试与设计文档
- `config.toml`、`requirements.txt`：配置文件与 Python 依赖（运行期目录 `data/`、`models/`、`logs/` 与 `_pi_hook.log` 不纳入版本控制）

## 许可证

本项目继承上游 [Claudecode-RecallHook](https://github.com/Moebius1453/Claudecode-RecallHook)，基于 Apache License 2.0 协议开源，详见 [LICENSE](LICENSE)。第三方模型与运行时遵循各自许可证。
