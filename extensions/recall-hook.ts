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
const HEALTH_URL = "http://127.0.0.1:8765/health";
const SERVICES_STATE_PATH = path.join(MEM_MAIN_DIR, "data", "services.json");
const PI_HOOK_EVENTS_PATH = path.join(RECALL_DIR, "logs", "hook_events.jsonl");
const PYTHON_EXE = "python";
const HARD_TIMEOUT_MS = 3500;

async function checkEmbedHealth(
	timeoutMs = 1500,
): Promise<{ ok: boolean; latencyMs: number; detail: string }> {
	const startedAt = Date.now();
	const controller = new AbortController();
	const timer = setTimeout(() => controller.abort(), timeoutMs);
	try {
		const res = await fetch(HEALTH_URL, { signal: controller.signal });
		const latencyMs = Date.now() - startedAt;
		return { ok: res.ok, latencyMs, detail: `HTTP ${res.status}` };
	} catch (err) {
		const latencyMs = Date.now() - startedAt;
		const msg = err instanceof Error ? err.message : String(err);
		return { ok: false, latencyMs, detail: msg };
	} finally {
		clearTimeout(timer);
	}
}

function readRecordedEmbedPid(): string {
	try {
		if (!fs.existsSync(SERVICES_STATE_PATH)) return "无";
		const data = JSON.parse(fs.readFileSync(SERVICES_STATE_PATH, "utf-8"));
		return data?.embed ? String(data.embed) : "无";
	} catch {
		return "读取失败";
	}
}

function summarizeRecentHookEvents(limit = 20): string {
	try {
		if (!fs.existsSync(PI_HOOK_EVENTS_PATH)) return "无 Pi hook 事件日志";
		const lines = fs
			.readFileSync(PI_HOOK_EVENTS_PATH, "utf-8")
			.split(/\r?\n/)
			.filter((l) => l.trim());
		const slice = lines.slice(-limit);
		if (slice.length === 0) return "Pi hook 事件日志为空";
		let emitted = 0;
		let vector = 0;
		let tfidf = 0;
		let latencySum = 0;
		let latencyCount = 0;
		let lastTs = "";
		for (const line of slice) {
			const row = JSON.parse(line);
			if (row.outcome === "emitted") emitted += 1;
			const pathUsed = String(row.path_used ?? "");
			if (pathUsed.includes("vector")) vector += 1;
			if (pathUsed.includes("tfidf")) tfidf += 1;
			if (typeof row.latency_ms === "number") {
				latencySum += row.latency_ms;
				latencyCount += 1;
			}
			if (typeof row.ts === "string") lastTs = row.ts;
		}
		const avgMs = latencyCount > 0 ? Math.round(latencySum / latencyCount) : 0;
		return `最近 ${slice.length} 次: 注入 ${emitted} | vector ${vector} | tfidf ${tfidf} | avg ${avgMs}ms | 最新 ${lastTs}`;
	} catch (err) {
		return `日志读取失败: ${err instanceof Error ? err.message : String(err)}`;
	}
}

function startEmbedService(timeoutMs = 30000): Promise<{ ok: boolean; output: string }> {
	return new Promise((resolve) => {
		const servicesScript = path.join(MEM_MAIN_DIR, "src", "services.py");
		if (!fs.existsSync(servicesScript)) {
			resolve({ ok: false, output: `找不到 ${servicesScript}` });
			return;
		}
		let out = "";
		let settled = false;
		const child = spawn(PYTHON_EXE, [servicesScript, "start", "--only", "embed", "--wait", "20"], {
			cwd: MEM_MAIN_DIR,
			stdio: ["ignore", "pipe", "pipe"],
			windowsHide: true,
		});
		const done = (ok: boolean, output: string) => {
			if (settled) return;
			settled = true;
			clearTimeout(timer);
			resolve({ ok, output: output.trim() });
		};
		const timer = setTimeout(() => {
			try {
				child.kill();
			} catch {
				// 忽略进程终止错误
			}
			done(false, out || "启动超时");
		}, timeoutMs);
		child.stdout.setEncoding("utf-8");
		child.stdout.on("data", (c: string) => {
			out += c;
		});
		child.stderr.setEncoding("utf-8");
		child.stderr.on("data", (c: string) => {
			out += c;
		});
		child.on("error", (err) => done(false, err.message));
		child.on("close", (code) => done(code === 0, out || `exit=${code ?? "unknown"}`));
	});
}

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
		const res = await runHookInject({ prompt: params.query, cwd: ctx.cwd }, ["--no-log"], 5000);
		appendLog("recall_memory", res.status, res.elapsedMs);
		if (!res.context) {
			return {
				content: [
					{ type: "text", text: `No matching memory pointers found (status=${res.status}).` },
				],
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

	pi.registerCommand("embed", {
		description: "查看或拉起本地 8765 嵌入服务 (/embed [status|start])",
		handler: async (args, ctx) => {
			const action = String(args || "status")
				.trim()
				.toLowerCase();
			if (action === "start") {
				const before = await checkEmbedHealth();
				if (before.ok) {
					ctx.ui.notify(
						`embed 8765 已在线 (${before.latencyMs}ms, PID=${readRecordedEmbedPid()})`,
						"info",
					);
					return;
				}
				const started = await startEmbedService();
				const after = await checkEmbedHealth();
				if (after.ok) {
					ctx.ui.notify(
						`embed 8765 已启动并就绪 (${after.latencyMs}ms, PID=${readRecordedEmbedPid()})`,
						"info",
					);
				} else {
					ctx.ui.notify(`embed 8765 启动后仍未就绪: ${after.detail}\n${started.output}`, "warning");
				}
				return;
			}

			const health = await checkEmbedHealth();
			const pid = readRecordedEmbedPid();
			const recent = summarizeRecentHookEvents(20);
			const statusLine = health.ok
				? `embed 8765: 在线 (${health.latencyMs}ms, ${health.detail}, 记录PID=${pid})`
				: `embed 8765: 离线 (${health.latencyMs}ms, ${health.detail}, 记录PID=${pid}) — 用 /embed start 拉起`;
			ctx.ui.notify(`${statusLine}\n${recent}`, health.ok ? "info" : "warning");
		},
	});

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
