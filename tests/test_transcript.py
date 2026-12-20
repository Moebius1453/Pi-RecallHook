"""transcript.py 的测试：jsonl → 纯文本轮次。

这一层全是"哪些行算人说的话"的判断，规则错一个就会把工具输出或 harness 噪声
喂给模型，而且**症状是静默的**（候选卡质量变差，但看不出是哪一步漏的）。
所以每条规则都单独钉住。

夹具用合成 jsonl，形状照抄真实文件（字段名与嵌套结构一致）。
"""

import json
import pathlib
import sys
import tempfile

MAIN = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(MAIN / "src"))

from memlib import transcript

results = []


def check(name, condition, detail=""):
    results.append((name, bool(condition), detail))
    print(("PASS " if condition else "FAIL ") + name + (f"  {detail}" if detail else ""))


def line(**kwargs) -> bytes:
    return (json.dumps(kwargs, ensure_ascii=False) + "\n").encode("utf-8")


tmp = pathlib.Path(tempfile.mkdtemp())


def write_jsonl(name: str, rows: list[bytes]) -> pathlib.Path:
    path = tmp / name
    path.write_bytes(b"".join(rows))
    return path


# ---- T1 只认 user / assistant ----
src = write_jsonl(
    "types.jsonl",
    [
        line(
            type="user",
            sessionId="s1",
            timestamp="t1",
            uuid="u1",
            message={"role": "user", "content": "真实发言"},
        ),
        line(
            type="attachment",
            sessionId="s1",
            attachment={
                "type": "hook_additional_context",
                "content": ["[记忆索引] memory/xxx.md — 我们自己注入的块"],
            },
        ),
        line(type="ai-title", sessionId="s1", title="标题"),
        line(type="mode", sessionId="s1"),
        line(type="system", sessionId="s1", content="系统提示"),
        line(
            type="assistant",
            sessionId="s1",
            timestamp="t2",
            uuid="u2",
            message={"role": "assistant", "content": [{"type": "text", "text": "助手发言"}]},
        ),
    ],
)
turns, consumed, stats = transcript.scan(src)
check("T1a 只抽出 user + assistant 两条", len(turns) == 2, [t.role for t in turns])
check(
    "T1b 注入块（attachment 行）进不来 —— 回声环天然被挡",
    all("记忆索引" not in t.text for t in turns),
)
check("T1c 其余 type 计入 skipped_type", stats.skipped_type == 4, stats.skipped_type)
check("T1d 偏移等于文件大小", consumed == src.stat().st_size)

# ---- T2 content 列表：只取 text 块 ----
src = write_jsonl(
    "blocks.jsonl",
    [
        line(
            type="assistant",
            sessionId="s2",
            message={
                "role": "assistant",
                "content": [
                    {"type": "thinking", "thinking": "内部思考不该记"},
                    {"type": "text", "text": "看得见的话"},
                    {"type": "tool_use", "name": "Bash", "input": {"command": "rm -rf /"}},
                ],
            },
        ),
        line(
            type="user",
            sessionId="s2",
            message={
                "role": "user",
                "content": [
                    {"type": "tool_result", "content": "工具输出不该记"},
                ],
            },
        ),
        line(
            type="user",
            sessionId="s2",
            message={
                "role": "user",
                "content": [
                    {"type": "document", "source": {"type": "base64", "data": "JVBERi0xLjQ"}},
                ],
            },
        ),
    ],
)
turns, _, stats = transcript.scan(src)
check(
    "T2a 只留下 text 块那一条",
    len(turns) == 1 and turns[0].text == "看得见的话",
    [t.text[:20] for t in turns],
)
check(
    "T2b thinking / tool_use / tool_result 全丢",
    all(k not in turns[0].text for k in ("内部思考", "rm -rf", "工具输出")),
)
check("T2c base64 document 没进来", stats.skipped_noise >= 2, stats.skipped_noise)

# ---- T3 sidechain / isMeta ----
src = write_jsonl(
    "flags.jsonl",
    [
        line(
            type="user",
            sessionId="s3",
            isSidechain=True,
            message={"role": "user", "content": "子 agent 的话"},
        ),
        line(
            type="user", sessionId="s3", isMeta=True, message={"role": "user", "content": "元信息"}
        ),
        line(type="user", sessionId="s3", message={"role": "user", "content": "正常"}),
    ],
)
turns, _, stats = transcript.scan(src)
check(
    "T3a sidechain 默认不收", len(turns) == 1 and turns[0].text == "正常", [t.text for t in turns]
)
check("T3b isMeta 不收", stats.skipped_meta == 1, stats.skipped_meta)
turns_side, _, _ = transcript.scan(src, include_sidechain=True)
check("T3c 开关打开才收 sidechain", len(turns_side) == 2, len(turns_side))

# ---- T4 噪声前缀（全部来自实测） ----
NOISY = [
    "[Request interrupted by user for tool use]",
    "<task-notification>\n<task-id>x</task-id>\n…",
    "<ide_opened_file>The user opened the file d:\\x.py</ide_opened_file>",
    "<ide_selection>选中的代码</ide_selection>",
    "This session is being continued from a previous conversation that ran out of…",
    "<command-message>init</command-message>",
    "   ",
]
src = write_jsonl(
    "noise.jsonl",
    [line(type="user", sessionId="s4", message={"role": "user", "content": text}) for text in NOISY]
    + [
        line(
            type="user",
            sessionId="s4",
            message={"role": "user", "content": "root@romulus:~# ls\nroot@romulus:~# 这才前四十啊"},
        ),
    ],
)
turns, _, stats = transcript.scan(src)
check("T4a 噪声全部被滤", len(turns) == 1, [t.text[:30] for t in turns])
check(
    "T4b 粘贴的终端输出**不**被误伤（实测过是真人发言）",
    turns[0].text.startswith("root@romulus"),
    turns[0].text[:30],
)
check("T4c 噪声计数对得上", stats.skipped_noise == len(NOISY), stats.skipped_noise)

# ---- T5 超长截断 ----
long_text = "头" * 5000 + "中间内容" + "尾" * 5000
src = write_jsonl(
    "long.jsonl",
    [
        line(type="user", sessionId="s5", message={"role": "user", "content": long_text}),
    ],
)
turns, _, _ = transcript.scan(src, max_text_chars=8000)
check("T5a 超长被截", len(turns[0].text) < len(long_text), len(turns[0].text))
check("T5b 头尾都保留", turns[0].text.startswith("头头") and turns[0].text.endswith("尾尾"))
check(
    "T5c 中间标注了省略多少字（不能伪装成完整的话）",
    "中间省略" in turns[0].text,
    turns[0].text[len(turns[0].text) // 2 - 20 :][:60],
)
short, was = transcript.truncate("短短的", 8000)
check("T5d 不超限就不动", short == "短短的" and was is False)

# ---- T6 字节增量 + 半截行 ----
src = write_jsonl(
    "incr.jsonl",
    [
        line(type="user", sessionId="s6", message={"role": "user", "content": "第一句"}),
    ],
)
first, offset, _ = transcript.scan(src)
check("T6a 第一轮抽到 1 条", len(first) == 1, len(first))

with src.open("ab") as handle:
    handle.write(line(type="user", sessionId="s6", message={"role": "user", "content": "第二句"}))
second, offset2, _ = transcript.scan(src, offset)
check(
    "T6b 增量只读到新增的那条",
    len(second) == 1 and second[0].text == "第二句",
    [t.text for t in second],
)
check("T6c 偏移前进到文件末尾", offset2 == src.stat().st_size, offset2)

# 半截行：写入一个没有换行结尾的行，不能被消费
with src.open("ab") as handle:
    handle.write(
        json.dumps(
            {
                "type": "user",
                "sessionId": "s6",
                "message": {"role": "user", "content": "写到一半"},
            },
            ensure_ascii=False,
        ).encode("utf-8")
    )
third, offset3, _ = transcript.scan(src, offset2)
check("T6d 半截行不被解析", len(third) == 0, [t.text for t in third])
check("T6e 偏移停在半截行之前（下次还能读到）", offset3 == offset2, f"{offset3} vs {offset2}")

# ---- T7 hash 稳定性 ----
same = [
    transcript.extract_turns(
        {"type": "user", "sessionId": "s", "message": {"content": "同样的文本"}}, "x"
    )[0][0],
    transcript.extract_turns(
        {"type": "user", "sessionId": "s", "message": {"content": "同样的文本"}}, "y"
    )[0][0],
]
check("T7a 同样文本 hash 相同（去重靠它）", same[0].text_hash == same[1].text_hash)
check(
    "T7b 不同文本 hash 不同",
    same[0].text_hash
    != transcript.extract_turns({"type": "user", "message": {"content": "别的"}}, "x")[0][
        0
    ].text_hash,
)

# ---- T8 真实语料冒烟（本机有就跑，没有就跳过） ----
real_root = pathlib.Path.home() / ".claude" / "projects"
real = sorted(real_root.rglob("*.jsonl"), key=lambda p: p.stat().st_size, reverse=True)
if real:
    turns, consumed, stats = transcript.scan(real[0])
    check("T8a 真实 jsonl 能解析出轮次", stats.turns > 0, f"{stats.turns} 轮")
    check("T8b 真实文件没有坏 JSON", stats.bad_json == 0, stats.bad_json)
    check("T8c 真实文件抽出的都不是噪声开头", all(not transcript.is_noise(t.text) for t in turns))
else:
    check("T8 本机无 jsonl，跳过", True, "跳过")

passed = sum(1 for _, ok, _ in results if ok)
print(f"\n{passed}/{len(results)} 通过")
sys.exit(0 if passed == len(results) else 1)
