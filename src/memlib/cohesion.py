"""查询侧具体度的**共用**实现（08 §28、§32）。

两处用它，而且**必须用同一套**：

| 用在哪 | 干什么 |
|---|---|
| `src/trigger_cohesion.py` | 给**在用**的触发词算分，写进 `triggers.utterances/cohesion` |
| `src/gen_triggers.py` | 拿同一把尺子筛**候选**词，止住"打地鼠" |

生成侧和检索侧用两个口径的话，归档的理由和放行的理由会互相打架 ——
一个词可能因为检索侧的判据被归档，又因为生成侧的判据被重新放行。

## 判据

对每个词，拿 **1469 条真实用户发言**当查询样本，算
  - `utterances` —— 命中多少条（样本量）
  - `cohesion`   —— 那些发言之间的平均两两余弦（主题聚焦度）

然后**向 baseline 收缩**再比：`shrunk = (n*c + k*baseline) / (n + k)`。
收缩是必须的 —— `定位` 命中 3 条、凝聚度 0.721 看着很"具体"，
其实只是样本少加碰巧同话题，收缩后掉到 0.572。

返回 0.3~1.0 的分数：`0.3 + 0.7 * (delta / delta_scale)`，clamp 到 [0.3, 1.0]。

**判不出来就不罚**：命中发言 < 2 条时返回 1.0，即保持"没有证据说它泛化"。
评估不了的词不该因为"没数据"被降权。

## 向量从哪来

磁盘缓存 `data/utterance_vecs.npy`。没有缓存时 `load()` 会尝试现算；
嵌入服务也不可用就返回 `None` —— 调用方据此**跳过这道检查**，不要因此报错。
"""

import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from . import db, embed

CACHE_NAME = "utterance_vecs.npy"
# 送嵌入前截断。有个别发言极长（capture 的 max_text_chars=8000），
# 整批发过去会让 ONNX 服务 500。截断对"主题聚焦度"没影响。
UTTERANCE_CHARS = 400
BATCH = 16


@dataclass
class UtteranceIndex:
    texts: list[str]
    unit: np.ndarray  # 已归一化的发言向量
    baseline: float
    pseudocount: float = 5.0
    delta_scale: float = 0.15

    def stats(self, word: str) -> tuple[int, float | None]:
        """命中该词的发言条数，以及它们之间的平均两两余弦（<2 条时为 None）。"""
        if not word:
            return 0, None
        rows = [i for i, text in enumerate(self.texts) if word in text]
        if len(rows) < 2:
            return len(rows), None
        block = self.unit[rows]
        similarity = block @ block.T
        count = len(rows)
        return count, float((similarity.sum() - np.trace(similarity)) / (count * (count - 1)))

    def specificity(self, word: str) -> float:
        count, cohesion = self.stats(word)
        if cohesion is None:
            return 1.0
        shrunk = (count * cohesion + self.pseudocount * self.baseline) / (count + self.pseudocount)
        delta = shrunk - self.baseline
        return max(0.3, min(1.0, 0.3 + 0.7 * (delta / self.delta_scale)))

    @classmethod
    def from_texts(
        cls,
        texts: list[str],
        vectors: np.ndarray,
        pseudocount: float = 5.0,
        delta_scale: float = 0.15,
    ):
        valid = ~np.isnan(vectors).any(axis=1)
        clean = np.where(valid[:, None], vectors, 0.0).astype(np.float32)
        unit = clean / (np.linalg.norm(clean, axis=1, keepdims=True) + 1e-9)
        similarity = unit @ unit.T
        count = len(unit)
        baseline = float((similarity.sum() - np.trace(similarity)) / (count * (count - 1)))
        return cls(
            texts=texts,
            unit=unit,
            baseline=baseline,
            pseudocount=pseudocount,
            delta_scale=delta_scale,
        )

    @classmethod
    def load(cls, connection, config: dict, log=lambda _m: None, allow_embed: bool = True):
        """从 turns + 向量缓存建索引。建不出来返回 None（调用方跳过检查）。"""
        rows = connection.execute(
            "SELECT text FROM turns WHERE role='user' AND text IS NOT NULL"
        ).fetchall()
        texts = [row[0][:UTTERANCE_CHARS] for row in rows if row[0] and row[0].strip()]
        if not texts:
            log("turns 里没有用户发言 —— 跳过具体度检查")
            return None

        settings = config.get("retrieval", {})
        pseudocount = float(settings.get("cohesion_pseudocount", 5))
        delta_scale = float(settings.get("cohesion_delta_scale", 0.15))

        cache = db.resolve_path(Path("data") / CACHE_NAME)
        if cache.exists():
            cached = np.load(cache)
            if cached.shape[0] == len(texts):
                return cls.from_texts(texts, cached, pseudocount, delta_scale)
            log(f"向量缓存条数不符（{cached.shape[0]} != {len(texts)}）")

        if not allow_embed:
            log("没有可用的向量缓存 —— 跳过具体度检查")
            return None

        embedder = embed.get_embedder(config, bulk=True)
        if not getattr(embedder, "available", True):
            log("嵌入服务不可用且无缓存 —— 跳过具体度检查")
            return None

        log(f"现算 {len(texts)} 条发言的向量…")
        dim = int(config.get("embed", {}).get("dim", 0))
        out: list[np.ndarray] = []
        for start in range(0, len(texts), BATCH):
            chunk = texts[start : start + BATCH]
            try:
                out.append(np.asarray(embedder.embed(chunk), dtype=np.float32))
            except Exception:  # noqa: BLE001 —— 逐条降级，别让一条坏发言毁掉整轮
                for text in chunk:
                    try:
                        out.append(np.asarray(embedder.embed([text]), dtype=np.float32))
                    except Exception:  # noqa: BLE001
                        out.append(np.full((1, dim), np.nan, dtype=np.float32))
        vectors = np.vstack(out)
        cache.parent.mkdir(parents=True, exist_ok=True)
        np.save(cache, vectors)
        return cls.from_texts(texts, vectors, pseudocount, delta_scale)


def main() -> None:  # pragma: no cover —— 方便手工试探
    connection = db.connect(db.resolve_path(db.load_config()["db"]["path"]))
    index = UtteranceIndex.load(connection, db.load_config(), print)
    if index is None:
        sys.exit(1)
    for word in sys.argv[1:] or ["解析", "openbmc", "确认", "课表"]:
        count, cohesion = index.stats(word)
        print(
            f"  {word:<10} 发言 {count:>4}  具体度 {index.specificity(word):.2f}"
            + (f"  凝聚度 {cohesion:.3f}" if cohesion else "")
        )


if __name__ == "__main__":  # pragma: no cover
    main()
