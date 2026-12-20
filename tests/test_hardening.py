"""H1–H4 加固的测试（08 §10.2）。

这些条目大多是十几行的改动，但没有测试就会悄悄退化 —— 尤其是 ngram 那条：
它的症状是"偶尔召回一个不相关的文件"，不看日志根本发现不了。
"""

import pathlib
import sys
import tempfile

MAIN = pathlib.Path(__file__).resolve().parents[1]
SRC = MAIN / "src"
sys.path.insert(0, str(SRC))

import index_docs as idx
from memlib import db, llm, retrieve, store, text

results = []


def check(name, condition, detail=""):
    results.append((name, bool(condition), detail))
    print(("PASS " if condition else "FAIL ") + name + (f"  {detail}" if detail else ""))


# ---- H1 的实测结论：短查询不能拦 ----
# 08 §10.2-H1 抄自 claude-mem 的"~20 字以下不注入"。实测否决：
# 触发词主力就是两三字的词，拦掉等于把系统最强的通路关掉。
# 这里锁住"短查询必须仍能命中"这个前提，防止日后有人照搬那条建议。
corpus_dir = pathlib.Path(tempfile.mkdtemp())
(corpus_dir / "t.md").write_text(
    "---\nname: t\ndescription: 课表记忆插件\nmetadata:\n  type: project\n---\n正文\n",
    encoding="utf-8",
)
config = dict(db.load_config(MAIN / "config.toml"))
config["corpus"] = [{"label": "memory", "path": str(corpus_dir), "priority": 10, "enabled": True}]
db_path = corpus_dir / "mem.db"
db.ensure_schema(db_path)
conn = db.connect(db_path)
idx.run(conn, config, dry_run=False, prune=False, reembed=False, embedder=None, log=lambda _m: None)
fid = store.find_file_by_name(conn, "t")["id"]
store.add_triggers(conn, fid, ["课表"])
conn.commit()

ctx = {"order": ["trigger", "ngram"], "ngram_n": 2, "ngram_threshold": 0.5}
short = retrieve.retrieve(conn, "课表", context=ctx)
check(
    "H1a 两字查询仍能命中（短 prompt 闸门会掐死它）",
    "trigger" in short.path_used and short.candidates and short.candidates[0].name == "t",
    f"{short.path_used} {[c.name for c in short.candidates]}",
)

# ---- H4 ngram 的拉丁碎片（08 §14-D22，真 bug） ----
check(
    "H4a 拉丁整词：ok 不再切成 cookie 的碎片",
    "ok" not in text.ngrams("cookie", n=2),
    text.ngrams("cookie", n=2),
)
check("H4b 拉丁整词本身仍在", "cookie" in text.ngrams("cookie", n=2))
check(
    "H4c 下划线切成词，不是一坨",
    text.ngrams("astrbot_plugin_qzone", n=2) == ["astrbot", "plugin", "qzone"],
    text.ngrams("astrbot_plugin_qzone", n=2),
)
check(
    "H4d 中文段仍切字符 n-gram",
    text.ngrams("课表插件", n=2) == ["课表", "表插", "插件"],
    text.ngrams("课表插件", n=2),
)
check(
    "H4e 中英混排各走各的",
    set(text.ngrams("wsl迁移", n=2)) == {"wsl", "迁移"},
    text.ngrams("wsl迁移", n=2),
)

# 端到端：查询 "ok" 不该召回任何东西
ok_result = retrieve.retrieve(conn, "ok", context=ctx)
check("H4f 查询 ok 现在沉默", ok_result.empty, [c.name for c in ok_result.candidates])

# 但描述里真的有 "ok" 这个词时，应当命中（别修过头）
(corpus_dir / "w.md").write_text(
    "---\nname: w\ndescription: 状态 ok 的检查器\nmetadata:\n  type: project\n---\n正文\n",
    encoding="utf-8",
)
idx.run(conn, config, dry_run=False, prune=False, reembed=False, embedder=None, log=lambda _m: None)
wid = store.find_file_by_name(conn, "w")["id"]
store.add_triggers(conn, wid, ["状态检查"])
conn.commit()
ok_hit = retrieve.retrieve(conn, "状态 ok", context=ctx)
check(
    "H4g 真正的 ok 词仍能命中（没修过头）",
    any(c.name == "w" for c in ok_hit.candidates),
    [c.name for c in ok_hit.candidates],
)

# ---- H4 Qwen 回复：empty 与 malformed 必须分开 ----
check("H4h 空回复判为 empty", llm.JsonReply("empty", None, "").kind == "empty")
reply_ok = llm.extract_json('{"triggers": ["课表"]}')
check("H4i 正常 JSON 能抽出", reply_ok == {"triggers": ["课表"]}, reply_ok)
check("H4j 围栏 JSON 能抽出", llm.extract_json('```json\n{"a": 1}\n```') == {"a": 1})
check("H4k 带解释的 JSON 能抽出", llm.extract_json('好的，结果是 {"a": 1} 请查收') == {"a": 1})
check(
    "H4l 纯文本判为 malformed（不是 empty）",
    llm.extract_json("我觉得这个文件应该有三个触发词") is None,
)
check(
    "H4m JsonReply.ok 只在 ok 时为真",
    llm.JsonReply("ok", {"x": 1}, "").ok and not llm.JsonReply("malformed", None, "garbage").ok,
)

# ---- H2 会话级去重 ----
store.log_injection(conn, "h1", fid, "trigger", "warm", session_id="sess-A")
store.log_injection(conn, "h2", fid, "trigger", "warm", session_id="sess-B")
conn.commit()
check("H2a 时间窗口径照常", fid in store.recently_injected(conn, 6))
check("H2b 会话口径认自己的会话", fid in store.recently_injected(conn, 0, session_id="sess-A"))
check(
    "H2c 会话口径不认别的会话（时间窗为 0 时）",
    fid not in store.recently_injected(conn, 0, session_id="sess-Z"),
)
check(
    "H2d 旧行 session_id 为 NULL 不会被会话口径误伤",
    store.recently_injected(conn, 0, session_id=None) == set(),
)

# ---- H3 每路名次进 injection_log ----
res = retrieve.retrieve(conn, "课表", context=ctx)
ranks = res.ranks_of(fid)
check("H3a 有命中时能序列化出名次", ranks.startswith("{") and "trigger" in ranks, ranks)
check("H3b 未命中的文件给空对象", res.ranks_of(999999) == "{}", res.ranks_of(999999))
store.log_injection(conn, "h3", fid, "trigger", "warm", session_id="sess-C", route_ranks=ranks)
conn.commit()
row = conn.execute("SELECT route_ranks FROM injection_log ORDER BY id DESC LIMIT 1").fetchone()
check("H3c 名次真的落库了", row[0] == ranks, row[0])

conn.close()

passed = sum(1 for _, ok, _ in results if ok)
print(f"\n{passed}/{len(results)} 通过")
sys.exit(0 if passed == len(results) else 1)
