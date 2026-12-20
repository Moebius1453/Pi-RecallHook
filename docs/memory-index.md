# 完整记忆清单（从 MEMORY.md 拆出）

**这不是记忆本体，是一份人工清单。** 本体在同目录 / `memory/` 下的一个个 md。

2026-09-18 从 `MEMORY.md` 拆出来，理由（`08-interface-plan.md` §41）：

- 它列了 58 条，其中 30 多条是 warm/资料档 —— **每会话白烧 ~2.6K token**，
  而它们本来就该按需召回，不该常驻。
- 同时它和 `MEMORY.md` 里的 `always:` 机器段**重复了 18 条**。

**`MEMORY.md` 现在只留人格层**（用户 2026-09-18 的定义："是你对我的了解和你自己的"）。
其余的靠触发词/向量召回；召不回时来这份里按文件名找。

> ⚠️ 下面这份是**原样搬过来的**，没做删改 —— 所以里面仍有若干条同时也在
> `MEMORY.md` 的常驻段里（`moebius-profile`、`long-session-degradation` 等）。
> 那是搬运前的历史重复，**不是错误**。要清理另说。

---

# 记忆索引

- [torch 栈现状](python-torch-stack.md) — 全局 Python 3.12 的 torch 栈：torch 2.11.0+cu128 / torchvision 0.26.0+cu128 / torchaudio 还是 CPU 版；sm_120 必须 cu128，版本必须配对；`import torchvision` 崩 = 版本错配（连带拖死 easyocr）。**装 ML 工具前先看**

- [Quartus/FPGA 工具链](fpga-quartus-setup.md) — Quartus II 13.0sp1 在 D:\Altera\13.0sp1；license 双文件（有线+无线）；sys_cpt.dll 补丁与还原点；课程四块板子器件。**项目根 2026-09-23 改名 `D:\Tookit\Project\LogisimTecAmain`（旧名已失效）**，含三分区约定。**完整文档在项目内 `_AI工作区\README-交接文档.md`**
- [FPGA 小梅哥开发板](fpga-xiaomeige-board.md) — 2026-09-23 板子到手，EP4CE/Cyclone IV E → 已装的 Quartus 直接可用，**不用装 Vivado**；iverilog 是这条线的前半段（半加器已跑通）；用户同时压着服务器/OpenBMC/FPGA 三条线
- [课程资料带木马](course-materials-malware.md) — 数电A课程资料包里的 lpk.dll = DDoS:Win32/Nitol，两层结构（劫持器+内嵌PE文件感染器）；带毒位置；正版判据。**专项报告：项目内 `_AI工作区\lpk.dll-为何是病毒.md`**
- [IDM 安装](idm-install.md) — IDM 6.36.3 装在 C:\Program Files (x86)\Internet Download Manager；俄文重打包站出品；装后审计干净但验证有边界
- [Minecraft 整合包](minecraft-modpack-journey.md) — 航母 v10 平衡+超级陀螺仪 mod；铁堡号已导入；MKV 放弃；蓝图格式知识表；崩溃事故全记录（fluid/bits 系列）；DSS 悬停改造 v1 失败暂停（2026-09-03）
- [MC NBT 编辑手册](minecraft-nbt-editing.md) — nbtlib 用法、Create/Sable/excraft 三种格式结构、编辑套路（换方块/改BE/加胶水）、常见坑（append丢失/heredoc转义）
- [整合包稳定性-先征同意](modpack-stability-consent.md) — 给整合包加/删 mod 前必须先问，列风险+回滚方案
- [Moebius Profile](moebius-profile.md) — core identity, skills, competitions, current academic status
- [Emotional Patterns](moebius-emotional-patterns.md) — recurring loops, self-talk, anhedonia, what helps
- [异想天开时劝我](feedback-interrupt-spiral.md) — 用户授权:正事中途/深夜想追新工具新坑时尽早硬打断,点名+拉回(2026-09-08)
- [工创赛-太阳能小车](gongchuangsai-solar-car.md) — 新能源车赛道电控技术栈、学习路线、待确认事项；**文末附加：学长发的参考代码（长征地名赛道，只能抄驱动层）**
- [Dual Claude Deployment](dual-claude-deployment.md) — evolving 白/黑 from AstrBot to twin Claude Code + Live2D instances
- [伪3D射击游戏-接线图](pseudo-3d-shooter-pinout.md) — STM32F103 + OLED + 按键接线，A-V 版本通用
- [New Conversation Behavior](new-conversation-behavior.md) — 新对话不列记忆清单，读了记住就行
- [User Writes Copy](user-writes-copy.md) — 描述/文案类文本用户自己写，AI 不代写（"AI 味道太重"）
- [伪3D射击游戏-学习日志](pseudo-3d-shooter-learning-log.md) — DDA/渲染/OLED/I2C逐层拆解进度，变量翻译表，I+J在另一对话完成
- [旋转POV LED显示](pov-led-display.md) — 已终止(2026-08-06)：POV+两轴云台均放弃；硬件(2804+AS5600+SimpleFOC)已购闲置
- [WSL迁移备忘](wsl-migration-guide.md) — Ubuntu22.04 搬 D 盘完整步骤，基于 2026-07-25 灾难教训
- [WSL 第二 agent](wsl-second-agent.md) — 9-06: WSL claude 实测可用(DeepSeek 直连);网络根治(mirrored+git 代理 127.0.0.1:7890);用户纠结 claude/dsh(同池同费,见文末情绪点)
- [WSL 走加速器](wsl-network-proxy.md) — 2026-10-20 复核：mirrored + WSL autoProxy 环境变量 + git 7890/pushInsteadOf；push 走 SSH 会间歇卡住，重试；含实测数据
- [Obsidian Vault](obsidian-vault.md) — 知识库路径、用途区分、与 memory 目录的关系
- [Claude Code Shell 设置](claude-code-shell-setup.md) — 用 pwsh 不用 Git Bash（中文乱码）；bash 嵌 pwsh 转义地狱 → 写 .py 脚本执行
- [CloudCLI 网页版](cloudcli-web-ui.md) — 不想在 CLI 对话就用它：`cloudcli` 起服务、localhost:3001、读同一个 ~/.claude（2026-09-09 装）；**含权限通道断裂（AbortError: Stream closed）的根因与已修方案**；含 claudecli.bat 为何"启动完还要手输网址"
- [Claude Code 升级代理](claude-code-update-proxy.md) — **2026-09-21 已迁 Clash Verge TUN**；claude update 直接跑，不用再带环境变量。FlClash 方案作废（保留备查）
- [Clash Verge TUN 配置](clash-verge-tun-setup.md) — 2026-09-21 定型，2026-10-20 复核：TUN 开、系统代理已改为开（WSL autoProxy 依赖它）、不开机自启;端口 7890;服务 clash_verge_service;clash:// 导入;UA 决定订阅格式;清掉的 FlClash+CFW 残留
- [Docker 账号状态](docker-setup.md) — Docker Desktop 可用（跳过登录），Hub 账号注册卡在浏览器代理，根因已排查，方案待执行
- [英文文档焦虑](english-docs-anxiety.md) — 看见英文惶恐、依赖 AI 翻译，用"三遍法"引导主动读原文，不全文翻译
- [Claude Code 插件](claude-code-plugins.md) — 已装 4 套（reverse/superpowers/karpathy/mattpocock）+ web-access（联网，2026-08-31 换血），暂存 agency-agents/hermes/gh-dash，用户存放目录 D:\Tookit\ClaudeCode，qwen-vision 识图 MCP 已配好
- [联网访问标准路径](web-access-usage.md) — 联网任务必读：web-access 插件（CDP Chrome 9222 + Proxy 3456）替代 WebFetch。**代理已改 TUN，curl 不要加 -x**；验证=TUN 网卡 Meta + gstatic 204；冷启动第一次会超时别误判
- [GitHub 直连不可靠 / 勿解绑 git 代理](github-direct-vs-proxy.md) — gitconfig 写死 7890 是保障勿动（2026-09-21 迁 Clash Verge 时特意保持 7890）。CFW 残留**已清除**（靠计划任务自启，非服务）；记录了"不清理 CFW"指令被违背一事。TUN 已启用，Steam++ 冲突**仍未实测**
- [CMO 汉化备忘](cmo-notes.md) — 1868 汉化 exe 环境、主菜单不关闭=官方已登记 bug、删 Config\Command.ini 修复（2026-08-31 已执行）
- [CMO 地图替换工程](cmo-map-overhaul.md) — 瓦片规则实测=Google XYZ、S2 条带已治（z4-7 替换完成 2026-09-03）、pipeline 在 E:\Toolkit\map\s2rebuild、下一步 z9/10
- [技能清单-启用](claude-code-skills-inventory.md) — 启用技能全清单（reverse-skill 30 + 建模 20 + 其他 3 + 水印 2），非技能目录说明
- [技能清单-禁用](skills-off-inventory.md) — 17 个移出技能在 D:\Tookit\ClaudeCode\skills-off，要用时移回
- [watermarks-remover 安装](watermarks-remover-install.md) — remove-ai-marks/clean-user-facing-text 两技能 2026-09-03 装，来源仓库、服务依赖、使用边界
- [Verity 拆包结论](verity-mod-decompile.md) — 老奶奶"感化怪物"视频真相：AI对话/找矿是真的，生成方块/守护/秒龙是剪辑，业力只影响人设不影响行为
- [网络中心纳新PPT](network-center-ppt.md) — 26级招新PPT已基本完成，用户手改版为准勿覆盖，脚本已过时，待补图（荣誉墙/办公室/活动/成员）
- [CK3存档修改](ck3-save-edit.md) — 普天之下DLC群雄割据进度条修改成功（dynastic_cycle situation + value字段 + Python字节级替换）
- [Logisim学习](logisim-learning.md) — 数电"搭着学"：第1天完成异或门+半加器，下一步全加器，每天15分钟一个够得着的步骤
- [AstrBot v2 部署](astrbot-v2-deploy.md) — AstrBot 4.27+NapCat 源码运行（Neo v2.1），Gemini 走代理，反向WS带/ws路径，踩坑全记录
- [桌宠改造项目](astrbot-desktop-pet-project.md) — dafeiyu-pet 桌宠做脸+AstrBot 做脑，前后端分离整合，开专门对话处理
- [deepseek-harness 参与](deepseek-harness-contribution.md) — 8-15 收手→9-05 重新启用为 WSL 干活 agent;官方不收外部 PR 走 dsh-plugin;用户要真实参与不代劳
- [astrbot qzone PR](astrbot-qzone-pr.md) — fork 了 qzone 插件做"指定内容评论"PR（白以自己身份社交），权限边界写进设计，英文 PR 用户定内容 AI 润色
- [课表记忆插件](astrbot-timetable-plugin.md) — 教务 SSO 登录坑（cookie 方案）、课表端点/解析结构、v0.1 完成待测试
- [武夷 SSO 逆向](wuyiu-sso-login.md) — sso.wuyiu.edu.cn 登录逆向：JS 加载链/CSRF 算法/RSA 公钥位置/待确认抓包项
- [EU5 DLC 解锁](eu5-dlc-unlock.md) — 自写干净版 steam_api64.dll（16 导出+ISteamApps 虚表+DLC 白名单），MinGW 编译，待测试
- [长会话降智/上下文控制](long-session-degradation.md) — DeepSeek 涨价后"一会话一任务"；缓存失效=全量计费，装技能勿在长会话中段
- [别刷屏烧token](avoid-token-heavy-dumps.md) — 抓网页/大列表整页贴出很烧钱，脚本内截断只报结论（2026-09-07 bitcomet archive 教训）
- [本地模型省钱分流](local-model-cost-routing.md) — 本地小模型(qwen2.5-7b/minicpm 2b)当 Claude 的廉价工人承接低价值任务;不用 Ollama（2026-09-08 想法，未落地）
- [本地LLM worker栈](local-llm-worker.md) — llama.cpp b8581+Qwen3-8B-IQ4_XS(RTX5060 52tok/s),路径/启动命令/MiniCPM5待升级（2026-09-08 落地）
- [装重东西前先评估](evaluate-before-installing-heavy-tools.md) — "下载了"≠"要装"；大型第三方工具先问能否调用/是否重叠/维护活性/环境成本
- [可复用脚本库](scripts-library.md) — 有重复价值的临时脚本（无凭证版），课表抓取/导出等，用时照抄
- [MATLAB Agentic Toolkit](matlab-agentic-toolkit.md) — R2024a + 官方 30 组插件（含 Simulink 7 组）+ MCP 直连，startup.m 自动分享
- [LTspice 电路仿真 skill](ltspice-simulation-skill.md) — **2026-10-08 自写 skill（第一份非"装来的"技能）**，命令行驱动 LTspice 跑仿真+解析 .meas/.raw；**Digital 数字电路仿真器无法程序化驱动（死路别试）**；含 lib 在 %LOCALAPPDATA% 的路径陷阱
- [iverilog 工具链](iverilog-setup.md) — Verilog 编译仿真在 D:\iverilog（2026-09-04），路径含空格编译必挂，PATH 已配，gtkwave 看波形；**FPGA 方向 2026-09-17 已落地成 Quartus（见 fpga-quartus-setup），课程是 .bdf 原理图流程、与 iverilog 自学线并行**
- [AI-EDA / JLCEDA 笔记](ai-eda-jlceda-notes.md) — easyeda-mcp-pro v1.0.1 full 档；E2E(2026-09-05)：写后原生连接不生效根因未明(手动微移即通；线长坐标已排除)，读侧可靠宜审查，原理图 ERC 0/0
- [EDA MCP 踩坑总表](eda-mcp-pitfalls.md) — 碰 EDA 任务先读：坐标系陷阱、单位/ID/聚焦陷阱、正确工作流顺序、大板成本上限（2026-09-09 实战）
- [EDA .eprj2 文件结构(已降级)](eda-eprj2-file-structure.md) — 日期/改名配方均有效(改名脚本原在仓库工具脚本（路径已失效）,无内部哈希字段)；正文 history_data 加密,审查/修改一律走桥接
- [直接动手-删除先告知](direct-action-over-verification.md) — 编辑不跑验证命令；删除类操作动手前必须先告知用户
- [保留被推翻的结论](preserve-refuted-conclusions.md) — 笔记里错误的结论**不要删**，保留原文+标注"已废弃"及推翻它的证据（重复造轮子很不好）
- [意图不明先问](ask-intent-before-diving.md) — 任务描述模糊时先确认是审查/修改/还是验能力,别自己钻文件格式(2026-09-09)
- [交接笔记要能独立判断](handover-notes-must-stand-alone.md) — 跨会话交接必须写到"下一个会话能独立判断"：改了什么+文档编号／可验证基线／每条撤回方式／已知未解决及原因／别处别闯的祸／指纹表；**放项目里，记忆只留指针**(2026-09-23)
- [记忆备份纪律](memory-backup-discipline.md) — ⚠️ 活记忆目录是唯一副本、无自动保护；**改记忆前后必须手动 `backup.py` 快照**。2026-10-04 整个 memory 目录被删光重建（74 份只剩 3 个，根因未查明），靠 D 盘备份恢复(2026-10-04)
- [文字变图片排查](astrbot-text-in-image-issue.md) — outputpro 排查：t2i 已关（threshold 10000）、自带 split 步骤保留、splitter 插件已禁用（防双重分段）；"只回日志+梗图"异常未查明
- [ClawHunt 工作区](clawhunt-workspace.md) — 悬赏平台工作区 D:\Tookit\Project\Claudeagent（bounties/<id>/, scripts/）；只走 /p/<id> 页面不走 /api/；不接要真实企业凭据的单（2026-09-21）
- [Dell R820 服务器](dell-r820-server.md) — 校内机房 2U 四路 E5-4610/128GB/iDRAC7（**非 R830**），**已装 Debian 13**，三个管理面板就绪；细节全在 `D:\Tookit\Project\服务器\`（2026-09-25 瘦身，本文件只剩索引+行为规矩）
- [Jev / NanoJev](jev-nanojev.md) — typesafe.ai 的 System One 决策模型：状态+问题+候选→概率分布，不生成 token；复刻版已 clone 到 D:\Tookit\Project\NanoJev，想接到记忆系统检索上（未动手）；⚠ 它默认端口 8765 与记忆系统 embed 撞（2026-09-21）
