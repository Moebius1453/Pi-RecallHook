"""触发词的**查询侧**具体度：给在用的触发词算分并写库（08 §28）。

判据本身在 `memlib/cohesion.py`（`UtteranceIndex`）—— 生成侧
（`src/gen_triggers.py` 的闸门）用的是**同一个类**。两处必须共用一份实现，
否则归档的理由和放行的理由会互相打架：一个词可能在检索侧被判泛化归档、
又因为生成侧另一套判据被重新放行。

## 要解决什么

注册闸门（`gen_triggers.gate` 的 `MAX_FANOUT`）量的是"在 62 个语料文件里撞几个"，
但危害发生在**无界的查询空间**里：`解析` 只出现在课表插件自己的 description 里
（"课表解析/查询实现"）—— 语料内 DF=1，顺利过闸；可它能把任何含"解析"的发言
拉到课表插件上。实测：

    查「铁堡号战列舰NBT解析与飞行原因分析」
      [trigger] astrbot-timetable-plugin  kw='解析'  0.0164   ← 赢
      [trigger] minecraft-modpack-journey kw='铁堡'  0.0161   ← 输

而且 `search_triggers` 原来的 `ORDER BY f.tier, f.path` 说明：**多个触发词同时
命中时，赢家是字母序靠前的那个** —— 具体词打败泛化词靠的是运气，不是判据。

## 这个分数用在哪

**软信号，不是闸门**（对已经在用的词而言）。不删词。只用于：
  - `retrieve.strategy_trigger` 给命中排序（替掉字母序）
  - `retrieve.Result.confidence()` 判断单个触发词命中该不该给 high

要真正"等同于删除"，用 `memctl retire <词> <原因>`（§29 的归档区）。

    python src\\trigger_cohesion.py            # 算 + 写库
    python src\\trigger_cohesion.py --json     # 给机器
    python src\\trigger_cohesion.py --top 40   # 看最泛化的 40 个

向量缓存在 `data/utterance_vecs.npy`，第二次跑不用再调嵌入服务。
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from memlib import cohesion, db, store


def main() -> None:
    parser = argparse.ArgumentParser(description="量触发词的查询侧具体度（软信号）。")
    parser.add_argument("--config", type=Path, default=db.DEFAULT_CONFIG_PATH)
    parser.add_argument("--db", type=Path, default=None)
    parser.add_argument("--top", type=int, default=20, help="列最泛化的前 N 个（0 = 不列）")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--no-write", action="store_true", help="只算不写库")
    args = parser.parse_args()

    def log(message: str) -> None:
        if not args.json:
            print(message, file=sys.stderr)

    config = db.load_config(args.config)
    db_path = args.db or db.resolve_path(config["db"]["path"])
    db.ensure_schema(db_path)
    connection = db.connect(db_path)

    index = cohesion.UtteranceIndex.load(connection, config, log)
    if index is None:
        parser.exit(1, "建不出向量索引 —— 检查 turns 表或嵌入服务\n")
    log(f"发言样本：{len(index.texts)} 条")
    log(f"语料 baseline（全样本平均两两余弦）：{index.baseline:.4f}")

    keywords = [
        row[0]
        for row in connection.execute("SELECT DISTINCT keyword FROM triggers WHERE status='active'")
    ]
    log(f"在用触发词：{len(keywords)} 个")

    stats = []
    for keyword in keywords:
        count, value = index.stats(keyword)
        stats.append(
            {
                "keyword": keyword,
                "utterances": count,
                "cohesion": value,
                "specificity": index.specificity(keyword),
            }
        )

    if not args.no_write:
        connection.executemany(
            "UPDATE triggers SET utterances=?, cohesion=? WHERE keyword=?",
            [(s["utterances"], s["cohesion"], s["keyword"]) for s in stats],
        )
        store.set_meta(connection, "trigger_cohesion_baseline", f"{index.baseline:.6f}")
        connection.commit()
        log("已写库：triggers.utterances / triggers.cohesion + meta.trigger_cohesion_baseline")

    if args.json:
        print(
            json.dumps(
                {
                    "utterances_total": len(index.texts),
                    "baseline": index.baseline,
                    "triggers": stats,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return

    known = sorted((s for s in stats if s["cohesion"] is not None), key=lambda s: s["cohesion"])
    log(f"算得出凝聚度的：{len(known)} 个（其余命中的发言 < 2 条 —— 判不出来就不罚）")
    if args.top:
        for title, rows in (
            ("最泛化的", known[: args.top]),
            ("最具体的", known[-args.top :][::-1]),
        ):
            print(f"\n{title} {len(rows)} 个：")
            print(f"  {'词':<12}{'发言':>6}{'凝聚度':>9}{'vs baseline':>13}{'具体度':>8}")
            for item in rows:
                print(
                    f"  {item['keyword']:<12}{item['utterances']:>6}"
                    f"{item['cohesion']:>9.3f}"
                    f"{item['cohesion'] - index.baseline:>+13.3f}"
                    f"{item['specificity']:>8.2f}"
                )


if __name__ == "__main__":
    main()
