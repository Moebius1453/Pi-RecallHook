"""T1 实验：尾部附加的注入，到底动没动前缀缓存？

问题：我们的 hook 把记忆指针**追加**在当轮用户消息上。追加不该破坏前缀缓存，
但之前用 `--resume` 测到 turn2 的 cache_read 掉、input 涨到 6560。那可能是
新进程重建上下文的产物，而不是注入的锅。

方法：同一个进程里连跑 3 轮（stream-json），跑两组对照：
    A 组：不挂 hook
    B 组：挂 hook（--settings 临时文件，不动全局配置）
两组用同样的 prompt。看第 2、3 轮的 input_tokens（= 未命中缓存的全价 token）
和 cache_read 怎么走。

判据：
    注入没破坏前缀  → B 组第 2/3 轮 input 只比 A 组多出**注入块本身**的字数（几百 token 量级）
    注入破坏了前缀  → B 组 input 出现数量级跳变（几千以上）
"""

import json
import pathlib
import subprocess

MAIN = pathlib.Path(__file__).resolve().parents[1]
SETTINGS = MAIN / "tmp-hook-settings.json"

PROMPTS = [
    "课表插件 —— 只回复 A 这一个字母，不要使用任何工具",
    "WSL 迁移 —— 只回复 B 这一个字母，不要使用任何工具",
    "水印工具 —— 只回复 C 这一个字母，不要使用任何工具",
]

SETTINGS.write_text(
    json.dumps(
        {
            "hooks": {
                "UserPromptSubmit": [
                    {
                        "hooks": [
                            {
                                "type": "command",
                                "command": f'python "{MAIN / "src" / "hook_inject.py"}" --no-log',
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


def run_session(with_hook: bool):
    payload = (
        "\n".join(
            json.dumps(
                {"type": "user", "message": {"role": "user", "content": prompt}}, ensure_ascii=False
            )
            for prompt in PROMPTS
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
    ]
    if with_hook:
        command += ["--settings", str(SETTINGS)]
    done = subprocess.run(
        command, input=payload, capture_output=True, text=True, encoding="utf-8", timeout=900
    )
    if done.returncode != 0:
        print("  运行失败:", done.stderr[:400])
        return []
    return parse_turns(done.stdout)


def parse_turns(stream: str) -> list[dict]:
    # 按轮分段：stream-json 不吐 user 事件，但**每轮开头有一个 system:init**。
    # 轮内还会夹一堆 system:thinking_tokens —— 它们 subtype 不是 init，会被下面挡掉。
    # 一次用户输入可能触发多次 API 调用（工具循环），所以逐行比会错位；
    # 只取每轮的**第一次**调用 —— 那一次才付"未命中缓存"的账。
    turns: list[dict] = []
    awaiting_first = False
    for line in stream.splitlines():
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        kind = obj.get("type")
        if kind == "system" and obj.get("subtype") == "init":
            awaiting_first = True
            continue
        if kind != "assistant" or not awaiting_first:
            continue
        usage = (obj.get("message") or {}).get("usage") or {}
        if not usage:
            continue
        turns.append(
            {
                "input": usage.get("input_tokens", 0),
                "cache_read": usage.get("cache_read_input_tokens", 0),
            }
        )
        awaiting_first = False
    return turns


def report(label: str, turns: list[dict]) -> list[dict]:
    print(f"\n=== {label} ===")
    if not turns:
        print("  无数据")
        return turns
    print(
        "  {:<6} {:>9} {:>12} {:>10}   {}".format(
            "轮次", "input", "cache_read", "总计", "(每轮首次调用)"
        )
    )
    for index, turn in enumerate(turns, 1):
        print(
            "  {:<6} {:>9} {:>12} {:>10}".format(
                index, turn["input"], turn["cache_read"], turn["input"] + turn["cache_read"]
            )
        )
    return turns


print("连跑 3 轮的连续会话（同进程）。input = 未命中缓存、按全价计费的部分。")
base = report("A 组：不挂 hook", run_session(False))
hooked = report("B 组：挂 hook（尾部附加注入）", run_session(True))

SETTINGS.unlink(missing_ok=True)

if len(base) >= 2 and len(hooked) >= 2:
    print()
    print("=== 判读 ===")
    for index in range(1, min(len(base), len(hooked))):
        # 看总上下文（input + cache_read），单看 input 会漏掉被缓存的那部分
        total_a = base[index]["input"] + base[index]["cache_read"]
        total_b = hooked[index]["input"] + hooked[index]["cache_read"]
        delta = total_b - total_a
        flag = "★前缀被破坏" if delta > 3000 else "缓存安全（差额应≈一块注入的大小）"
        print(
            f"  第 {index + 1} 轮：A 总计={total_a}  B 总计={total_b}"
            f"  差 {delta:+d} token  → {flag}"
        )
