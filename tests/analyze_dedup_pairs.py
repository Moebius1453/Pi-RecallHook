"""按 DB 精确重算每一对判重的分数，并标出高风险误判。

日志里没有"新卡 id"，只有分数，所以日志分析到此为止 —— 真正该看的是
**每一对具体是谁和谁**。这里直接用 dedup.py 重算 300 对，按分数从低到高
列出来：分数最低的那批就是误判的嫌疑犯。
"""

import pathlib
import sys

MAIN = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(MAIN / "src"))

from memlib import db, dedup

conn = db.connect(MAIN / "data" / "mem.db")
rows = conn.execute("""
    SELECT c.id, c.topic, c.summary, p.id, p.topic, p.summary
    FROM candidate_cards c JOIN candidate_cards p ON c.duplicate_of = p.id
""").fetchall()
conn.close()

pairs = []
for cid, ctopic, csum, pid, ptopic, psum in rows:
    new = dedup.Card(id=cid, topic=ctopic or "", summary=csum or "")
    old = dedup.Card(id=pid, topic=ptopic or "", summary=psum or "")
    pairs.append(
        (
            dedup.overlap(new.topic_fp, old.topic_fp),
            dedup.jaccard(new.full_fp, old.full_fp),
            cid,
            ctopic or "",
            pid,
            ptopic or "",
        )
    )

print(f"共 {len(pairs)} 对\n")
print("=== 分数最低的 20 对（误判嫌疑犯）===")
for topic_s, full_s, cid, ctopic, pid, ptopic in sorted(pairs)[:20]:
    print(f"  topic={topic_s:.3f} full={full_s:.3f}   #{cid} {ctopic[:38]}")
    print(f"                                  ↳ #{pid} {ptopic[:38]}")
print()

print("=== 分数最高的 5 对（应当是真重复）===")
for topic_s, full_s, cid, ctopic, pid, ptopic in sorted(pairs, reverse=True)[:5]:
    print(f"  topic={topic_s:.3f} full={full_s:.3f}   #{cid} {ctopic[:38]}")
    print(f"                                  ↳ #{pid} {ptopic[:38]}")
print()

for label, values in (
    ("topic 重叠系数", [p[0] for p in pairs]),
    ("full Jaccard", [p[1] for p in pairs]),
):
    print(f"=== {label} 分位数 ===")
    ordered = sorted(values)
    for q in (0.05, 0.10, 0.25, 0.50, 0.75, 0.90):
        print(f"  p{int(q * 100):<3} = {ordered[int(len(ordered) * q)]:.3f}")
    print(f"  最低 = {ordered[0]:.3f}")
    print()

# 试几个候选阈值，看会把多少对上"标为重复"的卡解绑
print("=== 若把阈值改成 X，有多少对被解绑 ===")
for name, index, candidates in (
    ("topic", 0, (0.30, 0.35, 0.40, 0.45, 0.50, 0.55, 0.60)),
    ("full", 1, (0.10, 0.15, 0.20, 0.25, 0.30)),
):
    for threshold in candidates:
        kept = sum(1 for p in pairs if p[index] >= threshold)
        flag = (
            "  <- 现值"
            if (name == "topic" and threshold == 0.30) or (name == "full" and threshold == 0.10)
            else ""
        )
        print(f"  {name} >= {threshold:.2f}  →  留下 {kept:>4}/{len(pairs)} 对{flag}")
    print()
