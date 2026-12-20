"""触发词与文件的**语义审计**（08 §39）。

## 它解决什么

触发词有个反复出现的病：**某个词能命中大量互不相干的发言，于是往注入块里塞无关指针**。
实测（§38）：排水剩的 163 个 `high` 簇里，44% 是被 `验证`/`启动`/`审查`/`信号` 这种词抢的，
而它们全都挂在 `always` 档的**行为规矩**类文件上 —— 话题词沾上行为规矩，
基本必然是噪声。

## 为什么现有的两个判据不够

| 判据 | 量的是什么 | 为什么不够 |
|---|---|---|
| `gen_triggers` 的闸门 | 语料内 DF、长度、归属 | 量的是 **62 个文件**里的撞车，而危害发生在**无界的查询空间** |
| `trigger_cohesion.py` | 命中发言彼此的**紧密度** | 一个词可以**既紧凑又横跨几十个话题**（`仓库` 0.99、`dll` 0.72、`验证` 0.60） |

**它们量的是簇内，缺的是簇间。** 所以 `验证`/`定位`/`仓库`/`dll` 这一整类结构性漏网。

本工具补两个**语义**口径。都不走触发机制，所以**不循环**：

### 一、按词看：W 的发言真的指向它那个文件吗

对触发词 W 和它所属的文件 F：把命中 W 的每条真实发言拿去和**全部文件的描述向量**比余弦，
看 F 在多少条里进了 top3。

    课表    1.00  → 好词（发言确实指向 astrbot-timetable-plugin）
    空格    0.00  → 泛化词
    验证    0.00  → 泛化词

**顺带算出"这些发言实际指向谁"** —— 这是本工具最有用的一列。它能分开两种完全不同的病：

    openbmc  归属 english-docs-anxiety，但发言实际指向 openbmc-learning
             ⇒ **词是对的，归属错了**。处置是改归属，不是归档
    空格     归属 iverilog-setup，发言指向散乱
             ⇒ **词是泛化的**。处置是归档

自动归档会把这两种一起干掉，所以**这个判据只当筛子，判断留给人**。

### 二、按文件看：它的描述代表得住自己的触发词吗

对文件 F：把它全部触发词命中的发言收集起来，算它们到 F 描述向量的平均余弦。
低 = 描述没代表住这些触发词实际拉进来的东西（要么描述该重写，要么触发词该清）。

## 已知的边界（别当成自动判据）

三次试错换来的（§39 有全部过程）：

1. **"W 的发言里 F 被召回的比例"是循环的** —— F 被召回正是因为 W 触发了它。
   实测几乎全 1.00，只有归档/缺失文件是 0.00。**作废。**
2. **"扇出"（同时有几个别的文件在响）量的是周边词汇丰不丰富**，不是区分度 ——
   `wsl`/`cmo` 是好词却高。**作废。**
3. 本工具的语义口径**两极分得开、中间糊**：`0.2~0.8` 那一带好坏混着
   （`matlab` 0.55 是好词，`新对话` 0.55 是坏的）。**没有阈值能干净切开。**

4. **必须做 hubness 校正，否则结论是错的。** 第一版没减"hub 度"，
   `idm-install`（描述里通用技术词最多）在 24 个嫌疑词里当了 **6 次**
   "实际指向"、`cloudcli-web-ui` 当了 4 次 —— 它们不是话题中心，只是对谁都像。
   校正后嫌疑词从 24 降到 **17**。

实测（2026-09-17）：187 个在用触发词里，**17 个落进 `< 0.2` 的强嫌疑区**。
判据的作用是把 187 缩到 17，**剩下那步是人做的**（§39：它不能自动归档 ——
"词泛化"和"归属错"的处置完全相反，判据只能指出是哪一类）。

### ⚠️ 嫌疑名单**不能整批归档**（§39-补，当场踩到）

按本工具的名单把 16 个嫌疑词一次处理掉，**检索基线从 15/18 掉到 13/18** ——
`led` 和 `会话` 确实区分度低（`led` 是 `called`/`failed`/`enabled` 的子串），
**但它同时在少数几条上提供着唯一的入口**：

    姿态检测的 led 灯   → 靠 `led` 命中 pov-led-display
    长会话是不是会变笨   → 靠 `会话` 命中 long-session-degradation

**"有噪声"不等于"该删"。每处理一批，立刻跑 `tests/test_retrieval_baseline.py`。**
判错了用 `memctl unretire <词>` 撤回（这个命令就是那次补的 —— 归档一度没有撤销口）。

    python src\\trigger_audit.py              # 两栏报告
    python src\\trigger_audit.py --json
    python src\\trigger_audit.py --zone 0.2   # 只看嫌疑区
"""

import argparse
import collections
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

from memlib import cohesion, db
from memlib import vector as vec

# 一条发言至少被这个数以上的发言命中，才纳入统计 —— 样本太薄的分数没有意义。
MIN_UTTERANCES = 3
# "指向正确"的判据：目标文件的描述向量排进前几名。取 3 而不是 1，
# 是因为描述向量本身就粗（§33：文件两两余弦中位 0.507，信噪间距只有 0.15）。
TOP_K = 3


def build_tables(connection):
    """触发词 → 所属文件；文件名/描述/描述向量。"""
    trigger_files: dict[str, set[str]] = collections.defaultdict(set)
    for keyword, name in connection.execute(
        "SELECT t.keyword, f.name FROM triggers t JOIN files f ON f.id=t.file_id "
        "WHERE t.status='active'"
    ):
        trigger_files[keyword].add(name)

    rows = connection.execute(
        "SELECT name, description, desc_vector FROM files "
        "WHERE desc_vector IS NOT NULL AND missing_since IS NULL"
    ).fetchall()
    names = [row[0] for row in rows]
    descriptions = {row[0]: row[1] or "" for row in rows}
    matrix = np.stack([vec.unpack(row[2], 512) for row in rows])
    matrix /= np.linalg.norm(matrix, axis=1, keepdims=True) + 1e-9
    return trigger_files, names, descriptions, matrix


def hubness(unit: np.ndarray, matrix: np.ndarray) -> np.ndarray:
    """每个文件的"hub 度"：它对**全部发言**的平均余弦（08 §39）。

    **不减掉它会得出荒谬结论。** 这是嵌入检索里的经典 hubness 偏差：
    描述越泛（塞了越多通用技术词）的文件，跟所有发言的余弦都偏高，
    于是四处"赢" top-1。实测第一版没减，`idm-install` 在 24 个嫌疑词里
    当了 **6 次**"实际指向"，`cloudcli-web-ui` 当了 4 次 —— 它们不是话题中心，
    只是描述里通用词多。

    减掉之后，排的是"**相对于它的常态，这条发言有多向它靠**"，才是真的吸引力。
    """
    return (unit @ matrix.T).mean(axis=0)


def centred(unit_rows: np.ndarray, matrix: np.ndarray, hub: np.ndarray) -> np.ndarray:
    return unit_rows @ matrix.T - hub


def audit_triggers(index, trigger_files, names, matrix, hub, min_n: int):
    """按词看：每个在用触发词的语义指向（已做 hubness 校正）。"""
    lookup = {name: i for i, name in enumerate(names)}
    utterances = index.texts
    unit = index.unit

    reports = []
    for keyword, owners in sorted(trigger_files.items()):
        rows = [i for i, text in enumerate(utterances) if keyword in text]
        if len(rows) < min_n:
            continue
        score = centred(unit[rows], matrix, hub)
        hit, point_at = 0, collections.Counter()
        for vector in score:
            point_at[names[int(np.argmax(vector))]] += 1
            targets = [lookup[name] for name in owners if name in lookup]
            if targets:
                best = max(vector[t] for t in targets)
                if int((vector > best).sum()) < TOP_K:
                    hit += 1
        top_owner, top_count = point_at.most_common(1)[0]
        reports.append(
            {
                "keyword": keyword,
                "owners": sorted(owners),
                "utterances": len(rows),
                "top3_rate": hit / len(rows),
                # 发言实际指向最多的那个文件（hubness 校正后）。
                # **和 owners 不一致就是归属可疑** —— 这一列分开"词泛化"和"词对但挂错文件"。
                "points_at": top_owner,
                "points_at_share": top_count / len(rows),
                "misattributed": (top_owner not in owners) and (top_count / len(rows) >= 0.3),
            }
        )
    reports.sort(key=lambda item: item["top3_rate"])
    return reports


def audit_files(index, trigger_files, names, descriptions, matrix, hub, min_n: int):
    """按文件看：它自己的触发词拉进来的发言，有多少真指向它（同样做了校正）。"""
    lookup = {name: i for i, name in enumerate(names)}
    utterances = index.texts
    unit = index.unit

    by_file: dict[str, list[int]] = collections.defaultdict(list)
    for keyword, owners in trigger_files.items():
        rows = [i for i, text in enumerate(utterances) if keyword in text]
        for name in owners:
            by_file[name].extend(rows)

    reports = []
    for name, rows in by_file.items():
        unique = sorted(set(rows))
        if len(unique) < min_n or name not in lookup:
            continue
        score = centred(unit[unique], matrix, hub)
        own = score[:, lookup[name]]
        in_top3 = sum(1 for vector in score if int((vector > vector[lookup[name]]).sum()) < TOP_K)
        reports.append(
            {
                "file": name,
                "description": (descriptions.get(name) or "")[:60],
                "triggers": sum(1 for k, o in trigger_files.items() if name in o),
                "utterances": len(unique),
                "top3_rate": in_top3 / len(unique),
                "mean_corrected": float(own.mean()),
                "best_corrected": float(own.max()),
            }
        )
    reports.sort(key=lambda item: item["top3_rate"])
    return reports


def main() -> None:
    parser = argparse.ArgumentParser(description="触发词与文件的语义审计（探针，不 assert）。")
    parser.add_argument("--config", type=Path, default=db.DEFAULT_CONFIG_PATH)
    parser.add_argument("--db", type=Path, default=None)
    parser.add_argument(
        "--zone", type=float, default=0.2, help="只列 top3 率低于这个值的触发词（0 = 全部）"
    )
    parser.add_argument("--min-n", type=int, default=MIN_UTTERANCES)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    config = db.load_config(args.config)
    connection = db.connect(args.db or db.resolve_path(config["db"]["path"]))

    index = cohesion.UtteranceIndex.load(connection, config, lambda _m: None)
    if index is None:
        parser.exit(1, "建不出向量索引 —— 先跑 capture.py 和 index_docs.py\n")

    trigger_files, names, descriptions, matrix = build_tables(connection)
    hub = hubness(index.unit, matrix)
    print(
        f"hub 度（文件对全部发言的平均余弦）中位 {np.median(hub):.3f}｜"
        f"最高 {hub.max():.3f}（{names[int(np.argmax(hub))]}）",
        file=sys.stderr,
    )
    by_word = audit_triggers(index, trigger_files, names, matrix, hub, args.min_n)
    by_file = audit_files(index, trigger_files, names, descriptions, matrix, hub, args.min_n)

    if args.json:
        print(json.dumps({"triggers": by_word, "files": by_file}, ensure_ascii=False, indent=2))
        return

    suspect = [item for item in by_word if item["top3_rate"] < args.zone]
    print(
        f"在用触发词 {len(trigger_files)} 个｜发言 {len(index.texts)} 条"
        f"｜纳入统计 {len(by_word)} 个（发言 ≥{args.min_n}）"
    )
    print(f"top3 率 < {args.zone} 的嫌疑词：**{len(suspect)} 个**\n")

    print("── 一、嫌疑触发词（top3 率升序）")
    print(f"  {'词':<12}{'top3率':>7}{'发言':>6}  {'归属是否可疑':<14}{'实际指向':<30}所属文件")
    for item in suspect:
        flag = "★ 归属可疑" if item["misattributed"] else ""
        print(
            f"  {item['keyword']:<12}{item['top3_rate']:>7.2f}{item['utterances']:>6}  "
            f"{flag:<14}{item['points_at'][:28]:<30}{'、'.join(item['owners'])[:26]}"
        )

    print("\n── 二、描述与触发词最脱节的文件（平均余弦升序）")
    print(f"  {'文件':<30}{'触发词':>6}{'发言':>6}{'top3率':>8}{'校正均分':>9}")
    for item in by_file[:15]:
        print(
            f"  {item['file'][:28]:<30}{item['triggers']:>6}{item['utterances']:>6}"
            f"{item['top3_rate']:>8.2f}{item['mean_corrected']:>9.3f}"
        )

    print("\n判读：**归属可疑** = 这些发言实际指向的是另一个文件 ⇒ 该改归属，不是归档。")
    print("      没标的 = 发言指向散乱 ⇒ 该词本身泛化，**考虑**归档。")
    print()
    print("⚠️ **别整批归档！** 实测 2026-09-17：按本表把 16 个嫌疑词一次处理掉，")
    print("   检索基线从 **15/18 掉到 13/18** —— `led` 和 `会话` 正在承担真实查询")
    print('   （"姿态检测的 led 灯" / "长会话是不是会变笨"）。')
    print("   **每处理一批，立刻跑 python tests/test_retrieval_baseline.py。**")
    print("   判错了用 `memctl unretire <词>` 撤回。")


if __name__ == "__main__":
    main()
