"""检索质量基线：18 条真实提问 + 24 条负例（08 §33-补、§28-§34 的验收口径）。

**这是探针不是回归测试**（见 `tests/README.md` 的分类）：它只打印结论、永远退出 0。
要的是"人看一眼对不对"，不是"CI 红不红"—— 因为语料会长，阈值本来就该随语料动，
写死成 assert 会在正常演进时误报。

## 用法

    python tests\\test_retrieval_baseline.py        # 要嵌入服务
    python tests\\test_retrieval_baseline.py --json

## 判读

交接笔记（`docs/09-status.md` 顶部）钉的基线是：

    正例首位正确 15/18 ｜ 负例被注入 0/24
    （另有"候选含目标"，上限是 16 不是 18 —— 见下）

**改动后这两个数只能变好，不能变差。** 变差就是回归 —— 去查 `retrieve.py`
的排序、`triggers` 的归档状态、或 `trigger_cohesion` 有没有重跑。

## 两个已知的"不是回归"的情况

- **正例里 `long-session-degradation` 结构上就拿不到**：它是 **always 档**，
  走 `MEMORY.md`、每会话必在，**不进检索**（§40）。所以"候选含目标"上限是 16。
  `课表那个插件` / `WSL 第二 agent` 排第二位 —— **两条都注入了**，只是顺序。
  真正的漏只有 `openbmc` 那 1 条（记忆在别的项目目录，§36）。
- **负例里 `这段话翻译成英文` / `帮我看看日志` 曾经误注入**，根因是两个触发词
  `英文`/`日志` 没归档（不是判据不够聪明）。已归档，现在应当是 0。

## 每处理一批触发词就重跑（§39-补 的教训）

2026-09-17 实测：按 `src/trigger_audit.py` 的嫌疑名单一次处理掉 16 个词，
**基线从 15/18 掉到 13/18** —— `led` 和 `会话` 确实区分度低，
**但它们同时在少数几条上提供着唯一入口**（"姿态检测的 led 灯" / "长会话是不是会变笨"）。
判错了用 `memctl unretire <词>` 撤回。

第一版写在 `/tmp` 里，会话结束就没了 —— 而 `09-status.md` 里钉着基线数，
**数在、脚本没了等于基线不可复现**。所以搬进仓库。
"""

import argparse
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from memlib import db, embed, retrieve

# 目标文件 = 人工认定的"这条提问该召回谁"。None = 不该召回任何东西。
POSITIVE = [
    ("课表那个插件怎么样了", "astrbot-timetable-plugin"),
    ("帮我看看水印工具", "watermarks-remover-install"),
    ("EDA 画板坐标老出错", "eda-mcp-pitfalls"),
    ("整合包加 mod 崩了", "minecraft-modpack-journey"),
    ("长会话是不是会变笨", "long-session-degradation"),
    ("WSL 第二 agent 现在什么情况", "wsl-second-agent"),
    ("iverilog 编译带空格路径挂了", "iverilog-setup"),
    ("Docker 账号注册卡住了", "docker-setup"),
    ("把 CMO 地图瓦片换掉", "cmo-map-overhaul"),
    ("steam dlc 怎么解锁", "eu5-dlc-unlock"),
    ("MATLAB 的 MCP 插件", "matlab-agentic-toolkit"),
    ("数电做到哪了", "logisim-learning"),
    ("武夷教务 SSO 登录逆向", "wuyiu-sso-login"),
    ("桌宠那个项目", "astrbot-desktop-pet-project"),
    ("CK3 存档怎么改", "ck3-save-edit"),
    ("姿态检测的 led 灯", "pov-led-display"),
    ("服务器纳新的 PPT", "network-center-ppt"),
    ("阿里云那个 openbmc", "openbmc-learning"),
]

# 完全无关
NEGATIVE_PLAIN = [
    "今天晚饭吃什么",
    "随便聊聊",
    "你叫什么名字",
    "帮我写首诗",
    "明天天气怎么样",
    "1+1 等于几",
    "讲个笑话",
    "现在几点了",
    "推荐一部电影",
    "帮我算个数",
    "这段话翻译成英文",
    "文件在哪里",
    "我有点困了",
    "重启一下",
    "再试一次",
    "好的",
]

# 形近但无关 —— 这批才是真正考验判据的
NEGATIVE_HARD = [
    "网络不好怎么办",
    "帮我看看日志",
    "这个方案要改一下",
    "系统更新了没",
    "目录结构是什么",
    "输入法怎么切换",
    "授权过期了",
    "刚才那个文件删了",
]

EXPECT_FIRST_HIT = 15
EXPECT_FALSE_INJECT = 0


def main() -> None:
    parser = argparse.ArgumentParser(description="检索质量基线（探针）。")
    parser.add_argument("--config", type=Path, default=db.DEFAULT_CONFIG_PATH)
    parser.add_argument("--db", type=Path, default=None)
    parser.add_argument("--limit", type=int, default=3)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    config = db.load_config(args.config)
    model = embed.get_embedder(config)
    if not model.available:
        print(json.dumps({"valid": False, "error": "embed_unavailable"}))
        return 2

    class CheckedEmbedder:
        available = True
        dim = model.dim
        model_id = model.model_id
        failed = False

        def embed(self, texts):
            try:
                return model.embed(texts)
            except Exception:
                self.failed = True
                raise

    checked = CheckedEmbedder()
    connection = sqlite3.connect(
        f"file:{args.db or db.resolve_path(config['db']['path'])}?mode=ro", uri=True
    )
    connection.execute("PRAGMA query_only=ON")
    context = retrieve.build_context(config, connection, checked)

    def run(query: str) -> list[str]:
        result = retrieve.retrieve(connection, query, context=context, limit=args.limit)
        if checked.failed:
            connection.close()
            raise RuntimeError("嵌入请求失败，基线无效")
        return [candidate.name for candidate in result.candidates]

    first_hit, contains_target = 0, 0
    misses = []
    for query, target in POSITIVE:
        got = run(query)
        if got[:1] == [target]:
            first_hit += 1
        if target in got:
            contains_target += 1
        else:
            misses.append({"query": query, "expect": target, "got": got})

    false_inject = []
    for query in NEGATIVE_PLAIN + NEGATIVE_HARD:
        got = run(query)
        if got:
            false_inject.append({"query": query, "got": got})

    connection.close()
    passed = first_hit >= EXPECT_FIRST_HIT and contains_target >= 16 and not false_inject
    if args.json:
        print(
            json.dumps(
                {
                    "valid": True,
                    "passed": passed,
                    "backend": model.model_id,
                    "first_hit": first_hit,
                    "total": len(POSITIVE),
                    "contains_target": contains_target,
                    "false_inject": len(false_inject),
                    "misses": misses,
                    "false_injections": false_inject,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0 if passed else 1

    print(f"后端 {model.model_id}，环境有效")
    print(
        f"正例首位正确 {first_hit}/{len(POSITIVE)}（候选含目标 {contains_target}/{len(POSITIVE)}）"
    )
    print(f"负例被注入 {len(false_inject)}/{len(NEGATIVE_PLAIN) + len(NEGATIVE_HARD)}")
    print(
        f"\n基线：{EXPECT_FIRST_HIT}/{len(POSITIVE)} 与 "
        f"{EXPECT_FALSE_INJECT}/{len(NEGATIVE_PLAIN) + len(NEGATIVE_HARD)}"
        "（只能变好，变差就是回归）"
    )
    if misses:
        print("\n正例里没召回到目标的：")
        for item in misses:
            print(f"  {item['query']:<24} 应={item['expect']:<28} 实={item['got']}")
    if false_inject:
        print("\n负例里被注入的（**这是最该盯的一栏**）：")
        for item in false_inject:
            print(f"  {item['query']:<24} → {item['got']}")
    return 0 if passed else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as error:
        print(json.dumps({"valid": False, "error": type(error).__name__}))
        sys.exit(2)
