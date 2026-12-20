"""TF-IDF 兜底的性能与**可分离性**实测。

可分离性 = 正样本最低首名分 vs 负样本最高分。这个比值决定阈值能不能定，
也决定 TF-IDF 到底值不值得开。性能早已证明不是瓶颈（查询 0.05ms）。
"""

import pathlib
import statistics
import sys
import time

MAIN = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(MAIN / "src"))

from memlib import db, store, tfidf
from memlib import vector as vec

POSITIVE = [
    ("课表那个插件怎么样了", "astrbot-timetable-plugin"),
    ("帮我看看水印工具", "watermarks-remover-install"),
    ("EDA 画板坐标老出错", "eda-mcp-pitfalls"),
    ("长会话是不是会变笨", "long-session-degradation"),
    ("iverilog 编译带空格路径挂了", "iverilog-setup"),
    ("Docker 账号注册卡住了", "docker-setup"),
    ("把 CMO 地图瓦片换掉", "cmo-map-overhaul"),
    ("steam dlc 怎么解锁", "eu5-dlc-unlock"),
    ("WSL 迁移", "wsl-migration-guide"),
    ("MATLAB 的 MCP 插件", "matlab-agentic-toolkit"),
]
NEGATIVE = ["今天晚饭吃什么", "随便聊聊", "你叫什么名字", "啊啊啊啊啊", "嗯", "123"]

config = db.load_config(MAIN / "config.toml")
conn = db.connect(db.resolve_path(config["db"]["path"]))
texts = [store.embed_text(r["path"], r["description"]) for r in store.list_files(conn)]


def timeit(fn, n=5):
    samples = []
    for _ in range(n):
        start = time.perf_counter()
        fn()
        samples.append((time.perf_counter() - start) * 1000)
    return statistics.median(samples)


tokens = [tfidf.tokenize(t) for t in texts]
idf = tfidf.build_idf(tokens)
distinct = len({token for row in tokens for token in row})
print("=== 规模 ===")
print(
    f"  语料 {len(texts)} 条｜不同 token {distinct} 个｜桶数 {tfidf.DIM}"
    f"｜每桶平均 {distinct / tfidf.DIM:.2f} 个"
)

print()
print("=== 性能 ===")
for label, fn in (
    ("分词全部", lambda: [tfidf.tokenize(t) for t in texts]),
    ("建 IDF", lambda: tfidf.build_idf(tokens)),
    ("编码全部", lambda: [tfidf.encode(t, idf) for t in texts]),
    ("编码一条查询", lambda: tfidf.encode("课表那个插件怎么样了", idf)),
):
    print(f"  {label:<14} {timeit(fn):8.3f} ms")

rows = store.tfidf_rows(conn)
if not rows:
    print("\n库里没有 TF-IDF 向量 —— 先跑 index_docs.py")
    sys.exit(1)
if len(rows[0][1]) != tfidf.DIM * 4:
    print(f"\n库内向量维度 {len(rows[0][1]) // 4} ≠ 代码 {tfidf.DIM} —— 需要重建（index_docs.py）")
    sys.exit(1)

matrix = vec.stack([blob for _, blob in rows], tfidf.DIM)
names_all = [row[0]["name"] for row in rows]

# 每条查询：目标文件的实际得分 + 最高噪声得分
target_scores = []
for query, expect in POSITIVE:
    query_vector = vec.unpack(vec.pack(tfidf.encode(query, idf)), tfidf.DIM)
    scores = vec.cosine_topk(query_vector, matrix, len(rows))
    target_scores.append(next((s for i, s in scores if names_all[i] == expect), 0.0))

noise_scores = []
for query in NEGATIVE:
    query_vector = vec.unpack(vec.pack(tfidf.encode(query, idf)), tfidf.DIM)
    top = vec.cosine_topk(query_vector, matrix, 1)
    noise_scores.append(top[0][1] if top else 0.0)

print()
print("=== 目标文件得分 vs 噪声（真正的可分离性）===")
for (query, expect), score in zip(POSITIVE, target_scores):
    mark = "高于噪声" if score > max(noise_scores) else "★低于噪声"
    print(f"  {score:.4f}  {mark:<10} {expect[:28]:<30} {query[:24]}")
print(f"  噪声最高 {max(noise_scores):.4f}")

print()
print("=== 阈值扫描（在这个语料上）===")
print("  阈值   召回(正样本命中)   误召回(负样本被召回)")
for threshold in (0.06, 0.08, 0.09, 0.10, 0.12, 0.15):
    recall = sum(1 for s in target_scores if s >= threshold and s > 0)
    # 目标文件必须同时是首名才算"命中"，这里只算"过阈值"，故另算首名命中
    first_hit = 0
    for (query, expect), score in zip(POSITIVE, target_scores):
        if score < threshold:
            continue
        query_vector = vec.unpack(vec.pack(tfidf.encode(query, idf)), tfidf.DIM)
        top = vec.cosine_topk(query_vector, matrix, 1)
        if top and names_all[top[0][0]] == expect:
            first_hit += 1
    false_recall = sum(1 for s in noise_scores if s >= threshold)
    print(
        f"  {threshold:.2f}   {first_hit}/{len(POSITIVE)} 首位命中，"
        f"{recall}/{len(POSITIVE)} 过阈值      {false_recall}/{len(NEGATIVE)}"
    )

print()
print("=== 判读 ===")
best = max(noise_scores)
usable = [t for t in (0.06, 0.08, 0.09, 0.10, 0.12, 0.15) if t > best]
print(f"  噪声上限 {best:.4f}；高于它才有零误召回的阈值可选。")
if usable:
    print(f"  → 存在零误召回的阈值（如 {usable[0]:.2f}）。代价是召回变低 ——")
    print("    这是**精度优先**的兜底：只在字面强命中时出手，宁缺勿滥（04 §5.4）。")
else:
    print("  → 不存在零误召回的阈值。")
conn.close()
