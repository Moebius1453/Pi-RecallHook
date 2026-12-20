"""用稠密向量复核去重判据 —— 2-gram 那两条信号到底行不行。

**为什么又做一轮**：上一轮用「与」规则 + 4×4 网格得出"全对"，但那是拿
**8 个人工样本**跑的。随后在真实数据里立刻看到假阴性：

    #7  CloudCLI 服务与 Web UI 部署      是真重复
    #8  CloudCLI服务配置与启动           但 topic=0.333 full=0.075 → 没连起来

而那个**误判** #124（MATLAB Toolkit ↳ ClaudeCode安装）却是 topic=0.800。

⇒ `topic` 是**反的**（误判比重叠还高），`full` 分不开两者（0.067 vs 0.075）。
8 个样本给出的结论，跟 08 §5-D6 那次一模一样 —— 小样本会给出方向相反的结论。

这轮改用稠密向量（bge-small-zh-v1.5，本地免费）重测同样这批标注样本。
嵌入服务的射程本来就是"语义"，而 2-gram 是"字面"。

用法：python tests/analyze_dedup_vectors.py   （需要嵌入服务在 8765）
"""

import pathlib
import sys

MAIN = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(MAIN / "src"))

from memlib import db, dedup, embed

# 人工核对过的标签：(卡A, 卡B), 是不是同一件事
LABELS = [
    ((124, 3), False, "MATLAB Toolkit 安装与配置 ↳ ClaudeCode安装与配置"),
    ((40, 16), False, "Imperator Rome DLC ↳ Icarus Verilog 安装"),
    ((48, 26), False, "Waypaper 安装排查 ↳ cc-switch 配置排查"),
    ((46, 3), False, "Arch Linux 安装配置 ↳ ClaudeCode安装与配置"),
    ((275, 166), False, "bat文件编码与换行 ↳ Qwen-Vision MCP 乱码修复"),
    ((54, 53), True, "长期记忆系统架构与数据流 ↳ 长期记忆系统架构设计"),
    ((321, 320), True, "BMC 文件系统与 overlay ↳ 理解OpenBMC的文件系统与overlay"),
    ((254, 253), True, "Mod开发编译错误修复 ↳ 解决Mod编译错误"),
    ((67, 66), True, "anvillib导致游戏崩溃 ↳ anvillib 快照版导致物品栏崩溃"),
    ((8, 7), True, "CloudCLI服务配置与启动 ↳ CloudCLI 服务与 Web UI 部署"),
    ((9, 7), True, "CloudCLI 网页版运行状态与启动行为 ↳ CloudCLI 服务与 Web UI 部署"),
    ((21, 20), None, "EasyEDA MCP 配置与验证 ↳ MCP 工具配置与项目状态（存疑）"),
]

config = db.load_config(MAIN / "config.toml")
conn = db.connect(MAIN / "data" / "mem.db")
embedder = embed.get_embedder(config)
if not embedder.available:
    print(f"嵌入服务不可用：{getattr(embedder, 'reason', '?')}")
    print("先起服务：python src/services.py start")
    raise SystemExit(1)
print(f"嵌入模型 {embedder.model_id}（{embedder.dim} 维）\n")

rows = {
    row[0]: (row[1] or "", row[2] or "")
    for row in conn.execute("SELECT id, topic, summary FROM candidate_cards")
}
conn.close()

texts = []
for (left, right), _label, _desc in LABELS:
    texts.append(f"{rows[left][0]} {rows[left][1]}")
    texts.append(f"{rows[right][0]} {rows[right][1]}")
vectors = embedder.embed(texts)


def cosine(a, b):
    import numpy as np

    a, b = a / (np.linalg.norm(a) + 1e-9), b / (np.linalg.norm(b) + 1e-9)
    return float(a @ b)


print(f"{'向量余弦':>9} {'topic重叠':>10} {'full Jaccard':>13}  真值   样本")
print("-" * 78)
records = []
for index, ((left, right), label, desc) in enumerate(LABELS):
    cos = cosine(vectors[index * 2], vectors[index * 2 + 1])
    card_a = dedup.Card(id=left, topic=rows[left][0], summary=rows[left][1])
    card_b = dedup.Card(id=right, topic=rows[right][0], summary=rows[right][1])
    overlap = dedup.overlap(card_a.topic_fp, card_b.topic_fp)
    jac = dedup.jaccard(card_a.full_fp, card_b.full_fp)
    truth = {True: "重复", False: "无关", None: "存疑"}[label]
    print(f"{cos:>9.3f} {overlap:>10.3f} {jac:>13.3f}  {truth:<4} {desc[:44]}")
    if label is not None:
        records.append((cos, overlap, jac, label))

print()
for name, index in (("向量余弦", 0), ("topic重叠", 1), ("full Jaccard", 2)):
    pos = [r[index] for r in records if r[3]]
    neg = [r[index] for r in records if not r[3]]
    gap = min(pos) - max(neg)
    verdict = "分得开" if gap > 0 else f"**重叠**（差 {gap:+.3f}）"
    print(f"{name:<14} 真重复最低 {min(pos):.3f}｜无关最高 {max(neg):.3f}  → {verdict}")
