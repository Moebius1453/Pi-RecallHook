"""always 档 → MEMORY.md 文件本体（04 §6.1）。

设计意图：always 档是"风格呈现"，不每轮走 hook，而是在会话启动时**写死**进
MEMORY.md —— 写死了才稳定，稳了才永远命中前缀缓存（04 §6）。所以：

    always 档的注入通路 = 本模块；**hook 不注入 always**（render 里预算为 0）。

这是对 "memory 目录对自动写入关闭"（01 §1）的**受控例外**，边界必须由代码保证：

    ┌──────────────────────────────────────────────┐
    │ <!-- always:begin ... -->   ← 只有这里面是机器的 │
    │ <!-- always:end -->                           │
    └──────────────────────────────────────────────┘
    区外一字不动。

三条纪律：
  1. **幂等** —— 内容没变就压根不写盘（否则每次 SessionStart 都动 mtime）。
  2. **成对标记** —— 只找到一个标记 = 人手改坏了，报错退出，不猜、不切碎文件。
  3. **写前备份 + 原子写** —— 先 copy 一份，再写临时文件 os.replace，
     中途崩了也不会留下半截人格文件（08 §9.6-H）。
"""

import datetime as dt
import os
import shutil
import sqlite3
from pathlib import Path

from . import corpus, db, render, store

MEMORY_NAME = "MEMORY.md"
MARKER_BEGIN = "<!-- always:begin 由 tier.py 生成，勿手改；改档位用 memctl tier-set -->"
MARKER_END = "<!-- always:end -->"

# 首次插入的落点。常驻区在语义上就是"精炼过的记忆索引"，放在原索引标题之前。
# 没有这个标题就退化为追加到文件末尾 —— 只影响第一次插入，之后靠标记定位。
INSERT_ANCHOR = "# 记忆索引"

HEADING = "## 常驻记忆（always 档）"
BACKUP_DIR = db.MAIN_DIR / "data" / "memory_backups"

# 排序用：行为规矩在最前，项目/知识在后。
KIND_RANK = {"rule": 0, "profile": 1, "project": 2, "know-how": 3}


class MarkerError(RuntimeError):
    """标记不成对 —— 拒绝改写，交给人处理。"""


def memory_root(config: dict) -> Path | None:
    """config.toml 里 label='memory' 的那个语料根。找不到就别写。"""
    for root in corpus.enabled_roots(config):
        if root.get("label") == "memory":
            return Path(root["path"])
    return None


def memory_md_path(config: dict) -> Path | None:
    root = memory_root(config)
    return None if root is None else root / MEMORY_NAME


def select(connection: sqlite3.Connection) -> tuple[list[dict], list[dict]]:
    """返回 (要列出的, 超编挤掉的)。

    挤人规则（01 §2）：先挤 30 天注入次数最少的；并列时挤 kind 靠后的。
    实测教训：`inject_count` 全为 0 时这条规则退化成随机淘汰，
    所以调用方必须把 overflow 报出来，不能静默丢 —— 见 §11 的 always_cap 讨论。
    """
    cap = int(store.get_meta(connection, "always_cap", "15") or 15)
    rows = [row for row in store.always_rows(connection) if (row["description"] or "").strip()]
    rows.sort(key=lambda row: (KIND_RANK.get(row["kind"], 9), row["path"]))
    if len(rows) <= cap:
        return rows, []
    evicted = sorted(
        rows,
        key=lambda row: (
            int(row["inject_count"] or 0),
            -KIND_RANK.get(row["kind"], 9),
            row["path"],
        ),
    )[: len(rows) - cap]
    evicted_ids = {row["id"] for row in evicted}
    return [row for row in rows if row["id"] not in evicted_ids], evicted


def entry_line(row: dict, limit: int) -> str:
    """一行指针。格式跟 MEMORY.md 里手写的那批保持一致，Obsidian 里可点。"""
    label = f"[{row['name']}]({Path(row['path']).name})"
    description = (row["description"] or "").strip()
    if not description:
        return render.clip(label, limit)
    room = limit - len(label) - 3
    if room < 6:
        return render.clip(label, limit)
    return f"{label} — {render.clip(description, room)}"


def render_section(connection: sqlite3.Connection) -> str:
    """渲染机器拥有的那一整段（含首尾标记）。纯函数，同库同输出。"""
    cap = int(store.get_meta(connection, "always_cap", "15") or 15)
    limit = int(store.get_meta(connection, "always_line_chars", "120") or 120)
    rows, evicted = select(connection)

    lines = [MARKER_BEGIN, "", HEADING, ""]
    if not rows:
        lines.append("_（暂无 always 档文件）_")
    else:
        lines.append(f"_{len(rows)}/{cap} 条，由 tier.py 维护；区外内容不受影响。_")
        lines.append("")
        for row in rows:
            lines.append(f"- {entry_line(row, limit)}")
    if evicted:
        names = "、".join(row["name"] for row in evicted)
        lines += ["", f"_超编未列出（always_cap={cap}，按注入次数挤人）：{names}_"]
    lines += ["", MARKER_END]
    return "\n".join(lines)


def splice(text: str, section: str) -> tuple[str, str]:
    """把 section 放进 text。返回 (新文本, 动作)。

    动作 ∈ unchanged | replaced | inserted | appended。
    """
    begin = text.find(MARKER_BEGIN)
    end = text.find(MARKER_END)
    if begin >= 0 and end > begin:
        end += len(MARKER_END)
        if text[begin:end] == section:
            return text, "unchanged"
        return text[:begin] + section + text[end:], "replaced"
    if begin >= 0 or end >= 0:
        raise MarkerError(
            "MEMORY.md 里的 always 标记不成对（只找到一个）。拒绝改写 —— 请人工确认标记位置后再跑。"
        )
    anchor = text.find(INSERT_ANCHOR)
    if anchor < 0:
        return f"{text.rstrip()}\n\n{section}\n", "appended"
    return text[:anchor] + section + "\n\n" + text[anchor:], "inserted"


def backup(path: Path, stamp: str) -> Path:
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    target = BACKUP_DIR / f"{path.name}.{stamp}.bak"
    shutil.copy2(path, target)
    return target


def write_atomic(path: Path, text: str) -> None:
    """临时文件 + os.replace。同目录以保证 replace 是原子的。

    临时文件不能以 .md 结尾 —— 否则会被语料扫描当成记忆文件收进去。
    """
    temporary = path.with_name(f"{path.name}.tmp")
    temporary.write_text(text, encoding="utf-8")
    os.replace(temporary, path)


def sync(connection: sqlite3.Connection, config: dict, *, apply: bool = True) -> dict:
    """把 always 档同步进 MEMORY.md。apply=False 只算不写（--dry-run）。"""
    path = memory_md_path(config)
    if path is None:
        return {"ok": False, "reason": "config.toml 里没有启用的 memory 语料根"}
    if not path.exists():
        return {"ok": False, "reason": f"MEMORY.md 不存在：{path}", "path": str(path)}

    section = render_section(connection)
    original = path.read_text(encoding="utf-8")
    updated, action = splice(original, section)

    result = {
        "ok": True,
        "path": str(path),
        "action": action,
        "section_chars": len(section),
        "delta_chars": len(updated) - len(original),
        "written": False,
        "backup": None,
    }
    if action == "unchanged" or not apply:
        return result

    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    result["backup"] = str(backup(path, stamp))
    write_atomic(path, updated)
    result["written"] = True
    return result


__all__ = [
    "MarkerError",
    "MARKER_BEGIN",
    "MARKER_END",
    "MEMORY_NAME",
    "memory_md_path",
    "memory_root",
    "render_section",
    "select",
    "splice",
    "sync",
]
