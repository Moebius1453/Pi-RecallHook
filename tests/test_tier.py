"""tier 升降级的测试（04 §9.5）。

**为什么必须用种子数据**：判据来自 `injection_log`，而 hook 还没上电、它是空的
（现在升降级是空转的）。所以只能造出"最近用过 / 很久没用"的假历史来验规则，
否则这段代码要等真实数据攒够几个月才第一次被执行 —— 那时候出错代价更大。

时间一律**相对今天**算（100 天前、200 天前），不写死日期 ——
写死的话过几个月测试就自己失效了。
"""

import pathlib
import sys
import tempfile
from datetime import UTC, datetime, timedelta

MAIN = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(MAIN / "src"))

from memlib import db, regrade, store

results = []


def check(name, condition, detail=""):
    results.append((name, bool(condition), detail))
    print(("PASS " if condition else "FAIL ") + name + (f"  {detail}" if detail else ""))


def silent(_message):
    pass


def stamp(days_ago: float) -> str:
    moment = datetime.now(UTC) - timedelta(days=days_ago)
    return moment.strftime("%Y-%m-%d %H:%M:%S")


def make_db(cap: int = 20):
    path = pathlib.Path(tempfile.mkdtemp()) / "m.db"
    db.ensure_schema(path)
    conn = db.connect(path)
    store.set_meta(conn, "always_cap", str(cap))
    conn.commit()
    return conn


_counter = [0]


def add_file(
    conn, name: str, tier: str = "warm", *, kind: str = "know-how", pinned: bool = False
) -> int:
    _counter[0] += 1
    row = conn.execute(
        "INSERT INTO files(path, name, description, kind, tier, content_hash, pinned) "
        "VALUES(?,?,?,?,?,?,?)",
        (f"/x/{name}.md", name, "描述", kind, tier, f"hash{_counter[0]}", 1 if pinned else 0),
    )
    conn.commit()
    return int(row.lastrowid)


def inject(conn, file_id: int, *, times: int = 1, days_ago: float = 0.0) -> None:
    """往 injection_log 里造 n 条记录。**最近一条**在 days_ago 天前。"""
    for index in range(times):
        conn.execute(
            "INSERT INTO injection_log(prompt_hash, file_id, source, tier_at_inject, ts) "
            "VALUES(?,?,?,?,?)",
            (f"h{file_id}-{index}", file_id, "trigger", "warm", stamp(days_ago + index * 0.01)),
        )
    conn.commit()


# ---- T1 安全默认：从未注入的行一动不动 ----
conn = make_db()
never = add_file(conn, "never-used", tier="warm")
stale = add_file(conn, "stale", tier="warm")
inject(conn, stale, times=1, days_ago=200)
result = regrade.regrade(conn, apply=True, log=silent)
check(
    "T1a 从未注入的行不降级（hook 没上电时不误伤全库）",
    conn.execute("SELECT tier FROM files WHERE id=?", (never,)).fetchone()[0] == "warm",
)
check("T1b 跳过计数对得上（不翻倍）", result["stats"]["never_injected"] == 1, result["stats"])
check("T1c 评审行数 = 全部在盘文件", result["stats"]["reviewed"] == 2, result["stats"])

# ---- T2 降级：90 / 180 天 ----
conn = make_db()
warm_old = add_file(conn, "warm-100d", tier="warm")
resting_old = add_file(conn, "resting-200d", tier="resting")
warm_fresh = add_file(conn, "warm-10d", tier="warm")
inject(conn, warm_old, days_ago=100)
inject(conn, resting_old, days_ago=200)
inject(conn, warm_fresh, days_ago=10)
regrade.regrade(conn, apply=True, log=silent)
tiers = dict(conn.execute("SELECT name, tier FROM files"))
check("T2a 100 天没用的 warm → resting", tiers["warm-100d"] == "resting", tiers)
check("T2b 200 天没用的 resting → archived", tiers["resting-200d"] == "archived", tiers)
check("T2c 10 天前用过的 warm 不动", tiers["warm-10d"] == "warm", tiers)

# ---- T3 晋升：30 天内 ≥5 次 ----
conn = make_db()
hot = add_file(conn, "hot", tier="warm")
lukewarm = add_file(conn, "lukewarm", tier="warm")
inject(conn, hot, times=5, days_ago=5)
inject(conn, lukewarm, times=4, days_ago=5)
regrade.regrade(conn, apply=True, log=silent)
tiers = dict(conn.execute("SELECT name, tier FROM files"))
check("T3a 30 天内 5 次 → 晋升", tiers["hot"] == "always", tiers)
check("T3b 4 次不够，不晋升", tiers["lukewarm"] == "warm", tiers)

# ---- T4 统计窗口是滚动的：老记录不算数 ----
conn = make_db()
old_hot = add_file(conn, "old-hot", tier="warm")
inject(conn, old_hot, times=6, days_ago=100)  # 6 次但都在窗口外
regrade.regrade(conn, apply=True, log=silent)
tier_after = conn.execute("SELECT tier FROM files WHERE id=?", (old_hot,)).fetchone()[0]
check("T4a 窗口外的注入不计入晋升判据（没升到 always）", tier_after != "always", tier_after)
check("T4b 但 last_injected_at 仍记着（100 天前）→ 该降级", tier_after == "resting", tier_after)
check(
    "T4c 统计刷新把窗口内的次数算成 0",
    conn.execute("SELECT inject_count FROM files WHERE id=?", (old_hot,)).fetchone()[0] == 0,
)

# ---- T5 pinned 是撤销口：一律不碰 ----
conn = make_db()
pinned = add_file(conn, "pinned-stale", tier="warm", pinned=True)
inject(conn, pinned, days_ago=300)
pinned_hot = add_file(conn, "pinned-hot", tier="resting", pinned=True)
inject(conn, pinned_hot, times=9, days_ago=2)
result = regrade.regrade(conn, apply=True, log=silent)
tiers = dict(conn.execute("SELECT name, tier FROM files"))
check("T5a pinned 的行不降级", tiers["pinned-stale"] == "warm", tiers)
check("T5b pinned 的行也不晋升", tiers["pinned-hot"] == "resting", tiers)
check("T5c pinned 计数 = 2", result["stats"]["pinned"] == 2, result["stats"])

# ---- T6 always 永不自动降 ----
conn = make_db()
always_old = add_file(conn, "always-stale", tier="always", kind="rule")
inject(conn, always_old, days_ago=400)
regrade.regrade(conn, apply=True, log=silent)
check(
    "T6a always 档 400 天没动也不降",
    conn.execute("SELECT tier FROM files WHERE id=?", (always_old,)).fetchone()[0] == "always",
)

# ---- T7 always 超编：按用量挤人 ----
conn = make_db(cap=2)
low = add_file(conn, "always-low", tier="always", kind="rule")
mid = add_file(conn, "always-mid", tier="always", kind="profile")
high = add_file(conn, "always-high", tier="always", kind="rule")
inject(conn, low, times=1, days_ago=1)
inject(conn, mid, times=3, days_ago=1)
inject(conn, high, times=9, days_ago=1)
result = regrade.regrade(conn, apply=True, log=silent)
tiers = dict(conn.execute("SELECT name, tier FROM files"))
check("T7a 超编挤掉用量最低的", tiers["always-low"] == "warm", tiers)
check(
    "T7b 用量高的两个都留着",
    tiers["always-mid"] == "always" and tiers["always-high"] == "always",
    tiers,
)
check("T7c 计入了 evicted", result["stats"]["evicted"] == 1, result["stats"])
reason = conn.execute(
    "SELECT reason FROM tier_events WHERE file_id=? ORDER BY id DESC LIMIT 1", (low,)
).fetchone()[0]
check("T7d 审计里记的是 cap_eviction", reason == "cap_eviction", reason)

# ---- T8 审计可复核（04 §9.5 的原话）----
conn = make_db()
target = add_file(conn, "audited", tier="warm")
inject(conn, target, days_ago=120)
regrade.regrade(conn, apply=True, log=silent)
row = conn.execute(
    "SELECT old_tier, new_tier, reason, actor FROM tier_events "
    "WHERE file_id=? ORDER BY id DESC LIMIT 1",
    (target,),
).fetchone()
check(
    "T8a tier_events 记全了旧档/新档/原因/执行者", row == ("warm", "resting", "time", "auto"), row
)

# ---- T9 dry-run 不写库 ----
conn = make_db()
dry = add_file(conn, "dry", tier="warm")
inject(conn, dry, days_ago=120)
before = conn.execute("SELECT tier FROM files WHERE id=?", (dry,)).fetchone()[0]
result = regrade.regrade(conn, apply=False, log=silent)
after = conn.execute("SELECT tier FROM files WHERE id=?", (dry,)).fetchone()[0]
check("T9a dry-run 不改档位", before == after == "warm", f"{before} -> {after}")
check("T9b dry-run 仍然算出了待办", len(result["changes"]) == 1, result["changes"])
check(
    "T9c dry-run 不留 tier_events",
    conn.execute("SELECT COUNT(*) FROM tier_events").fetchone()[0] == 0,
)
check(
    "T9d dry-run 不留统计痕迹",
    conn.execute("SELECT inject_count FROM files WHERE id=?", (dry,)).fetchone()[0] == 0,
)

# ---- T10 幂等：跑第二遍不该再动 ----
conn = make_db()
once = add_file(conn, "once", tier="warm")
inject(conn, once, days_ago=120)
regrade.regrade(conn, apply=True, log=silent)
second = regrade.regrade(conn, apply=True, log=silent)
check("T10a 第二遍没有改动", second["applied"] == 0, second["stats"])
check(
    "T10b tier_events 只有一条", conn.execute("SELECT COUNT(*) FROM tier_events").fetchone()[0] == 1
)

# ---- T11 空库不炸 ----
conn = make_db()
result = regrade.regrade(conn, apply=True, log=silent)
check(
    "T11a 空库直接返回",
    result["applied"] == 0 and result["stats"]["reviewed"] == 0,
    result["stats"],
)

# ---- T12 缺文件的（missing_since）不参评 ----
conn = make_db()
gone = add_file(conn, "gone", tier="warm")
inject(conn, gone, days_ago=300)
conn.execute("UPDATE files SET missing_since=datetime('now') WHERE id=?", (gone,))
conn.commit()
result = regrade.regrade(conn, apply=True, log=silent)
check("T12a 路径已消失的行不参评", result["stats"]["reviewed"] == 0, result["stats"])

# ---- T13 档位轴 ----
check(
    "T13a next_up/down 走一格",
    (regrade.next_up("warm"), regrade.next_down("warm")) == ("always", "resting"),
)
check(
    "T13b 两端不越界", regrade.next_up("always") is None and regrade.next_down("archived") is None
)

# ---- T14 锁档开关本身（memctl pin/unpin 的底层）----
conn = make_db()
target = add_file(conn, "lockme", tier="warm")
check("T14a 锁上返回 True", store.set_pinned(conn, target, True) is True)
check("T14b 重复锁返回 False（没变更）", store.set_pinned(conn, target, True) is False)
check(
    "T14c 库里确实锁上了",
    conn.execute("SELECT pinned FROM files WHERE id=?", (target,)).fetchone()[0] == 1,
)
store.log_tier_event(conn, target, "warm", "warm", "pin", "user")
conn.commit()
row = conn.execute(
    "SELECT old_tier, new_tier, reason FROM tier_events WHERE file_id=? ORDER BY id DESC LIMIT 1",
    (target,),
).fetchone()
check("T14d 锁档不改档位，但审计记下来了", row == ("warm", "warm", "pin"), row)
check("T14e 解锁返回 True", store.set_pinned(conn, target, False) is True)

conn.close()
passed = sum(1 for _, ok, _ in results if ok)
print(f"\n{passed}/{len(results)} 通过")
sys.exit(0 if passed == len(results) else 1)
