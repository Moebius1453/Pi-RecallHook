"""试两种修法，看哪种能把误判挡掉又不误伤真重复。

现状（实测 300 对）：
  - `topic >= 0.30`（重叠系数）单独用 → 混进大量"共享通用后缀"的误判
    （"MATLAB Toolkit 安装与配置" vs "ClaudeCode 安装与配置" 竟得 0.800）
  - `full >= 0.10`（Jaccard）单独用 → Jaccard 中位数只有 0.067，这道线基本是噪声
  - 现在两条是**取或**，等于把两个缺陷并起来

修法 A：改成**取与** —— 两条都得过。
修法 B：给 topic 指纹**去通用词** —— "与/和/的/配置/问题/解决方案/状态/…" 不参与比对。

判据：把 300 对按分数排序，看**误判（低分那批）掉没掉、真重复（高分那批）留没留**。
"""

import pathlib
import sys

MAIN = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(MAIN / "src"))

from memlib import db, dedup
from memlib.text import ngrams

# 通用词：出现在主题里但不携带"是哪件事"的信息
GENERIC = {
    "与",
    "和",
    "的",
    "了",
    "在",
    "是",
    "中",
    "及",
    "等",
    "配置",
    "设置",
    "问题",
    "解决",
    "方案",
    "状态",
    "分析",
    "修复",
    "排查",
    "更新",
    "安装",
    "使用",
    "处理",
    "记录",
    "总结",
    "说明",
    "注意事项",
    "项目",
    "工作",
    "内容",
    "相关",
    "当前",
    "进行",
    "完成",
}


def generic_fp(topic: str) -> frozenset:
    return frozenset(g for g in ngrams(topic or "", n=2) if g not in GENERIC)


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
        {
            "id": cid,
            "topic_a": ct or "",
            "topic_b": pt or "",
            "t": dedup.overlap(new.topic_fp, old.topic_fp),
            "f": dedup.jaccard(new.full_fp, old.full_fp),
            "tg": dedup.overlap(generic_fp(ct or ""), generic_fp(pt or "")),
        }
    )

print(f"共 {len(pairs)} 对\n")

print("=== 现状：或（topic>=0.30 或 full>=0.10）===")
kept = [p for p in pairs if p["t"] >= 0.30 or p["f"] >= 0.10]
print(f"  留下 {len(kept)} 对\n")

print("=== 修法 A：与（topic>=0.30 且 full>=0.10）===")
kept_a = [p for p in pairs if p["t"] >= 0.30 and p["f"] >= 0.10]
print(f"  留下 {len(kept_a)} 对")
for p in sorted(kept_a, key=lambda x: x["t"])[:8]:
    print(f"    t={p['t']:.3f} f={p['f']:.3f}  #{p['id']} {p['topic_a'][:34]}")
print()

print("=== 修法 B：去通用词后的 topic 重叠 >= T ===")
for threshold in (0.30, 0.40, 0.50, 0.60, 0.70):
    kept_b = [p for p in pairs if p["tg"] >= threshold]
    print(f"  去通用词 topic >= {threshold:.2f}  →  留下 {len(kept_b):>4} 对")
print()

print("  去通用词后 >= 0.50 的那批（看看像不像真重复）：")
for p in sorted([x for x in pairs if x["tg"] >= 0.50], key=lambda x: -x["tg"])[:12]:
    print(f"    tg={p['tg']:.2f} f={p['f']:.3f}  #{p['id']} {p['topic_a'][:32]}")
    print(f"                             ↳ {p['topic_b'][:32]}")
print()

print("=== 三个关键样本在新旧规则下的命运 ===")
for target in (
    "MATLAB Agentic Toolkit 安装与配置",
    "Imperator Rome DLC 状态与 SmokeAPI 解决方案",
    "长期记忆系统架构与数据流设计",
):
    for p in pairs:
        if p["topic_a"].startswith(target[:14]):
            old = p["t"] >= 0.30 or p["f"] >= 0.10
            new_a = p["t"] >= 0.30 and p["f"] >= 0.10
            new_b = p["tg"] >= 0.50
            print(f"  #{p['id']} {p['topic_a'][:34]}")
            print(f"      ↳ {p['topic_b'][:34]}")
            print(
                f"      t={p['t']:.3f} f={p['f']:.3f} tg={p['tg']:.3f}"
                f"   旧={old}  A(与)={new_a}  B(去通用词)={new_b}"
            )
            break
