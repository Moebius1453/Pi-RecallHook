import pathlib
import statistics
import sys

MAIN = pathlib.Path(r"D:\ClaudecodeMem\main")
sys.path.insert(0, str(MAIN / "src"))

import numpy as np

from memlib import db, embed, store
from memlib import vector as vec

config = db.load_config(MAIN / "config.toml")
conn = db.connect(db.resolve_path(config["db"]["path"]))
client = embed.get_embedder(config, bulk=True)
dim = client.dim

rows = store.vector_rows(conn)
print(f"库内向量 {len(rows)} 条，dim={dim}")

matrix = vec.stack([blob for _, blob in rows], dim)
norms = np.linalg.norm(matrix, axis=1)
matrix = matrix / norms[:, None]

QUERIES = [
    ("课表那个插件怎么样了", "astrbot-timetable-plugin"),
    ("EDA 画板坐标和单位老出错", "eda-mcp-pitfalls"),
    ("整合包加了 mod 之后崩溃", "minecraft-modpack-journey"),
    ("长会话是不是会变笨", "long-session-degradation"),
    ("怎么减少上下文占用", None),
    ("今天晚饭吃什么", None),
    ("帮我看看那个水印工具", "watermarks-remover-install"),
]

INSTRUCTION = "为这个句子生成表示以用于检索相关文章："

print("\n" + "=" * 74)
for query, expect in QUERIES:
    for label, prefix in (("裸查询", ""), ("带指令", INSTRUCTION)):
        q = client.embed([prefix + query])[0]
        q = q / np.linalg.norm(q)
        scores = matrix @ q
        order = np.argsort(-scores)
        top = [(rows[i][0]["name"], float(scores[i])) for i in order[:4]]
        rest = [float(scores[i]) for i in order[4:]]
        hit = "✓" if expect and top[0][0] == expect else ("-" if expect is None else "✗")
        print(f"[{label}] {query}  期望={expect} {hit}")
        print(
            f"    第一 {top[0][1]:.3f} | 其余 中位 {statistics.median(rest):.3f} "
            f"最高 {max(rest):.3f}"
        )
        print("    " + " | ".join(f"{n}={s:.3f}" for n, s in top[:3]))
    print("-" * 74)

print("\n=== 阈值候选下的表现 ===")
for threshold in (0.40, 0.45, 0.50, 0.55, 0.60):
    correct = wrong = missed = 0
    for query, expect in QUERIES:
        q = client.embed([query])[0]
        q = q / np.linalg.norm(q)
        scores = matrix @ q
        order = np.argsort(-scores)
        best_name, best_score = rows[order[0]][0]["name"], float(scores[order[0]])
        if best_score < threshold:
            if expect:
                missed += 1
        elif expect is None:
            wrong += 1
        elif best_name == expect:
            correct += 1
        else:
            wrong += 1
    print(f"  阈值 {threshold:.2f}：命中 {correct}｜误召回 {wrong}｜漏掉 {missed}")
conn.close()
