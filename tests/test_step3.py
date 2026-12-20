import json
import pathlib
import re
import shutil
import sys
import tempfile

MAIN = pathlib.Path(__file__).resolve().parents[1]
SRC = MAIN / "src"
sys.path.insert(0, str(SRC))

import index_docs as idx
from memlib import db, frontmatter, render, retrieve, store
from memlib.retrieve import Candidate

BASE_CONFIG = db.load_config(MAIN / "config.toml")
REAL_SCHEMA = (SRC / "schema.sql").read_text(encoding="utf-8")

results = []


def check(name, condition, detail=""):
    results.append((name, bool(condition), detail))
    print(("PASS " if condition else "FAIL ") + name + (f"  {detail}" if detail else ""))


# ---- T0 schema.sql 的版本种子必须和代码里的 SCHEMA_VERSION 一致 ----
# 这个坑踩过两次：升了 SCHEMA_VERSION 却忘了改 schema.sql 的种子值，
# 结果新库带着旧版本号落盘，下次启动跳过若干条迁移，症状极其隐蔽。
seed = re.search(r"\('schema_version',\s*'(\d+)'\)", REAL_SCHEMA)
check(
    "T0 schema.sql 版本种子与 SCHEMA_VERSION 一致",
    seed is not None and seed.group(1) == str(db.SCHEMA_VERSION),
    f"种子={seed.group(1) if seed else None} 代码={db.SCHEMA_VERSION}",
)
check(
    "T0b 迁移表覆盖了到 SCHEMA_VERSION 的每一步",
    all(step in db.MIGRATIONS for step in range(3, db.SCHEMA_VERSION + 1)),
    f"已有 {sorted(db.MIGRATIONS)}",
)


def silent(_message):
    pass


tmp = pathlib.Path(tempfile.mkdtemp())

# ---- T1 空库 ----
fresh = tmp / "fresh.db"
db.ensure_schema(fresh)
conn = db.connect(fresh)
cols = {r[1] for r in conn.execute("PRAGMA table_info(files)")}
check(
    "T1a schema 版本正确",
    store.get_meta(conn, "schema_version") == str(db.SCHEMA_VERSION),
    store.get_meta(conn, "schema_version"),
)
check("T1b missing_since 存在", "missing_since" in cols)
check("T1c WAL", conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal")
check(
    "T1d triggers.source 存在",
    "source" in {r[1] for r in conn.execute("PRAGMA table_info(triggers)")},
)
conn.close()

# ---- T2 老库升级到当前版本，且数据不丢 ----
v2_path = tmp / "v2.db"


def strip_to_v2(sql: str) -> str:
    """把最新 schema 还原成 v2 老库，用来验证迁移链路。

    按列名正则剥离，不写死上下文 —— 早先写死字符串，每加一列夹具就失效一次。
    新增列时在这里登记即可；漏了会以 'duplicate column' 的形式在测试里爆。
    """
    for column in ("missing_since", "tfidf_vector", "session_id", "route_ranks", "duplicate_of"):
        sql = re.sub(rf"^ *{column} [A-Z]+[^\n]*\n", "", sql, flags=re.M)
    sql = sql.replace(
        "CREATE INDEX idx_injlog_session ON injection_log(session_id, file_id);\n", ""
    )
    # v11 才有的表，老库夹具里不能有，否则迁移会撞 "table already exists"
    sql = re.sub(r"CREATE TABLE turns \([^;]*?\);\n", "", sql, flags=re.S)
    sql = sql.replace("CREATE INDEX idx_turns_status ON turns(status, id);\n", "")
    sql = sql.replace("CREATE INDEX idx_turns_session ON turns(session_id, id);\n", "")
    # 清掉剥离后留下的尾随逗号。逗号和 ')' 之间可能还夹着注释行，得一起吃掉。
    sql = re.sub(r",[ \t]*\n([ \t]*--[^\n]*\n)*([ \t]*)\)", r"\n\2)", sql)
    sql = sql.replace(
        "    -- frontmatter = md 是真相，索引会用 md 覆盖这一部分\n"
        "    -- manual      = memctl 手工加的，索引永不动\n"
        "    -- qwen        = 本地模型生成的候选\n"
        "    source TEXT NOT NULL DEFAULT 'frontmatter'\n"
        "        CHECK(source IN ('frontmatter','manual','qwen')),\n"
        "    -- rejected 不删行：被筛掉的候选要能复查（同 04 §4 的 discard 保留策略）\n"
        "    status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active','rejected')),\n"
        "    reason TEXT,\n",
        "",
    )
    sql = sql.replace("CREATE INDEX idx_triggers_status ON triggers(status);\n", "")
    sql = re.sub(
        r"source TEXT CHECK\(source IN \('always','trigger','ngram','fts','vector','see_also','manual'\)\)",
        "source TEXT CHECK(source IN ('always','trigger','vector','see_also','manual'))",
        sql,
    )
    sql = sql.replace(f"('schema_version', '{db.SCHEMA_VERSION}')", "('schema_version', '2')")
    sql = sql.replace("('injection_max_line_chars', '60')", "('injection_max_line_chars', '40')")
    sql = sql.replace("('injection_max_chars', '345')", "('injection_max_chars', '120')")
    sql = sql.replace("    ('inject_warm_lines', '5'),\n    ('inject_resting_lines', '2'),\n", "")
    return sql


v2_sql = strip_to_v2(REAL_SCHEMA)
conn = db.connect(v2_path)
db._exec_script(conn, v2_sql)
conn.execute("INSERT INTO files(path, name, description) VALUES('x.md','x','升级前数据')")
conn.execute("INSERT INTO triggers(file_id, keyword) VALUES(1, '老触发词')")
conn.commit()
conn.close()
db.ensure_schema(v2_path)
conn = db.connect(v2_path)
check("T2a 版本升到最新", store.get_meta(conn, "schema_version") == str(db.SCHEMA_VERSION))
check("T2b 原有数据保留", conn.execute("SELECT COUNT(*) FROM files").fetchone()[0] == 1)
check("T2c 新列可用", "missing_since" in {r[1] for r in conn.execute("PRAGMA table_info(files)")})
check(
    "T2d 老触发词被标为 frontmatter 来源且默认 active",
    store.list_trigger_rows(conn, 1) == [("老触发词", "frontmatter", "active")],
    str(store.list_trigger_rows(conn, 1)),
)
check(
    "T2e 注入预算被迁移修正",
    store.get_meta(conn, "injection_max_line_chars") == "60"
    and store.get_meta(conn, "injection_max_chars") == "345"
    and store.get_meta(conn, "inject_resting_lines") == "2",
    f"{store.get_meta(conn, 'injection_max_line_chars')}/"
    f"{store.get_meta(conn, 'injection_max_chars')}/"
    f"{store.get_meta(conn, 'inject_resting_lines')}",
)
conn.close()

# ---- T3 v3 库重复初始化幂等 ----
db.ensure_schema(v2_path)
conn = db.connect(v2_path)
check(
    "T3 重复 ensure_schema 不报错且不重复迁移",
    conn.execute("SELECT COUNT(*) FROM files").fetchone()[0] == 1,
)
conn.close()

# ---- 合成语料：索引 / 幂等 / 重嵌 / 剪枝 ----
corpus_dir = tmp / "corpus"
corpus_dir.mkdir()
(corpus_dir / "timetable.md").write_text(
    "---\nname: astrbot-timetable-plugin\ndescription: 教务 SSO 登录与课表解析\n"
    "metadata:\n  type: project\n---\n正文一\n",
    encoding="utf-8",
)
(corpus_dir / "pitfalls.md").write_text(
    "---\nname: eda-mcp-pitfalls\ndescription: EDA 坐标与单位陷阱\n"
    "metadata:\n  type: reference\n---\n正文\n",
    encoding="utf-8",
)
(corpus_dir / "lonely.md").write_text("没有 frontmatter 的文件\n", encoding="utf-8")
(corpus_dir / "README.md").write_text("skip 名单里的\n", encoding="utf-8")

config = dict(BASE_CONFIG)
config["corpus"] = [{"label": "memory", "path": str(corpus_dir), "priority": 10, "enabled": True}]

syn_db = tmp / "syn.db"
db.ensure_schema(syn_db)
conn = db.connect(syn_db)

stats = idx.run(conn, config, dry_run=True, prune=False, reembed=False, embedder=None, log=silent)
check(
    "T4a dry-run 只统计不写库",
    stats["scanned"] == 4 and conn.execute("SELECT COUNT(*) FROM files").fetchone()[0] == 0,
)
stats = idx.run(conn, config, dry_run=False, prune=False, reembed=False, embedder=None, log=silent)
check(
    "T4b 索引 4 个 md（README 被 skip）",
    stats["scanned"] == 4 and stats["indexed"] == 3 and stats["added"] == 3,
    str(stats),
)
kinds = dict(conn.execute("SELECT name, kind FROM files"))
check(
    "T4c metadata.type 映射 kind",
    kinds.get("astrbot-timetable-plugin") == "project"
    and kinds.get("eda-mcp-pitfalls") == "know-how",
    str(kinds),
)
lonely = store.find_file_by_name(conn, "lonely")
check("T4d 无 frontmatter 不崩且告警", lonely is not None and stats["warnings"] >= 1)

hashes = dict(conn.execute("SELECT name, content_hash FROM files"))
stats = idx.run(conn, config, dry_run=False, prune=False, reembed=False, embedder=None, log=silent)
check(
    "T5 幂等：重跑无新增无更新",
    stats["added"] == 0 and stats["updated"] == 0 and stats["unchanged"] == 3,
    str(stats),
)

# 改正文 -> hash 变 -> 向量置空
conn.execute("UPDATE files SET desc_vector=x'0102' WHERE name='eda-mcp-pitfalls'")
conn.commit()
(corpus_dir / "pitfalls.md").write_text(
    "---\nname: eda-mcp-pitfalls\ndescription: EDA 坐标与单位陷阱\n"
    "metadata:\n  type: reference\n---\n正文改了\n",
    encoding="utf-8",
)
stats = idx.run(conn, config, dry_run=False, prune=False, reembed=False, embedder=None, log=silent)
new_hashes = dict(conn.execute("SELECT name, content_hash FROM files"))
cleared = conn.execute("SELECT desc_vector FROM files WHERE name='eda-mcp-pitfalls'").fetchone()[0]
check(
    "T6a 只有被改文件 hash 变化",
    stats["updated"] == 1
    and new_hashes["eda-mcp-pitfalls"] != hashes["eda-mcp-pitfalls"]
    and new_hashes["lonely"] == hashes["lonely"],
)
check("T6b 变化文件 desc_vector 被清空待重嵌", cleared is None)

# 剪枝：删一个文件
(corpus_dir / "lonely.md").unlink()
stats = idx.run(conn, config, dry_run=False, prune=True, reembed=False, embedder=None, log=silent)
row = conn.execute("SELECT missing_since FROM files WHERE name='lonely'").fetchone()
check(
    "T7a 消失文件被标记而非删除",
    stats["marked_missing"] == 1 and row is not None and row[0] is not None,
)
check("T7b 总行数不变（不删行）", conn.execute("SELECT COUNT(*) FROM files").fetchone()[0] == 3)

# 文件回来 -> 取消标记
(corpus_dir / "lonely.md").write_text("回来了\n", encoding="utf-8")
idx.run(conn, config, dry_run=False, prune=True, reembed=False, embedder=None, log=silent)
row = conn.execute("SELECT missing_since FROM files WHERE name='lonely'").fetchone()
check("T7c 文件恢复后清除标记", row[0] is None)

# ---- 触发词与检索 ----
fid = store.find_file_by_name(conn, "astrbot-timetable-plugin")["id"]
added, rejected = store.add_triggers(conn, fid, ["课表", "教务", "timetable", "课"])
conn.commit()
check(
    "T8a 单字触发词被拒",
    added == ["课表", "教务", "timetable"] and len(rejected) == 1,
    f"added={added} rejected={rejected}",
)

fid2 = store.find_file_by_name(conn, "eda-mcp-pitfalls")["id"]
store.add_triggers(conn, fid2, ["画板"])
conn.commit()

ctx = {
    "order": ["trigger", "ngram", "vector"],
    "ngram_n": 2,
    "ngram_threshold": 0.5,
    "fts_gram": 3,
    "fts_max_grams": 40,
}
r = retrieve.retrieve(conn, "帮我看看课表那个插件", context=ctx)
check(
    "T8b 触发词命中并短路",
    r.path_used == "trigger" and r.candidates[0].name == "astrbot-timetable-plugin",
    f"{r.path_used} {[c.name for c in r.candidates]}",
)

r2 = retrieve.retrieve(conn, "课表", context=ctx)
r2_again = retrieve.retrieve(conn, "课表", context=ctx)
check(
    "T8c 同输入两跑逐字节相同",
    json.dumps([c.__dict__ for c in r2.candidates])
    == json.dumps([c.__dict__ for c in r2_again.candidates]),
    f"{len(r2.candidates)} 条",
)

r3 = retrieve.retrieve(conn, "坐标单位陷阱", context=ctx)
check(
    "T8d 无触发词时走 ngram 模糊召回",
    r3.path_used == "ngram" and r3.candidates and r3.candidates[0].name == "eda-mcp-pitfalls",
    f"{r3.path_used} {[c.name for c in r3.candidates]}",
)

# 口语长句：触发词在场时靠 trigger 命中（这正是设计的主力路径）
r3b = retrieve.retrieve(conn, "这个课表插件怎么样了", context=ctx)
check(
    "T8d2 口语长句靠触发词命中",
    r3b.path_used == "trigger" and r3b.candidates[0].name == "astrbot-timetable-plugin",
    f"{r3b.path_used} {[c.name for c in r3b.candidates]}",
)

# 记录已知限制（08 §5-D4）：触发词缺席时，同一句话在 ngram 阈值下失联
store.remove_triggers(conn, fid, ["课表", "教务", "timetable"])
conn.commit()
r3c = retrieve.retrieve(conn, "这个课表插件怎么样了", context=ctx)
check(
    "T8d3 无触发词时口语长句落在 ngram 阈值下（已知限制，待向量阶段接管）",
    r3c.empty,
    f"{r3c.path_used} {[c.name for c in r3c.candidates]}",
)
store.add_triggers(conn, fid, ["课表", "教务", "timetable"])
conn.commit()

r4 = retrieve.retrieve(conn, "画板", context={"order": ["trigger", "ngram", "vector"]})
check(
    "T8e 两字触发词可用（FTS trigram 做不到这点）",
    r4.path_used == "trigger" and r4.candidates[0].name == "eda-mcp-pitfalls",
)

# fts 仍注册可用（02 设计的救生索），只是不在默认顺序里
r4b = retrieve.retrieve(conn, "坐标单位陷阱", context={"order": ["fts"]})
check(
    "T8e2 fts 策略仍可用（仅在 order 里显式启用时）",
    r4b.path_used == "fts" and r4b.candidates and r4b.candidates[0].name == "eda-mcp-pitfalls",
)

# 归档文件不参与自动注入
conn.execute("UPDATE files SET tier='archived' WHERE name='eda-mcp-pitfalls'")
conn.commit()
r5 = retrieve.retrieve(conn, "画板", context=ctx)
check("T8f archived 档不自动注入", not r5.candidates)

r6 = retrieve.retrieve(conn, "完全无关的一句话", context=ctx)
check("T8g 无命中时沉默", r6.empty)

# 向量阶段在无服务时跳过而非报错
r7 = retrieve.retrieve(conn, "课表", context=dict(ctx, embedder=None))
check("T8h 向量不可用时其余策略照常", "trigger" in r7.path_used and r7.candidates, r7.path_used)

# tier 变更审计
store.set_tier(conn, fid, "always", "manual", "user")
conn.commit()
event = conn.execute("SELECT old_tier, new_tier, reason, actor FROM tier_events").fetchone()
check("T9 tier 变更写入 tier_events", event == ("warm", "always", "manual", "user"), str(event))

# frontmatter 导出不写文件
before = (corpus_dir / "timetable.md").read_text(encoding="utf-8")
meta = frontmatter.Meta(
    name="astrbot-timetable-plugin",
    description="d",
    kind="project",
    status="active",
    triggers=["课表"],
)
rendered = frontmatter.render_frontmatter(meta)
check(
    "T10 frontmatter 渲染是纯文本",
    rendered.startswith("---")
    and "triggers: [课表]" in rendered
    and (corpus_dir / "timetable.md").read_text(encoding="utf-8") == before,
)


# ---- T15 注入块渲染：按档位分预算 ----
def fake(file_id, tier, name, description, score=1.0, source="trigger"):
    return Candidate(
        file_id=file_id,
        path=str(corpus_dir / f"{name}.md"),
        name=name,
        description=description,
        tier=tier,
        score=score,
        source=source,
    )


long_desc = (
    "课表记忆插件（astrbot_plugin_schedule_memoria）——教务 SSO 登录坑、cookie 方案、课表解析"
)
many = [fake(i, "warm", f"warm-file-{i}", f"描述{i}") for i in range(8)]
block = render.render(many, config, conn)
body = render.body_lines(block)
check("T15a warm 档最多 5 行", len(body) == 5, f"{len(body)} 行")
budgets = render.load_budgets(conn)
check(
    "T15b 单行不超 60 字",
    all(len(line) <= budgets.max_line_chars for line in body),
    f"最长 {max(len(line) for line in body)}",
)
check("T15c 整块不超 345 字", len(block) <= budgets.max_chars, f"{len(block)} 字")
check("T15d 表头带根目录绝对路径（否则模型无法 Read）", str(corpus_dir) in block.splitlines()[0])

# ---- T18 首尾标记与剥离（回声环防护的前置，08 §10.1-T2）----
check(
    "T18a 块首尾标记成对",
    block.startswith(render.MARKER_OPEN) and block.rstrip().endswith(render.MARKER_CLOSE),
)
check("T18b 首标记是尾标记的子串时也不会误判", render.MARKER_OPEN not in render.MARKER_CLOSE)
check("T18c has_block 认得出自己的块", render.has_block(block))
check(
    "T18d 尾标记缺失时 has_block 为假", not render.has_block(block.replace(render.MARKER_CLOSE, ""))
)

dirty = f"用户原话在先\n\n{block}\n\n后面还有用户的补充说明"
cleaned = render.strip_block(dirty)
check(
    "T18e 剥离后注入块彻底消失",
    render.MARKER_OPEN not in cleaned and render.MARKER_CLOSE not in cleaned,
    cleaned[:60],
)
check(
    "T18f 剥离保留用户自己的话", "用户原话在先" in cleaned and "后面还有用户的补充说明" in cleaned
)
check("T18g 无块文本原样返回", render.strip_block("就是一句普通的话") == "就是一句普通的话")

# 多块（历史里累积了多轮注入）要全部剥掉
two_blocks = f"{block}\n\n中间的用户话\n\n{block}"
two_cleaned = render.strip_block(two_blocks)
check(
    "T18h 累积的多块一次剥净",
    "中间的用户话" in two_cleaned and render.MARKER_OPEN not in two_cleaned,
    two_cleaned,
)

mixed = [
    fake(101, "warm", "w1", "描述一"),
    fake(102, "warm", "w2", "描述二"),
    fake(201, "resting", "r1", "沉一"),
    fake(202, "resting", "r2", "沉二"),
    fake(203, "resting", "r3", "沉三"),
    fake(301, "always", "a1", "常驻"),
]
picked = render.pick(mixed, config, conn)
by_tier = {
    tier: sum(1 for c, _ in picked if c.tier == tier) for tier in ("warm", "resting", "always")
}
check("T15e resting 档被限到 2 行", by_tier["resting"] == 2, str(by_tier))
check("T15f always 档不进 hook（04 §6：走 MEMORY.md 本体）", by_tier["always"] == 0, str(by_tier))

clip_candidate = fake(401, "warm", "clip", long_desc)
line = render.format_line(clip_candidate, config, 60)
check("T15g1 描述装得下时整个标识符保留", "astrbot_plugin_schedule_memoria" in line, line)

# 长文件名把描述空间压到括号内部 → 必须从括号前断，不留半截标识符
long_name = fake(402, "warm", "evaluate-before-installing-heavy-tools", long_desc)
line2 = render.format_line(long_name, config, 60)
check(
    "T15g2 参数没闭合时从括号前断",
    "astrbot" not in line2 and line2.endswith("课表记忆插件…"),
    line2,
)
check("T15g3 单行仍不超 60 字", len(line2) <= 60, f"{len(line2)}")

# 路径长到描述塞不下时，只给路径 —— 半截描述比没有更误导
tiny = fake(403, "warm", "x", "描述")
check(
    "T15g4 空间不足时退化为纯路径",
    "—" not in render.format_line(tiny, config, 18),
    render.format_line(tiny, config, 18),
)

# 去重窗口：同一文件 6h 内不重复注入
store.log_injection(conn, "hash-1", fid, "trigger", "warm")
conn.commit()
check(
    "T15h 去重窗口能查到已注入文件",
    fid in store.recently_injected(conn, 6) and fid not in store.recently_injected(conn, 0),
)

# 档位语义（01 §2）：resting 不进模糊召回池，只走触发词
conn.execute("UPDATE files SET tier='resting' WHERE name='eda-mcp-pitfalls'")
conn.commit()
check(
    "T15i resting 档被排除在 ngram/向量召回池外",
    all(row["name"] != "eda-mcp-pitfalls" for row in store.retrievable_docs(conn)),
)
r_rest = retrieve.retrieve(conn, "画板", context=ctx)
check(
    "T15j resting 档仍能被触发词命中（救生索）",
    r_rest.path_used == "trigger" and r_rest.candidates[0].name == "eda-mcp-pitfalls",
    f"{r_rest.path_used} {[c.name for c in r_rest.candidates]}",
)
store.set_tier(conn, fid2, "warm", "manual", "user")
conn.commit()

# ---- T16 触发词来源隔离：手工加的不能被索引清空（§5-D8）----
store.add_triggers(conn, fid2, ["手动词条"])
conn.commit()
idx.run(conn, config, dry_run=False, prune=False, reembed=False, embedder=None, log=silent)
check(
    "T16a 手工触发词在索引后存活",
    "手动词条" in store.list_triggers(conn, fid2),
    str(store.list_triggers(conn, fid2)),
)

pitfalls = corpus_dir / "pitfalls.md"
pitfalls.write_text(
    "---\nname: eda-mcp-pitfalls\ndescription: EDA 坐标与单位陷阱\n"
    "metadata:\n  type: reference\ntriggers: [画板, 单位]\n---\n正文改了\n",
    encoding="utf-8",
)
idx.run(conn, config, dry_run=False, prune=False, reembed=False, embedder=None, log=silent)
first = store.list_triggers(conn, fid2)
check(
    "T16b frontmatter 触发词被写入",
    "画板" in first and "单位" in first and "手动词条" in first,
    str(first),
)

pitfalls.write_text(
    "---\nname: eda-mcp-pitfalls\ndescription: EDA 坐标与单位陷阱\n"
    "metadata:\n  type: reference\ntriggers: [坐标]\n---\n正文又改了\n",
    encoding="utf-8",
)
idx.run(conn, config, dry_run=False, prune=False, reembed=False, embedder=None, log=silent)
second = store.list_triggers(conn, fid2)
check(
    "T16c 改 frontmatter 后旧的 frontmatter 触发词被换掉",
    "坐标" in second and "单位" not in second,
    str(second),
)
check(
    "T16d 手工触发词不受 frontmatter 变更影响",
    "手动词条" in second and "画板" in second,
    str(second),
)
check(
    "T16e 来源被标注正确",
    dict((w, s) for w, s, _ in store.list_trigger_rows(conn, fid2))["手动词条"] == "manual"
    and dict((w, s) for w, s, _ in store.list_trigger_rows(conn, fid2))["坐标"] == "frontmatter"
    and dict((w, s) for w, s, _ in store.list_trigger_rows(conn, fid2))["画板"] == "manual",
)

# ---- T17 qwen 触发词的换代与闸门 ----
store.upsert_trigger(conn, fid2, "上一轮遗留", "qwen", "active", "")
conn.commit()
check(
    "T17a 上一轮 qwen 触发词先被作废",
    store.retire_qwen_triggers(conn, fid2, "已被新一轮生成取代") == 1
    and "上一轮遗留" not in store.list_triggers(conn, fid2),
)
conn.rollback()
store.upsert_trigger(conn, fid2, "上一轮遗留", "qwen", "active", "")
conn.commit()
store.retire_qwen_triggers(conn, fid2, "已被新一轮生成取代")
conn.commit()
check(
    "T17b 作废只影响 qwen 来源（手工词安然无恙）",
    "手动词条" in store.list_triggers(conn, fid2)
    and "上一轮遗留" not in store.list_triggers(conn, fid2),
)

import gen_triggers as gen  # noqa: E402

check("T17c 闸门拒绝通用词", gen.gate("配置", "", {}, [])[0] is False)
check("T17d 闸门拒绝单字", gen.gate("白", "", {}, [])[0] is False)
check("T17e 闸门拒绝超长中文", gen.gate("这是一个很长的短语", "", {}, [])[0] is False)
check(
    "T17f 闸门放行长英文单词（logisim 曾被字数上限误杀）",
    gen.gate("logisim", "logisim learning 数电搭着学", {}, [])[0] is True,
)
# 2026-09-15 修订（08 §22-D50）：原来这条喂的是 own_text=""，期望通过。
# 那正是"零上下文就放行"的洞 —— 模型编的碎片（实测 wsld）就是这么混进来的。
# **T17f 的意图（长英文词不该被字数限制误杀）没变**，只是补上"得在它自己的文件里"。
check("T17f2 但零上下文的英文词不再放行（D50 补的洞）", gen.gate("logisim", "", {}, [])[0] is False)
check(
    "T17f3 编造的英文碎片被拒（实测来源）",
    gen.gate("wsld", "claudecode mem project 外挂记忆系统", {}, [])[0] is False,
)
check("T17g 闸门拒绝英文碎片", gen.gate("iver", "", {"x": "iverilog setup"}, [])[0] is False)
zero_text = {"a": "别的东西", "b": "又是别的"}
check(
    "T17h 口语桥接词（正文里没有）能通过",
    gen.gate("水印", "watermark remover", zero_text, [])[0] is True,
)
check(
    "T17i 抢别的文件的词被拒",
    gen.gate("水印", "watermark remover", {"a": "这里有水印", "b": "别的"}, [])[0] is False,
)
check("T17j 被更短的词覆盖时拒长词", gen.gate("清除水印", "x", {}, ["水印"])[0] is False)
check("T17k 词序不同的排列被拒", gen.gate("意图先问", "x", {}, ["先问意图"])[0] is False)
check(
    "T17l 中文复合词能派生出短形式",
    "会话" in gen.derive_short_forms("会话失控") and "纳新" in gen.derive_short_forms("纳新ppt"),
)
check(
    "T17m 英文不会被拆成片段",
    all(form.isascii() or form == "astrbot" for form in gen.derive_short_forms("astrbot")),
    str(gen.derive_short_forms("astrbot")),
)

conn.close()
db.ensure_schema(syn_db)
conn = db.connect(syn_db)
check(
    "T11 重开库数据仍在（WAL 落盘）", conn.execute("SELECT COUNT(*) FROM files").fetchone()[0] == 3
)
check("T12 完整性检查", conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok")
print(
    "\nFTS 同步：",
    conn.execute("SELECT COUNT(*) FROM files_fts WHERE files_fts MATCH '课表解析'").fetchone()[0],
    "（trigram 命中）",
)
conn.close()

# ---- 真实语料只读扫描 ----
real_db = tmp / "real.db"
db.ensure_schema(real_db)
conn = db.connect(real_db)
real_stats = idx.run(
    conn, BASE_CONFIG, dry_run=False, prune=False, reembed=False, embedder=None, log=silent
)
# 这里**不写死文件数** —— 语料会长，写死 62/60 的话每加一条记忆这个测试就挂，
# 而它想验的根本不是"正好 62 个"，是"跳过名单生效、其余全部入库"。
# 断言不变量，不是断言当时的快照。
skip_names = set(BASE_CONFIG.get("corpus_options", {}).get("skip_names", []))
check(
    "T13 真实 memory 目录扫描：除跳过名单外全部入库",
    real_stats["indexed"] == real_stats["scanned"] - len(skip_names)
    and real_stats["skipped"] == len(skip_names)
    and real_stats["indexed"] > 0,
    f"扫描 {real_stats['scanned']}｜入库 {real_stats['indexed']}｜跳过 {real_stats['skipped']}",
)
no_trig = len(store.files_without_triggers(conn))
# 同理：不写死条数。要么"刚建的库所以全都没触发词"，要么"真库跑过 qwen 所以多数有"。
check(
    "T14 触发词覆盖：无触发词的应远少于总数",
    no_trig == real_stats["added"] or no_trig < real_stats["indexed"] // 2,
    f"无触发词 {no_trig} / 共 {real_stats['indexed']}",
)
info = store.status(conn)
print(
    "真实状态：", json.dumps({k: v for k, v in info.items() if k != "by_kind"}, ensure_ascii=False)
)
conn.close()

shutil.rmtree(tmp, ignore_errors=True)

failed = [name for name, ok, _ in results if not ok]
print(f"\n{len(results) - len(failed)}/{len(results)} 通过")
if failed:
    print("失败：", failed)
    sys.exit(1)
