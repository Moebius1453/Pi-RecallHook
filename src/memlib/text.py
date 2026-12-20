"""归一化与 n-gram。索引侧和查询侧必须共用这里，否则触发词永远对不上。"""

import re
import unicodedata

_WS = re.compile(r"\s+")
MIN_KEYWORD_LEN = 2

# 分词：CJK 段整体取出，其余按 [a-z0-9] 连续段取词（下划线/连字符天然成了分隔符，
# 于是 astrbot_plugin_qzone 会切成三个词，而不是一坨）。
_TOKEN = re.compile(r"[㐀-䶿一-鿿豈-﫿]+|[a-z0-9]+")


def normalize(text: str) -> str:
    """NFKC（全角→半角）→ 小写 → 空白折叠。"""
    text = unicodedata.normalize("NFKC", text or "")
    return _WS.sub(" ", text).strip().lower()


def normalize_keyword(keyword: str) -> str:
    return normalize(keyword)


def keyword_reject_reason(keyword: str) -> str | None:
    """返回 None 表示可用，否则返回拒绝原因。"""
    kw = normalize_keyword(keyword)
    if len(kw) < MIN_KEYWORD_LEN:
        return "单字触发词误命中严重，最少 2 字（见 03-classification-draft.md：白/黑 禁用）"
    if not kw:
        return "空触发词"
    return None


def ngrams(text: str, n: int = 3, limit: int = 0) -> list[str]:
    """中文段切字符 n-gram，**拉丁/数字段保留整词**。去重且保持出现顺序。

    不能对整串无差别切字符 n-gram —— 实测（08 §14-D22）：查询 `ok` 会命中
    description 里的 `cookie`（它切成 co/oo/ok/ki/ie），于是 `ok` 这种填充词
    会召回课表插件。拉丁字母碎片在英文文本里遍地都是，跟 TF-IDF 的坑一
    （08 §5-D9）是同一个病根 —— 当时只修了 TF-IDF，漏了这里。

    代价（明确接受）：`timeta` 这类拉丁前缀不再能模糊命中 `timetable`。
    精度优先 —— 中文才是这份语料的检索主力。
    """
    seen: dict[str, None] = {}
    for token in _TOKEN.findall(normalize(text)):
        if token[0].isascii() or len(token) < n:
            pieces = [token]
        else:
            pieces = [token[i : i + n] for i in range(len(token) - n + 1)]
        for piece in pieces:
            seen.setdefault(piece, None)
            if limit and len(seen) >= limit:
                return list(seen)
    return list(seen)


def fts_query(grams: list[str]) -> str:
    """把 n-gram 拼成 FTS5 的 OR 查询串，转义双引号。"""
    return " OR ".join('"' + g.replace('"', '""') + '"' for g in grams if g)
