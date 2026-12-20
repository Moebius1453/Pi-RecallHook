"""零依赖的 TF-IDF 兜底嵌入。embed-serve 挂掉时的向量通路。

为什么需要它：`NullEmbedder` 会让整条向量通路消失（只剩关键词），而向量唯一不可替代的
能力是**同义改写**（"水印" ↔ "清除水印"）。TF-IDF 做不到同义，但至少保住"字面词频"层面的
模糊召回，比整条路消失强。

实现要点：
- **特征哈希**而非显式词表：省掉词表存储和词表漂移问题。1024 维有哈希冲突，作为兜底可接受。
- **中文用字符 2/3-gram**：不引分词器（jieba 是依赖，且对短查询效果一般）。
- **必须用稳定哈希**：Python 内置 `hash()` 每进程随机种子不同，会让索引进程和 hook 进程
  算出不同的桶。这里用 `zlib.crc32`。
- TF 用 `1+log(count)`，IDF 用 `log((1+N)/(1+df))+1`，最后 L2 归一化，与稠密向量同口径。
"""

import base64
import math
import re
import zlib

from .text import normalize

DIM = 8192
NGRAM_SIZES = (2, 3)
_LATIN_RE = re.compile(r"[a-z0-9][a-z0-9_.\-]{1,}")
_CJK_RE = re.compile(r"[一-鿿]+")


def tokenize(text: str) -> list[str]:
    """中文用字符 n-gram，拉丁用**整词**。索引侧与查询侧共用。

    不要对整串文本无差别切 n-gram：`wsl迁移` 会切出 `ws`/`sl` 这种拉丁字母碎片，
    它们在英文文本里遍地都是，会把噪声底噪抬到跟真实命中同一量级
    （实测底噪 0.075 vs 真实长查询命中 0.091，几乎分不开）。
    """
    normalized = normalize(text)
    tokens: list[str] = []
    for word in _LATIN_RE.findall(normalized):
        tokens.append(word)
    for run in _CJK_RE.findall(normalized):
        for size in NGRAM_SIZES:
            for index in range(len(run) - size + 1):
                tokens.append(run[index : index + size])
    return tokens


def _bucket(token: str, dim: int) -> tuple[int, float]:
    """稳定哈希 → (桶号, 符号)。符号用来抵消哈希冲突造成的系统性偏差。"""
    value = zlib.crc32(token.encode("utf-8"))
    return value % dim, (1.0 if (value >> 20) & 1 else -1.0)


def _term_counts(tokens: list[str], dim: int) -> dict[int, float]:
    counts: dict[int, float] = {}
    for token in tokens:
        index, sign = _bucket(token, dim)
        counts[index] = counts.get(index, 0.0) + sign
    return counts


def _sublinear(value: float) -> float:
    magnitude = abs(value)
    if magnitude < 1.0:
        return 0.0
    return math.copysign(1.0 + math.log(magnitude), value)


def build_idf(documents: list[list[str]], dim: int = DIM) -> list[float]:
    """df 按桶统计。哈希冲突会把不同词混进同一桶 —— 兜底场景可接受。"""
    total = len(documents)
    if total == 0:
        return [1.0] * dim
    df = [0] * dim
    for tokens in documents:
        for index in {_bucket(token, dim)[0] for token in tokens}:
            df[index] += 1
    return [math.log((1.0 + total) / (1.0 + count)) + 1.0 for count in df]


def encode(text: str, idf: list[float], dim: int = DIM) -> list[float]:
    """返回 L2 归一化后的 TF-IDF 向量（纯 list，交给 vector.pack 打包）。"""
    counts = _term_counts(tokenize(text), dim)
    if not counts:
        return [0.0] * dim
    vector = [0.0] * dim
    for index, value in counts.items():
        weight = _sublinear(value)
        if weight:
            vector[index] = weight * idf[index]
    norm = math.sqrt(sum(value * value for value in vector))
    if norm == 0.0:
        return vector
    return [value / norm for value in vector]


def pack_idf(idf: list[float]) -> str:
    import array

    return base64.b64encode(array.array("f", idf).tobytes()).decode("ascii")


def unpack_idf(blob: str | None, dim: int = DIM) -> list[float]:
    import array

    if not blob:
        return [1.0] * dim
    raw = array.array("f")
    raw.frombytes(base64.b64decode(blob))
    values = list(raw)
    if len(values) != dim:
        return [1.0] * dim
    return values
