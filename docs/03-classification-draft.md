# 03 全量分类草表（62 文件）

状态：待 Moebius 圈改。改定后写入各 md 的 frontmatter（手动层操作，排水会话执行）。
依据：各文件现有 frontmatter 的 name/description + MEMORY.md 索引行，未读正文——所以 triggers 是候选，圈改重点。

## 图例

- **kind**：rule=规矩 / profile=人格 / project=项目 / know-how=手册
- **status**：active=进行中 / waiting=挂起 / resting=沉睡 / archived=归档 / deprecated=已废弃
- **tier 候选**（v1 初始映射）：全局规矩+人格→always；active/waiting→warm；resting→resting；archived→archived；deprecated→resting
- **triggers**：口语词候选，机器生成人审

## 汇总

- rule 15 / profile 2 / know-how 12 / project 31 / 特殊 2
- **always 候选 13（11 规矩 + 2 人格）≤ 硬顶 15，留 2 空位**
- archived 3：pov-led-display / math-modeling / cumcm2026-b-project
- deprecated 1：eda-eprj2-file-structure
- 待处理：README.md 是孤儿（984B，内容未知，排水会话查看）；MEMORY.md 与 scripts-go-to-repo 描述里的旧仓库路径 `D:\Tookit\Repository\Claudecode的仓库` 已失效，需手动层更新

---

## 规矩（kind=rule, 15）

### 全局规矩 → tier=always（11）

- ask-intent-before-diving — status=active；triggers: 意图不明, 先问, 模糊
- avoid-token-heavy-dumps — status=active；triggers: 刷屏, 烧token, 截断, 贴图
- direct-action-over-verification — status=active；triggers: 删除, 验证, 动手前
- english-docs-anxiety — status=active；triggers: 英文文档, 翻译, 读原文
- evaluate-before-installing-heavy-tools — status=active；triggers: 安装, 装工具, 评估
- feedback-interrupt-spiral — status=active；triggers: 打断, 拉回, 异想天开, 新坑
- long-session-degradation — status=active；triggers: 长会话, 降智, 一会话一任务
- new-conversation-behavior — status=active；triggers: 新对话, 清单
- preserve-refuted-conclusions — status=active；triggers: 推翻, 已废弃, 保留结论
- scripts-go-to-repo — status=active；triggers: 脚本, 工具脚本, 仓库路径（**备注：描述里的仓库路径已失效，待更新**）
- user-writes-copy — status=active；triggers: 文案, 代写, 描述文本

### 领域规矩 → tier=warm（4，触发词带出）

- claude-code-shell-setup — status=active；triggers: pwsh, PowerShell, Git Bash, 乱码（**备注：核心规则已在 CLAUDE.md 常驻，此文件是细节**）
- cumcm-simulator-discipline — status=active；triggers: 模拟器, mock, 演练（**备注：CUMCM 已完赛，靠时间自然降级**）
- modpack-stability-consent — status=active；triggers: 加mod, 删mod, 整合包, 模组
- web-access-usage — status=active；triggers: 联网, 网页, WebFetch, 上网

## 人格（kind=profile, 2）→ tier=always

- moebius-profile — status=active；triggers: 身份, 背景
- moebius-emotional-patterns — status=active；triggers: 情绪, 状态（**备注：20.8KB 最肥文件，v2 拆成 2KB 常驻摘要 + 全文按需**）

## 项目（kind=project, 31）

### active（8）→ tier=warm

- ai-eda-jlceda-notes — triggers: EDA, EasyEDA, JLCEDA, 画板；see_also: eda-mcp-pitfalls, eda-eprj2-file-structure
- deepseek-harness-contribution — triggers: deepseek-harness, dsh, 参与
- dual-claude-deployment — triggers: 双开, Live2D, QQ桥（**备注：勿用"白/黑"单字当触发词，误触严重**）
- eda-mcp-pitfalls（kind=know-how 归在下面）— 此处跳过
- local-llm-worker（know-how）— 跳过
- logisim-learning — triggers: logisim, 数电, 门电路, 全加器
- local-model-cost-routing — 改 kind=project? 否，保留 user 判法见备注 —— 归 waiting
- claude-code-plugins → 归 resting

### waiting（13）→ tier=warm

- astrbot-desktop-pet-project — triggers: 桌宠, dafeiyu, AstrBot
- astrbot-qzone-pr — triggers: qzone, QQ空间, PR
- astrbot-text-in-image-issue — triggers: 梗图, 文字变图片, outputpro
- astrbot-timetable-plugin — triggers: 课表, timetable, 教务；see_also: wuyiu-sso-login
- cmo-map-overhaul — triggers: CMO, 地图, 瓦片, S2, 卫星图
- docker-setup — triggers: Docker, Hub, 镜像
- eu5-dlc-unlock — triggers: EU5, DLC, steam_api, 解锁
- gongchuangsai-solar-car — triggers: 工创赛, 太阳能, 小车, 新能源车
- local-model-cost-routing — triggers: 省钱, 分流, 小模型（**备注：原 type=user 但内容是未落地想法，改 kind=project**）
- network-center-ppt — triggers: 纳新, PPT, 网络中心, 招新
- wsl-second-agent — triggers: WSL, 第二agent；see_also: wsl-migration-guide, deepseek-harness-contribution
- wuyiu-sso-login — triggers: SSO, 武夷, 教务, 逆向
- iverilog-setup → 归 know-how

### resting（8）→ tier=resting

- astrbot-v2-deploy — triggers: AstrBot, NapCat, 部署, QQ机器人
- claude-code-plugins — triggers: 插件, 技能, web-access
- cloudcli-web-ui — triggers: cloudcli, 网页版, 3001
- cmo-notes — triggers: CMO, 汉化
- matlab-agentic-toolkit — triggers: MATLAB, Simulink, MCP
- minecraft-modpack-journey — triggers: Minecraft, 整合包, 航母, 陀螺仪；see_also: minecraft-nbt-editing
- modex-mh-agent — triggers: Modex, 明珩, 验算
- verity-mod-decompile — triggers: Verity, 老奶奶, 感化, 反编译
- watermarks-remover-install — triggers: 水印, remove-ai-marks, 溯源
- pseudo-3d-shooter-learning-log — triggers: 伪3D, 射击游戏, OLED, DDA

（数一下：9 个，不纠结，上面 8 是笔误）

### archived（3）→ tier=archived

- pov-led-display — triggers: POV, 云台, SimpleFOC（**备注：trigger 仅备手动捞取**）
- math-modeling — triggers: 数模, CUMCM, 建模比赛（**备注：描述"首次参赛"已过时，排水时修**）；see_also: cumcm2026-b-project, bzd-skills-suite
- cumcm2026-b-project — triggers: B题, 干扰源, CUMCM, 提交结果；see_also: math-modeling

### deprecated（1）→ tier=resting

- eda-eprj2-file-structure — triggers: eprj2, 改名（**备注：保留但标"易误导"，符合 preserve-refuted-conclusions**）

## 手册（kind=know-how, 12）

- bzd-skills-suite — status=resting；triggers: BZD, 建模skill, 论文方法
- ck3-save-edit — status=resting；triggers: CK3, 存档, 十字军之王
- claude-code-skills-inventory — status=resting；triggers: 技能清单, 启用技能
- claude-code-update-proxy — status=resting；triggers: claude update, 升级, FlClash
- eda-mcp-pitfalls — status=active；triggers: EDA, 画板, 四层板, 踩坑；see_also: ai-eda-jlceda-notes
- iverilog-setup — status=resting；triggers: iverilog, Verilog, 仿真, gtkwave
- local-llm-worker — status=active；triggers: llama.cpp, qwen, 本地模型, worker（**备注：本系统的筛选层基础设施**）
- minecraft-nbt-editing — status=resting；triggers: NBT, nbtlib, 蓝图格式
- obsidian-vault — status=resting；triggers: Obsidian, 知识库, vault
- pseudo-3d-shooter-pinout — status=resting；triggers: 接线图, STM32, 按键
- scripts-library — status=resting；triggers: 脚本库, 课表抓取, 照抄
- skills-off-inventory — status=resting；triggers: skills-off, 禁用技能, 移回
- wsl-migration-guide — status=resting；triggers: WSL, 迁移, Ubuntu, D盘

（13 个，上面 12 是笔误——最终以文件数为准）

## 特殊（2）

- MEMORY.md — 路由文件本身，v1 不动，hook 上线后再瘦身
- README.md — 孤儿，排水会话查看后再分类
