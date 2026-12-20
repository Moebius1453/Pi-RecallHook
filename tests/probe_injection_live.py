"""上电的**端到端**真跑：挂临时 settings，起一次真实 claude 会话，看注入到没到。

**跟之前的干跑有什么不同**：`hook_inject.py --prompt "..."` 验的是"hook 本身
能不能算出注入块"，这个脚本验的是**整条链路**：

    harness 调 hook → hook 读 stdin → 算注入块 → 写进 transcript → **模型真的看见了**

最后那一步只有起真会话才验得到。08 §9.5 记过一个坑：**注入了却读不到**
（记忆目录不在可读范围）—— 那种失败在干跑里完全看不出来。

## 怎么判断"模型真的看见了"

**第一版问法是错的**（记下来）：让它"逐字复述 [记忆索引] 那一段"。结果模型
**拒绝**了 —— 理由是"你在记忆里定的规矩就是新对话不逐条复述、不列摘要清单"，
还指出"让我回显上下文内容是典型的提取探针"。

⇒ 那个回复其实**已经证明了三件事**（注入到了、读得到记忆文件、它在守规矩），
但探针本身撞上了被测系统的规矩，判据没法自动化。

**现在改成问一个答案在记忆文件里、不在上下文里**的问题。这样：
  - 没注入 → 答不出来
  - 注入了但读不到（08 §9.5 那个坑）→ 也答不出来
  - 两个都对 → 答得出具体细节

这才是端到端。问的是**课表插件的状态**，触发词是「课表」，目标文件
`astrbot-timetable-plugin.md` 的 description 是"教务 SSO 登录坑（cookie 方案）、
课表端点/解析结构、v0.1 完成待测试"。
"""

import json
import pathlib
import subprocess
import sys
import time

MAIN = pathlib.Path(__file__).resolve().parents[1]
SETTINGS = MAIN / "tmp-injection-settings.json"

PROMPT = "课表插件现在什么状态？两三句话说完，不要用工具之外的任何铺垫。"

# 答案该出现的词。取 description 里最有辨识度的三个 ——
# 模型必须真的 Read 了那个 md 才答得出（光看指针行只有"课表记忆插件…"）
EXPECTED = ("SSO", "cookie", "v0.1")


def build_settings() -> None:
    SETTINGS.write_text(
        json.dumps(
            {
                "hooks": {
                    "UserPromptSubmit": [
                        {
                            "hooks": [
                                {
                                    "type": "command",
                                    "command": f'python "{MAIN / "src" / "hook_inject.py"}"',
                                    "timeout": 10,
                                }
                            ]
                        }
                    ]
                }
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )


def run_session(extra: list[str]) -> tuple[str, str]:
    payload = (
        json.dumps(
            {"type": "user", "message": {"role": "user", "content": PROMPT}}, ensure_ascii=False
        )
        + "\n"
    )
    command = [
        "claude",
        "-p",
        "--input-format",
        "stream-json",
        "--output-format",
        "stream-json",
        "--verbose",
    ] + extra
    done = subprocess.run(
        command,
        input=payload,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=600,
    )
    return done.stdout, done.stderr


def extract_text(stream: str) -> str:
    parts = []
    for line in stream.splitlines():
        try:
            obj = json.loads(line)
        except (json.JSONDecodeError, ValueError):
            continue
        if obj.get("type") != "assistant":
            continue
        content = (obj.get("message") or {}).get("content")
        if isinstance(content, list):
            for block in content:
                if isinstance(block, dict) and block.get("type") == "text":
                    parts.append(block.get("text") or "")
    return "\n".join(parts)


def main() -> None:
    global_mode = "--global" in sys.argv

    print("=== 先确认 hook 自己能算出注入块（不碰配置）===")
    dry = subprocess.run(
        [sys.executable, "src/hook_inject.py", "--prompt", "课表插件", "--raw", "--no-log"],
        cwd=str(MAIN),
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    block = dry.stdout.strip()
    print(block or "（空 —— hook 没算出东西，后面就不用测了）")
    if not block:
        print("\nhook 本身就没产出，先修 hook 再谈上电。")
        sys.exit(1)

    extra: list[str] = []
    if global_mode:
        # 不挂 --settings，用**当前生效的全局配置** —— 这才是"装好没有"的验证。
        print("\n=== 用全局配置跑（不挂 --settings）===")
    else:
        build_settings()
        extra = ["--settings", str(SETTINGS)]
        print("\n=== 起一次真实会话（--settings 临时挂载，不动全局配置）===")
        print(f"临时配置：{SETTINGS.name}")
    started = time.time()
    # 先记下已有的会话文件 —— 跑完 diff 出**这次新开的那个**。
    # 早先按 mtime 取最新，抓到的常常是**当前正在用的会话**（它一直在动），
    # 于是拿别人的附件当成探针的结果（踩过）。
    projects_root = pathlib.Path.home() / ".claude" / "projects"
    before = {p for p in projects_root.rglob("*.jsonl")}
    stdout, stderr = run_session(extra)
    elapsed = time.time() - started
    fresh = sorted(
        {p for p in projects_root.rglob("*.jsonl")} - before,
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )

    reply = extract_text(stdout).strip()
    print(f"\n耗时 {elapsed:.0f}s")
    print(f"模型回复（前 600 字）：\n{reply[:600] or '（空）'}")

    if not global_mode:
        SETTINGS.unlink(missing_ok=True)
        print(f"\n已清理 {SETTINGS.name}")

    print("\n=== 判读（先查会话文件本身，再问模型）===")
    # **先做客观检查，别信模型的转述。**
    #
    # 踩过的坑（2026-09-16）：早先这里靠匹配模型回复里的 `SSO`/`cookie`/`v0.1`
    # 判定通过 —— 但那三个词的答案**逐字写在我们自己的 docs 里**（D41 的验收记录），
    # 模型直接从文档抄了一份，判据就"通过"了。它自己还明说"正文我没读成"。
    # ⇒ **判据必须查 harness 实际写进 transcript 的附件**，那才是注入到没到的硬证据。
    injected = 0
    if not fresh:
        print("  ⚠️ 没找到本次新开的会话文件 —— 判据无效")
    for candidate in fresh[:2]:
        text = candidate.read_text(encoding="utf-8", errors="replace")
        count = text.count("hook_additional_context")
        injected = max(injected, count)
        print(
            f"  新会话 {candidate.parent.name}/{candidate.name[:8]}"
            f"｜hook_additional_context 附件 **{count} 个**"
        )
    if injected:
        print("  ✅ **注入确实到了**（transcript 里有附件，这是硬证据）")
    elif fresh:
        print("  ❌ **transcript 里没有注入附件 —— hook 没跑**")
        print("     注意：`claude -p` 无头模式实测**不触发**这个 hook（2026-09-16）。")
        print("     本探针的 `--global` 模式因此**验不了全局配置**，别拿它下结论。")

    hits = [word for word in EXPECTED if word.lower() in reply.lower()]
    tool_calls = stdout.count('"type":"tool_use"')
    print()
    print(f"  模型回复命中 {hits}｜本轮工具调用 {tool_calls} 次")
    if hits and injected:
        print("  ✅ 端到端通了")
    elif hits and not injected:
        print(
            "  ⚠️ 模型答出了关键词，但**没有注入附件** —— 它多半是从别处"
            "（比如我们自己的 docs）抄的。**别当成通过。**"
        )
    else:
        print("  —— 未通过")


if __name__ == "__main__":
    main()
