"""变更前快照：把"会失忆的东西"整包存下来。

## 为什么单独有这个脚本

平时改代码有 git 兜底，但**记忆系统有三样东西不在 git 里**：

| 什么 | 在哪 | 丢了会怎样 |
|---|---|---|
| 状态真相 | `data/mem.db` | 606 张候选卡、61 个文件的档位/触发词/向量全没 |
| **内容真相** | `~/.claude/.../memory/` | **真正的记忆本体，最要命的一个** |
| 客户端配置 | `~/.claude/settings*.json` | 挂 hook 改的就是它；改坏了工具链直接断（踩过） |

`data/` 和 `models/` 都在 `.gitignore` 里，所以 git 帮不上忙。

## 用法

    python src/backup.py                 # 存到 备份/<时间戳>-<标签>/
    python src/backup.py --label 上电前    # 给这次快照起个名
    python src/backup.py --root 'E:\\Toolkit\\claudecode'   # 跨盘第二份副本

产出是一个自包含的目录 + `MANIFEST.md`（说明每样是什么、怎么还原）。
**不碰任何源文件**，纯拷贝。

> `--root` 是 2026-10-04 加的：那天整个 memory 目录被删光重建（根因未查明），
> 说明"单份备份"不够。规矩见记忆 `memory-backup-discipline`。
"""

import argparse
import re
import shutil
import sqlite3
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from memlib import db

WORKSPACE = db.MAIN_DIR.parent  # D:\ClaudecodeMem
BACKUP_ROOT = WORKSPACE / "备份"
CLAUDE_HOME = Path.home() / ".claude"

# 快照目录名：<UTC 时间戳>-<标签>。轮换时只认这个形状，别误删别的东西。
SNAPSHOT_RE = re.compile(r"^\d{8}-\d{6}(-.*)?$")

# 代码快照要跳过的东西：大、可再生、或已经单独存了
SKIP_DIRS = {"__pycache__", "data", "models", "logs", ".git", "tmp"}


def prune(root: Path, keep: int, *, protect: Path) -> list[str]:
    """只保留 root 下最新的 keep 份快照（含刚建的这份），返回被删的目录名。

    只认 SNAPSHOT_RE 形状的目录；`protect`（刚建的那份）永不删。
    """
    if keep <= 0:
        return []
    candidates = sorted(
        (d for d in root.iterdir() if d.is_dir() and SNAPSHOT_RE.match(d.name)),
        key=lambda d: d.name,
    )
    if len(candidates) <= keep:
        return []
    doomed = [d for d in candidates[: len(candidates) - keep] if d != protect]
    for d in doomed:
        shutil.rmtree(d)
    return [d.name for d in doomed]


def _stamp() -> str:
    """UTC。`datetime.now()` 在脚本里可用（这条限制只针对 workflow 脚本）。"""
    return datetime.now(UTC).strftime("%Y%m%d-%H%M%S")


def git_head(repo: Path) -> str:
    try:
        done = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=str(repo), capture_output=True, text=True
        )
        return done.stdout.strip() or "(未知)"
    except OSError:
        return "(不是 git 仓库)"


def copy_db(source: Path, target: Path) -> str:
    """用 SQLite 的 backup API，不是文件拷贝 ——
    WAL 模式下直接拷 `.db` 可能丢最近的事务（-wal 里还没落盘的部分）。"""
    src = sqlite3.connect(f"file:{source}?mode=ro", uri=True)
    dst = sqlite3.connect(target)
    try:
        with dst:
            src.backup(dst)
    finally:
        src.close()
        dst.close()
    return f"{target.stat().st_size / 1e6:.1f} MB"


def copy_tree(source: Path, target: Path, *, skip: set[str] = frozenset()) -> int:
    """递归拷贝，跳过 skip 里的目录名。返回拷贝的文件数。"""
    count = 0
    for item in source.rglob("*"):
        if any(part in skip for part in item.relative_to(source).parts):
            continue
        if not item.is_file():
            continue
        destination = target / item.relative_to(source)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(item, destination)
        count += 1
    return count


def run(label: str | None, root: Path | None = None) -> Path:
    config = db.load_config()
    db_path = db.resolve_path(config["db"]["path"])
    memory_dir = None
    for root_cfg in config.get("corpus", []):
        if root_cfg.get("label") == "memory":
            memory_dir = Path(root_cfg["path"])
            break

    name = "-".join(part for part in (_stamp(), label) if part)
    target = (root or BACKUP_ROOT) / name
    if target.exists():
        raise SystemExit(f"备份目录已存在：{target}")
    target.mkdir(parents=True)

    notes: list[tuple[str, str]] = []

    if db_path.exists():
        size = copy_db(db_path, target / "mem.db")
        cards = (
            sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
            .execute("SELECT COUNT(*) FROM candidate_cards")
            .fetchone()[0]
        )
        notes.append(("mem.db", f"状态真相（{size}，候选卡 {cards} 张）"))
    else:
        notes.append(("mem.db", "**源文件不存在**"))

    if memory_dir and memory_dir.is_dir():
        count = copy_tree(memory_dir, target / "memory")
        size = sum(p.stat().st_size for p in (target / "memory").rglob("*") if p.is_file())
        notes.append(("memory/", f"**内容真相**：{count} 个文件 / {size / 1024:.0f} KB"))
    else:
        notes.append(("memory/", "**memory 目录没找到**"))

    for name_json in ("settings.json", "settings.local.json"):
        source = CLAUDE_HOME / name_json
        if source.exists():
            shutil.copy2(source, target / name_json)
            notes.append((name_json, f"客户端配置（{source.stat().st_size} 字节）"))

    count = copy_tree(db.MAIN_DIR, target / "main", skip=SKIP_DIRS)
    notes.append(("main/", f"代码快照 {count} 个文件（models/data/logs/.git 已跳过）"))

    head = git_head(db.MAIN_DIR)
    manifest = [
        f"# 快照 {name}",
        "",
        f"- 时间：{datetime.now(UTC).isoformat(timespec='seconds')}（UTC）",
        f"- 代码 HEAD：`{head}`（完整历史仍在 `main/.git`，这里只是文件快照）",
        f"- 工作区：`{WORKSPACE}`",
        "",
        "## 内容",
        "",
        "| 项 | 说明 |",
        "|---|---|",
    ]
    manifest += [f"| `{path}` | {note} |" for path, note in notes]
    manifest += [
        "",
        "## 怎么还原",
        "",
        "```powershell",
        f"Copy-Item '{target}\\mem.db' '{db_path}' -Force",
    ]
    if memory_dir:
        manifest.append("# memory 目录：整目录覆盖（先确认！这是人格层）")
        manifest.append(f"# Copy-Item '{target}\\memory\\*' '{memory_dir}' -Force -Recurse")
    manifest += [
        "```",
        "",
        "**只还原需要的那一项** —— 全量覆盖 memory 目录是破坏性操作，想清楚再动。",
    ]
    (target / "MANIFEST.md").write_text("\n".join(manifest) + "\n", encoding="utf-8")

    return target


def main() -> None:
    parser = argparse.ArgumentParser(description="变更前快照（DB + memory + 配置 + 代码）")
    parser.add_argument("--label", default=None, help="给快照起个名，如 上电前")
    parser.add_argument(
        "--root", default=None, help=f"备份根目录（默认 {BACKUP_ROOT}）。跨盘留第二份副本时用它"
    )
    parser.add_argument(
        "--keep", type=int, default=0, help="在 --root 下只保留最新 N 份快照（0=不轮换，默认）"
    )
    args = parser.parse_args()
    root = Path(args.root) if args.root else None
    try:
        target = run(args.label, root)
        removed = prune(root or BACKUP_ROOT, args.keep, protect=target)
    except Exception as error:  # noqa: BLE001
        raise SystemExit(f"备份失败：{type(error).__name__}: {error}") from error
    print(f"快照已存：{target}")
    for line in (target / "MANIFEST.md").read_text(encoding="utf-8").splitlines():
        if line.startswith("| `"):
            print("  " + line)
    if removed:
        print(f"轮换：删除 {len(removed)} 份旧快照 —— {', '.join(removed)}")


if __name__ == "__main__":
    main()
