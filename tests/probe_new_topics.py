"""新主题定向诊断v1，正式索引只读，不写注入日志或缓存。"""

import hashlib
import json
import pathlib
import sqlite3
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
from memlib import db, embed, retrieve

CASES = [
    (
        "fpga",
        "fpga-exp3-review-requirements",
        "实验三所有Task用同一个工程",
        "实验三几个任务应该放一起还是分开",
    ),
    (
        "reporting",
        "no-prompt-injected-reporting",
        "不要插件另起模型替白说话",
        "后台任务完成以后应该让谁开口",
    ),
    (
        "starsector",
        "starsector-governance-project",
        "远行星号自由身后期建国",
        "那个太空游戏从自由人开始以后建立政权",
    ),
    (
        "wsl",
        "feedback-wsl-maintenance-safety",
        "WSL维护两次事故有什么边界",
        "机器维护弄坏WSL后应该守什么规矩",
    ),
    ("math", "linear-algebra-learning", "线性代数从基础重新学", "矩阵题那些符号我不懂要从头讲"),
    ("datasheets", "datasheets-library", "Datasheets文档库整理", "实验室器件文档应该往哪个库整理"),
]
config = db.load_config()
model = embed.get_embedder(config)
if not model.available:
    raise SystemExit("embed不可用，诊断无效")
connection = sqlite3.connect(f"file:{db.resolve_path(config['db']['path'])}?mode=ro", uri=True)
connection.execute("PRAGMA query_only=ON")
try:
    identity = hashlib.sha256(
        repr(
            connection.execute(
                "SELECT id,name,path,description,tier FROM files ORDER BY id"
            ).fetchall()
        ).encode()
    ).hexdigest()
    context = retrieve.build_context(config, connection, model)
    rows = []
    for case, target, explicit, spoken in CASES:
        for group, query in [("explicit", explicit), ("spoken", spoken)]:
            result = retrieve.retrieve(connection, query, context=context, limit=3)
            if any("vector" in str(item) for item in result.skipped):
                raise RuntimeError("向量检索跳过，结果无效")
            got = [c.name for c in result.candidates]
            rows.append(
                {
                    "id": case,
                    "group": group,
                    "target": target,
                    "got": got,
                    "first": got[:1] == [target],
                    "contains": target in got,
                }
            )
    print(
        json.dumps(
            {
                "version": 1,
                "model": model.model_id,
                "index_metadata_sha256": identity,
                "config_sha256": hashlib.sha256(
                    json.dumps(config, sort_keys=True, default=str).encode()
                ).hexdigest(),
                "limit": 3,
                "groups": {
                    g: {
                        "first": sum(r["first"] for r in rows if r["group"] == g),
                        "contains": sum(r["contains"] for r in rows if r["group"] == g),
                        "total": len(CASES),
                    }
                    for g in ["explicit", "spoken"]
                },
                "cases": rows,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
finally:
    connection.close()
