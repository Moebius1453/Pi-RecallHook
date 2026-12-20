"""触发词质量闸的回归测试。

闸门是**检索主力通路的守门人**：它放进来一个垃圾词，那个文件就多一条误召回；
它误杀一个好词，那个文件的召回能力就少一分。所以每条规则都单独钉住。

**这里全是纯函数测试** —— `gate()` 不碰数据库、不调模型，喂假语料就能验。
"""

import pathlib
import sys

MAIN = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(MAIN / "src"))

import gen_triggers as gt

results = []


def check(name, condition, detail=""):
    results.append((name, bool(condition), detail))
    print(("PASS " if condition else "FAIL ") + name + (f"  {detail}" if detail else ""))


# 假语料：{file_id: normalize(stem + description)}
CORPUS = {
    1: "claudecode mem project 外挂记忆系统（claudecodemem）——代码在 d:\\claudecodemem\\main",
    2: "cloudcli web ui cloudcli（claudecodeui）网页版——启动方式与权限通道断裂根因",
    3: "web access usage 联网任务标准路径——web-access 插件替代 webfetch",
    4: "logisim learning 数电搭着学——异或门与半加器",
    5: "docker setup docker desktop 可用——hub 账号注册卡在代理",
}


def verdict(word, own_id, accepted=None):
    return gt.gate(word, CORPUS[own_id], CORPUS, accepted or [])


# ---- T1 基本规则 ----
check("T1a 空词被拒", verdict("", 1)[0] is False)
check("T1b 含空白被拒", verdict("课 表", 1)[0] is False)
check("T1c 太短被拒", verdict("a", 1)[0] is False)
# STOPWORDS 目前只有英文高频词（all/and/data/file…），没有中文表
check(
    "T1d 通用词被拒（STOPWORDS）",
    verdict("data", 1)[1] == "无区分度的通用词",
    verdict("data", 1)[1],
)
check("T1e 太长被拒", verdict("docker安装", 5)[1].startswith("太长"), verdict("docker安装", 5)[1])

# ---- T2 归属 ----
check(
    "T2a 属于别的文件的词被拒",
    verdict("docker", 1)[1].startswith("不属于本文件"),
    verdict("docker", 1)[1],
)
check(
    "T2b 同上（logisim 属于 logisim-learning）",
    verdict("logisim", 1)[1].startswith("不属于本文件"),
    verdict("logisim", 1)[1],
)
check("T2c 属于本文件的词通过", verdict("docker", 5)[0] is True, verdict("docker", 5))

# ---- T3 ⚠️ 补的那个洞：hits==0 的 ASCII 幻觉词 ----
# 实测来源（08 §22-D50）：模型从 `D:\ClaudecodeMem` 编出 `wsld`，
# 它在语料任何地方都不出现，hits==0 让下面两道检查双双跳过。
check(
    "T3a 编造的 ASCII 词被拒（**这条是补的洞**）",
    verdict("wsld", 1)[0] is False,
    verdict("wsld", 1),
)
check("T3b 拒绝原因说得清", "找不到" in verdict("wsld", 1)[1], verdict("wsld", 1)[1])

# ---- T4 但不能误杀合法的 ASCII 词（第一版修法就在这儿翻车）----
# `webui` 对正文里的 `web ui`、`webaccess` 对 `web access` —— 都是真会打的词。
check(
    "T4a 分隔符不同的合法词仍通过（webui ↔ web ui）",
    verdict("webui", 2)[0] is True,
    verdict("webui", 2),
)
check(
    "T4b webaccess ↔ web access 也通过", verdict("webaccess", 3)[0] is True, verdict("webaccess", 3)
)
check("T4c 正文里就有的 ASCII 词通过", verdict("cloudcli", 2)[0] is True)

# ---- T5 中文的"全局无人认领"豁免要保留 ----
# 「水印」这类口语桥接词本来就不在正文里，豁免是特意留给它的。
check("T5a 中文新词可以不在正文里（口语桥接）", verdict("水印", 1)[0] is True, verdict("水印", 1))

# ---- T6 英文整词 ----
check(
    "T6a 更长单词的碎片被拒（iver ← iverilog）",
    gt.gate("iver", "iverilog iverilog iverilog", {"x": "iverilog 安装"}, [])[1].startswith(
        "英文碎片"
    ),
)

# ---- T7 名额与包含关系 ----
check(
    "T7a 名额满了被拒",
    verdict("新词", 1, ["一", "二", "三", "四", "五"])[1].startswith("名额已满"),
    verdict("新词", 1, ["一", "二", "三", "四", "五"])[1],
)
check(
    "T7b 被更短的词覆盖时拒长的",
    verdict("安装包", 1, ["安装"])[1].startswith("被更短的"),
    verdict("安装包", 1, ["安装"])[1],
)
check(
    "T7c 词序不同被拒",
    verdict("表课", 1, ["课表"])[1].startswith("与「"),
    verdict("表课", 1, ["课表"])[1],
)

# ---- T8 _squash 本身 ----
check(
    "T8a _squash 只留字母数字与汉字",
    gt._squash("Web UI_2.0（网页）") == "webui20网页",
    gt._squash("Web UI_2.0（网页）"),
)
check("T8b _squash_in 分隔符无关", gt._squash_in("webui", "cloudcli web ui") is True)
check("T8c _squash_in 对编造词为假", gt._squash_in("wsld", CORPUS[1]) is False)

passed = sum(1 for _, ok, _ in results if ok)
print(f"\n{passed}/{len(results)} 通过")
sys.exit(0 if passed == len(results) else 1)
