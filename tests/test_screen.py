"""screen.py 的测试。用桩客户端，不依赖 llama-server。

要钉住的是**失败路径**：正常路径写不出卡一眼就能看见，而"试了 3 次之后放弃"
如果不测，坏掉的方式是静默的 —— 一批轮次永远卡在水位线上，整条流水线停摆。
"""

import pathlib
import sys
import tempfile

MAIN = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(MAIN / "src"))

import screen
from memlib import db, dedup, llm, store

results = []


def check(name, condition, detail=""):
    results.append((name, bool(condition), detail))
    print(("PASS " if condition else "FAIL ") + name + (f"  {detail}" if detail else ""))


def silent(_message):
    pass


class StubClient:
    """按预设脚本回话。脚本元素可以是 dict（成功）或 JsonReply（empty/malformed）。"""

    def __init__(self, script):
        self.script = list(script)
        self.calls = []

    def chat_json_reply(self, prompt, *, max_tokens=600, schema=None):
        if schema is not None:
            assert schema == screen.CARD_SCHEMA
        self.calls.append(prompt)
        item = self.script.pop(0) if self.script else {"classification": "discard"}
        if isinstance(item, llm.JsonReply):
            return item
        text = item.get("_text")
        if text is not None:
            return llm.JsonReply("ok", llm.extract_json(text), text)
        return llm.JsonReply("ok", item, "")


def fresh_db():
    path = pathlib.Path(tempfile.mkdtemp()) / "m.db"
    db.ensure_schema(path)
    conn = db.connect(path)
    return conn, path


def add_turns(conn, count, prefix="句子", session_id="s1"):
    ids = []
    for index in range(count):
        turn_id = store.insert_turn(
            conn,
            session_id=session_id,
            source_path="x.jsonl",
            role="user",
            ts="2026-01-01T00:00:00Z",
            uuid=f"u{index}",
            text=f"{prefix}{index} 这是第 {index} 句",
            text_hash=f"hash-{prefix}-{index}",
        )
        ids.append(turn_id)
    conn.commit()
    return ids


config = dict(db.load_config(MAIN / "config.toml"))
config["screen"] = {"batch_turns": 3, "batch_max_chars": 10000, "max_retries": 3}

# ---- T1 切批 ----
turn_rows = [
    {"id": i, "role": "user", "text": "x" * 10, "ts": None, "session_id": "s"} for i in range(7)
]
batches = screen.make_batches(turn_rows, 3, 10000)
check("T1a 按轮数切", [len(b) for b in batches] == [3, 3, 1], [len(b) for b in batches])
batches = screen.make_batches(turn_rows, 100, 25)
check(
    "T1b 按字符预算切",
    all(sum(len(t["text"]) for t in b) <= 25 for b in batches),
    [sum(len(t["text"]) for t in b) for b in batches],
)
check("T1c 一条都不丢", sum(len(b) for b in batches) == 7)

session_rows = [
    dict(turn, session_id=session)
    for turn, session in zip(turn_rows, ["a", "a", "b", "b", "a", "a", "a"])
]
batches = screen.make_batches(session_rows, 100, 10000)
check(
    "T1d 会话切换立即切批", [[t["id"] for t in b] for b in batches] == [[0, 1], [2, 3], [4, 5, 6]]
)
batches = screen.make_batches(session_rows, 2, 40)
check("T1e 会话边界与预算共同生效", [len(b) for b in batches] == [2, 2, 2, 1])
check("T1f 输入顺序不变且恰好处理一次", [t["id"] for b in batches for t in b] == list(range(7)))
check("T1g 单条超长轮次完整保留", screen.make_batches(session_rows[:1], 2, 1) == [session_rows[:1]])

conn, _ = fresh_db()
add_turns(conn, 1, prefix="会话甲", session_id="a")
add_turns(conn, 1, prefix="会话乙", session_id="b")
client = StubClient(
    [
        {"classification": "fact", "topic": "甲", "summary": "甲"},
        {"classification": "fact", "topic": "乙", "summary": "乙"},
    ]
)
stats = screen.run(conn, config, client, limit_batches=1, log=silent)
check("T1h 批次限制保留下一会话", len(client.calls) == 1 and store.turn_counts(conn)["new"] == 1)
screen.run(conn, config, client, log=silent)
check(
    "T1i 卡片来源与关联轮次会话一致",
    conn.execute(
        "SELECT COUNT(*) FROM turns t JOIN candidate_cards c ON t.card_id=c.id "
        "WHERE t.session_id != c.source_session"
    ).fetchone()[0]
    == 0
    and conn.execute("SELECT COUNT(*) FROM candidate_cards").fetchone()[0] == 2,
)

conn, _ = fresh_db()
add_turns(conn, 1, prefix="失败会话", session_id="a")
add_turns(conn, 1, prefix="成功会话", session_id="b")
client = StubClient(
    [
        llm.JsonReply("malformed", None, "bad"),
        {"classification": "fact", "topic": "乙", "summary": "乙"},
    ]
)
screen.run(conn, config, client, log=silent)
check(
    "T1j 失败次数不跨会话传播",
    [tuple(r) for r in conn.execute("SELECT session_id, attempts, status FROM turns ORDER BY id")]
    == [("a", 1, "new"), ("b", 0, "screened")],
)

# ---- T2 解析 ----
reply = llm.JsonReply("ok", {"classification": "fact", "topic": "t"}, "")
check("T2a 合法分类通过", screen.parse_reply(reply)[0] == "fact")
reply = llm.JsonReply("ok", {"classification": "重要"}, "")
check(
    "T2b 非法分类被拒",
    screen.parse_reply(reply)[2].startswith("分类非法"),
    screen.parse_reply(reply)[2],
)
reply = llm.JsonReply("empty", None, "")
check("T2c 空回复标 empty", "empty" in screen.parse_reply(reply)[2])
reply = llm.JsonReply("malformed", None, "我觉得这挺好的")
check("T2d 畸形标 malformed", "malformed" in screen.parse_reply(reply)[2])
check(
    "T2e 围栏 JSON 也能解析",
    screen.parse_reply(
        StubClient([{"_text": '```json\n{"classification":"rule"}\n```'}]).chat_json_reply("")
    )[0]
    == "rule",
)

# ---- T3 正常路径 ----
conn, _ = fresh_db()
ids = add_turns(conn, 3)
client = StubClient(
    [{"classification": "fact", "topic": "课表插件", "summary": "做完了", "why": "项目状态"}]
)
stats = screen.run(conn, config, client, log=silent)
check("T3a 成卡 1 张", stats["cards"] == 1, stats)
cards = conn.execute("SELECT topic, classification FROM candidate_cards").fetchall()
check("T3b 卡内容落库", cards and cards[0][0] == "课表插件", cards)
check(
    "T3c 轮次标 screened",
    store.turn_counts(conn) == {"new": 0, "screened": 3, "discarded": 0, "total": 3},
    store.turn_counts(conn),
)
check(
    "T3d 轮次关联到卡（可追溯）",
    conn.execute("SELECT COUNT(*) FROM turns WHERE card_id IS NOT NULL").fetchone()[0] == 3,
)

# ---- T4 discard 路径：卡仍然落库（04 §4 保留 30 天可抽查） ----
conn, _ = fresh_db()
add_turns(conn, 2, prefix="闲聊")
client = StubClient([{"classification": "discard", "topic": "", "summary": "", "why": ""}])
stats = screen.run(conn, config, client, log=silent)
check("T4a 计数进 discarded", stats["discarded"] == 1 and stats["cards"] == 0, stats)
check(
    "T4b discard 卡也落库可抽查",
    conn.execute("SELECT COUNT(*) FROM candidate_cards WHERE classification='discard'").fetchone()[
        0
    ]
    == 1,
)
check("T4c 轮次标 discarded", store.turn_counts(conn)["discarded"] == 2, store.turn_counts(conn))

# ---- T5 失败重试 → 到上限放弃 ----
conn, _ = fresh_db()
add_turns(conn, 2, prefix="顽固")
client = StubClient([llm.JsonReply("empty", None, "")] * 5)
for _ in range(3):
    stats = screen.run(conn, config, client, log=silent)
check("T5a 前两次失败，第三次放弃", stats["abandoned"] == 1 and stats["failed"] == 1, stats)
counts = store.turn_counts(conn)
check("T5b 轮次最终标 discarded（不再卡住水位线）", counts["discarded"] == 2, counts)
row = conn.execute("SELECT attempts, fail_reason FROM turns LIMIT 1").fetchone()
check(
    "T5c 保留了 attempts 和原因（能分清'筛掉'与'放弃'）",
    row[0] == 3 and row[1] and "empty" in row[1],
    row,
)

# ---- T6 放弃之后不再被反复捞起来 ----
stats = screen.run(conn, config, client, log=silent)
check("T6a 没有待处理的轮次了", stats["batches"] == 0, stats)

# ---- T7 幂等：跑完再跑不动任何东西 ----
conn, _ = fresh_db()
add_turns(conn, 3)
client = StubClient([{"classification": "project_state", "topic": "x", "summary": "y"}])
screen.run(conn, config, client, log=silent)
again = screen.run(conn, config, client, log=silent)
check("T7a 第二次不产卡", again["cards"] == 0 and again["batches"] == 0, again)
check(
    "T7b 库里的卡还是 1 张", conn.execute("SELECT COUNT(*) FROM candidate_cards").fetchone()[0] == 1
)

# ---- T8 空库不炸 ----
conn, _ = fresh_db()
stats = screen.run(conn, config, StubClient([]), log=silent)
check("T8a 空库直接返回", stats["batches"] == 0 and stats["cards"] == 0, stats)

# ---- T9 去重的两块信号 ----
same_a = dedup.fingerprint("CloudCLI 服务与 Web UI 部署", "")
same_b = dedup.fingerprint("CloudCLI 服务配置与启动", "")
other = dedup.fingerprint("数学建模论文定稿", "")
check(
    "T9a 主题重叠：同一件事 > 不同的事",
    dedup.overlap(same_a, same_b) > dedup.overlap(same_a, other),
    f"{dedup.overlap(same_a, same_b):.3f} vs {dedup.overlap(same_a, other):.3f}",
)
check("T9b 完全无关时为 0", dedup.jaccard(same_a, other) == 0.0)
check(
    "T9c 空指纹不炸",
    dedup.jaccard(frozenset(), same_a) == 0.0 and dedup.overlap(frozenset(), same_a) == 0.0,
)
check("T9d 自己跟自己相似度为 1", dedup.overlap(same_a, same_a) == 1.0)

known = [
    dedup.Card(
        id=1,
        topic="CloudCLI 服务与 Web UI 部署",
        summary="CloudCLI 服务运行在 localhost:3001，bat 脚本管理启动",
    )
]
hit, score, signal = dedup.find_duplicate(
    dedup.Card(id=2, topic="CloudCLI 服务配置与启动", summary=""),
    known,
    topic_threshold=0.30,
    full_threshold=0.10,
)
# 注意第三个返回值是**原始分最高的那条信号**（给日志记分布用），不是判定原因 ——
# 判定原因在新规则下恒为"两条都过"。真正该验的是 T9g/T9h 那两个反例。
check("T9e 两条信号都过 → 命中", hit == 1, f"{hit} {signal} {score:.3f}")

miss, _, _ = dedup.find_duplicate(
    dedup.Card(id=3, topic="数学建模论文定稿", summary="论文已定稿"),
    known,
    topic_threshold=0.30,
    full_threshold=0.10,
)
check("T9f 无关的不误判（精确优先）", miss is None, miss)

# ---- T9g/T9h：把全量 pilot 抓到的两类真误判钉成回归 ----
# 这对来自真实语料（card #124 vs #3）。主题都含"安装与配置"这个通用后缀，
# 所以 topic 重叠很高，但说的是两件事（MATLAB 工具包 vs Claude Code）。
# "或"会误判，"与"不会 —— 这就是改算子的原因（08 §17-D31）。
real_known = [
    dedup.Card(
        id=3,
        topic="ClaudeCode安装与配置",
        summary="用户同意安装ClaudeCode并询问记忆文件读取导致输入量大的原因，需记录安装步骤和注意事项。",
    )
]
topic_only, t_score, t_signal = dedup.find_duplicate(
    dedup.Card(
        id=124,
        topic="MATLAB Agentic Toolkit 安装与配置",
        summary="用户安装 MATLAB Agentic Toolkit 并选择全局安装所有技能组，"
        "配置建议只装核心技能组以避免触发混淆，但用户选择全部安装以确保功能完整。",
    ),
    real_known,
    topic_threshold=0.30,
    full_threshold=0.10,
)
check(
    "T9g 只有 topic 过 → 不判重（通用后缀骗不过「与」）",
    topic_only is None,
    f"{topic_only} topic={t_score:.3f}/{t_signal}",
)

# 这对也来自真实语料（#275 vs #166）。主题毫无重合，但 summary 都提到"编码/解决"，
# 让 full 的 Jaccard 摸到 0.10 的线 —— 单独用 full 就会误判。
full_known = [
    dedup.Card(
        id=166,
        topic="Qwen-Vision MCP 乱码修复",
        summary="修复 qwen-vision-mcp 的中文乱码问题，通过设置 UTF-8 编码解决 Windows 下 stdout 编码冲突",
    )
]
full_only, f_score, f_signal = dedup.find_duplicate(
    dedup.Card(
        id=275,
        topic="bat文件编码与换行问题",
        summary="用户修改了启动AstrBot.bat文件，将其转为GBK编码并使用CRLF换行，"
        "解决了cmd解析UTF-8中文行导致的命令碎片报错问题。",
    ),
    full_known,
    topic_threshold=0.30,
    full_threshold=0.10,
)
check(
    "T9h 只有 full 过 → 不判重（Jaccard 0.10 那条线太松）",
    full_only is None,
    f"{full_only} full={f_score:.3f}/{f_signal}",
)

# ---- T10 去重接进 screen：相邻批次的同一件事 ----
conn, _ = fresh_db()
add_turns(conn, 3, prefix="批次一")
add_turns(conn, 3, prefix="批次二")
client = StubClient(
    [
        {
            "classification": "project_state",
            "topic": "CloudCLI 服务与 Web UI 部署",
            "summary": "CloudCLI 服务运行在 localhost:3001，通过 bat 脚本管理启动与检查",
        },
        {
            "classification": "project_state",
            "topic": "CloudCLI 服务与 Web UI 部署",
            "summary": "CloudCLI 服务运行在 localhost:3001，通过 bat 脚本管理启动与检查",
        },
    ]
)
stats = screen.run(conn, config, client, log=silent)
check(
    "T10a 两张卡都落库（不删不隐藏）",
    conn.execute("SELECT COUNT(*) FROM candidate_cards").fetchone()[0] == 2,
)
check(
    "T10b 第二张标了指向第一张",
    stats["duplicates"] == 1
    and conn.execute("SELECT duplicate_of FROM candidate_cards WHERE id=2").fetchone()[0] == 1,
    stats,
)
check(
    "T10c 第一张没被标",
    conn.execute("SELECT duplicate_of FROM candidate_cards WHERE id=1").fetchone()[0] is None,
)
check(
    "T10d 比对基准只留源头（不链式指向）",
    len(store.canonical_cards(conn)) == 1,
    store.canonical_cards(conn),
)

# ---- T11 不同主题不误判 ----
conn, _ = fresh_db()
add_turns(conn, 3, prefix="甲")
add_turns(conn, 3, prefix="乙")
client = StubClient(
    [
        {
            "classification": "project_state",
            "topic": "数学建模论文定稿",
            "summary": "论文已定稿，MD5 已报备",
        },
        {
            "classification": "fact",
            "topic": "iverilog 工具链",
            "summary": r"Verilog 编译仿真在 D:\iverilog",
        },
    ]
)
stats = screen.run(conn, config, client, log=silent)
check(
    "T11a 无关的两张卡都不标重复",
    stats["duplicates"] == 0 and len(store.canonical_cards(conn)) == 2,
    stats,
)

# ---- T12 discard 卡不参与去重 ----
conn, _ = fresh_db()
add_turns(conn, 2, prefix="废")
client = StubClient([{"classification": "discard", "topic": "x", "summary": "y", "why": "一次性"}])
screen.run(conn, config, client, log=silent)
check(
    "T12a discard 卡不进比对基准",
    len(store.canonical_cards(conn)) == 0,
    store.canonical_cards(conn),
)


# ---- T15 向量判据（08 §19）----
# **不依赖嵌入服务**：直接造向量。回归测试一旦要起服务就变成"有时能跑"，等于没有。
import numpy as np

unit_x = np.array([1.0, 0.0, 0.0], dtype=np.float32)
unit_y = np.array([0.0, 1.0, 0.0], dtype=np.float32)
near_x = np.array([0.9, 0.4359, 0.0], dtype=np.float32)  # 与 unit_x 余弦 ≈ 0.9

check(
    "T15a embed_text 把主题和摘要拼起来",
    dedup.embed_text("课表", "修复了日期比较") == "课表 修复了日期比较",
    dedup.embed_text("课表", "修复了日期比较"),
)
check("T15b 空字段不炸", dedup.embed_text("", "") == "")

known_vec = [dedup.Card(id=1, topic="A", summary="", vector=unit_x)]

hit, score, signal = dedup.find_duplicate_vector(
    dedup.Card(id=2, topic="B", summary="", vector=near_x), known_vec, threshold=0.68
)
check("T15c 相似度过阈值 → 命中", hit == 1 and signal == "vector", f"{hit} {score:.3f}")
check("T15d 分数是余弦（≈0.9）", abs(score - 0.9) < 0.01, f"{score:.3f}")

miss, raw, _ = dedup.find_duplicate_vector(
    dedup.Card(id=3, topic="C", summary="", vector=unit_y), known_vec, threshold=0.68
)
check("T15e 正交向量不命中", miss is None, miss)
check("T15f **原始分照样返回**（阈值靠这个分布定，没过也要看得见）", raw == 0.0, raw)

# 没有向量的卡：跳过，不能当成"不相似"
no_vec = [dedup.Card(id=1, topic="A", summary="", vector=None)]
miss, raw, _ = dedup.find_duplicate_vector(
    dedup.Card(id=2, topic="B", summary="", vector=near_x), no_vec, threshold=0.68
)
check(
    "T15g 基准里没向量 → 不命中（而不是判成不相似）", miss is None and raw == 0.0, f"{miss} {raw}"
)
miss, raw, _ = dedup.find_duplicate_vector(
    dedup.Card(id=3, topic="C", summary="", vector=None), known_vec, threshold=0.68
)
check("T15h 新卡没向量 → 直接返回 0", miss is None and raw == 0.0, f"{miss} {raw}")

# ---- T16 判据分发与降级 ----
known_cards = [
    dedup.Card(
        id=1,
        topic="CloudCLI 服务与 Web UI 部署",
        summary="CloudCLI 在 3001 端口，bat 脚本管理",
        vector=unit_x,
    )
]
with_vec = dedup.Card(
    id=2, topic="CloudCLI服务配置与启动", summary="记录了启动命令、端口、路径", vector=near_x
)
found, _score, signal = dedup.find_duplicate_by(
    "vector", with_vec, known_cards, vector_threshold=0.68
)
check(
    "T16a 向量仍测相似度但不把新增内容判重",
    found is None and signal == "vector",
    f"{found} {signal}",
)

found, _score, signal = dedup.find_duplicate_by(
    "vector",
    dedup.Card(
        id=3, topic="CloudCLI服务配置与启动", summary="记录了启动命令、端口、路径", vector=None
    ),
    known_cards,
    vector_threshold=0.68,
)
check(
    "T16b 新卡没向量 → **明确标出降级**（日志里要一眼看得出）", signal == "ngram(fallback)", signal
)

found, _score, signal = dedup.find_duplicate_by(
    "ngram", with_vec, known_cards, topic_threshold=0.30, full_threshold=0.10
)
check("T16c method=ngram → 走 2-gram，不碰向量", signal in ("topic", "full"), signal)

conn.close()
passed = sum(1 for _, ok, _ in results if ok)
print(f"\n{passed}/{len(results)} 通过")
sys.exit(0 if passed == len(results) else 1)
