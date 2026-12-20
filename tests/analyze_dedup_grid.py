"""在「与」规则下扫一遍阈值网格，找既不误伤真重复、又不放过误判的那组。

手头有标签的样本（人工核对过）：
  误判（应排除）：
    #124 MATLAB Toolkit 安装与配置 ↳ ClaudeCode安装与配置   t=0.800 f=0.067
    #40  Imperator Rome DLC ↳ Icarus Verilog                t=0.333 f=0.040
    #275 bat文件编码与换行 ↳ Qwen-Vision MCP 乱码修复        t=0.000 f=0.100
    #423 sdbusplus object_t ↳ 读取 calculator-server.cpp    t=0.000 f=0.100
  真重复（应保留）：
    #54  长期记忆系统架构与数据流设计 ↳ 长期记忆系统架构设计  t=0.889 f=0.105
    #321 BMC 文件系统与 overlay 机制 ↳ 理解OpenBMC的文件系统 t=0.857 f=0.154
    #254 Mod开发编译错误修复 ↳ 解决Mod编译错误               t=0.800 f=0.159
    #395 D-Bus GetSubTree 方法使用 ↳ BMC GetSubTree 方法使用 t=0.800 f=0.111
"""

import pathlib
import sys

MAIN = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(MAIN / "src"))

from memlib import db, dedup

MUST_DROP = {124, 40, 275, 423}
MUST_KEEP = {54, 321, 254, 395}

conn = db.connect(MAIN / "data" / "mem.db")
rows = conn.execute("""
    SELECT c.id, c.topic, c.summary, p.id, p.topic, p.summary
    FROM candidate_cards c JOIN candidate_cards p ON c.duplicate_of = p.id
""").fetchall()
conn.close()

pairs = []
for cid, ct, cs, pid, pt, ps in rows:
    new = dedup.Card(id=cid, topic=ct or "", summary=cs or "")
    old = dedup.Card(id=pid, topic=pt or "", summary=ps or "")
    pairs.append(
        (cid, dedup.overlap(new.topic_fp, old.topic_fp), dedup.jaccard(new.full_fp, old.full_fp))
    )

print(f"{'topic_t':>8} {'full_t':>7} | {'留下':>5} | {'漏掉真重复':>10} | {'放过误判':>8}")
print("-" * 52)
best = []
for tt in (0.25, 0.30, 0.35, 0.40):
    for ft in (0.06, 0.08, 0.10, 0.12):
        kept = {cid for cid, t, f in pairs if t >= tt and f >= ft}
        lost = MUST_KEEP - kept
        leaked = MUST_DROP & kept
        mark = ""
        if not lost and not leaked:
            mark = "  <-- 全对"
            best.append((tt, ft, len(kept)))
        print(f"{tt:>8.2f} {ft:>7.2f} | {len(kept):>5} | {len(lost):>10} | {len(leaked):>8}{mark}")

print()
if best:
    print("可行的阈值组合：")
    for tt, ft, n in best:
        print(f"  topic>={tt:.2f} 且 full>={ft:.2f}  →  留下 {n} 对")
    print()
    print("推荐取 **topic>=0.30 且 full>=0.10** —— 它是唯一一组**不改现值**的组合：")
    print("只把布尔算子从 or 改成 and，两个阈值一个都不用动。")
else:
    print("没有一组能同时做到不误伤也不放过 —— 需要更细的标签才能定。")
