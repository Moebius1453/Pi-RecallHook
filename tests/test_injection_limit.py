"""置信度分档 + 注入限频的测试（08 §25）。

用户 2026-09-16 的裁定：

> 限制附带频率，除非在高可置信度下，**但是都得限制频率**

动机是实测出来的：当时 **87% 的发言都会注入**，其中 37% 证据薄弱。
**频次本身就是噪声** —— 每轮塞一条低置信指针，模型会不停被拉走注意力。
"""

import pathlib
import sys
import tempfile

MAIN = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(MAIN / "src"))

import hook_inject
from memlib import db, store
from memlib.retrieve import Candidate, Result

results = []


def check(name, condition, detail=""):
    results.append((name, bool(condition), detail))
    print(("PASS " if condition else "FAIL ") + name + (f"  {detail}" if detail else ""))


def card(file_id=1, source="trigger", score=1.0, keyword=""):
    return Candidate(
        file_id=file_id,
        path=f"/x/{file_id}.md",
        name=f"f{file_id}",
        description="",
        tier="warm",
        score=score,
        source=source,
        keyword=keyword,
    )


def make_result(source, *, routes, score=1.0):
    return Result(
        query="q",
        path_used="+".join(routes) if routes else "none",
        candidates=[card(source=source, score=score)],
        skipped=[],
        route_ranks={1: {name: 0 for name in routes}},
    )


# ---- T1 置信度分档 ----
check("T1a 无候选 → none", Result("q", "none", [], []).confidence() == "none")

check("T1b 触发词命中 → high", make_result("trigger", routes=["trigger"]).confidence() == "high")
check(
    "T1c 多路一致 → high（即使顶层来源是弱的那路）",
    make_result("ngram", routes=["trigger", "ngram"]).confidence() == "high",
    make_result("ngram", routes=["trigger", "ngram"]).confidence(),
)
check(
    "T1d 只有向量 → medium",
    make_result("vector", routes=["vector"], score=0.8).confidence() == "medium",
)
check(
    "T1e 只有 tfidf（向量的兜底）→ medium",
    make_result("tfidf", routes=["tfidf"], score=0.3).confidence() == "medium",
)
check("T1f 只有 ngram → low", make_result("ngram", routes=["ngram"]).confidence() == "low")
check(
    "T1g 分档**不看分数**（只有向量就是 medium，哪怕 0.9）",
    make_result("vector", routes=["vector"], score=0.95).confidence() == "medium",
)

# ---- T2 限频：三档都读自己的键 ----
tmp = pathlib.Path(tempfile.mkdtemp())
path = tmp / "m.db"
db.ensure_schema(path)
conn = db.connect(path)
for key, value in (
    ("inject_gap_high_min", "1"),
    ("inject_gap_medium_min", "30"),
    ("inject_gap_low_min", "120"),
):
    store.set_meta(conn, key, value)
conn.commit()

silent = lambda _m: None

# injection_log.file_id 有外键，得先有文件行
conn.execute("INSERT INTO files(path, name, description) VALUES('/x/1.md','f1','d')")
conn.commit()

check(
    "T2a 没有 session_id → 不限（宁可不限也不能因为拿不到字段就全静默）",
    hook_inject.rate_limit_ok(conn, None, "low", silent) is True,
)
check(
    "T2b 本会话从没注入过 → 放行", hook_inject.rate_limit_ok(conn, "sess-A", "low", silent) is True
)

# 写一条 5 分钟前的注入
conn.execute(
    "INSERT INTO injection_log(prompt_hash, file_id, source, session_id, ts) "
    "VALUES('h', 1, 'trigger', 'sess-A', datetime('now', '-5 minutes'))"
)
conn.commit()
check(
    "T2c medium 档（要求 30 分钟）在该拦的时候拦住",
    hook_inject.rate_limit_ok(conn, "sess-A", "medium", silent) is False,
)
check(
    "T2d high 档（只要求 1 分钟）放行 —— 高置信更宽松",
    hook_inject.rate_limit_ok(conn, "sess-A", "high", silent) is True,
)
check(
    "T2e low 档（要求 120 分钟）拦住",
    hook_inject.rate_limit_ok(conn, "sess-A", "low", silent) is False,
)
check(
    "T2f **别的会话不受影响**（只按本会话统计）",
    hook_inject.rate_limit_ok(conn, "sess-B", "low", silent) is True,
)

# 把那条推到 2 小时前 → low 也该放行
conn.execute("UPDATE injection_log SET ts = datetime('now', '-121 minutes')")
conn.commit()
check("T2g 过了 low 的间隔就放行", hook_inject.rate_limit_ok(conn, "sess-A", "low", silent) is True)

# 间隔设为 0 时完全不限
store.set_meta(conn, "inject_gap_high_min", "0")
conn.commit()
check(
    "T2h 间隔设 0 = 不限（可退回旧行为）",
    hook_inject.rate_limit_ok(conn, "sess-A", "high", silent) is True,
)

# ---- T3 三档的默认值必须在（用户要求「都得限制频率」）----
for gap in ("inject_gap_high_min", "inject_gap_medium_min", "inject_gap_low_min"):
    default = float(store.DEFAULT_META.get(gap, "0"))
    check(f"T3 {gap} 有非零默认值", default > 0, default)
check(
    "T3d 三档间隔递增（高最宽松、低最严）",
    float(store.DEFAULT_META["inject_gap_high_min"])
    < float(store.DEFAULT_META["inject_gap_medium_min"])
    < float(store.DEFAULT_META["inject_gap_low_min"]),
)

# ---- T4 minutes_since_last_injection ----
conn.execute("DELETE FROM injection_log")
conn.commit()
check("T4a 无记录 → None", store.minutes_since_last_injection(conn, "sess-A") is None)
conn.execute(
    "INSERT INTO injection_log(prompt_hash, file_id, source, session_id, ts) "
    "VALUES('h', 1, 'trigger', 'sess-C', datetime('now', '-45 minutes'))"
)
conn.commit()
elapsed = store.minutes_since_last_injection(conn, "sess-C")
check("T4b 45 分钟前那条算出来约 45", elapsed is not None and 44 <= elapsed <= 46, elapsed)
check("T4c 别的会话依然 None", store.minutes_since_last_injection(conn, "sess-D") is None)

conn.close()
passed = sum(1 for _, ok, _ in results if ok)
print(f"\n{passed}/{len(results)} 通过")
sys.exit(0 if passed == len(results) else 1)
