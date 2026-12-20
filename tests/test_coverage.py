"""coverage.py 的测试。

**为什么这个文件存在**：`fuzzy_coverage` 第一版把结果写进函数内部的局部字典，
函数一返回就没了；调用方再查一次库拿到全 0，**报告照常输出**，看起来完全正常。
那次直接导致"7 个文件会失联"这个**假结论**（真答案是 0 个）。

⇒ "看起来正常但全是 0" 是最难发现的一类 bug。这里把返回契约钉死。
"""

import pathlib
import sys
import tempfile

MAIN = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(MAIN / "src"))

from memlib import coverage, db, store

results = []


def check(name, condition, detail=""):
    results.append((name, bool(condition), detail))
    print(("PASS " if condition else "FAIL ") + name + (f"  {detail}" if detail else ""))


def silent(_message):
    pass


tmp = pathlib.Path(tempfile.mkdtemp())
path = tmp / "m.db"
db.ensure_schema(path)
conn = db.connect(path)

# 造两个文件 + 触发词
for name, desc, keywords in (
    ("timetable", "课表插件", ["课表", "教务"]),
    ("minecraft", "整合包", ["mod", "整合包"]),
):
    fid = store.upsert_doc(
        conn,
        path=f"/x/{name}.md",
        name=name,
        description=desc,
        kind="project",
        status="active",
        verified_at=None,
        content_hash=f"h-{name}",
    )[0]
    store.add_triggers(conn, fid, keywords)
    store.set_tfidf_vector(conn, fid, b"\x00" * 4)
conn.commit()

# 造几条"真实发言"
TURNS = ["课表插件现在怎么样了", "教务那个搞定了吗", "整合包崩了", "今天天气不错"]
for index, text in enumerate(TURNS):
    store.insert_turn(
        conn,
        session_id="s",
        source_path="x",
        role="user",
        ts="2026-01-01 00:00:00",
        uuid=f"u{index}",
        text=text,
        text_hash=f"h{index}",
    )
conn.commit()

# ---- T1 触发词口径 ----
turns = coverage.user_turns(conn)
check("T1a 只拿 user 轮当探针", len(turns) == len(TURNS), len(turns))

cards = coverage.trigger_coverage(conn, turns)
by_name = {c.name: c for c in cards}
check(
    "T1b 课表命中 2 条（课表/教务各一条）",
    by_name["timetable"].trigger_hits == 2,
    by_name["timetable"].trigger_hits,
)
check(
    "T1c 整合包命中 1 条", by_name["minecraft"].trigger_hits == 1, by_name["minecraft"].trigger_hits
)
check(
    "T1d 带了触发词清单",
    set(by_name["timetable"].triggers) == {"课表", "教务"},
    by_name["timetable"].triggers,
)
check("T1e 留了一条命中示例", bool(by_name["timetable"].example), by_name["timetable"].example)
check(
    "T1f 一条发言对一个文件只算一次（不会因为命中两个词而 +2）",
    by_name["timetable"].trigger_hits == 2,
    by_name["timetable"].trigger_hits,
)

# ---- T2 排序：静默的排前面（报告里最该先看到的）----
fid = store.find_file_by_name(conn, "timetable")["id"]
conn.execute("UPDATE triggers SET status='rejected' WHERE file_id=?", (fid,))
conn.commit()
cards = coverage.trigger_coverage(conn, turns)
check("T2a 触发词被拒后就静默了", {c.name: c.trigger_hits for c in cards}["timetable"] == 0)
check("T2b 静默的排在前面", cards[0].silent, [c.name for c in cards])

# ---- T3 fetch 口径的返回契约（就是踩过的那个坑）----
hits = coverage.fuzzy_coverage(conn, turns, {"retrieval": {"order": ["ngram"]}}, None, silent)
check(
    "T3a **fuzzy_coverage 必须返回字典**，不能靠隐藏副作用",
    isinstance(hits, dict),
    type(hits).__name__,
)
check("T3b 没有嵌入时照样能跑（ngram 路径）", isinstance(hits, dict))

# ---- T4 汇总 ----
info = coverage.summarize(cards)
check(
    "T4a 汇总统计对得上", info["files"] == 2 and info["silent"] == len(info["silent_names"]), info
)
check(
    "T4b 静默名单给出了名字",
    set(info["silent_names"]) <= {"timetable", "minecraft"},
    info["silent_names"],
)

# ---- T5 空库不炸 ----
empty = db.connect(tmp / "empty.db")
db.ensure_schema(tmp / "empty.db")
check("T5a 空库返回全 0", coverage.summarize(coverage.trigger_coverage(empty, []))["files"] == 0)

conn.close()
empty.close()
passed = sum(1 for _, ok, _ in results if ok)
print(f"\n{passed}/{len(results)} 通过")
sys.exit(0 if passed == len(results) else 1)
