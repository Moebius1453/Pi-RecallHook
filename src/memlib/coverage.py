"""召回覆盖度：拿真实用户发言当探针，量每个文件"召不召得回来"。

## 为什么需要它

撤掉 `MEMORY.md` 的手写索引之前，必须先知道**哪些文件会因此失联**。
`MEMORY.md` 是常驻的、不需要命中就一直在；撤了之后每个文件就只剩 hook 一条路 ——
触发词差的、description 写得含糊的，会**彻底无声**。

等一周的注入日志也能看出这个，但**我们有更快的数据**：`turns` 表里躺着
1469 条真实用户发言。拿它们当探针回放一遍，当场就能看出谁召不回来。

## 两条口径，不要混

| 口径 | 含义 | 怎么测 |
|---|---|---|
| **触发词** | 触发词命中（检索主力） | 纯本地字符串匹配，**不需要任何服务** |
| **模糊** | ngram / 向量兜底 | 要跑一遍 `retrieve()`，向量那路要嵌入服务 |

一个文件触发词覆盖为 0，但向量能召回 —— 那它**不算失联**，只是走兜底。
所以 `--full` 才给结论，默认只报触发词口径（快、零依赖）。

## 明确不做的

**不判断"该不该撤"** —— 只报数。撤不撤是人的决定，
而"某个文件召回次数低"可能是**它本来就该安静**（比如 `pov-led-display` 那种已终止的项目）。
"""

import sqlite3
from dataclasses import dataclass, field

from . import store
from .text import normalize


@dataclass
class FileCoverage:
    file_id: int
    name: str
    kind: str
    tier: str
    description: str
    triggers: list[str] = field(default_factory=list)
    trigger_hits: int = 0  # 多少条真实发言命中它的触发词
    inject_count: int = 0  # 真实日志里被注入过几次
    fuzzy_hits: int = 0  # --full 才有：ngram/向量召回次数
    example: str = ""  # 一条命中的发言示例

    @property
    def silent(self) -> bool:
        """触发词一条都没命中。**不代表一定失联**，但如果连模糊也召不回，
        撤掉手写索引它就真的没了。"""
        return self.trigger_hits == 0

    def line(self) -> str:
        flag = "静默" if self.silent else "    "
        return (
            f"  {flag} {self.trigger_hits:>5}  {len(self.triggers):>4}  {self.tier:<8} {self.name}"
        )


def user_turns(connection: sqlite3.Connection, limit: int = 0) -> list[str]:
    """真实用户发言，归一化后返回。**只要 user 轮** ——
    助手说的话不是查询，拿它当探针会虚高覆盖度。"""
    sql = "SELECT text FROM turns WHERE role='user' ORDER BY id"
    if limit:
        sql += f" LIMIT {int(limit)}"
    return [normalize(row[0]) for row in connection.execute(sql)]


def trigger_coverage(connection: sqlite3.Connection, turns: list[str]) -> list[FileCoverage]:
    """纯本地回放：每条发言过一遍触发词表。**不碰任何服务。**

    实现跟 `retrieve.strategy_trigger` 一致（`normalize` 后子串匹配），
    不重写一套 —— 两边漂移的话这份报告就没意义了。
    """
    rows = store.list_files(connection, limit=0)
    by_id: dict[int, FileCoverage] = {}
    for row in rows:
        if row["missing_since"]:
            continue
        by_id[row["id"]] = FileCoverage(
            file_id=row["id"],
            name=row["name"],
            kind=row["kind"],
            tier=row["tier"],
            description=row["description"] or "",
            inject_count=int(row["inject_count"] or 0),
        )

    # 一次性把 (file_id, keyword) 拉出来，别每条发言查一次库
    for file_id, keyword in connection.execute(
        "SELECT file_id, keyword FROM triggers WHERE status='active'"
    ):
        card = by_id.get(file_id)
        if card is not None:
            card.triggers.append(keyword)

    for turn in turns:
        for card in by_id.values():
            for keyword in card.triggers:
                if keyword in turn:
                    card.trigger_hits += 1
                    if not card.example:
                        card.example = turn[:60]
                    break  # 一条发言对一个文件只算一次
    return sorted(by_id.values(), key=lambda c: (c.trigger_hits, c.name))


def fuzzy_coverage(
    connection: sqlite3.Connection, turns: list[str], config: dict, embedder, log
) -> dict[int, int]:
    """跑一遍完整检索，返回 {file_id: 被召回的次数}。

    只统计各文件出现在候选里的次数（含被预算挤掉的那些）——
    这里问的是"**能不能召到**"，不是"有没有真的注入"。

    **返回一个字典，不要偷偷改调用方看不见的局部状态**（踩过：早先写进函数内部的
    `by_id`，函数一返回就没了，调用方再查一次库自然全是 0，报告还照常出——
    那种"看起来正常但全是 0"的 bug 最难发现）。
    """
    from . import retrieve

    context = retrieve.build_context(config, connection, embedder)
    hits: dict[int, int] = {}
    for index, turn in enumerate(turns):
        try:
            result = retrieve.retrieve(connection, turn, context=context)
        except Exception as error:  # noqa: BLE001 - 一条失败不该毁掉整轮统计
            log(f"  [warn] 第 {index} 条检索失败：{error}")
            continue
        for candidate in result.candidates:
            hits[candidate.file_id] = hits.get(candidate.file_id, 0) + 1
    return hits


def workhorse_triggers(
    connection: sqlite3.Connection, turns: list[str], limit: int = 15
) -> list[tuple[str, int, str]]:
    """哪些触发词在真干活（命中发言数最多的）。返回 [(词, 命中数, 文件)]。"""
    rows = connection.execute(
        "SELECT t.keyword, t.file_id, f.name FROM triggers t "
        "JOIN files f ON f.id = t.file_id "
        "WHERE t.status='active' AND f.missing_since IS NULL"
    ).fetchall()
    counts = []
    for keyword, _file_id, name in rows:
        hits = sum(1 for turn in turns if keyword in turn)
        if hits:
            counts.append((keyword, hits, name))
    counts.sort(key=lambda item: (-item[1], item[0]))
    return counts[:limit]


def summarize(cards: list[FileCoverage]) -> dict:
    silent = [c for c in cards if c.silent]
    return {
        "files": len(cards),
        "silent": len(silent),
        "silent_names": [c.name for c in silent],
        "covered": len(cards) - len(silent),
        "total_hits": sum(c.trigger_hits for c in cards),
    }
