"""比较"嵌什么文本"对召回的影响。描述单独嵌是 04 的设计，但没验证过。"""

import pathlib
import sys

MAIN = pathlib.Path(r"D:\ClaudecodeMem\main")
sys.path.insert(0, str(MAIN / "src"))

import numpy as np

from memlib import db, embed, store

config = db.load_config(MAIN / "config.toml")
conn = db.connect(db.resolve_path(config["db"]["path"]))
client = embed.get_embedder(config, bulk=True)
dim = client.dim

rows = store.list_files(conn)
docs = []
for row in rows:
    stem = pathlib.Path(row["path"]).stem
    keywords = store.list_triggers(conn, row["id"])
    docs.append(
        {
            "name": row["name"],
            "desc": row["description"] or "",
            "stem": stem.replace("-", " "),
            "kw": " ".join(keywords),
        }
    )

QUERIES = [
    ("课表那个插件怎么样了", "astrbot-timetable-plugin"),
    ("EDA 画板坐标和单位老出错", "eda-mcp-pitfalls"),
    ("整合包加了 mod 之后崩溃", "minecraft-modpack-journey"),
    ("长会话是不是会变笨", "long-session-degradation"),
    ("帮我看看那个水印工具", "watermarks-remover-install"),
    ("WSL 怎么迁到 D 盘", "wsl-migration-guide"),
    ("iverilog 路径带空格就编译不过", "iverilog-setup"),
    ("Docker 账号注册卡住了", "docker-setup"),
    ("把 CMO 的地图瓦片换掉", "cmo-map-overhaul"),
    ("steam dlc 怎么解锁", "eu5-dlc-unlock"),
    ("MATLAB 的 MCP 插件", "matlab-agentic-toolkit"),
    ("数电实验做到哪了", "logisim-learning"),
    ("武夷教务 SSO 登录逆向", "wuyiu-sso-login"),
    ("今天晚饭吃什么", None),
    ("随便聊聊", None),
    ("你叫什么名字", None),
]

VARIANTS = {
    "A 仅 description（现方案）": lambda d: d["desc"],
    "B 文件名 + description": lambda d: f"{d['stem']} {d['desc']}",
    "C 文件名 + description + 触发词": lambda d: f"{d['stem']} {d['desc']} {d['kw']}",
}


def build_index(text_of):
    texts = [text_of(d) for d in docs]
    out = []
    for start in range(0, len(texts), 16):
        out.append(client.embed(texts[start : start + 16]))
    matrix = np.vstack(out)
    return matrix / np.linalg.norm(matrix, axis=1)[:, None]


def evaluate(matrix, threshold):
    correct = wrong = missed = silent = 0
    for query, expect in QUERIES:
        q = client.embed([query])[0]
        q = q / np.linalg.norm(q)
        scores = matrix @ q
        order = np.argsort(-scores)
        top = docs[order[0]]["name"]
        top_score = float(scores[order[0]])
        if top_score < threshold:
            silent += 1
            if expect:
                missed += 1
            continue
        if expect is None:
            wrong += 1
        elif top == expect:
            correct += 1
        else:
            wrong += 1
    return correct, wrong, missed, silent


print(f"语料 {len(docs)} 条，查询 {len(QUERIES)} 条\n")
for label, text_of in VARIANTS.items():
    matrix = build_index(text_of)
    print(f"=== {label}")
    for threshold in (0.40, 0.45, 0.50, 0.55):
        correct, wrong, missed, silent = evaluate(matrix, threshold)
        print(
            f"    阈值 {threshold:.2f}: 命中 {correct:2d}｜误召回 {wrong:2d}｜"
            f"漏 {missed:2d}｜沉默 {silent:2d}"
        )
    # 看分数分布
    tops = []
    for query, expect in QUERIES:
        q = client.embed([query])[0]
        q = q / np.linalg.norm(q)
        scores = matrix @ q
        order = np.argsort(-scores)
        tops.append(
            (
                query,
                expect,
                docs[order[0]]["name"],
                float(scores[order[0]]),
                docs[order[1]]["name"],
                float(scores[order[1]]),
            )
        )
    hit = [t for t in tops if t[1] and t[2] == t[1]]
    miss = [t for t in tops if t[1] and t[2] != t[1]]
    noise = [t for t in tops if not t[1]]
    if hit:
        print(f"    命中样本首名均分 {np.mean([t[3] for t in hit]):.3f}")
    if miss:
        print(f"    未命中样本首名均分 {np.mean([t[3] for t in miss]):.3f}")
    if noise:
        print(f"    无关查询首名均分 {np.mean([t[3] for t in noise]):.3f}")
    print()
conn.close()
