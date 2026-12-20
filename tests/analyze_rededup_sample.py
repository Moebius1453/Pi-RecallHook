"""重算后抽样看一眼：新的指向关系像不像"同一件事"。

不改库，只是把 rebuild 的决定重放一遍并打印样本。
"""

import pathlib
import sys

MAIN = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(MAIN / "src"))

from memlib import db, dedup, store

conn = db.connect(MAIN / "data" / "mem.db")
rows = store.all_card_rows(conn)
conn.close()

canonical: list[dedup.Card] = []
decisions: list[tuple[int, str, int, str, str]] = []
for row in rows:
    if row["classification"] == "discard":
        continue
    card = dedup.Card(id=row["id"], topic=row["topic"] or "", summary=row["summary"] or "")
    dup_id, score, signal = dedup.find_duplicate(
        card, canonical, topic_threshold=0.30, full_threshold=0.10
    )
    if dup_id is None:
        canonical.append(card)
    else:
        parent = next(c for c in canonical if c.id == dup_id)
        decisions.append((row["id"], row["topic"] or "", dup_id, parent.topic, signal))

print(f"重建后判重 {len(decisions)} 对\n")
print("=== 极端样本：最不像的 10 对（若这些看着合理，整体可信）===")
for cid, ctopic, pid, ptopic, signal in decisions[-10:]:
    print(f"  #{cid} {ctopic[:40]}")
    print(f"    ↳ #{pid} {ptopic[:40]}")
print()
print("=== 最初 10 对 ===")
for cid, ctopic, pid, ptopic, signal in decisions[:10]:
    print(f"  #{cid} {ctopic[:40]}")
    print(f"    ↳ #{pid} {ptopic[:40]}")

print()
print("=== 源头的规模分布（一个源头带多少张重复）===")
import collections

sizes = collections.Counter(pid for _, _, pid, _, _ in decisions)
print(f"  源头总数 {len(sizes)}，最大簇 {max(sizes.values())} 张")
for pid, n in sizes.most_common(6):
    parent = next((p for _, _, p, pt, _ in decisions if p == pid), None)
    print(f"    #{pid} 带 {n} 张")
