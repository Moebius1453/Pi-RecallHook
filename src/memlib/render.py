"""把 Candidate 渲染成注入块（04 §5.3）。纯函数：同输入必同输出，不碰 DB 写。

I3 的用处在这里兑现 —— 渲染层只吃 Candidate，不再查库。
"""

import re
import sqlite3
from collections import Counter
from dataclasses import dataclass

from . import corpus, store
from .retrieve import Candidate

# 块的首尾标记。**必须成对**：只有开头就剥不干净，而"剥掉旧注入"是回声环防护
# （08 §10.1-T2）和将来任何清理动作的前提。首标记同时也是 hook 的自我保护依据
# （prompt 里已有它 = 历史重放，跳过注入）。
MARKER_OPEN = "[记忆索引]"
MARKER_CLOSE = "[/记忆索引]"
_BLOCK_RE = re.compile(re.escape(MARKER_OPEN) + r".*?" + re.escape(MARKER_CLOSE), re.S)


@dataclass(frozen=True)
class Budgets:
    max_lines: int
    max_line_chars: int
    max_chars: int
    tier_lines: dict

    def lines_for(self, tier: str) -> int:
        return self.tier_lines.get(tier, 0)


def load_budgets(connection: sqlite3.Connection) -> Budgets:
    def number(key: str, fallback: int) -> int:
        return int(store.get_meta(connection, key, str(fallback)))

    return Budgets(
        max_lines=number("injection_max_lines", 5),
        max_line_chars=number("injection_max_line_chars", 60),
        max_chars=number("injection_max_chars", 345),
        tier_lines={
            "warm": number("inject_warm_lines", 5),
            "resting": number("inject_resting_lines", 2),
            # always 走 MEMORY.md 文件本体，不经 hook（04 §6）；archived 不自动注入。
            "always": 0,
            "archived": 0,
        },
    )


def label_for(path: str, config: dict) -> str:
    """绝对路径 -> 注入块里的短标签，如 memory/eda-mcp-pitfalls.md。"""
    from pathlib import Path

    target = Path(path)
    for root in corpus.enabled_roots(config):
        root_path = Path(root["path"])
        try:
            relative = target.relative_to(root_path)
        except ValueError:
            continue
        return f"{root.get('label', root_path.name)}/{relative.as_posix()}"
    return target.name


def build_header(config: dict) -> str:
    """表头必须给出根目录绝对路径，否则模型拿 memory/xxx.md 无法 Read。

    **措辞是"提醒"，不是"事实"**（2026-09-16 夜，用户第二轮裁定）：

        现在：[记忆索引] 以下为检索猜的线索，未必相关；不确定时去对应 md 确认（根目录 …）：

    用户原话：「跟在我输入后面的提示词应该作为**提醒**……知道**可能**得去对应的
    md 文件找我可能想说的关于什么，而不是**确定的给出信息**。我不认为向量匹配
    可以这么精确。」

    这一条针对的是**描述的确定性**：`memory/xxx.md — 课表记忆插件…` 读起来像
    "这就是你问的东西"，而实际上匹配是向量+ngram 猜的 —— 实测 §28 那批误召回
    （"WSL网络"→纳新PPT）就是猜错的样子。所以表头要把"猜的"和"未必相关"说在前面，
    并给出**去读原文**这个动作。

    ---

    **已废弃（2026-09-16 白天，同一天被上面推翻）：**

        旧：[记忆索引] memory=…｜按需 Read：      ←「按需 Read」是**元命令**
        新：[记忆索引] 记忆条目（根目录 memory=…） ← 只陈述"有这么些条目、在哪"

    当时的理由是：注入块挂在每一轮用户消息上，一旦是命令就在跟用户当下真正要做的事
    **抢注意力**（用户原话：「只是让模型知道有这么个事情」）。

    **保留原文的理由**（规矩 `preserve-refuted-conclusions`）：那次判断没有被完全推翻 ——
    "不要写成裸元命令"仍然成立，现在这版**依然不写成命令**，只是补回了"这些线索未必
    准确、可以去读原文"这个信息。两次的差别在**确定性**，不在**语气**。

    代价要认：少了明确的"去读"，模型可能**不去读**那些文件。
    08 §23 那次端到端验证（模型答出只在正文里的细节）是在**最早的措辞**下测的，
    换过两轮措辞之后，**要重新验一次**才知道有没有影响。
    """
    parts = [
        f"{root.get('label', root['path'])}={root['path']}" for root in corpus.enabled_roots(config)
    ]
    return (
        "[记忆索引] 以下为检索猜的线索，未必相关；不确定时去对应 md 确认（根目录 "
        + "｜".join(parts)
        + "）："
    )


def clip(text: str, limit: int) -> str:
    """按字符截断，尽量不在词中间下刀。always.py 也用它，两边截法必须一致。"""
    if limit <= 1:
        return ""
    if len(text) <= limit:
        return text
    cut = text[: limit - 1]

    # 括号没闭合 → 从括号前断开。半截标识符（"…（astrbot_plugin_"）比没有更误导。
    for opener, closer in (("（", "）"), ("(", ")")):
        if cut.count(opener) > cut.count(closer):
            index = cut.rfind(opener)
            if index >= 6:
                return cut[:index].rstrip() + "…"

    for boundary in (" ", "、", "，", ",", "；", ";", "/", "—", "-", "_"):
        index = cut.rfind(boundary)
        if index >= max(6, limit - 10):
            return cut[:index].rstrip() + "…"
    return cut.rstrip() + "…"


def format_line(candidate: Candidate, config: dict, max_line_chars: int) -> str:
    label = label_for(candidate.path, config)
    description = (candidate.description or "").strip()
    if not description:
        return clip(label, max_line_chars)
    room = max_line_chars - len(label) - 3
    if room < 6:
        # 路径太长，描述塞不下就别塞 —— 半截描述比没有更误导
        return clip(label, max_line_chars)
    return f"{label} — {clip(description, room)}"


def pick(
    candidates: list[Candidate], config: dict, connection: sqlite3.Connection
) -> list[tuple[Candidate, str]]:
    """按档位分预算挑行。装不下就丢，绝不超 max_chars。

    返回 (候选, 渲染行) 对 —— 调用方据此知道到底注入了哪几条（去重窗口要用）。
    """
    if not candidates:
        return []
    budgets = load_budgets(connection)
    # 首尾标记各占一行，预算里先扣掉
    used = len(build_header(config)) + len(MARKER_CLOSE) + 1
    used_by_tier: Counter = Counter()
    picked: list[tuple[Candidate, str]] = []

    for candidate in candidates:
        if len(picked) >= budgets.max_lines:
            break
        if used_by_tier[candidate.tier] >= budgets.lines_for(candidate.tier):
            continue
        line = format_line(candidate, config, budgets.max_line_chars)
        if not line:
            continue
        if used + 1 + len(line) > budgets.max_chars:
            continue
        picked.append((candidate, line))
        used_by_tier[candidate.tier] += 1
        used += len(line) + 1
    return picked


def render_selected(
    candidates: list[Candidate], config: dict, connection: sqlite3.Connection
) -> tuple[str, list[Candidate]]:
    picked = pick(candidates, config, connection)
    if not picked:
        return "", []
    lines = [build_header(config)]
    lines += [line for _, line in picked]
    lines.append(MARKER_CLOSE)
    return "\n".join(lines), [candidate for candidate, _ in picked]


def render(candidates: list[Candidate], config: dict, connection: sqlite3.Connection) -> str:
    block, _ = render_selected(candidates, config, connection)
    return block


def pick_candidates(
    candidates: list[Candidate], config: dict, connection: sqlite3.Connection
) -> list[Candidate]:
    return [candidate for candidate, _ in pick(candidates, config, connection)]


def body_lines(block: str) -> list[str]:
    """取出块里的指针行（去掉首尾标记）。预算断言和日志都该用这个，
    而不是自己切片 —— 加了尾标记之后 `splitlines()[1:]` 会把尾标记也算进去。"""
    if not block:
        return []
    lines = block.splitlines()
    if lines and lines[0].startswith(MARKER_OPEN):
        lines = lines[1:]
    if lines and lines[-1] == MARKER_CLOSE:
        lines = lines[:-1]
    return lines


def strip_block(text: str) -> str:
    """剥掉我们注入的块。回声环防护：任何从 transcript 提炼素材的路径，
    都必须先过这里，否则会把我们自己注入的指针当新素材重新吃回去（08 §10.1-T2）。"""
    if not text or MARKER_OPEN not in text:
        return text
    cleaned = _BLOCK_RE.sub("", text)
    return re.sub(r"\n{3,}", "\n\n", cleaned).strip()


def has_block(text: str) -> bool:
    return bool(text) and MARKER_OPEN in text and MARKER_CLOSE in text


def assert_within_budget(block: str, connection: sqlite3.Connection) -> None:
    """04 §9.2 的断言。注入块变肥要在测试里爆，不要在生产里烧 token。"""
    budgets = load_budgets(connection)
    body = body_lines(block)
    if not body:
        return
    if len(body) > budgets.max_lines:
        raise AssertionError(f"注入块 {len(body)} 行，超过上限 {budgets.max_lines}")
    if len(block) > budgets.max_chars:
        raise AssertionError(f"注入块 {len(block)} 字，超过上限 {budgets.max_chars}")
    for line in body:
        if len(line) > budgets.max_line_chars:
            raise AssertionError(f"单行 {len(line)} 字超过 {budgets.max_line_chars}：{line}")
    if not block.rstrip().endswith(MARKER_CLOSE):
        raise AssertionError("注入块缺尾标记，将来剥不干净")
