"""用本地 Qwen 生成触发词候选，再用确定性闸门筛掉垃圾。

分工（用户目标：让大模型不必做太简单的工作）：
    Qwen   —— 只做它擅长的：读懂（可能是英文的）摘要，想出用户会怎么用中文说
    闸门   —— 只做规则能判的：长度、撞车、包含关系。不花任何模型

实测依据见 08-interface-plan.md §5-D9 / §5-D10。
"""

import argparse
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from memlib import cohesion, db, llm, store
from memlib.text import normalize

# 放哪个文件都行的词，不该当触发词（03 草表里"白/黑"踩过的坑）
STOPWORDS = {
    "项目",
    "配置",
    "工具",
    "文档",
    "记录",
    "内容",
    "系统",
    "问题",
    "东西",
    "相关",
    "记忆",
    "文件",
    "设置",
    "使用",
    "方法",
    "信息",
    "部分",
    "工作",
    "事情",
    "情况",
    "功能",
    "代码",
    "数据",
    "结果",
    "计划",
    "想法",
    "经验",
    "笔记",
    "学习",
    # **动作类泛化词**（2026-09-16 补，08 §28）。上面那一批全是名词，而实测闯祸的
    # `解析` `确认` `修正` 全是动词 —— 模型从摘要里抠动词，整类穿闸。
    # 伤害不是理论：`解析` 是 astrbot-timetable-plugin 的触发词，
    # 于是"铁堡号战列舰NBT**解析**"被它抢走；`修正` 把"论文格式核查与**修正**"
    # 指到了 preserve-refuted-conclusions。
    #
    # **已废弃（2026-09-16 夜，同日被 §32 解决）**：
    #   "这一条治不了根：模型会再生新的泛化词。真正的判据是查询侧的……这里只是把
    #    已知的重灾区先堵上。"
    # 现在 `gate()` 里接了 `memlib.cohesion.UtteranceIndex` —— 就是那个查询侧判据，
    # 生成侧和检索侧共用一把尺子。这份名单因此退回成**快路径**：明显没救的词
    # 不必再走一遍 1469 条发言的统计。留着它，但不再是主力。
    "解析",
    "确认",
    "修正",
    "修改",
    "评估",
    "分析",
    "检查",
    "核对",
    "排查",
    "定位",
    "整理",
    "汇总",
    "更新",
    "升级",
    "迁移",
    "处理",
    "解决",
    "验证",
    "测试",
    "对比",
    "总结",
    "说明",
    "介绍",
    "讨论",
    "实现",
    "支持",
    "影响",
    "导致",
    "出现",
    "发现",
    "完成",
    "开始",
    "结束",
    "继续",
    "需要",
    "要求",
    "建议",
    "选择",
    "决定",
    "状态",
    "方案",
    "方式",
    "过程",
    "步骤",
    "阶段",
    "范围",
    "目标",
    "任务",
    "结构",
    "环境",
    "网络",
    "显示",
    "输入",
    "输出",
    "列表",
    "位置",
    "时间",
    "数量",
    # 英文散文用词：模型常从摘要里抠出这些（"full 档" → full），用户不会当检索词打
    "full",
    "test",
    "main",
    "new",
    "old",
    "file",
    "files",
    "doc",
    "docs",
    "note",
    "list",
    "item",
    "part",
    "first",
    "next",
    "data",
    "info",
    "type",
    "name",
    "size",
    "high",
    "low",
    "more",
    "less",
    "when",
    "what",
    "this",
    "that",
    "with",
    "from",
    "over",
    "and",
    "the",
    "for",
    "can",
    "use",
    "all",
    "any",
    "get",
    "set",
    "run",
    "log",
    "logs",
    "text",
    "time",
    "date",
    "path",
    "user",
    "step",
    "mode",
}
MAX_FANOUT = 3  # 一个词最多允许命中几个文件的正文
MIN_LEN, MAX_LEN = 2, 6
MAX_ASCII_LEN = 24  # 英文单词按"一个词"算，不能拿汉字字数卡它（logisim 就被卡掉过）
MIN_ASCII_LEN = 3  # 挡掉 "in"/"de" 这种碎片
MAX_PER_FILE = 5  # 每个文件最多收录几个

# 模型爱给"纳新ppt""cpu学习"这种带通用后缀的复合词。它们匹配面窄得多
# （"服务器纳新的 PPT" 匹配不上 "纳新ppt"，但能匹配 "纳新"），
# 所以额外派生出短形式，交给包含关系闸门去择优。
GENERIC_TAILS = (
    "学习",
    "编辑",
    "修改",
    "步骤",
    "脚本",
    "记录",
    "笔记",
    "配置",
    "设置",
    "流程",
    "成本",
    "陷阱",
    "问题",
    "方法",
    "工具",
    "教程",
    "清单",
    "模板",
    "方案",
    "调研",
    "实现",
    "实践",
    "体系",
    "架构",
    "复盘",
    "总结",
    "分析",
)
GENERIC_HEADS = ("关于", "我的", "这个", "那个")

PROMPT = """你在给一个外挂记忆系统生成"检索触发词"。

用户会在对话里打这些词，系统用**精确子串匹配**决定把哪个记忆文件推给他。
词越短越容易命中。

文件：{stem}
摘要：{description}

要求：
- 给 3-5 个词
- 中文词 2-4 个字
- 英文用**完整的单词或缩写**（WSL / Docker / logisim）。
  绝对不要把英文单词拆成片段：「astrbot」不能拆成「astr」「bot」，「dafeiyu」不能拆成「dafei」
- 必须是用户会打出来的**最短名词形式**，不要动词短语、不要描述句
- 不要加"学习/编辑/修改/步骤/清单"这类后缀，也不要把两个词拼起来
- 反例：「清除水印」太长，应该是「水印」；「纳新ppt」应该是「纳新」
- 每个词要对应**不同的说法入口**（口语词 / 简称 / 英文名），
  **不要给只是词序不同的排列组合**
- 不要"项目""配置""工具"这种放哪个文件都行的词
- 只输出 JSON：{{"triggers": ["...", "..."]}}"""


def build_prompt(stem: str, description: str) -> str:
    return PROMPT.format(stem=stem, description=description or "（无摘要）")


def _is_cjk(char: str) -> bool:
    return "一" <= char <= "鿿"


def derive_short_forms(word: str) -> list[str]:
    """派生短形式。模型偏爱给复合词（「会话失控」「纳新ppt」），
    而用户打的是短词（「会话」「纳新」）。

    与其反复调 prompt（试过了：改成"2-3 字为主"就把英文单词拆碎了），
    不如机械派生 + 让闸门择优 —— 候选按长度升序过闸，短形式天然优先。
    """
    forms = [word]
    for tail in GENERIC_TAILS:
        if word.endswith(tail) and len(word) - len(tail) >= MIN_LEN:
            forms.append(word[: -len(tail)])
    for head in GENERIC_HEADS:
        if word.startswith(head) and len(word) - len(head) >= MIN_LEN:
            forms.append(word[len(head) :])

    head_cjk = ""
    for char in word:
        if not _is_cjk(char):
            break
        head_cjk += char
    tail_cjk = ""
    for char in reversed(word):
        if not _is_cjk(char):
            break
        tail_cjk = char + tail_cjk

    if head_cjk == word and len(word) >= 4:
        # 纯中文复合词：前 2 字和后 2 字往往就是用户实际会打的词
        forms.extend([word[:MIN_LEN], word[-MIN_LEN:]])
    else:
        # 中英混合：「纳新ppt」→「纳新」，「ck3编辑」→「ck3」/「编辑」
        if MIN_LEN <= len(head_cjk) < len(word):
            forms.append(head_cjk)
        if MIN_LEN <= len(tail_cjk) < len(word):
            forms.append(tail_cjk)
        prefix = word[: len(word) - len(tail_cjk)] if tail_cjk else ""
        if len(prefix) >= MIN_ASCII_LEN and prefix != word:
            forms.append(prefix)
    return forms


def _squash(text: str) -> str:
    """去掉分隔符，只留字母数字与汉字。

    为的是让 `webui` 能对上正文里的 `web ui`、`webaccess` 对上 `web access` ——
    这两个都是**合法**触发词，一刀切按字面比对会误杀（实测过）。
    """
    return "".join(char for char in text.lower() if char.isalnum() or _is_cjk(char))


def _squash_in(word: str, text: str) -> bool:
    return _squash(word) in _squash(text)


def gate(
    word: str,
    own_text: str,
    corpus_text: dict[int, str],
    accepted: list[str],
    retired: set[str] | None = None,
    index=None,
    floor: float = 0.6,
) -> tuple[bool, str]:
    """返回 (是否通过, 原因)。原因在拒绝时写进 DB 供复查。

    `retired` 是**永久封禁名单**（`store.retired_keywords`，只含显式归档的）。
    它排在最前面：一个词一旦被归档，无论后面的规则怎么算都不再放行 ——
    这是"归档等同于删除"能成立的地方（08 §29）。

    `index` 是**查询侧具体度**（`memlib.cohesion.UtteranceIndex`，08 §32）。
    注册闸门原来只量"在 62 个语料文件里撞几个"（下面的 MAX_FANOUT），
    但危害发生在**无界的查询空间**里：`审查`/`关键`/`字段`/`仓库`/`日志`
    这些词在语料内撞车很少，却能命中大量互不相干的用户发言。
    现在用**和检索侧完全同一把尺子**在这里拦掉 —— 这是止住"打地鼠"的地方：
    不靠人工往 STOPWORDS 里加词，而是看它在真实发言上会不会乱炸。

    `index` 为 None（没有向量缓存且嵌入服务不可用）时**跳过这道检查**，
    不因为"量不了"就一律拒绝。
    """
    if not word:
        return False, "空词"
    if retired and word in retired:
        return False, "已归档（不再重新生成）"
    if any(char.isspace() for char in word):
        return False, "含空白"
    if len(word) < MIN_LEN:
        return False, f"太短（{len(word)} 字，最少 {MIN_LEN}）"
    limit = MAX_ASCII_LEN if word.isascii() else MAX_LEN
    if len(word) > limit:
        return False, f"太长（{len(word)}，上限 {limit}）"
    if word in STOPWORDS:
        return False, "无区分度的通用词"
    if index is not None:
        count, _ = index.stats(word)
        score = index.specificity(word)
        if count >= 2 and score < floor:
            return False, f"查询侧泛化（命中 {count} 条发言，具体度 {score:.2f}）"
    if len(accepted) >= MAX_PER_FILE:
        return False, f"名额已满（每个文件最多 {MAX_PER_FILE} 个）"
    if word.isascii() and len(word) < MIN_ASCII_LEN:
        return False, f"英文碎片（{len(word)} 字符，最少 {MIN_ASCII_LEN}）"

    hits = sum(1 for text in corpus_text.values() if word in text)
    if hits > MAX_FANOUT:
        return False, f"撞车：命中 {hits} 个文件（上限 {MAX_FANOUT}）"

    # 英文必须是完整单词："iver" 是从 iverilog 截出来的，会误匹配 driver / diver
    if word.isascii() and hits:
        pattern = re.compile(rf"(?<![a-z0-9]){re.escape(word)}(?![a-z0-9])")
        if not any(pattern.search(text) for text in corpus_text.values()):
            return False, "英文碎片（只是更长单词的一部分）"

    # 归属规则：一个词要么本来就属于这个文件（出现在它自己的 name/description 里），
    # 要么是个全局没人认领的新词（hits==0，"水印" 这类口语桥接就是靠它活）。
    # 不许去抢别的文件已有的词 —— 实测这是排序错乱的头号来源
    # （claude-code-plugins 抢到 docker/eda/wsl 就是这么来的）。
    if hits and word not in own_text:
        return False, f"不属于本文件（{hits} 个别的文件正文里有它）"

    # ASCII 词必须在**本文件**里找得到（允许分隔符差异："webui" 对 "web ui"）。
    #
    # 补的是这个洞（08 §22-D50）：上面两道检查都带 `if hits:` 条件，所以 hits==0 时
    # **双双跳过** —— 模型编的碎片能一路穿闸。实测 `wsld`
    # （从 `D:\ClaudecodeMem` 编出来的）就是这么混进 `claudecode-mem-project` 的。
    #
    # **位置在归属规则之后**：放前面会抢掉"撞车"/"不属于本文件"这些更有信息量的理由
    # （实测过，判定结果一样但日志变模糊）。
    #
    # **中文词不设这条**：`水印` 那种口语桥接词本来就不在正文里，
    # 全局无人认领的豁免是刻意留给它的。
    if word.isascii() and not _squash_in(word, own_text):
        return False, "英文词在本文件里找不到（不在正文里，多半是模型编的）"

    # 包含关系：既然匹配是子串，"水印" 能命中的场合 "清除水印" 未必能，
    # 所以短的那个严格更优，长的丢掉。候选按长度升序处理。
    subsumed = next((short for short in accepted if short in word), None)
    if subsumed:
        return False, f"被更短的「{subsumed}」覆盖（短词命中面更大）"

    # 纯词序排列：模型爱把同一个概念排成好几组占名额
    permuted = next((kept for kept in accepted if sorted(kept) == sorted(word)), None)
    if permuted:
        return False, f"与「{permuted}」只是词序不同"

    return True, ""


def corpus_texts(connection) -> dict[int, str]:
    texts = {}
    for row in store.list_files(connection):
        stem = Path(row["path"]).stem.replace("-", " ")
        texts[row["id"]] = normalize(f"{stem} {row['description'] or ''}")
    return texts


def run(
    connection,
    config: dict,
    client: llm.LlamaClient,
    *,
    limit: int = 0,
    force: bool = False,
    dry_run: bool = False,
    log,
) -> dict:
    rows = store.list_files(connection)
    texts = corpus_texts(connection)
    retired = store.retired_keywords(connection)
    # 查询侧具体度（08 §32）。建不出来（没有向量缓存 + 嵌入服务不可用）就跳过检查，
    # 不能因为量不了就把所有候选一律拒掉。
    index = cohesion.UtteranceIndex.load(connection, config, log)
    floor = float(store.get_meta(connection, "trigger_specific_floor", "0.6") or 0.6)
    if index is None:
        log("查询侧具体度：不可用，本轮的候选不做这道检查")
    stats = {
        "files": 0,
        "skipped": 0,
        "accepted": 0,
        "rejected": 0,
        "failed": 0,
        "failed_empty": 0,
        "failed_malformed": 0,
        "reject_reasons": Counter(),
    }

    for row in rows[:limit] if limit else rows:
        file_id = row["id"]
        existing = store.list_trigger_rows(connection, file_id)
        if any(source == "qwen" for _, source, _ in existing) and not force:
            stats["skipped"] += 1
            continue

        stats["files"] += 1
        stem = Path(row["path"]).stem
        reply = client.chat_json_reply(build_prompt(stem, row["description"] or ""), max_tokens=300)
        payload = reply.data
        if (
            not reply.ok
            or not isinstance(payload, dict)
            or not isinstance(payload.get("triggers"), list)
        ):
            # 分开记：empty 是"模型没说话"（重试/调预算），malformed 是"说了但不是 JSON"
            # （改 prompt）。合成一个 failed 就没法知道该动哪边（08 §10.2-H4）。
            stats["failed"] += 1
            stats["failed_empty" if reply.kind == "empty" else "failed_malformed"] += 1
            detail = "模型没说话（空回复）" if reply.kind == "empty" else "模型回的不是可用 JSON"
            diagnostic = llm.json_failure_reason(reply.raw)
            log(f"  [fail:{reply.kind}] {row['name']}: {detail}｜{diagnostic}")
            continue

        own_text = texts[file_id]
        accepted: list[str] = []
        decided: list[tuple[str, bool, str]] = []
        raw_candidates = {normalize(str(item)) for item in payload["triggers"] if str(item).strip()}
        expanded = {form for word in raw_candidates for form in derive_short_forms(word)}
        candidates = sorted((word for word in expanded if word), key=lambda word: (len(word), word))
        for word in candidates:
            if any(word == kept for kept, ok, _ in decided if ok):
                continue
            ok, reason = gate(word, own_text, texts, accepted, retired, index, floor)
            if ok:
                accepted.append(word)
            decided.append((word, ok, reason))

        log(f"  {row['name']}: 收 {accepted}｜拒 {[w for w, ok, _ in decided if not ok]}")

        if dry_run:
            stats["accepted"] += len(accepted)
            stats["rejected"] += sum(1 for _, ok, _ in decided if not ok)
            continue

        # 重新生成必须先把上一轮的 qwen 触发词作废，否则多次运行会层层叠加
        # （logisim-learning 就这样攒到 7 个，超过每文件上限 5）。
        store.retire_qwen_triggers(connection, file_id, "已被新一轮生成取代")
        for word, ok, reason in decided:
            store.upsert_trigger(
                connection, file_id, word, "qwen", "active" if ok else "rejected", reason
            )
            if ok:
                stats["accepted"] += 1
            else:
                stats["rejected"] += 1
                stats["reject_reasons"][reason.split("（")[0]] += 1
        connection.commit()

    return stats


def main() -> None:
    parser = argparse.ArgumentParser(description="用 Qwen 批量生成触发词候选。")
    parser.add_argument("--config", type=Path, default=db.DEFAULT_CONFIG_PATH)
    parser.add_argument("--db", type=Path, default=None)
    parser.add_argument("--limit", type=int, default=0, help="只处理前 N 个文件（试跑用）")
    parser.add_argument("--force", action="store_true", help="已有 qwen 触发词的文件也重做")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()

    def log(message: str) -> None:
        if not args.quiet:
            print(message, file=sys.stderr)

    try:
        config = db.load_config(args.config)
        db_path = args.db or db.resolve_path(config["db"]["path"])
        db.ensure_schema(db_path)
        connection = db.connect(db_path)
    except (OSError, db.SchemaError, KeyError) as error:
        parser.exit(1, f"gen_triggers 失败：{error}\n")

    client = llm.get_client(config)
    if not llm.is_up(client):
        connection.close()
        parser.exit(1, f"筛选模型不可达：{client.endpoint}\n先起 llama-server（见 docs/08 §10）\n")

    try:
        stats = run(
            connection,
            config,
            client,
            limit=args.limit,
            force=args.force,
            dry_run=args.dry_run,
            log=log,
        )
    finally:
        connection.close()

    import json

    result = dict(stats, reject_reasons=dict(stats["reject_reasons"]))
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(
            f"处理 {stats['files']} 个文件（跳过 {stats['skipped']}）｜"
            f"采纳 {stats['accepted']}｜拒绝 {stats['rejected']}｜失败 {stats['failed']}"
            f"（空回复 {stats['failed_empty']} / 畸形 {stats['failed_malformed']}）"
        )
        if stats["reject_reasons"]:
            print(
                "拒绝原因："
                + "｜".join(
                    f"{reason} {count}" for reason, count in stats["reject_reasons"].most_common()
                )
            )


if __name__ == "__main__":
    main()
