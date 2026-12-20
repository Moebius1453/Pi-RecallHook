"""量"注入的可信度"：在真实发言上回放，看有多少次是**证据薄弱**的。

用户 2026-09-16 提出的担心：

> 我不可能所有对话都不会说新的东西甚至是完全没提过的。
> 如果因为这个导致模型高度误解会很麻烦。

⇒ **错的注入比不注入糟糕得多**（沉默只是没帮上忙，误导是把模型带沟里）。

当前设计里，"有一条信号过阈值就注入" —— 没有任何"这次到底靠不靠谱"的判断。
这个脚本把那条分布的底摸出来。

用法：python tests/measure_injection_confidence.py
"""

import collections
import pathlib
import sys

MAIN = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(MAIN / "src"))

from memlib import coverage, db, embed, retrieve

# 判"证据强度"用的界。**先看分布再定，别拍**。
STRONG_VECTOR = 0.70  # 远高于阈值 0.50
WEAK_VECTOR = 0.55


def keyword_frequency(connection, turns: list[str]) -> dict[str, float]:
    """每个触发词在真实发言里的出现率 —— 泛化度的代理指标。

    跟 coverage.py 同一套口径。**只用于分档观察，不在这里做自动判定**。
    """
    rows = connection.execute(
        "SELECT DISTINCT keyword FROM triggers WHERE status='active'"
    ).fetchall()
    total = max(len(turns), 1)
    return {row[0]: sum(1 for t in turns if row[0] in t) / total for row in rows}


def main() -> None:
    config = db.load_config(MAIN / "config.toml")
    connection = db.connect(MAIN / "data" / "mem.db")
    turns = coverage.user_turns(connection)
    if not turns:
        print("turns 表为空")
        return

    freq = keyword_frequency(connection, turns)
    # 泛化词的分界：出现在 >2% 的真实发言里。**这个数是观察值，不是判定规则**
    GENERIC = {word for word, rate in freq.items() if rate > 0.02}
    print(f"探针 {len(turns)} 条真实发言｜泛化触发词（出现率 >2%）{len(GENERIC)} 个")
    if GENERIC:
        print("  " + " ".join(f"{w}({freq[w] * 100:.1f}%)" for w in sorted(GENERIC)))

    embedder = embed.get_embedder(config, bulk=True)
    if not embedder.available:
        print(f"[degrade] 嵌入不可用（{embedder.reason}）—— 只跑 ngram 路")
    context = retrieve.build_context(config, connection, embedder)

    buckets = collections.Counter()
    examples: dict[str, list[str]] = collections.defaultdict(list)
    trigger_only_generic = []
    silent = 0
    failures: list[str] = []

    for turn in turns:
        try:
            result = retrieve.retrieve(connection, turn, context=context)
        except Exception as error:  # noqa: BLE001
            # 实测嵌入服务对个别输入返 500（长 URL / 怪字符）。跳过就好 ——
            # 生产里 hook 是 try/except 全包、异常输出空（04 §8），行为一致。
            failures.append(f"{type(error).__name__}: {str(error)[:40]}")
            continue
        if result.empty:
            silent += 1
            buckets["沉默"] += 1
            continue
        top = result.candidates[0]
        routes = set(result.path_used.split("+"))

        # 分档：这次注入靠什么撑起来的
        if top.source == "trigger" and len(routes) == 1:
            kind = "只靠触发词·泛化词" if top.keyword in GENERIC else "只靠触发词·具体词"
            if top.keyword in GENERIC:
                trigger_only_generic.append((turn[:50], top.name, top.keyword))
        elif top.source == "vector" and len(routes) == 1:
            kind = (
                "只靠向量·强"
                if top.score >= STRONG_VECTOR
                else "只靠向量·中"
                if top.score >= WEAK_VECTOR
                else "只靠向量·弱"
            )
        elif len(routes) >= 2:
            kind = "多路agree"
        else:
            kind = f"其他({top.source}/{result.path_used})"
        buckets[kind] += 1
        if len(examples[kind]) < 3:
            examples[kind].append(f"{turn[:38]} → {top.name}")

    print()
    print("=== 每次注入靠什么撑起来 ===")
    for kind, count in buckets.most_common():
        share = count / len(turns) * 100
        print(f"  {kind:<20} {count:>5}  ({share:>5.1f}%)")

    print()
    print("=== 各档举例 ===")
    for kind in (
        "多路agree",
        "只靠触发词·具体词",
        "只靠触发词·泛化词",
        "只靠向量·强",
        "只靠向量·弱",
    ):
        if examples[kind]:
            print(f"  [{kind}]")
            for e in examples[kind]:
                print(f"     {e}")

    if trigger_only_generic:
        print()
        print(f"⚠️ **只靠泛化触发词注入**的 {len(trigger_only_generic)} 次 —— 最可疑的一档")
        for turn, name, kw in trigger_only_generic[:12]:
            print(f"   「{kw}」 {turn}")
            print(f"        → {name}")

    if failures:
        print()
        print(f"（{len(failures)} 条发言检索失败被跳过，例：{failures[:2]}）")

    print()
    print("=== 底下那个问题：沉默率 ===")
    print(f"  1459 条真实发言里，**{silent} 条不注入**（{silent / len(turns) * 100:.0f}%）")
    print("  沉默本身不花钱也不误导 —— 真正要防的是「**自信地指错**」。")

    connection.close()


if __name__ == "__main__":
    main()
