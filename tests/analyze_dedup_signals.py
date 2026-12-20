"""把两条信号**分开**看，各自检验阈值。

合并直方图会掩盖问题：0.30 的 topic 阈值看着完美，但 38 条重复是靠
full 信号判出来的，而 full 的 0.10 阈值还没验证过。

用法：python tests/analyze_dedup_signals.py
"""

import pathlib
import re
import sqlite3

MAIN = pathlib.Path(__file__).resolve().parents[1]
LOG = MAIN / "logs" / "screen.log"
DB = MAIN / "data" / "mem.db"

DUP = re.compile(r"↳ 与 #(\d+) 重复（(\w+) ([\d.]+)）")
NEAR = re.compile(r"（最近 ([\d.]+)/(\w+)）")

by_signal = {"topic": {"dup": [], "near": []}, "full": {"dup": [], "near": []}}
for line in LOG.read_text(encoding="utf-8", errors="replace").splitlines():
    m = DUP.search(line)
    if m and m.group(2) in by_signal:
        by_signal[m.group(2)]["dup"].append(float(m.group(3)))
        continue
    m = NEAR.search(line)
    if m and m.group(2) in by_signal:
        by_signal[m.group(2)]["near"].append(float(m.group(1)))

for signal, data in by_signal.items():
    dup, near = data["dup"], data["near"]
    print(f"===== {signal} 信号 =====")
    print(f"  判为重复 {len(dup)} 条｜未判重 {len(near)} 条")
    if dup:
        print(
            f"  判重分数：最低 {min(dup):.3f}｜中位 {sorted(dup)[len(dup) // 2]:.3f}｜最高 {max(dup):.3f}"
        )
    if near:
        print(
            f"  未判重分数：最低 {min(near):.3f}｜中位 {sorted(near)[len(near) // 2]:.3f}｜最高 {max(near):.3f}"
        )
    if dup and near:
        lo, hi = min(dup), max(near)
        if lo > hi:
            print(f"  -> 完全分开（缝隙 {hi:.3f} ~ {lo:.3f}）")
        else:
            n = sum(1 for s in near if s >= lo)
            print(f"  -> 重叠：{n} 条未判重的分数 >= 判重最低分 {lo:.3f}")
    print()

# 真正该看的：被判重的卡，到底是不是同一件事
print("===== 抽样人工核对：随机 12 对判重 =====")
conn = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
rows = conn.execute("""
    SELECT c.id, c.topic, p.id, p.topic
    FROM candidate_cards c JOIN candidate_cards p ON c.duplicate_of = p.id
    ORDER BY c.id LIMIT 12
""").fetchall()
for cid, ctopic, pid, ptopic in rows:
    print(f"  #{cid} {ctopic[:46]}")
    print(f"    ↳ #{pid} {ptopic[:46]}")
print()

print("===== 判重率 =====")
total = conn.execute("SELECT COUNT(*) FROM candidate_cards").fetchone()[0]
marked = conn.execute(
    "SELECT COUNT(*) FROM candidate_cards WHERE duplicate_of IS NOT NULL"
).fetchone()[0]
print(f"  {marked}/{total} = {marked / total * 100:.0f}% 的卡被标为重复")
print("  比例偏高的事实要正视：这份语料是 76 个会话反复做同几个项目，")
print("  重复本来就多 —— 但也可能是阈值偏松，上面的人工抽样就是判据。")
conn.close()
