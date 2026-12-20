"""触发词的"撞车率"实测：一个候选词会命中多少个文件？

用来定 fan-out 阈值，而不是拍一个数。同时看描述的语言分布。
"""

import collections
import pathlib
import sys

MAIN = pathlib.Path(r"D:\ClaudecodeMem\main")
sys.path.insert(0, str(MAIN / "src"))

from memlib import db, store
from memlib import text as textlib

config = db.load_config(MAIN / "config.toml")
conn = db.connect(db.resolve_path(config["db"]["path"]))
rows = store.list_files(conn)

corpus_text = {}
for row in rows:
    stem = pathlib.Path(row["path"]).stem.replace("-", " ")
    corpus_text[row["id"]] = textlib.normalize(f"{stem} {row['description'] or ''}")

print(f"文件 {len(rows)}\n")

# --- 描述语言分布 ---
latin = sum(
    1
    for r in rows
    if sum(c.isascii() and c.isalpha() for c in (r["description"] or ""))
    > sum(1 for c in (r["description"] or "") if "\u4e00" <= c <= "\u9fff")
)
print(f"description 以英文为主的文件：{latin}/{len(rows)}")
print(
    "  例：",
    [
        r["name"]
        for r in rows
        if sum(c.isascii() and c.isalpha() for c in (r["description"] or ""))
        > sum(1 for c in (r["description"] or "") if "\u4e00" <= c <= "\u9fff")
    ][:5],
)

# --- 所有 2-gram 的 fan-out 分布 ---
grams = collections.defaultdict(set)
for file_id, blob in corpus_text.items():
    for gram in textlib.ngrams(blob, n=2):
        grams[gram].add(file_id)

fanout = collections.Counter(len(v) for v in grams.values())
total = len(grams)
print(f"\n语料里共 {total} 个不同的 2-gram，按命中文件数分布：")
for size in sorted(fanout):
    if size > 6 and size != max(fanout):
        continue
    print(f"  命中 {size:2d} 个文件: {fanout[size]:4d} 个词  ({fanout[size] * 100 // total}%)")
big = sum(v for k, v in fanout.items() if k > 6)
print(f"  命中 >6 个文件: {big:4d} 个词 ({big * 100 // total}%)")

print("\n最泛滥的 2-gram（这些绝不能当触发词）：")
for gram, files in sorted(grams.items(), key=lambda kv: -len(kv[1]))[:12]:
    print(f"  {gram}  → {len(files)} 个文件")

# --- 人工草表里的候选触发词，实际 fan-out 是多少 ---
CANDIDATES = [
    "课表",
    "画板",
    "EDA",
    "WSL",
    "数模",
    "水印",
    "整合包",
    "插件",
    "桌宠",
    "纳新",
    "存档",
    "接线",
    "逆向",
    "日志",
    "架构",
    "赛",
    "项目",
    "记忆",
    "上下文",
    "模型",
    "配置",
    "压缩",
    "会话",
]
print("\n人工候选触发词的实际 fan-out：")
for word in CANDIDATES:
    hits = [r["name"] for r in rows if word.lower() in corpus_text[r["id"]]]
    flag = "  ← 太泛" if len(hits) > 3 else ""
    print(f"  {word:<7} {len(hits):2d} 个文件{flag}  {hits[:3]}")
conn.close()
