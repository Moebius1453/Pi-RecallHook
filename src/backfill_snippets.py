"""回填候选卡的 `snippet`：把"批次第一轮"换成真正的支撑原文（08 §30）。

## 为什么

`screen.py` 原来存的是 `snippet=batch[0]["text"][:500]` —— 一个 12 轮批次里
**第一轮**的原文，而 `summary`/`topic` 描述的是整个批次。两者经常无关：

    #40 Imperator Rome DLC  → snippet 讲的是 AstrBot t2i
    #44 Hyprland 配置过时    → snippet 是"文件夹里只有一个 .git 目录"

后果是**排水模板自我矛盾**：模板铁律说"只读候选卡、永不读 jsonl 原文"，
模板的判断标准又要求"项目名、文件名、路径、命令、数字照抄" —— 管道里根本没有
那些细节。信了 snippet 更糟：会写出张冠李戴的笔记。

## 怎么回填

**不用碰 jsonl。** `turns.card_id` 把 6862 轮全部挂到了 606 张卡上，支撑原文
一直在库里。按 `screen.evidence_text` 的同一套规则重算（用户发言优先）。

`screen.py` 已同步改掉，所以这只脚本只负责**存量 606 张**。

    python src\\backfill_snippets.py --dry-run     # 先看变成什么样
    python src\\backfill_snippets.py               # 落库
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import screen
from memlib import db, store


def main() -> None:
    parser = argparse.ArgumentParser(description="重算候选卡的支撑原文。")
    parser.add_argument("--config", type=Path, default=db.DEFAULT_CONFIG_PATH)
    parser.add_argument("--db", type=Path, default=None)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--show", type=int, default=5, help="打印前 N 张的改前/改后")
    args = parser.parse_args()

    config = db.load_config(args.config)
    db_path = args.db or db.resolve_path(config["db"]["path"])
    connection = db.connect(db_path)

    changed = same = orphan = 0
    samples: list[tuple] = []
    for card in store.cards_all(connection):
        turns = store.card_turns(connection, card["id"])
        if not turns:
            orphan += 1
            continue
        fresh = screen.evidence_text(turns)
        if fresh == card["snippet"]:
            same += 1
            continue
        changed += 1
        if len(samples) < args.show:
            samples.append((card["id"], card["topic"], card["snippet"], fresh))
        if not args.dry_run:
            store.set_card_snippet(connection, card["id"], fresh)

    if not args.dry_run:
        connection.commit()

    print(f"共 {changed + same + orphan} 张卡：改 {changed}｜未变 {same}｜没有挂靠轮次 {orphan}")
    print("（dry-run，未写库）" if args.dry_run else "（已写库）")
    for card_id, topic, old, new in samples:
        print(f"\n--- #{card_id} {topic}")
        print(f"  旧：{(old or '(空)')[:150]}")
        print(f"  新：{(new or '(空)')[:150]}")


if __name__ == "__main__":
    main()
