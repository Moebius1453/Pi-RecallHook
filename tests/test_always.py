"""always.py 的测试：always 档 → MEMORY.md（04 §6.1）。

核心命题只有一条：**机器只能碰自己那两个标记之间**。所有用例都在验它，
因为被写坏的是人格层，没有第二次机会。
"""

import pathlib
import sys
import tempfile

MAIN = pathlib.Path(__file__).resolve().parents[1]
SRC = MAIN / "src"
sys.path.insert(0, str(SRC))

import index_docs as idx
import tier as tier_cli
from memlib import always, db, store

results = []


def check(name, condition, detail=""):
    results.append((name, bool(condition), detail))
    print(("PASS " if condition else "FAIL ") + name + (f"  {detail}" if detail else ""))


def silent(_message):
    pass


MEMORY_MD = """# 行为规矩（强制生效）

- **手写的规矩**：这段一个字都不许动。

# 记忆索引

- [手写条目](handwritten.md) — 手工维护的描述

## 其他项目记忆位置

- **别处**：`C:\\somewhere\\memory\\`
"""

tmp = pathlib.Path(tempfile.mkdtemp())
always.BACKUP_DIR = tmp / "backups"

corpus_dir = tmp / "corpus"
corpus_dir.mkdir()
(corpus_dir / "MEMORY.md").write_text(MEMORY_MD, encoding="utf-8")
(corpus_dir / "a-rule.md").write_text(
    "---\nname: a-rule\ndescription: 一条行为规矩\nmetadata:\n  type: feedback\n---\n正文\n",
    encoding="utf-8",
)
(corpus_dir / "b-profile.md").write_text(
    "---\nname: b-profile\ndescription: 身份\nmetadata:\n  type: user\n---\n正文\n",
    encoding="utf-8",
)
(corpus_dir / "c-project.md").write_text(
    "---\nname: c-project\ndescription: 一个项目\nmetadata:\n  type: project\n---\n正文\n",
    encoding="utf-8",
)

config = dict(db.load_config(MAIN / "config.toml"))
config["corpus"] = [{"label": "memory", "path": str(corpus_dir), "priority": 10, "enabled": True}]

db_path = tmp / "mem.db"
db.ensure_schema(db_path)
conn = db.connect(db_path)
idx.run(conn, config, dry_run=False, prune=False, reembed=False, embedder=None, log=silent)

# ---- T1 初值映射：一律 warm ----
#
# 2026-09-18 改的：原来 `rule/profile → always`，按 kind 自动进常驻档。作废了 ——
# **kind 是内容分类，always 是人格层**，两回事。按 kind 映射的后果是"每写一条新规矩
# 就自动顶掉一个常驻名额"（实测把 always 顶到 23/21）。现在 always 只能人来给，
# 或者 regrade 按使用频率晋升。
rows = {r["name"]: r for r in store.always_rows(conn)}
check("T1a 初值一律 warm —— 没有任何文件按 kind 自动进 always", not rows, sorted(rows))
check("T1b project 也不进 always", "c-project" not in rows, sorted(rows))

# 下面 T2 起要验的是"always → MEMORY.md"那条通路，所以这里**显式**把两份钉进 always。
# 这不是绕过测试，这本来就是改映射之后的正常用法。
by_name = {r["name"]: r for r in store.list_files(conn)}
for name in ("a-rule", "b-profile"):
    store.set_tier(conn, by_name[name]["id"], "always", reason="manual", actor="agent")
conn.commit()

# ---- T2 首次插入：落在锚点前，区外不动 ----
path = corpus_dir / "MEMORY.md"
report = always.sync(conn, config, apply=False)
check("T2a dry-run 动作是 inserted", report["action"] == "inserted", report["action"])
check("T2b dry-run 不写盘", path.read_text(encoding="utf-8") == MEMORY_MD)
check("T2c dry-run 不备份", report["backup"] is None)

report = always.sync(conn, config, apply=True)
text = path.read_text(encoding="utf-8")
check("T2d 已写盘", report["written"] and report["action"] == "inserted", report["action"])
check(
    "T2e 备份已生成",
    report["backup"] and pathlib.Path(report["backup"]).read_text(encoding="utf-8") == MEMORY_MD,
)
check("T2f 机器段落在 # 记忆索引 之前", text.index(always.MARKER_BEGIN) < text.index("# 记忆索引"))
check("T2g 手写规矩原样保留", "- **手写的规矩**：这段一个字都不许动。" in text)
check("T2h 手写条目原样保留", "- [手写条目](handwritten.md) — 手工维护的描述" in text)
check("T2i 末尾的别处指路原样保留", "`C:\\somewhere\\memory\\`" in text)
check(
    "T2j 两个 always 文件各一行",
    text.count("](a-rule.md)") == 1 and text.count("](b-profile.md)") == 1,
)
check("T2k project 不出现", "](c-project.md)" not in text)

# ---- T3 幂等 ----
report = always.sync(conn, config, apply=True)
check("T3a 重跑是 unchanged", report["action"] == "unchanged", report["action"])
check("T3b unchanged 时不写盘", report["written"] is False)
check("T3c 文件逐字节没变", path.read_text(encoding="utf-8") == text)

# ---- T4 always 集合变了 → 原地替换，区外仍不动 ----
before_outside = text.split(always.MARKER_END, 1)[1]
store.set_tier(conn, by_name["a-rule"]["id"], "warm", reason="manual", actor="agent")
conn.commit()
report = always.sync(conn, config, apply=True)
after = path.read_text(encoding="utf-8")
check("T4a 动作是 replaced", report["action"] == "replaced", report["action"])
check("T4b 退档的文件已移出", "](a-rule.md)" not in after)
check("T4c 标记区外逐字节未变", after.split(always.MARKER_END, 1)[1] == before_outside)
check(
    "T4d 标记仍成对", after.count(always.MARKER_BEGIN) == 1 and after.count(always.MARKER_END) == 1
)

# ---- T5 标记不成对 → 拒绝改写 ----
broken = tmp / "broken.md"
broken.write_text(f"# 标题\n\n{always.MARKER_BEGIN}\n乱七八糟\n", encoding="utf-8")
try:
    always.splice(broken.read_text(encoding="utf-8"), "新内容")
    check("T5a 标记不成对必须报错", False, "没有抛异常")
except always.MarkerError:
    check("T5a 标记不成对必须报错", True)
check("T5b 坏文件没被碰过", broken.read_text(encoding="utf-8").endswith("乱七八糟\n"))

# ---- T6 没有锚点 → 追加到末尾 ----
plain = "# 只有标题\n\n一些内容\n"
updated, action = always.splice(plain, "SECTION")
check("T6a 无锚点时追加", action == "appended", action)
check("T6b 追加不破坏原文", updated.startswith("# 只有标题\n\n一些内容"))
check("T6c 追加内容在末尾", updated.rstrip().endswith("SECTION"))

# ---- T7 超编：报告而不静默丢弃 ----
store.set_tier(conn, by_name["a-rule"]["id"], "always", reason="manual", actor="agent")
conn.commit()
store.set_meta(conn, "always_cap", "1")
kept, evicted = always.select(conn)
check("T7a 超编被截到 cap", len(kept) == 1, f"kept={len(kept)}")
check("T7b 挤掉的有名单，不是静默", len(evicted) == 1, f"evicted={len(evicted)}")
section = always.render_section(conn)
check("T7c 超编写进区块里", "超编未列出" in section)
check("T7d 规则优先于身份（kind 排序）", kept[0]["name"] == "a-rule", [r["name"] for r in kept])
store.set_meta(conn, "always_cap", "15")

# ---- T8 空 always 集不炸 ----
conn.execute("UPDATE files SET tier='warm'")
conn.commit()
section = always.render_section(conn)
check(
    "T8a 空集照样成对",
    section.count(always.MARKER_BEGIN) == 1 and section.count(always.MARKER_END) == 1,
)
check("T8b 空集有说明文字", "暂无 always" in section)

# ---- T9 tier.py 的回填只碰没有 tier_events 的行 ----
fresh = tmp / "fresh2.db"
db.ensure_schema(fresh)
conn2 = db.connect(fresh)
idx.run(conn2, config, dry_run=False, prune=False, reembed=False, embedder=None, log=silent)
conn2.execute("UPDATE files SET tier='warm'")  # 假装是没跑过映射的老库
conn2.commit()
info = tier_cli.init_tiers(conn2, apply=True, log=silent)
conn2.commit()
# 回填现在**一行都不动**（初值一律 warm，而这三行本来就是 warm）。
# 下面这条验的是"回填跑得动且不误伤"，不是"它能把谁顶成 always"。
check("T9a 回填不动任何行（初值一律 warm）", len(info["moved"]) == 0, info["moved"])
info2 = tier_cli.init_tiers(conn2, apply=True, log=silent)
check("T9b 再跑不动了（已被 tier 系统接管）", len(info2["moved"]) == 0, info2["moved"])

# ---- T10 没有 memory 语料根时安静跳过 ----
noconf = dict(config)
noconf["corpus"] = [{"label": "repo", "path": str(corpus_dir), "priority": 90, "enabled": True}]
report = always.sync(conn, noconf, apply=True)
check("T10a 找不到 memory 根 → ok=False", report["ok"] is False, report.get("reason"))

conn.close()
conn2.close()

passed = sum(1 for _, ok, _ in results if ok)
print(f"\n{passed}/{len(results)} 通过")
sys.exit(0 if passed == len(results) else 1)
