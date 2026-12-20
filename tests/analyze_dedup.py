"""阈值校准：用全量 screening 的真实分数分布，检验 dedup 的 0.30 / 0.10。

`dedup.find_duplicate` 刻意**始终返回原始最高分**（哪怕远低于阈值），
所以日志里既有"判为重复"的分数，也有"差一点"的分数 —— 这两条分布合起来
才能看出阈值切在哪、有没有把本该判重的漏掉。

用法：python tests/analyze_dedup.py
"""

import collections
import pathlib
import re
import sqlite3

MAIN = pathlib.Path(__file__).resolve().parents[1]
LOG = MAIN / "logs" / "screen.log"
DB = MAIN / "data" / "mem.db"

DUP = re.compile(r"↳ 与 #(\d+) 重复（(\w+) ([\d.]+)）")
NEAR = re.compile(r"（最近 ([\d.]+)/(\w+)）")

dups = []  # (score, signal)
nears = []  # (score, signal)
for line in LOG.read_text(encoding="utf-8", errors="replace").splitlines():
    m = DUP.search(line)
    if m:
        dups.append((float(m.group(3)), m.group(2)))
        continue
    m = NEAR.search(line)
    if m:
        nears.append((float(m.group(1)), m.group(2)))

print(f"日志解析：判为重复 {len(dups)} 条｜未判重 {len(nears)} 条")
print()

conn = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
total = conn.execute("SELECT COUNT(*) FROM candidate_cards").fetchone()[0]
dup_marked = conn.execute(
    "SELECT COUNT(*) FROM candidate_cards WHERE duplicate_of IS NOT NULL"
).fetchone()[0]
by_class = dict(
    conn.execute(
        "SELECT classification, COUNT(*) FROM candidate_cards "
        "GROUP BY classification ORDER BY 2 DESC"
    )
)
conn.close()

print(f"库里：候选卡 {total} 张，其中标了 duplicate_of 的 {dup_marked} 张")
print(f"分类分布：{by_class}")
print()

if not dups and not nears:
    print("日志里没有分数 —— 可能这次跑的是被 --quiet 或截断过的日志。")
    raise SystemExit(0)


def histogram(
    values, title, bins=(0, 0.05, 0.10, 0.15, 0.20, 0.25, 0.30, 0.35, 0.40, 0.50, 0.70, 1.01)
):
    print(f"--- {title}（{len(values)} 条）---")
    for lo, hi in zip(bins, bins[1:]):
        n = sum(1 for v in values if lo <= v < hi)
        if n:
            bar = "#" * min(50, n)
            print(f"  [{lo:.2f},{hi:.2f})  {n:>5}  {bar}")
    print()


histogram([s for s, _ in dups], "判为重复的分数")
histogram([s for s, _ in nears], "未判重者的最高分（差一点的那批）")

print("--- 信号占比 ---")
for label, data in (("判为重复", dups), ("未判重", nears)):
    c = collections.Counter(sig for _, sig in data)
    print(f"  {label}: {dict(c)}")
print()

if nears:
    top = sorted(nears, reverse=True)[:15]
    print("--- 未判重里分数最高的 15 条（人工看一眼是不是漏判）---")
    for score, sig in top:
        print(f"  {score:.3f}  [{sig}]")
    print()

if dups and nears:
    lo_dup = min(s for s, _ in dups)
    hi_near = max(s for s, _ in nears)
    print(f"判为重复的最低分 = {lo_dup:.3f}")
    print(f"未判重的最高分   = {hi_near:.3f}")
    if lo_dup > hi_near:
        print("-> 两个分布完全分开，阈值落在缝隙里，没问题。")
    else:
        overlap = sum(1 for s, _ in nears if s >= lo_dup)
        print(f"-> 有重叠：{overlap} 条未判重的分数 >= 判重最低分 {lo_dup:.3f}。")
        print("   注意这不一定是误判 —— 阈值是「与已存在的卡比」，")
        print("   重叠区间的样本需要人工核对才能定性。")
