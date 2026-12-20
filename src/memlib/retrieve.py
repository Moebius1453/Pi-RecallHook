"""检索策略注册表（I4）。只产 Candidate，不负责渲染 —— 渲染是 render.py 的事。

融合用 RRF（Reciprocal Rank Fusion），不用分数加权：
    score(d) = Σ_s  w_s / (k + rank_s(d) + 1)
理由见 08-interface-plan.md §5-D12 —— 触发词分数恒为 1.0、向量是 0.3–0.7 的余弦，
两者量纲不可比，任何线性加权都是硬凑；RRF 只看排名，天然免疫这个问题。
"""

import sqlite3
from dataclasses import dataclass, field, replace

from . import store, tfidf
from . import vector as vec
from .text import fts_query, ngrams, normalize


@dataclass(frozen=True)
class Candidate:
    file_id: int
    path: str
    name: str
    description: str
    tier: str
    score: float
    source: str  # 命中它的最高优先策略
    keyword: str = ""  # source == 'trigger' 时命中的词
    # 触发词的**查询侧具体度**（08 §28），0.3~1.0。只有 source=='trigger' 时有意义。
    # 默认 1.0 = "没有证据说它泛化" —— 判不出来就不罚，保持原行为。
    specificity: float = 1.0
    # **每一路的原始分**（08 §33 的副产物）：`{"vector": 0.61, "ngram": 0.33, ...}`。
    # RRF 融合后 `score` 只剩排名信息，而调权重/阈值要看的是"这个文件在向量路上
    # 到底多像" —— 那个数只在这里。由 rrf_fuse 填充，`memctl query` 会显示。
    routes: dict = field(default_factory=dict)


@dataclass
class Result:
    query: str
    path_used: str  # 实际参与融合的策略，如 "trigger+vector"
    candidates: list[Candidate]
    skipped: list[str]  # 被跳过的策略及原因，给 stderr 用
    # file_id -> {策略名: 名次}。**H3 的证据来源**（08 §10.2）：
    # 只记最终 source 的话，就没法判断 1.0/0.8/0.6 该不该调、
    # 某次召回到底是哪一路救回来的。
    route_ranks: dict[int, dict[str, int]] = field(default_factory=dict)
    # 单靠触发词命中时，具体度要到多少才给 high（meta `trigger_specific_floor`）。
    specific_floor: float = 0.6

    @property
    def empty(self) -> bool:
        return not self.candidates

    def confidence(self) -> str:
        """这次检索的证据强度：`high` / `medium` / `low` / `none`。

        **判据只用已经算出来的东西**（`route_ranks` / `source`），不额外查库 ——
        hook 每轮都要跑，加一次 IO 就是加在用户每一条输入上。

        | 档 | 判据 | 为什么 |
        |---|---|---|
        | `high` | 顶层候选有 **≥2 路命中** | 多路一致，互相印证 |
        | `high` | 顶层是 **trigger 命中且词够具体** | 触发词过了质量闸，且查询侧也对得上 |
        | `medium` | 只有 **vector / tfidf** | 语义像，但不保证是同一件事 |
        | `medium` | 只有 trigger，但**命中的是泛化词** | 08 §28：`解析` 一个词就能注入课表插件 |
        | `low` | 只有 **ngram** | 2-gram 重合，最容易被通用词骗 |

        用户 2026-09-16 的担心是这件事的动机：**错的注入比不注入糟糕得多**。
        实测当时 87% 的发言都会注入，其中 37% 证据薄弱 —— 这个分档就是给限频用的。

        泛化词那一档是同日追加的（08 §28）。改之前"trigger 命中 = high"一律成立，
        而 high 的注入间隔是 `inject_gap_high_min`（实测配的 1 分钟）—— 等于
        **一个泛化词就能每分钟往上下文里塞一条指针**。这不是理论风险：
        "铁堡号NBT解析"和"WSL网络限速"都被别人的触发词抢过。
        """
        if not self.candidates:
            return "none"
        top = self.candidates[0]
        if len(self.route_ranks.get(top.file_id, {})) >= 2:
            return "high"
        if top.source == "trigger":
            return "high" if top.specificity >= self.specific_floor else "medium"
        if top.source in ("vector", "tfidf"):
            return "medium"
        return "low"

    def ranks_of(self, file_id: int) -> str:
        """序列化成 injection_log.route_ranks 存的那串 JSON。"""
        import json

        return json.dumps(
            self.route_ranks.get(file_id, {}),
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )


class SkipStrategy(Exception):
    """策略依赖缺失，跳过这一阶段而不是报错（04 §8）。"""


def _candidate(
    item: dict, score: float, source: str, keyword: str = "", specificity: float = 1.0
) -> Candidate:
    return Candidate(
        file_id=int(item["id"]),
        path=item["path"],
        name=item["name"],
        description=item["description"] or "",
        tier=item["tier"],
        score=score,
        source=source,
        keyword=keyword,
        specificity=specificity,
    )


def trigger_specificity(utterances, cohesion, context: dict) -> float:
    """把一个触发词的"查询侧具体度"折算成 0.3~1.0 的分数（08 §28）。

    数据来自 `src\\trigger_cohesion.py`：`utterances` = 命中它的真实用户发言条数，
    `cohesion` = 那些发言的平均两两余弦。判据是**相对 baseline**，不是绝对值 ——
    这份语料的发言本来就都挺像（baseline 实测 0.4824），绝对阈值没法跨语料搬运。

    两处刻意的保守：
      - **向 baseline 收缩**（伪计数）。`定位` 只命中 3 条发言、凝聚度 0.721，
        看着很"具体"，其实只是样本太少+碰巧同话题。收缩后它掉到 0.572。
      - **判不出来就不罚**。没有 cohesion（命中发言 < 2 条）时返回 1.0，
        即保持改造前的行为 —— 评估不了的词不该因为"没数据"而被降权。

    分不干净是已知的：`eda` 是合法具体词，收缩后 +0.06，刚够到 floor。
    所以这个分数**只用来排序和降档，不用来删词**。
    """
    try:
        count = int(utterances) if utterances is not None else 0
    except (TypeError, ValueError):
        return 1.0
    if count < 2 or cohesion is None:
        return 1.0

    baseline = float(context.get("trigger_cohesion_baseline", 0.0))
    pseudo = float(context.get("trigger_cohesion_pseudocount", 5.0))
    delta_scale = float(context.get("trigger_specific_delta", 0.15))
    if delta_scale <= 0:
        return 1.0

    shrunk = (count * float(cohesion) + pseudo * baseline) / (count + pseudo)
    delta = shrunk - baseline
    return max(0.3, min(1.0, 0.3 + 0.7 * (delta / delta_scale)))


# ---------- 策略：每个返回按相关性降序的列表 ----------


def strategy_trigger(connection: sqlite3.Connection, query: str, context: dict) -> list[Candidate]:
    """子串精确命中。分数是**查询侧具体度**，真正的名次由 RRF 给。

    以前一律给 1.0，名次交给 `store.search_triggers` 的 `ORDER BY f.tier, f.path`
    —— 也就是字母序。于是"铁堡号战列舰NBT解析"被撞 `解析` 的课表插件抢走，
    因为 `astrbot-` 排在 `minecraft-` 前面。现在按具体度排，具体词先出。
    """
    rows = store.search_triggers(connection, query)
    candidates = []
    for item in rows:
        score = trigger_specificity(item.get("utterances"), item.get("cohesion"), context)
        candidates.append(_candidate(item, score, "trigger", item.get("keyword", ""), score))
    candidates.sort(key=lambda c: (-c.specificity, c.tier, c.path))
    return candidates


def strategy_ngram(connection: sqlite3.Connection, query: str, context: dict) -> list[Candidate]:
    """2-gram 重叠，精度优先。见 08 §5-D4。

    **至少要有 `ngram_min_shared`（默认 2）个共享 gram 才算数**（08 §37）。
    原来只看比例，于是**2 个字的查询必然退化成 0/1 二分**：query 只有一个 gram，
    撞上就是 1.0 满分。实测 2026-09-17：用户输入「好的」命中了 `arch-niri-setup`，
    因为那份笔记的描述里有「含已配**好的** config.kdl 片段」——
    撞的是"已配好的"中间那两个字。这不是"有点像"，是**纯粹的巧合**。

    加绝对下限之后，短查询不再能靠一个字面巧合拿满分。
    """
    size = int(context.get("ngram_n", 2))
    query_grams = set(ngrams(query, n=size))
    if not query_grams:
        return []
    threshold = float(context.get("ngram_threshold", 0.5))
    min_shared = int(context.get("ngram_min_shared", 2))
    found = []
    for item in store.retrievable_docs(connection):
        text = f"{item['name']} {item['description'] or ''}"
        shared = query_grams & set(ngrams(text, n=size))
        if len(shared) < min_shared:
            continue
        score = len(shared) / len(query_grams)
        if score >= threshold:
            found.append(_candidate(item, score, "ngram"))
    found.sort(key=lambda item: (-item.score, item.path))
    return found


def strategy_fts(connection: sqlite3.Connection, query: str, context: dict) -> list[Candidate]:
    """trigram FTS。默认不在顺序里（中文易失配，见 08 §5-D4），可配置启用。"""
    grams = ngrams(query, n=context.get("fts_gram", 3), limit=context.get("fts_max_grams", 40))
    if not grams:
        return []
    rows = store.search_fts(connection, fts_query(grams), limit=context.get("fts_limit", 20))
    return [_candidate(item, score, "fts") for item, score in rows]


def strategy_vector(connection: sqlite3.Connection, query: str, context: dict) -> list[Candidate]:
    embedder = context.get("embedder")
    if embedder is None or not embedder.available:
        raise SkipStrategy("向量不可用")
    rows = store.vector_rows(connection)
    if not rows:
        return []
    matrix = vec.stack([blob for _, blob in rows], embedder.dim)
    query_vector = embedder.embed([query])[0]
    threshold = float(context.get("vector_threshold", 0.50))
    found = []
    for index, score in vec.cosine_topk(query_vector, matrix, context.get("vector_topk", 10)):
        if score < threshold:
            continue
        found.append(_candidate(rows[index][0], score, "vector"))
    return found


def strategy_tfidf(connection: sqlite3.Connection, query: str, context: dict) -> list[Candidate]:
    """TF-IDF 兜底（tfidf.py）。**仅在稠密向量不可用时顶替它**，不与之并列 ——
    两者找的是同一种信号，并列会让 RRF 重复计权。切换在 build_context 里做。

    阈值刻意偏高（0.09）：TF-IDF 在这份语料上**信号与噪声会重叠**
    （实测目标分最低 0.000、噪声最高 0.066），只能做精度优先的兜底 ——
    字面强命中才出手，同义改写交给稠密向量。见 08 §5-D9。
    """
    stored_dim = store.get_meta(connection, "tfidf_dim")
    if stored_dim and int(stored_dim) != tfidf.DIM:
        raise SkipStrategy(
            f"TF-IDF 索引维度不符（库 {stored_dim} / 代码 {tfidf.DIM}），跑 index_docs.py 重建"
        )
    idf = tfidf.unpack_idf(store.get_meta(connection, "tfidf_idf"))
    rows = store.tfidf_rows(connection)
    if not rows:
        return []
    query_vector = vec.pack(tfidf.encode(query, idf))
    matrix = vec.stack([blob for _, blob in rows], tfidf.DIM)
    threshold = float(context.get("tfidf_threshold", 0.09))
    found = []
    for index, score in vec.cosine_topk(
        vec.unpack(query_vector, tfidf.DIM), matrix, context.get("vector_topk", 10)
    ):
        if score < threshold:
            continue
        found.append(_candidate(rows[index][0], score, "tfidf"))
    return found


STRATEGIES = {
    "trigger": strategy_trigger,
    "ngram": strategy_ngram,
    "fts": strategy_fts,
    "vector": strategy_vector,
    "tfidf": strategy_tfidf,
}


# ---------- RRF 融合 ----------


def rrf_fuse(
    lists: dict[str, list[Candidate]], k: int, weights: dict[str, float]
) -> tuple[list[Candidate], dict[int, dict[str, int]]]:
    """按加权 RRF 融合多路排名。返回 (融合结果, file_id → {策略: 名次})。

    权重不是拍脑袋：实测触发词精度远高于向量（见 08 §5-D13），所以
    w_trigger > w_vector。取 w_vector = 0.6 时，向量单独命中的最高分
    0.6/(k+1) 也低于触发词第 6 名的 1.0/(k+6)，即**纯向量命中永远压不过
    任何一条触发词命中** —— 保住"关键词优先"的精度，同时让向量能参与排序。
    """
    scores: dict[int, float] = {}
    origin: dict[int, Candidate] = {}
    ranks: dict[int, dict[str, int]] = {}
    # 每路在这个文件上的**原始分**（不是 RRF 分）。RRF 只看名次，名次丢掉了
    # "这个文件在向量路上到底多像" —— 那个数调权重/阈值时要看（同 route_ranks 的理由）。
    raw: dict[int, dict[str, float]] = {}
    for name, items in lists.items():
        weight = float(weights.get(name, 1.0))
        seen: set[int] = set()
        for candidate in items:
            key = candidate.file_id
            if key in seen:
                continue
            rank = len(seen)
            seen.add(key)
            scores[key] = scores.get(key, 0.0) + weight / (k + rank + 1)
            ranks.setdefault(key, {})[name] = rank
            raw.setdefault(key, {})[name] = float(candidate.score)
            # 列表按优先级顺序传入，先到的即最高优先策略
            origin.setdefault(key, candidate)

    fused = [
        replace(origin[key], score=score, routes=raw.get(key, {})) for key, score in scores.items()
    ]
    # 确定性排序：tier → RRF 分数 → 路径。绝不依赖 set 迭代顺序。
    fused.sort(key=lambda item: (store.TIER_RANK.get(item.tier, 9), -item.score, item.path))
    return fused, ranks


def retrieve(
    connection: sqlite3.Connection,
    query: str,
    *,
    order: list[str] | None = None,
    context: dict | None = None,
    limit: int = 0,
) -> Result:
    context = dict(context or {})
    order = order or context.get("order") or ["trigger", "ngram", "vector"]
    normalized = normalize(query)
    weights = context.get("weights") or {}
    skipped: list[str] = []
    lists: dict[str, list[Candidate]] = {}

    for name in order:
        strategy = STRATEGIES.get(name)
        if strategy is None:
            skipped.append(f"{name}：未注册的策略")
            continue
        try:
            found = strategy(connection, normalized, context)
        except SkipStrategy as reason:
            skipped.append(f"{name}：{reason}")
            continue
        if found:
            lists[name] = found

    if not lists:
        return Result(query=query, path_used="none", candidates=[], skipped=skipped)

    fused, ranks = rrf_fuse(lists, int(context.get("rrf_k", 60)), weights)
    if limit:
        fused = fused[:limit]
    return Result(
        query=query,
        path_used="+".join(lists),
        candidates=fused,
        skipped=skipped,
        route_ranks=ranks,
        specific_floor=float(context.get("trigger_specific_floor", 0.6)),
    )


def build_context(config: dict, connection: sqlite3.Connection, embedder=None) -> dict:
    """把 config 的检索参数 + DB meta 的阈值合成策略上下文。"""
    retrieval = config.get("retrieval", {})
    order = list(retrieval.get("order", ["trigger", "ngram", "vector"]))
    # 稠密向量不可用 → 用 TF-IDF 顶替它的位置，而不是让向量通路整条消失。
    # 这是"顶替"不是"并列"：两者找同一种信号，并列会让 RRF 重复计权。
    if embedder is None or not getattr(embedder, "available", False):
        if retrieval.get("tfidf_fallback", True):
            order = ["tfidf" if name == "vector" else name for name in order]

    context = {
        "order": order,
        "rrf_k": int(retrieval.get("rrf_k", 60)),
        "tfidf_threshold": float(retrieval.get("tfidf_threshold", 0.08)),
        "ngram_n": int(retrieval.get("ngram_n", 2)),
        "ngram_threshold": float(retrieval.get("ngram_threshold", 0.5)),
        "fts_gram": int(retrieval.get("fts_gram", 3)),
        "fts_max_grams": int(retrieval.get("fts_max_grams", 40)),
        "fts_limit": int(retrieval.get("fts_limit", 20)),
        "vector_topk": int(retrieval.get("vector_topk", 10)),
        "vector_threshold": float(
            store.get_meta(connection, "vector_threshold")
            or retrieval.get("vector_threshold", 0.50)
        ),
        "weights": {
            "trigger": float(retrieval.get("weight_trigger", 1.0)),
            "ngram": float(retrieval.get("weight_ngram", 0.8)),
            "vector": float(retrieval.get("weight_vector", 0.6)),
            "tfidf": float(retrieval.get("weight_vector", 0.6)),
        },
        "injection_max_lines": int(store.get_meta(connection, "injection_max_lines", "5")),
        # 触发词具体度（08 §28）。baseline 由 trigger_cohesion.py 实测写入；
        # 其余三个是判据参数，改它们不用改代码。
        "trigger_cohesion_baseline": float(
            store.get_meta(connection, "trigger_cohesion_baseline", "0.0") or 0.0
        ),
        "trigger_cohesion_pseudocount": float(
            store.get_meta(connection, "trigger_cohesion_pseudocount", "5") or 5
        ),
        "trigger_specific_delta": float(
            store.get_meta(connection, "trigger_specific_delta", "0.15") or 0.15
        ),
        "trigger_specific_floor": float(
            store.get_meta(connection, "trigger_specific_floor", "0.6") or 0.6
        ),
    }
    if embedder is not None:
        context["embedder"] = embedder
    return context
