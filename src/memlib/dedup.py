"""跨批去重（08 §17 起，§19 改判）。让卡片之间互相指认"讲的是同一件事"。

## 判据换过一次，两条都留着

**曾经的理由（保留，因为它是错的）**：

> 刻意的选择：2-gram Jaccard 擅长**近重复**，稠密向量擅长同义改写 ——
> 而我们要的是近重复。livingmemory 在原子层用的也是 Jaccard。

**推翻它的证据**（08 §19-D37，12 个标注样本实测）：两条 2-gram 信号**根本分不开**。

| 判据 | 真重复最低 | 无关最高 | |
|---|---|---|---|
| **向量余弦**（bge-small-zh-v1.5） | **0.700** | **0.662** | ✅ 分得开 |
| `topic` 重叠系数 | 0.167 | **0.800** | ❌ **方向是反的** |
| `full` Jaccard | 0.067 | 0.100 | ❌ 重叠 |

`topic` 量的是"通用后缀有多像"（"…安装与配置"、"…问题与解决方案"），
不是"说的是不是一件事"—— 所以**误判的重叠系数比真重复还高**。

⇒ 默认走**向量**（`find_duplicate_by(method='vector')`），
2-gram 两条保留为**嵌入不可用时的降级**（跟检索的 vector→tfidf 一个套路）。

## 不做的事

**不做合并**。08 §10.3 判定"记忆整合在几百张卡的规模下过度"。这里只标指向关系，
被指的卡**不删不隐藏**（规矩：归档而非删除）。
"""

from dataclasses import dataclass

from .text import ngrams

# 指纹用的 n。2 跟检索层保持一致（08 §5-D4 的实测结论）。
FP_N = 2


def fingerprint(topic: str, summary: str) -> frozenset[str]:
    """卡片指纹 = 主题 + 摘要的 2-gram 集合。

    两者都要：光看主题，"CloudCLI 服务" 和 "CloudCLI 部署" 重合不够；
    加上摘要才能把"同一件事"认出来。
    """
    return frozenset(ngrams(f"{topic or ''} {summary or ''}", n=FP_N))


def jaccard(left: frozenset[str], right: frozenset[str]) -> float:
    if not left or not right:
        return 0.0
    union = len(left | right)
    return len(left & right) / union if union else 0.0


def overlap(left: frozenset[str], right: frozenset[str]) -> float:
    """重叠系数 = |A∩B| / min(|A|,|B|)。

    比 Jaccard 宽容长度差：一次是"CloudCLI 服务与 Web UI 部署"（短主题），
    另一次是"CloudCLI 服务配置与启动"，长度不同但说的是一件事。
    实测（08 §17）主题上用这个分离度明显好于 Jaccard。
    """
    if not left or not right:
        return 0.0
    return len(left & right) / min(len(left), len(right))


@dataclass(frozen=True)
class Card:
    """去重比对用的卡片视图（只要 id/主题/正文，不用整行）。

    `vector` 是可选字段：走向量判据时必须先由调用方填好（`screen.py` 产卡时算、
    `rededup.py` 回填）。走 2-gram 判据时它一直是 None —— 两种判据的**输入不同**，
    硬凑成一种反而看不清。
    """

    id: int
    topic: str
    summary: str
    vector: object = None  # np.ndarray 或 None（不 import numpy，这里是鸭子类型）

    @property
    def topic_fp(self) -> frozenset[str]:
        return frozenset(ngrams(self.topic or "", n=FP_N))

    @property
    def full_fp(self) -> frozenset[str]:
        return fingerprint(self.topic, self.summary)


def embed_text(topic: str, summary: str) -> str:
    """卡片嵌什么文本。**主题 + 摘要** —— 跟 08 §5-D6 的结论一致：
    光看主题，"CloudCLI 服务" 和 "CloudCLI 部署" 分不开；加上摘要才认得出同一件事。
    """
    return f"{topic or ''} {summary or ''}".strip()


def cosine(left, right) -> float:
    import numpy as np

    left = np.asarray(left, dtype=np.float32).ravel()
    right = np.asarray(right, dtype=np.float32).ravel()
    denominator = float(np.linalg.norm(left)) * float(np.linalg.norm(right))
    if denominator == 0.0:
        return 0.0
    return float(left @ right / denominator)


def find_duplicate_vector(
    new: Card, existing: list[Card], *, threshold: float
) -> tuple[int | None, float, str]:
    """按稠密向量判重。返回 (card_id 或 None, **原始最高余弦**, 'vector')。

    分数同 2-gram 版一样**始终返回原始最高值**（哪怕没过阈值）——
    阈值是靠这个分布定的，只在超过阈值时才给分数就永远看不到"差一点"那批。

    没有向量的卡（embedder 当时没起）直接跳过，不会误判成"不相似"。
    全都没向量时返回 (None, 0.0, 'vector')，调用方据此决定要不要降级到 2-gram。
    """
    if new.vector is None:
        return None, 0.0, "vector"
    best_id, best_score = None, 0.0
    raw = 0.0
    for other in existing:
        if other.vector is None:
            continue
        score = cosine(new.vector, other.vector)
        if score > raw:
            raw = score
        if score >= threshold and score > best_score:
            best_id, best_score = other.id, score
    return best_id, raw, "vector"


def find_duplicate(
    new: Card, existing: list[Card], *, topic_threshold: float, full_threshold: float
) -> tuple[int | None, float, str]:
    """找出讲同一件事的**最早**那张卡。

    两条信号必须**同时**满足：
      - 主题重叠系数 ≥ topic_threshold
      - 全文 Jaccard  ≥ full_threshold

    **为什么是「与」而不是「或」**（2026-09-15 全量 pilot 后改，证据见 08 §17-D31）：
    「或」把两条信号各自的缺陷并了起来，全量 300 对判重里混进大量误判 -

    | 单独用 | 缺陷 | 实例 |
    |---|---|---|
    | 只用 `topic` | 短主题指纹被**通用后缀**灌满 | "MATLAB Agentic Toolkit 安装与配置" vs "ClaudeCode 安装与配置" 拿到 **0.800**，却是两件事 |
    | 只用 `full` | Jaccard 中位数只有 **0.067**，0.10 那道线基本是噪声 | "bat文件编码与换行问题" vs "Qwen-Vision MCP 乱码修复" = 0.100 |

    改成「与」之后，人工标注的 4 个误判**全部排除**、4 个真重复**全部保留**，
    判重从 300 对降到 40 对（08 §17 的表）。

    取最早的而不是最像的：链式指向会退化成 A→B→C，排水时还得追；
    全部指向同一个"源头"才能直接按簇看。

    返回 (card_id 或 None, **原始最高分**, 哪条信号原始分最高)。

    分数**始终返回原始最高值**（哪怕远低于阈值、哪怕最终没判重）—— 调阈值靠的是
    这个分布，只在超过阈值时才给分数的话就永远看不到"差一点"的那批，等于没测（踩过一次）。
    """
    new_topic, new_full = new.topic_fp, new.full_fp
    if not new_topic and not new_full:
        return None, 0.0, ""

    best_id, best_score = None, 0.0
    raw_score, raw_signal = 0.0, ""
    for other in existing:
        topic_score = overlap(new_topic, other.topic_fp)
        full_score = jaccard(new_full, other.full_fp)
        # raw 分与判定无关，永远记最高的那条 —— 日志里的分布全靠它
        if topic_score > raw_score:
            raw_score, raw_signal = topic_score, "topic"
        if full_score > raw_score:
            raw_score, raw_signal = full_score, "full"
        # 两道闸门都得过
        if topic_score < topic_threshold or full_score < full_threshold:
            continue
        combined = max(topic_score, full_score)
        if combined > best_score:
            best_id, best_score = other.id, combined
    return best_id, raw_score, raw_signal


def equivalent_content(left: Card, right: Card) -> bool:
    # 不折叠大小写、标点或内部空白，避免改变路径、数值和命令的含义。
    markers = ("<已抹去>", "<手机号>", "<密钥>", "<邮箱>")
    if any(
        marker in text
        for marker in markers
        for text in (left.topic, left.summary, right.topic, right.summary)
    ):
        return False
    return (
        bool(left.topic.strip())
        and bool(left.summary.strip())
        and left.topic.strip() == right.topic.strip()
        and left.summary.strip() == right.summary.strip()
    )


def find_duplicate_by(
    method: str,
    new: Card,
    existing: list[Card],
    *,
    vector_threshold: float = 0.68,
    topic_threshold: float = 0.30,
    full_threshold: float = 0.10,
) -> tuple[int | None, float, str]:
    """自动指向仅接受非空主题和摘要逐字相同（忽略首尾空白）。

    向量或 ngram 仅提供原始相似度诊断，不再授权自动标重复。
    完全等价时取最小 id，不依赖向量是否可用。
    """
    if method == "vector" and new.vector is not None:
        _, score, signal = find_duplicate_vector(new, existing, threshold=vector_threshold)
    else:
        _, score, signal = find_duplicate(
            new, existing, topic_threshold=topic_threshold, full_threshold=full_threshold
        )
        if method == "vector":
            signal = "ngram(fallback)"
    matches = [other.id for other in existing if equivalent_content(new, other)]
    return min(matches) if matches else None, score, signal
