import { spawn } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { Type } from "@earendil-works/pi-ai";
import { defineTool, type ExtensionAPI } from "@earendil-works/pi-coding-agent";

const RECALL_DIR = "D:\\Tookit\\Project\\Pi-RecallHook";
const MEM_MAIN_DIR = "D:\\ClaudecodeMem\\main";
const HOOK_SCRIPT = path.join(RECALL_DIR, "src", "hook_inject.py");
const CONFIG_PATH = path.join(RECALL_DIR, "config.toml");
const DB_PATH = path.join(MEM_MAIN_DIR, "data", "mem.db");
const MEMORY_MD_PATH = "C:\\Users\\Moebius\\.claude\\projects\\C--Users-Moebius\\memory\\MEMORY.md";
const LOG_PATH = path.join(RECALL_DIR, "_pi_hook.log");
const PYTHON_EXE = "python";
const HARD_TIMEOUT_MS = 3500;

function appendLog(event: string, status: string, elapsedMs: number, detail = ""): void {
	const ts = new Date().toISOString().replace("T", " ").slice(0, 19);
	const line = detail
		? `${ts}\t${event}\t${status}\t${elapsedMs}ms\t${detail}\n`
		: `${ts}\t${event}\t${status}\t${elapsedMs}ms\n`;
	try {
		fs.appendFileSync(LOG_PATH, line, "utf-8");
	} catch {
		// 日志写入失败不应影响主流程
	}
}

function runHookInject(
	payload: { prompt: string; session_id?: string; cwd?: string },
	extraArgs: string[] = [],
	timeoutMs = HARD_TIMEOUT_MS,
): Promise<{ context: string; status: string; elapsedMs: number }> {
	const startedAt = Date.now();
	return new Promise((resolve) => {
		if (!fs.existsSync(HOOK_SCRIPT) || !fs.existsSync(DB_PATH)) {
			resolve({ context: "", status: "missing_file", elapsedMs: Date.now() - startedAt });
			return;
		}

		const args = [HOOK_SCRIPT, "--config", CONFIG_PATH, "--db", DB_PATH, ...extraArgs];
		let stdout = "";
		let settled = false;

		const child = spawn(PYTHON_EXE, args, {
			cwd: MEM_MAIN_DIR,
			stdio: ["pipe", "pipe", "ignore"],
			windowsHide: true,
		});

		const finish = (context: string, status: string) => {
			if (settled) return;
			settled = true;
			clearTimeout(timer);
			resolve({ context, status, elapsedMs: Date.now() - startedAt });
		};

		const timer = setTimeout(() => {
			try {
				child.kill();
			} catch {
				// 忽略进程终止错误
			}
			finish("", "timeout");
		}, timeoutMs);

		child.stdout.setEncoding("utf-8");
		child.stdout.on("data", (chunk: string) => {
			stdout += chunk;
		});

		child.on("error", () => {
			finish("", "spawn_error");
		});

		child.on("close", (code) => {
			const trimmed = stdout.trim();
			if (!trimmed) {
				finish("", code === 0 ? "empty" : `exit_${code ?? "unknown"}`);
				return;
			}
			try {
				const parsed = JSON.parse(trimmed);
				const ctx = parsed?.hookSpecificOutput?.additionalContext;
				if (typeof ctx === "string" && ctx.trim()) {
					finish(ctx.trim(), "hit");
				} else {
					finish("", "no_context");
				}
			} catch {
				finish("", "invalid_json");
			}
		});

		try {
			child.stdin.write(JSON.stringify(payload), "utf-8");
			child.stdin.end();
		} catch {
			finish("", "stdin_error");
		}
	});
}

const recallMemoryTool = defineTool({
	name: "recall_memory",
	label: "Recall Memory",
	description:
		"Search the shared long-term memory database (mem.db) for relevant memory card pointers when you need historical project decisions, preferences, or context not in the current conversation.",
	parameters: Type.Object({
		query: Type.String({ description: "Topic, project name, or keywords to search in memory" }),
	}),
	async execute(_toolCallId, params, _signal, _onUpdate, ctx) {
		const res = await runHookInject(
			{ prompt: params.query, cwd: ctx.cwd },
			["--no-log"],
			5000,
		);
		appendLog("recall_memory", res.status, res.elapsedMs);
		if (!res.context) {
			return {
				content: [{ type: "text", text: `No matching memory pointers found (status=${res.status}).` }],
				details: { status: res.status, elapsedMs: res.elapsedMs },
			};
		}
		return {
			content: [{ type: "text", text: res.context }],
			details: { status: res.status, elapsedMs: res.elapsedMs },
		};
	},
});

export default function (pi: ExtensionAPI) {
	pi.registerTool(recallMemoryTool);

	pi.on("before_agent_start", async (event, ctx) => {
		// 1. 通过 systemPromptOptions.sections 注入共享 MEMORY.md（仅行为规矩与 always 档，截断近期项目清单以保持轻量）
		try {
			if (fs.existsSync(MEMORY_MD_PATH)) {
				const rawMemory = fs.readFileSync(MEMORY_MD_PATH, "utf-8");
				const cutoffIdx = rawMemory.indexOf("## 近期项目");
				const slimMemory = (cutoffIdx > 0 ? rawMemory.slice(0, cutoffIdx) : rawMemory).trim();
				if (slimMemory) {
					event.systemPromptOptions.sections["shared-memory"] =
						`<shared-memory path="${MEMORY_MD_PATH}">\n${slimMemory}\n\n（注：## 近期项目 清单已拆分至同目录 recent-projects.md，按需使用 read 或 recall_memory 检索。）\n</shared-memory>`;
				}
			}
		} catch (err) {
			appendLog("memory_md", "read_error", 0, String(err));
		}

		// 2. 仅针对真实用户输入触发动态记忆检索
		if (event.messageType !== "user" || !event.prompt || !event.prompt.trim()) {
			return;
		}

		const sessionId = ctx.sessionManager.getSessionId();
		const res = await runHookInject({
			prompt: event.prompt,
			session_id: sessionId,
			cwd: ctx.cwd,
		});
		appendLog("before_agent_start", res.status, res.elapsedMs);

		if (res.context) {
			return {
				message: {
					customType: "recall-hook",
					content: res.context,
					display: false,
				},
			};
		}
	});
}
