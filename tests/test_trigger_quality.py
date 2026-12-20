"""评测：自动生成的触发词，在真实口语查询下的命中率。"""

import pathlib
import sys

MAIN = pathlib.Path(r"D:\ClaudecodeMem\main")
sys.path.insert(0, str(MAIN / "src"))

from memlib import db, render, retrieve

config = db.load_config(MAIN / "config.toml")
conn = db.connect(db.resolve_path(config["db"]["path"]))

QUERIES = [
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
    ("今天晚饭吃什么", None),
    ("随便聊聊", None),
    ("你叫什么名字", None),
]

ctx = retrieve.build_context(config, conn)
hit = partial = miss = silent = falsehit = 0
lines_total = 0
for query, expect in QUERIES:
    result = retrieve.retrieve(conn, query, context=ctx)
    names = [c.name for c in result.candidates]
    injected = render.pick_candidates(result.candidates, config, conn)
    injected_names = [c.name for c in injected]
    count = len(injected)
    lines_total += count
    if expect is None:
        if names:
            falsehit += 1
            mark = "误召回"
        else:
            silent += 1
            mark = "沉默"
    elif names and names[0] == expect:
        hit += 1
        mark = "精确命中"
    elif expect in injected_names:
        partial += 1
        mark = "在注入块里"
    else:
        miss += 1
        mark = "漏"
    print(f"[{mark:<10}] {query}")
    print(f"      走 {result.path_used:<8} 注入 {count} 行 → {injected_names[:4]}")

total_pos = sum(1 for _, e in QUERIES if e)
print(
    f"\n精确命中 {hit}｜在候选里（其实也会被注入）{partial}｜漏 {miss}｜"
    f"误召回 {falsehit}｜正确沉默 {silent}"
)
print(f"正样本 {total_pos} 条：")
print(
    f"  目标文件出现在注入块里 = {(hit + partial) * 100 // total_pos}%"
    f"（{hit + partial}/{total_pos}）  ← 这才是实际生效的指标"
)
print(f"  目标文件排第一 = {hit * 100 // total_pos}%")
print(f"  平均每次注入 {lines_total / len(QUERIES):.1f} 行")
conn.close()
