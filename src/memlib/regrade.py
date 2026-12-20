"""档位升降级（01 §2 / 04 §6）。**逻辑层，CLI 在 `src/tier.py`。**

流水线（顺序有讲究）：

    ① 刷新用量统计    ← 证据来源，不先刷新就没得判
    ② 晋升            ← 最近 N 天被注入 ≥M 次
    ③ always 挤人      ← 超编时挤掉用量最低的
    ④ 降级            ← 太久没被想起

**为什么 ② 在 ④ 前**：晋升看"最近用过"、降级看"很久没用"，两者互斥 ——
一个 30 天内被注入 5 次的行，`last_injected_at` 必然在 30 天内，够不着 90 天的线。
但反过来（先降后升）会出现"刚降完又升回去"的无意义往返。所以先升后降。

## 三类永不自动动的行

| 行 | 为什么不碰 | 依据 |
|---|---|---|
| `always` 档 | 常驻由硬顶统一管理，只在大清洗时处理 | 01 §2 |
| `pinned` | 人工覆盖自动逻辑的"撤销口" | 01 §2 |
| `last_injected_at IS NULL` | **从未被观察到使用过** —— 没有证据就降级，等于把"hook 还没上电"误判成"这些东西没人要" | 本轮新增 |

最后一条是**安全默认**：`injection_log` 空的时候（比如现在），整套规则必须是空转，
不能因为"90 天内一次都没注入过"就把全库降档。

## 明确没做的

**连续半衰期衰减**（08 §10.1-T3）没做。它跟这里的悬崖式规则是两种设计：
T3 要把"距离上次命中的天数"折成一个连续分数，参与**检索排序**。
那会改变 hook 每轮注入什么 —— 属于检索行为，该单独一轮实测再动，
不该混在档位规则里悄悄生效。
"""

import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime

from . import store

# 档位从低到高。升降级就是在这个轴上走一格。
TIER_ORDER = ["archived", "resting", "warm", "always"]


def _step(tier: str, delta: int) -> str | None:
    if tier not in TIER_ORDER:
        return None
    index = TIER_ORDER.index(tier) + delta
    return TIER_ORDER[index] if 0 <= index < len(TIER_ORDER) else None


def next_up(tier: str) -> str | None:
    return _step(tier, 1)


def next_down(tier: str) -> str | None:
    return _step(tier, -1)


@dataclass(frozen=True)
class Change:
    file_id: int
    name: str
    old_tier: str
    new_tier: str
    reason: str  # time | frequency | cap_eviction
    detail: str = ""  # 给人看的，写进日志不写库（tier_events 没这列）


def days_since(stamp: str | None, now: datetime | None = None) -> float | None:
    """距某个 UTC 时间戳多少天。解析失败或为空返回 None。

    `injection_log.ts` 存的是 `datetime('now')` 的格式（UTC，'YYYY-MM-DD HH:MM:SS'），
    所以这里也按 UTC 比 —— 混用 localtime 会凭空多出 8 小时误差。
    """
    if not stamp:
        return None
    now = now or datetime.now(UTC)
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
        try:
            parsed = datetime.strptime(stamp[:19], fmt).replace(tzinfo=UTC)
            return (now - parsed).total_seconds() / 86400.0
        except ValueError:
            continue
    return None


def plan(connection: sqlite3.Connection, *, now: datetime | None = None) -> dict:
    """算出**该做哪些改动**，一行都不写。返回 {changes, stats, thresholds}。

    拆出来是为了可测：`regrade` 只是"把 plan 的结果落盘 + 记审计"。
    """
    window_days = int(store.get_meta(connection, "promotion_window_days", "30") or 30)
    min_injections = int(store.get_meta(connection, "promotion_min_injections", "5") or 5)
    warm_days = float(store.get_meta(connection, "warm_demotion_days", "90") or 90)
    resting_days = float(store.get_meta(connection, "resting_demotion_days", "180") or 180)
    cap = int(store.get_meta(connection, "always_cap", "15") or 15)

    rows = store.files_for_tier_review(connection)
    # 模拟档位（不写库），保证同一轮里的改动互相看得见
    tiers = {row["id"]: row["tier"] for row in rows}
    changes: list[Change] = []
    stats = {
        "reviewed": len(rows),
        "pinned": 0,
        "never_injected": 0,
        "promoted": 0,
        "demoted": 0,
        "evicted": 0,
    }

    # **先算一遍"能不能动"**，别在晋升、降级两轮里各判一次 ——
    # 那样同一行会被数两次，日志上就成了"评审 61 行、跳过 122 行"（踩过）。
    frozen: set[int] = set()
    for row in rows:
        if row["pinned"]:
            frozen.add(row["id"])
            stats["pinned"] += 1
        elif not row["last_injected_at"]:
            frozen.add(row["id"])
            stats["never_injected"] += 1

    # ---- ② 晋升：最近 window_days 天内被注入 ≥ min_injections 次 ----
    for row in rows:
        if row["id"] in frozen:
            continue
        if int(row["inject_count"] or 0) < min_injections:
            continue
        target = next_up(tiers[row["id"]])
        if target is None:
            continue
        changes.append(
            Change(
                row["id"],
                row["name"],
                tiers[row["id"]],
                target,
                "frequency",
                f"{window_days} 天内注入 {row['inject_count']} 次",
            )
        )
        tiers[row["id"]] = target
        stats["promoted"] += 1

    # ---- ③ always 挤人：超编就挤掉用量最低的 ----
    #
    # **锁档（pinned）的行不参与挤人**（08 §34）。`pin` 的语义是"tier 升降级一律
    # 跳过"（01 §2 的人工撤销口），而这里原来只排 inject_count、没看 `pinned` ——
    # 实测 2026-09-16：`ask-intent-before-diving` 带着 `pinned=1` 还是被挤成了 warm。
    #
    # 后果比普通降级严重：挤掉之后它**既不进 MEMORY.md**（那一段只列 always），
    # **又不会被 hook 注入**（`render.pick()` 给 always 的预算本来就是 0，
    # 现在它连 always 都不是了）—— 直接从两条路同时消失。这正是 08 §14-D17 记的坑。
    always = [row for row in rows if tiers[row["id"]] == "always"]
    if len(always) > cap:
        # 挤人键：用量升序 → 从未注入的排最前 → path 兜底保证确定性
        evictable = [row for row in always if row["id"] not in frozen]
        evictable.sort(
            key=lambda row: (
                int(row["inject_count"] or 0),
                row["last_injected_at"] is not None,
                row["path"],
            )
        )
        need = len(always) - cap
        if len(evictable) < need:
            # 挤不动了。**必须报出来，不能静默超编** —— 静默的话，超出的那几份
            # 会在渲染时被 `always.select()` 二次挤掉，而那次是写完就忘的。
            stats["cap_stuck"] = need - len(evictable)
        for row in evictable[:need]:
            changes.append(
                Change(
                    row["id"],
                    row["name"],
                    "always",
                    "warm",
                    "cap_eviction",
                    f"always 超编 {len(always)}/{cap}，用量最低",
                )
            )
            tiers[row["id"]] = "warm"
            stats["evicted"] += 1

    # ---- ④ 降级：太久没被想起 ----
    for row in rows:
        if row["id"] in frozen:
            continue
        current = tiers[row["id"]]
        if current == "always":
            continue  # 01 §2：always 永不自动降（挤人是另一条路）
        age = days_since(row["last_injected_at"], now)
        if age is None:
            continue
        if current == "resting" and age > resting_days:
            changes.append(
                Change(
                    row["id"],
                    row["name"],
                    current,
                    "archived",
                    "time",
                    f"{age:.0f} 天未注入 > {resting_days:.0f}",
                )
            )
            tiers[row["id"]] = "archived"
            stats["demoted"] += 1
        elif current == "warm" and age > warm_days:
            changes.append(
                Change(
                    row["id"],
                    row["name"],
                    current,
                    "resting",
                    "time",
                    f"{age:.0f} 天未注入 > {warm_days:.0f}",
                )
            )
            tiers[row["id"]] = "resting"
            stats["demoted"] += 1

    return {
        "changes": changes,
        "stats": stats,
        "thresholds": {
            "promotion_window_days": window_days,
            "promotion_min_injections": min_injections,
            "warm_demotion_days": warm_days,
            "resting_demotion_days": resting_days,
            "always_cap": cap,
        },
    }


def regrade(connection: sqlite3.Connection, *, apply: bool, log) -> dict:
    """跑一遍升降级。apply=False 只算不写。

    dry-run 用 **SAVEPOINT** 而不是 `BEGIN`：Python 的 sqlite3 在 DML 前会自动开事务，
    显式 BEGIN 会撞 "cannot start a transaction within a transaction"。
    SAVEPOINT 不管当前有没有事务都能用。
    """
    window_days = int(store.get_meta(connection, "promotion_window_days", "30") or 30)

    if not apply:
        connection.execute("SAVEPOINT regrade_dry")
        try:
            store.refresh_injection_stats(connection, window_days)
            result = plan(connection)
        finally:
            connection.execute("ROLLBACK TO regrade_dry")
            connection.execute("RELEASE regrade_dry")
        result["applied"] = 0
        return result

    store.refresh_injection_stats(connection, window_days)
    result = plan(connection)
    for change in result["changes"]:
        store.set_tier(
            connection, change.file_id, change.new_tier, reason=change.reason, actor="auto"
        )
        log(
            f"  {change.name}：{change.old_tier} → {change.new_tier}"
            f"（{change.reason}｜{change.detail}）"
        )
    result["applied"] = len(result["changes"])
    return result
