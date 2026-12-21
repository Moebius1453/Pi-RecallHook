"""jsonl 会话记录 → 纯文本轮次。capture.py 的解析层，**不碰 DB、不碰模型**。

为什么单独一层：解析规则是"哪些行算人说的话"这件事的全部复杂度，而它
可以完全脱离存储和模型来验证。上层换缓冲方式（文件 / 表）都不用动这里。

实测的 jsonl 形状（2026-09-15，最大的一份 5944 行 / 39 MB）：

| type | 条数 | 处理 |
|---|---|---|
| `user` + content 是**字符串** | 86 | ✅ 真实用户发言 |
| `user` + content 是列表 | 1194 | 只取 `text` 块；`tool_result` / `document` 丢掉 |
| `assistant` + content 是列表 | 2918 | 只取 `text` 块；`thinking` / `tool_use` 丢掉 |
| `attachment` | 370 | ❌ 全丢 |
| `last-prompt` / `ai-title` / `mode` / `queue-operation` / `system` | 1372 | ❌ 全丢 |

⇒ 5944 行里真实用户发言只有 **97 条**。不按 `type` 过滤的话，工具输出会把
上下文彻底淹没 —— 这正是 04 §3 说的"噪声过滤是硬要求"。

顺带一个白捡的好处：我们的注入块是独立的 `attachment` 行（`hook_additional_context`），
**不在 user 消息里**，所以"只取 user/assistant" 本身就挡住了回声环（08 §10.1-T2）。
"""

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

# 只认这两种。其余（attachment / ai-title / mode / system / …）一律不看。
TURN_TYPES = ("user", "assistant")

# content 列表里只认 text 块。document 是 base64 附件（实测最大单行 127 万字符），
# image 同理 —— 它们不是"说的话"。
TEXT_BLOCK = "text"
DROP_BLOCK_TYPES = frozenset({"thinking", "tool_use", "tool_result", "document", "image"})

# harness 自己塞进 user 轮的占位文本，不是人说的。
#
# 这些是实测认出来的（2026-09-15，把某会话 74 条 user 轮逐条看过一遍，
# 又在全量 6899 轮里按前缀聚类复核）：
#   `<task-notification>`    后台任务完成通知，最长 6609 字
#   `This session is being continued…`  上下文压缩后的续接摘要，4017 字，一次会话出现多次
#   `<ide_opened_file>`      IDE 上报"用户打开了哪个文件"，37 条
#   `<ide_selection>`        IDE 上报选中片段，9 条
#   `<command-message>`      斜杠命令回显
# 它们都伪装成 user 轮，按 type 过滤挡不住。
#
# **不要误伤**：`root@romulus:~# …` 那种是用户**粘贴终端输出**后自己接了话
# （实测那条尾巴是"这才前四十啊 能看出什么"），是真实发言，必须留。
NOISE_PREFIXES = (
    "[request interrupted by user",
    "<task-notification>",
    "<ide_opened_file>",
    "<ide_selection>",
    "<command-message>",
    "this session is being continued",
    "<command-name>",
    "<local-command",
    "<system-reminder>",
    "caveat: the messages below",
)

DEFAULT_MAX_TEXT_CHARS = 8000
DEFAULT_KEEP_CHARS = 2000


@dataclass(frozen=True)
class Turn:
    session_id: str
    role: str  # user | assistant
    text: str
    ts: str
    uuid: str
    source_path: str

    @property
    def text_hash(self) -> str:
        return hashlib.sha256(self.text.encode("utf-8")).hexdigest()


@dataclass
class ScanStats:
    lines: int = 0
    parsed: int = 0
    bad_json: int = 0
    skipped_type: int = 0
    skipped_sidechain: int = 0
    skipped_meta: int = 0
    skipped_noise: int = 0
    truncated: int = 0
    turns: int = 0


def truncate(
    text: str, max_chars: int = DEFAULT_MAX_TEXT_CHARS, keep: int = DEFAULT_KEEP_CHARS
) -> tuple[str, bool]:
    """超长文本只留头尾（04 §3：单条 > 8 KB 即截断，留头尾各 2 KB）。

    中间切掉多少写字面量里 —— 下游（模型/人）要能看出这里有东西被拿掉了，
    不能伪装成一段完整的话。
    """
    if max_chars <= 0 or len(text) <= max_chars:
        return text, False
    head, tail = text[:keep], text[-keep:]
    dropped = len(text) - len(head) - len(tail)
    return f"{head}\n[…中间省略 {dropped} 字…]\n{tail}", True


def blocks_to_text(content) -> str | None:
    """content 可能是字符串，也可能是块列表。只取 text 块，其余类型丢掉。"""
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return None
    parts = []
    for block in content:
        if not isinstance(block, dict):
            continue
        if block.get("type") != TEXT_BLOCK:
            continue
        text = block.get("text")
        if isinstance(text, str) and text.strip():
            parts.append(text)
    return "\n".join(parts) if parts else None


def is_noise(text: str) -> bool:
    stripped = text.strip()
    if not stripped:
        return True
    lowered = stripped.lower()
    return any(lowered.startswith(prefix) for prefix in NOISE_PREFIXES)


def extract_turns(
    obj: dict,
    source_path: str,
    *,
    include_sidechain: bool = False,
    max_text_chars: int = DEFAULT_MAX_TEXT_CHARS,
) -> tuple[list[Turn], str]:
    """从一条 jsonl 记录里抽轮次。返回 (轮次列表, 跳过原因或空串)。

    一条记录最多产出一条轮次 —— 同一条里出现多个 text 块的情况
    （罕见）按顺序拼成一段。
    """
    kind = obj.get("type")
    if kind not in TURN_TYPES:
        return [], "type"
    if obj.get("isSidechain") and not include_sidechain:
        return [], "sidechain"
    if obj.get("isMeta"):
        return [], "meta"

    content = (obj.get("message") or {}).get("content")
    text = blocks_to_text(content)
    if text is None or is_noise(text):
        return [], "noise"

    text, _ = truncate(text, max_text_chars)

    # 兜底：万一某个版本把注入块内联进了正文，这里再剥一次。
    # （实测是独立的 attachment 行，压根进不到这里 —— 但便宜，留着。）
    from .render import strip_block

    text = strip_block(text)
    if not text.strip():
        return [], "noise"

    turn = Turn(
        session_id=str(obj.get("sessionId") or ""),
        role="user" if kind == "user" else "assistant",
        text=text,
        ts=str(obj.get("timestamp") or ""),
        uuid=str(obj.get("uuid") or ""),
        source_path=source_path,
    )
    return [turn], ""


def read_from(path: Path, offset: int = 0) -> tuple[list[dict], int]:
    """从字节偏移读到底。返回 (记录列表, 新偏移)。

    按字节偏移续扫（04 §3-②）—— 大文件 39 MB，每次重扫既慢又浪费。
    只处理**完整的行**：最后一行没有换行结尾说明写入进行中，把偏移退回到
    那一行的开头，下次再来。否则会解析到半截 JSON，还可能丢掉真实内容。
    """
    records: list[dict] = []
    consumed = offset
    with path.open("rb") as handle:
        handle.seek(offset)
        for raw in handle:
            if not raw.endswith(b"\n"):
                break  # 半截行，留给下次
            consumed += len(raw)
            line = raw.decode("utf-8", errors="replace").strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except (json.JSONDecodeError, ValueError):
                records.append({"_bad_json": True})
                continue
            if isinstance(obj, dict):
                records.append(obj)
    return records, consumed


def scan(
    path: Path,
    offset: int = 0,
    *,
    include_sidechain: bool = False,
    max_text_chars: int = DEFAULT_MAX_TEXT_CHARS,
) -> tuple[list[Turn], int, ScanStats]:
    """扫一个 jsonl 文件。返回 (轮次, 新偏移, 统计)。"""
    records, consumed = read_from(path, offset)
    stats = ScanStats(lines=len(records))
    turns: list[Turn] = []
    reasons = {
        "sidechain": "skipped_sidechain",
        "meta": "skipped_meta",
        "noise": "skipped_noise",
        "type": "skipped_type",
    }
    for obj in records:
        if obj.get("_bad_json"):
            stats.bad_json += 1
            continue
        stats.parsed += 1
        found, reason = extract_turns(
            obj, str(path), include_sidechain=include_sidechain, max_text_chars=max_text_chars
        )
        if reason:
            setattr(stats, reasons[reason], getattr(stats, reasons[reason]) + 1)
            continue
        turns.extend(found)
    stats.turns = len(turns)
    return turns, consumed, stats


def scan_pi(
    path: Path,
    *,
    max_text_chars: int = DEFAULT_MAX_TEXT_CHARS,
) -> tuple[list[Turn], int, ScanStats]:
    """解析 Pi 树形会话 jsonl（id/parentId 分支结构）。

    只取当前活跃主干（从最后一个带 id 的节点沿 parentId 回溯至根节点），
    忽略被 /tree 切掉的废弃分支；靠 turns.text_hash UNIQUE 去重，增量追加安全。
    """
    records, consumed = read_from(path, 0)
    stats = ScanStats(lines=len(records))
    session_id = ""
    nodes: dict[str, dict] = {}
    last_node_id: str | None = None

    for obj in records:
        if obj.get("_bad_json"):
            stats.bad_json += 1
            continue
        stats.parsed += 1
        if obj.get("type") == "session" and not session_id:
            session_id = str(obj.get("id") or "")
        nid = obj.get("id")
        if isinstance(nid, str) and nid:
            nodes[nid] = obj
            last_node_id = nid

    # 沿 parentId 从末尾节点回溯主干
    branch: list[dict] = []
    seen_ids: set[str] = set()
    cur = last_node_id
    while cur and cur not in seen_ids and cur in nodes:
        seen_ids.add(cur)
        node = nodes[cur]
        branch.append(node)
        cur = node.get("parentId")
    branch.reverse()

    from .render import strip_block

    turns: list[Turn] = []
    for obj in branch:
        if obj.get("type") != "message":
            stats.skipped_type += 1
            continue
        msg = obj.get("message") or {}
        role = msg.get("role")
        if role not in TURN_TYPES:
            stats.skipped_type += 1
            continue

        text = blocks_to_text(msg.get("content"))
        if text is None or is_noise(text):
            stats.skipped_noise += 1
            continue

        text, _ = truncate(text, max_text_chars)
        text = strip_block(text)
        if not text.strip():
            stats.skipped_noise += 1
            continue

        turns.append(
            Turn(
                session_id=session_id,
                role=role,
                text=text,
                ts=str(obj.get("timestamp") or ""),
                uuid=str(obj.get("id") or ""),
                source_path=str(path),
            )
        )
    stats.turns = len(turns)
    return turns, consumed, stats
