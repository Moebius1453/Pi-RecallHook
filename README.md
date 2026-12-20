# Pi-RecallHook

`Pi-RecallHook` 是 [Claudecode-RecallHook](https://github.com/Moebius1453/Claudecode-RecallHook) 的 Pi 适配版本仓库（本机原版位于 `D:\ClaudecodeMem\main`）。

本项目在保留原版 SQLite 记忆检索核心（多路召回、RRF 融合、注入防抖与日志）的基础上，面向 Pi（`@earendil-works/pi-coding-agent`）进行扩展与采集层适配，实现与 Claude Code 共用同一套长期记忆体系。

## 与原仓库的关系

- 上游原版：`Moebius1453/Claudecode-RecallHook`（面向 Claude Code 的 `UserPromptSubmit` hook 与 `~/.claude/projects/*.jsonl` 平面会话记录）
- 当前分支仓库：`Moebius1453/Pi-RecallHook`（面向 Pi Extension 与 `~/.pi/agent/sessions/**/*.jsonl` 树形会话记录）
- 数据关系：核心检索与 SQLite schema 保持兼容，不破坏原版数据结构。

## Pi 适配计划（待开发）

1. **注入适配（Pi Extension）**：
   - 监听 `before_agent_start`，调用 `src/hook_inject.py` 获取记忆指针，通过 `display: false` 的上下文消息注入本轮对话。
   - 在 `before_agent_start` 中通过 `systemPromptOptions.sections` 挂载常驻记忆文件 `MEMORY.md`，保持双端“同一个体”一致性。
2. **采集适配（`src/capture.py`）**：
   - 新增对 `~/.pi/agent/sessions/<cwd-slug>/*.jsonl` 树形会话文件（`id` / `parentId` 分支结构及 `compaction` 节点）的只读解析，按当前活跃分支提取 `(user, assistant)` 轮次写入 `turns` 表。

## 目录说明

- `src/`：核心检索、建库、注入、采集与管理脚本（从 `D:\ClaudecodeMem\main` 迁入）
- `scripts/`、`tests/`、`docs/`：辅助脚本、测试与设计文档
- `config.toml`、`requirements.txt`：配置文件与 Python 依赖（运行期大体积目录 `data/`、`models/`、`logs/` 不纳入版本控制）
