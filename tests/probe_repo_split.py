"""模拟：把 project/skill 类记忆搬到 repo 语料，会改变什么。

不改真实配置、不动真实文件 —— 复制几个 md 到临时目录，用临时 config 跑一遍
index_docs + hook_inject，看**实际输出**变了什么。

用法：python tests/probe_repo_split.py
"""

import pathlib
import shutil
import sys
import tempfile

MAIN = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(MAIN / "src"))

import index_docs as idx
from memlib import always, corpus, db, frontmatter, render, store

MEMORY_DIR = None
CONFIG = db.load_config(MAIN / "config.toml")
for root in CONFIG.get("corpus", []):
    if root.get("label") == "memory":
        MEMORY_DIR = pathlib.Path(root["path"])


def silent(_message):
    pass


def line_count(text):
    return len([l for l in text.splitlines() if l.strip()])


print("=== 0. 现状 ===")
print(f"memory 目录：{MEMORY_DIR}")
print(f"启用的语料根：{[r['label'] for r in corpus.enabled_roots(CONFIG)]}")
print()

tmp = pathlib.Path(tempfile.mkdtemp())

# ---- 1. 挑几个 project / know-how 类的文件搬过去（只复制，不动原件）----
MOVE = [
    "minecraft-modpack-journey.md",
    "claude-code-plugins.md",
    "ai-eda-jlceda-notes.md",
    "matlab-agentic-toolkit.md",
    "math-modeling.md",
]
repo_dir = tmp / "repo"
repo_dir.mkdir()
moved = []
for name in MOVE:
    source = MEMORY_DIR / name
    if not source.exists():
        continue
    shutil.copy2(source, repo_dir / name)
    meta = frontmatter.parse(source.read_text(encoding="utf-8", errors="replace"), source.stem)
    moved.append((name, meta.kind, frontmatter.tier_for_kind(meta.kind)))

print("=== 1. 搬走的文件（按 kind 看它们本来是什么档）===")
for name, kind, tier in moved:
    print(f"  {name:<36} kind={kind:<9} → tier={tier}")
print()

# ---- 2. 双语料配置 ----
split_config = dict(CONFIG)
split_config["corpus"] = [
    {**root, "enabled": True}
    if root.get("label") == "memory"
    else {"label": "repo", "path": str(repo_dir), "priority": 90, "enabled": True}
    if root.get("label") == "repo"
    else root
    for root in CONFIG.get("corpus", [])
]
# 把 memory 里那 5 个剪掉，模拟"搬走"而不是"复制"
shutil.copytree(MEMORY_DIR, tmp / "memory", ignore=shutil.ignore_patterns(*MOVE))
for root in split_config["corpus"]:
    if root.get("label") == "memory":
        root["path"] = str(tmp / "memory")

print("=== 2. 双语料下，注入块的表头 ===")
left = render.build_header(CONFIG)
right = render.build_header(split_config)
print(f"  单语料（{len(left)} 字）：{left}")
print(f"  双语料（{len(right)} 字）：{right}")
print(f"  → 表头多 {len(right) - len(left)} 字，**每一轮都要付**")
print()

# ---- 3. 索引两边，看 label 怎么变 ----
conn = db.connect(tmp / "m.db")
db.ensure_schema(tmp / "m.db")
idx.run(conn, split_config, dry_run=False, prune=False, reembed=False, embedder=None, log=silent)
print("=== 3. 入库后的路径标签 ===")
for row in conn.execute("select name, path, kind, tier from files order by path limit 6"):
    print(f"  {render.label_for(row[1], split_config):<44} kind={row[2]} tier={row[3]}")
print()

# ---- 4. always 档：MEMORY.md 的链接还对不对 ----
print("=== 4. always 档的文件在不在 memory 根里 ===")
memory_root = always.memory_root(split_config)
print(f"  MEMORY.md 所在根：{memory_root}")
inside, outside = [], []
for row in store.always_rows(conn):
    (inside if pathlib.Path(row["path"]).parent == memory_root else outside).append(row["name"])
print(f"  always 档在 memory 根内：{len(inside)} 个")
print(f"  **在根外**（MEMORY.md 的相对链接会指错）：{outside or '无'}")
print()

# ---- 5. 检索能不能找到 repo 里的东西 ----
print("=== 5. 检索 repo 里的文件 ===")
from memlib import retrieve

ctx = retrieve.build_context(split_config, conn)
for query in ("minecraft 整合包", "matlab toolkit", "eda 坐标"):
    result = retrieve.retrieve(conn, query, context=ctx)
    top = [(c.name, c.source) for c in result.candidates[:2]]
    print(f"  {query:<18} → {top or '（无命中）'}")
conn.close()
shutil.rmtree(tmp, ignore_errors=True)
print()
print("临时目录已清理；真实配置与文件**未被触碰**。")
