# 13 记忆系统修复变更日志

## 2026-11-04 新主题漏召回定位与阈值反证

仅只读测量，未修改生产检索或DB。新增 tests/probe_retrieval_thresholds.py，复用旧基线题目并固定六个新主题明确问法，临时覆盖内存context，缓存本轮query向量；不写任何缓存文件或配置。

确认当前meta向量门槛0.70，topk10。目标均为存在且未缺失的warm文件；实验三向量第1名0.6503、禁止另起模型汇报第2名0.6406、远行星号第1名0.6007、线代第1名0.6850。因此这些明确问法主要在分数门槛被过滤，不是索引不存在或topk太小。Datasheets第1名0.7883正常通过。

| 临时门槛 | 旧首位 | 负例产生候选 | 新主题前三包含 |
|---|---|---|---|
| 0.70 | 15/18 | 0/24 | 2/6 |
| 0.68 | 15/18 | 1/24 | 3/6 |
| 0.65 | 16/18 | 1/24 | 4/6 |
| 0.60 | 16/18 | 2/24 | 6/6 |

判断：单纯放宽门槛立即违反现有负例0的边界，不实施。旧首位增加也不能抵销误召回。样本是已知目标的定向诊断，不作独立总体准确率；未测口语组的新门槛效果，未宣称所有漏召回只有此根因。

下一步需研究额外证据（明确实体定位、查询与索引文本结构、候选歧义）并扩展近邻负例；不先为本六题编实体白名单或恢复人工补触发词。不引入额外模型，不改历史数据。新增探针可保留复测；如撤回先另存再经确认移出，无需恢复DB。

集中收尾补充：test_baseline_health增加健康后请求失败模拟并通过，覆盖不可用和请求失败两条拒绝路径。hook补短输入、重放、缺DB、异常的终态reason，异常只输出类型不输出可能含正文的异常消息；hook_logging重跑通过。probe_new_topics新增配置sha256（不输出配置正文），该字段尚未重新运行实测。所有reason仍为verbose文本而非持久化统计，未宣称自然成功率。下方早期“未专项测试”与“终态未补齐”的描述由本段修正，保留原文。

## 2026-11-04 集中收尾

回滚点：D:\ClaudecodeMem\备份\20261103-165400-集中收尾前、E:\Toolkit\claudecode\20261103-165401-集中收尾前（UTC），--keep 0。mem-feed技能副本不在main快照内，本次只插入顶部修正段；撤回时仅移除此段并先另存当前版本，不整份覆盖。

修改与新增：

- src/services.py：stop复用pick，仅移除所选已停服务的PID；taskkill失败且进程仍在时保留记录并退出1；拒绝--all与--only同用。
- tests/test_retrieval_baseline.py：正式库URI只读与query_only，先探活并包装嵌入请求以检测失败；0=至少15首位/16包含/0负例，1=质量失败，2=环境或执行无效，JSON带valid/passed/backend。函数主注释仍保留旧探针历史，当前行为以测试README顶部为准。异常连接释放仍可改进，不能声称所有异常路径均显式close。
- src/hook_inject.py：verbose新增retrieved、dedup_remaining、selected和明确终态；未持久化，也未补齐所有早退为统一结构化终态，无法直接计算自然使用总分母。
- src/gen_triggers.py：先验证payload是dict，避免列表类型引发.get异常。
- tests/test_services.py：mock选择性停止、默认全停、失败保留及互斥参数。
- tests/probe_screen_live.py：真实模型和嵌入、两个合成会话、临时库、四字段schema成卡。
- tests/probe_new_topics.py：固定六主题、明确/口语各六问，正式索引只读，记录索引元数据摘要；不是盲测，不是语料正文或向量的完整快照校验。
- tests/test_trigger_failure_log.py：mock类型错误、空响应、失败诊断不泄露合成正文，不触碰cohesion缓存。
- tests/test_hook_logging.py：补main的no-log、emit失败不记账、先输出后记账顺序和emit格式。
- README、tests/README、docs/09-status、10-operations、11-feed-and-drain-runbook及mem-feed技能副本追加当前规则，保留历史文本。

实测：真实qwen筛选两会话通过，四字段schema、会话来源和临时库成卡正常；停止仅qwen成功，embed PID 43940保持不变，最终qwen停、embed在跑。旧基线valid=true、passed=true，首位15/18，包含16/18，负例0/24。本轮没有模拟嵌入服务健康后请求失败的基线分支，环境异常退出的自动回归仍需补。

离线回归：services、trigger_failure_log、hook_logging、redaction、dedup_guard、json_diagnostics全部通过；screen54/54、hardening21/21、injection_limit22/22。既有路径字符串SyntaxWarning保留。未运行test_step3真实语料扫描。

新主题v1：明确首位1/6、前三包含2/6；口语首位0/6、包含0/6。索引元数据sha256=3ce86f358eaa58adddf7291f067d1e57b17a96e2b2b2cca3b2fc25902416072f。保持弱结果，不修改标签、阈值或触发词。混有常驻手写索引已可见主题，指标仅评价外挂检索。

边界：未修复新主题召回质量、语义重复漏判、自然使用收益测量；24轮、历史误摘要和错误指向均未改。没有正式投喂、重筛、清洗、配置修改或Git操作。--all进程名终止的失败处理未全面重构，不建议日常使用。回滚仅逐文件恢复本节快照，新增测试先保存再移出，禁止整包覆盖DB或memory。

另补tests/test_baseline_health.py并运行通过：embed不可用时返回2且不打开数据库。请求途中失败分支仍未专项测试。

## 2026-11-04 新候选数据脱敏出口阶段

修改前双盘快照：D:\ClaudecodeMem\备份\20261103-163930-新数据脱敏前、E:\Toolkit\claudecode\20261103-163930-新数据脱敏前（UTC），--keep 0。

修改文件及行为：

- src/screen.py：topic、summary、why 在截断、嵌入、去重、落库和日志前经过既有 redact；snippet 改为先脱敏再截断，避免截断破坏密钥识别边界。没有扩张既有正则的匹配范围。
- src/gen_triggers.py：失败诊断不再打印模型回复前 60 字，改用不含正文的 JSON 错误原因；不改变触发词生成逻辑。
- src/memlib/dedup.py：含现有脱敏占位符的卡不自动判重，避免两份不同凭据脱敏后变成相同字符串而错误关联。
- tests/test_redaction.py：新增合成凭据出口与临时库集成测试。

验证：test_redaction、test_dedup_guard、test_json_diagnostics 通过，test_screen 54/54。覆盖高置信度密钥／token／password／电话／邮箱、MD5 和普通路径命令保留、重复脱敏幂等、用户和助手 snippet 截断边界、卡字段和嵌入输入及筛选日志不含合成秘密，以及原始 turns 内容不被修改。gen_triggers 新失败日志未做专门运行路径测试，仅复用已测试的诊断函数。

限制：只是新卡出口的既有规则覆盖，不是全面 DLP。原始 turns、筛选模型输入、历史卡片与向量、旧日志、备份和服务端日志均未清洗；对普通自然语言的误抹与未知凭据漏检仍可能发生。脱敏后值相同不意味着原始事实相同，故禁用这些卡的自动指向。没有调用外部服务、扫描真实凭据、改配置或恢复历史 24 轮。

回滚：经确认并保存当前文件，从本节快照仅恢复 screen.py、gen_triggers.py、memlib/dedup.py；新增 test_redaction.py 先保存再移出。不恢复整个数据库或记忆目录。后续脱敏新增卡是有损产物，即使撤回代码也不能从其脱敏文本恢复原值；原始轮次仍按原边界保留。

## 2026-11-04 保守自动判重阶段

用户授权按完整阶段推进。修改前双盘快照：D:\ClaudecodeMem\备份\20261103-163437-保守判重前、E:\Toolkit\claudecode\20261103-163438-保守判重前（UTC），--keep 0，旧快照未删除。

生产变更：src/memlib/dedup.py 的 find_duplicate_by 仍计算原始向量／ngram 相似度供诊断，但只有非空 topic 和 summary 分别逐字一致（仅去除首尾空白）才自动返回 duplicate_of，匹配多个时取最小 id。不折叠大小写、标点、内部空白，不依据相似度阈值判定等价。完全相同文本不依赖向量可用性。低层 find_duplicate_vector/find_duplicate 保持旧相似候选行为；直接调用低层函数的外部消费者不受新防线保护，不能将其当等价证明。现有历史数据未重新计算。

测试变更：新增 tests/test_dedup_guard.py 覆盖高向量相似但数值／实体／状态／内容不同、空内容、首尾空白、最早 id、向量缺失、大小写与内部空白保护。test_screen 的 T10 改为真正相同的摘要以测试自动指向，T16a 改为要求不同内容不指向；没有把语义探针预期改成迎合实现。

验收：test_dedup_guard、test_json_diagnostics、test_hook_logging 通过；test_screen 54/54。真实本地嵌入语义探针重跑符合预期 8/10，返回失败 1：七组非重复全部保留，三组真正重复中仅原样重复自动合并，同义改写与同义偏好两组未合并。之前 4/10 中六组误归并已阻止，代价是两组同义重复漏判。此结果不称为全部解决或全库准确率提升。

取舍：这是可撤回的保守止损，避免新事实被旧簇吸收，暂时接受重复卡增加；不是完整语义去重器。不引入额外模型、没有调整配置阈值。筛选仍保留全部卡片，独立待排增长速度可能提高。保留原语义样本失败作为后续改进目标。

回滚：经确认并保存当前修改后，只从本节快照恢复 src/memlib/dedup.py 和 tests/test_screen.py；新增 test_dedup_guard.py 先保存再移出。不得恢复 DB、memory 或 settings。此次不改动历史 duplicate_of、候选状态、触发词与档位。

## 2026-11-04 判重语义对照样本

新增 tests/probe_dedup_semantics.py：预先固定十组合成文本与人工预期，只调用本地 127.0.0.1:8765 的 bge-small-zh-v1.5 嵌入，不读取配置、真实卡片或数据库。未改生产判据与阈值，未重算已有指向。新增文件没有覆盖原文件，故本项无覆盖回滚；如需撤回先保存再经确认移出该文件。

运行现有向量判据、默认阈值 0.68，符合预期 4/10，脚本按设计退出 1。此为故障诊断发现，不是应当被忽略的通过结果。

| 对照类别 | 预期重复 | 实际重复 | 余弦 |
|---|---|---|---|
| 同义重复 | 是 | 是 | 0.9724 |
| 原样重复 | 是 | 是 | 1.0000 |
| 同项目新增功能 | 否 | 是 | 0.7854 |
| 不同游戏共享术语 | 否 | 是 | 0.8349 |
| 状态反转 | 否 | 是 | 0.8713 |
| 端口变更 | 否 | 是 | 0.8654 |
| 位宽扩展 | 否 | 是 | 0.6906 |
| 不同工具共享后缀 | 否 | 是 | 0.6848 |
| 目录不同 | 否 | 否 | 0.6568 |
| 同义偏好 | 是 | 是 | 0.7832 |

结论：本组合中真同义偏好 0.7832，比多个应保留的新事实／状态变更得分更低，单靠提高阈值无法同时区分这些样本。不据此估计全库准确率，不用这十组直接拟合新阈值。合成标签表达本轮任务定义：相关但新增、状态变化不应由 duplicate_of 合并隐藏入口。

建议方向：向量只作候选召回，自动重复标记应依赖更强的等价证据；先比较保守字面等价与额外语义判定的收益及成本，不偷偷引入另一轮模型。当前生产逻辑仍未修改，下一步需选择具体防线并补反例测试。

## 使用方式

这份记录不依赖 Git。每项修改记录目的、文件、行为变化、验证状态和回滚边界。后续追加记录，不覆盖历史结论。备份存在不代表修改已验证，也不代表备份已做恢复演练。

## 2026-11-04 第一批：会话切批与输出记账

状态：代码及回归用例已修改，测试尚未运行。不得作为已验证修复引用。记录在修改后补齐。

### 修改前回滚点

- D:\ClaudecodeMem\备份\20261103-155935-逐项修复前
- E:\Toolkit\claudecode\20261103-155936-逐项修复前

目录时间戳为 UTC。两份快照由 backup.py 创建，使用 --keep 0，未删除旧备份。快照报告数据库 35.1 MB、1774 张卡，memory 175 文件，main 代码快照 90 文件。未进行恢复演练。

### 第一项：跨会话合批

问题：pending_turns 按 id 读取，make_batches 只按轮数和字符切分，导致不同会话进入同一模型请求，卡片来源统一取首轮会话。

| 文件 | 修改 |
|---|---|
| src/screen.py | make_batches 增加 session_id 切换即结束当前批次的条件；不重排输入，不改变原有轮数和字符限制 |
| tests/test_screen.py | add_turns 支持指定 session_id；增加 T1d 至 T1j，覆盖会话切换、预算、保序、超长单轮、limit_batches、来源与关联一致、失败 attempts 隔离 |

影响边界：仅改变今后筛选的切批方式，不修复已有混批卡，不重新处理历史轮次。会话片段较短时模型调用次数可能增加。

### 第二项：日志与实际输出不一致

问题：build_block 对去重后的候选渲染，而 log_injections 从原始检索候选再次挑选，会把未输出的文件记入日志或漏记实际输出文件。

| 文件 | 修改 |
|---|---|
| src/memlib/render.py | 新增 render_selected，返回同一次选择产生的输出块和候选列表；原 render 保持字符串返回接口 |
| src/hook_inject.py | build_block 返回 block、result、selected；无输出或限频时 selected 为空；main 传递 selected；log_injections 只遍历 selected，不再重新选择 |
| tests/test_hook_logging.py | 新文件；使用内存 SQLite 和 mock，覆盖单行预算、已注入候选过滤、日志候选及路由排名、限频、no_dedup、全过滤、记账失败隔离 |

影响边界：只修复今后日志，不回填或清洗旧日志，不改变检索权重、置信度或限频阈值。新测试尚未覆盖 main 的完整 --no-log CLI 路径和实际 emit 失败场景，不应声称覆盖全部 hook 端到端行为。

### 验证状态

遵循用户此前编辑后不自动运行验证命令的偏好，本批测试未运行。没有“通过多少项”的结果。模型服务、真实 hook 和真实数据库均未作为本批验证对象。仅完成修改不代表运行正确。

拟验收脚本：tests/test_screen.py、tests/test_hook_logging.py、tests/test_hardening.py、tests/test_injection_limit.py、tests/test_step3.py。执行前核实临时库边界；是否执行需按用户授权处理。

### 回滚步骤与限制

回滚是覆盖现有文件，实际执行前必须得到用户确认，并先保存回滚当时的文件，防止抹掉后续修复。

1. 核对上述快照 main 子目录中的五个文件路径与内容，确认与本条记录对应。
2. 仅恢复 src/screen.py、src/memlib/render.py、src/hook_inject.py、tests/test_screen.py 到 main 下同名位置，不恢复整个目录。
3. tests/test_hook_logging.py 是本轮新增文件。回滚时先另存，再经确认移出测试目录，不直接删除。
4. 不覆盖 mem.db、memory 或 settings；本批没有修改它们，整包还原反而会丢失此后的正常数据。
5. 后续改动已叠加时，不直接覆盖旧快照，应先逐处比对并逆向撤回本项修改。

### 本批明确未执行

没有重筛、重置失败轮次、重算 duplicate_of、改候选状态、补触发词、调整档位、修改配置、提交或推送 Git。没有初始化 Git 仓库。

## 2026-11-04 下一项：格式失败调查

状态：仅阅读 src/memlib/llm.py，尚未修改解析器或调用参数。

已确认：chat_json_reply 调用 extract_json；extract_json 接受围栏及对象外解释，但对象内部仍由 json.loads 严格解析。不合法的 JSON 转义和截断对象都会失败。已有失败原因只保存响应片段，不能仅凭其中的 Windows 路径断定根因。

下一步：先添加不含真实数据的合成响应探针，区分合法转义、非法转义、截断及错误字段类型；不靠补反斜杠猜测修复模型输出。保留共用解析接口的既有兼容行为。历史 24 轮保持原状，任何重新入队另行记录和确认。

### 本项实现记录

状态：已补诊断与字段类型防护，合成测试未运行；历史失败根因仍未确认，不称为已解决成卡失败。

修改前原始版本可从本日志第一批双盘快照恢复；其中 src/memlib/llm.py 此前未修改，src/screen.py 已叠加第一项会话边界修复。若单独回滚本项，不能直接覆盖 screen.py，否则会撤掉第一项。

| 文件 | 修改 |
|---|---|
| src/memlib/llm.py | 新增 json_failure_reason，只返回 JSON 解析器错误与位置，不返回模型正文；不修改 extract_json 或模型调用参数 |
| src/screen.py | parse_reply 对失败输出记录结构诊断，不再记录原始响应前 80 字；先检查 payload 为 dict、classification 为字符串、已提供的 topic/summary/why 为字符串，避免异常或把列表字典强转成正文 |
| tests/test_json_diagnostics.py | 新增合成用例：合法 Windows 路径、围栏与解释兼容、非法转义、截断、字段类型、防止诊断包含响应正文 |

兼容边界：保留缺省字段的既有行为，不新增非空字段要求；保留 discard 空字段，保留共用提取器容错。不尝试修复非法 JSON，不恢复未闭合字符串，不改模型提示词，不启动 qwen。

尚未处理：结构化模型输出约束、响应 finish_reason、针对截断的不同重试策略、历史 24 轮重新入队、其他出口及原始 turns 的脱敏。测试未运行，下一步需在授权下运行合成用例后再判断非法转义和截断的诊断是否符合预期。

## 2026-11-04 输出截断诊断

修改前双盘快照：D:\ClaudecodeMem\备份\20261103-161157-截断诊断前、E:\Toolkit\claudecode\20261103-161157-截断诊断前（UTC）；--keep 0，未清理旧备份。

| 文件 | 修改 |
|---|---|
| src/memlib/llm.py | 将 HTTP 响应读取抽到 _chat_response，保留 chat 返回字符串；JsonReply 增加有默认值的 finish_reason，原三参数构造兼容；chat_json_reply 保留服务返回的结束原因 |
| src/screen.py | 服务明确返回 length 时记录 truncated:finish_reason=length，不再只凭 JSON 解析错误猜测是否截断 |
| tests/test_json_diagnostics.py | mock HTTP 响应，覆盖 stop、缺结束原因、length 的空内容／不完整对象／完整对象，以及 chat 字符串接口兼容 |

安全选择：服务报告 length 时不采纳任何提取出的对象，即使前缀恰好构成完整 JSON；不自动增加输出预算，不更改重试上限。kind 仍保持已有三种值，截断暂计入 malformed 汇总，但 fail_reason 可区分。未来若需要独立截断计数，需另行修改统计口径。

验证：本轮运行 json_diagnostics 通过，screen 54/54，hardening 21/21。HTTP 全部由 mock 替代，未联网调用模型，未写真实数据库。未重跑其他测试，未证明实际本地服务一定返回 finish_reason。已有 test_screen 路径转义警告仍在。

兼容限制：chat_json_reply 现直接调用 _chat_response，已知仓内调用与测试兼容；外部若通过重写 chat 来替换 JSON 请求，需要改为替换 _chat_response 或 chat_json_reply。本轮未调用外部消费者。

回滚：经确认并先保存当前文件后，可从本节快照仅恢复上述三个文件；不能整包恢复 DB 或 memory。历史 24 轮、既有候选与日志均未修改。非法转义生成、自动重试策略与真实服务验证仍待处理。

## 2026-11-04 结构化输出能力核查

状态：完成只读能力检查，未启用约束，未修改生产请求或服务启动参数。

本机 D:\Tookit\llama\llama-server.exe --help 明确列出 --grammar、--json-schema、--json-schema-file，说明本地二进制具备约束生成能力。仅执行帮助命令，未加载模型或启动服务。

同时读取 llama.cpp 官方服务文档：https://raw.githubusercontent.com/ggml-org/llama.cpp/master/tools/server/README.md 。当前文档列出 chat completions 的 response_format，并支持 json_object 与 schema 形式。远端 master 文档不等于本机版本，尚不能证明本地 HTTP 接口支持同一请求结构。

推荐下一步：经用户确认，通过 services.py 临时启动 qwen，只发送含合成 Windows 路径的测试请求，对照普通输出与 response_format 约束输出，核实 HTTP 状态、JSON 解析、字段类型、路径往返和 finish_reason。不要用真实会话，不写 DB，不把单次成功当语义正确性证据。测试后按既有流程停 qwen 并恢复 embed。验证成功后再把约束作为仅筛选请求的显式参数接入，不全局修改 gen_triggers；不支持时明确报错，不静默回退为无约束重试。

风险与边界：启动 qwen 占用 GPU；现有 stop 会连 embed 一起停，必须恢复。结构约束可降低非法 JSON，不能阻止达到 token 上限或生成事实错误。此轮没有启动模型，因此以上真实服务核查仍未执行。

## 2026-11-04 本地结构化输出接口实测

用户明确授权临时启动 qwen。通过 services.py 启动后，仅向 127.0.0.1:8080/v1/chat/completions 发送两次合成请求：普通请求一次、response_format={type:json_object,schema:...} 一次。schema 要求 topic、summary、classification 三个字符串字段，classification 为枚举，禁止额外属性。路径仅为 D:\Synthetic\Datasheets\operation-probe，不含真实数据。

两次均 HTTP 200、finish_reason=stop，完整响应直接 json.loads 成功，字段与类型符合要求，summary 路径逐字符往返一致。普通请求本次也成功，因此不能据此计算约束带来的改善率；仅确认本机接口接受并成功执行此请求格式，没有复现历史失败。此次 schema 不等同于生产四字段完整契约，未验证所有 schema 关键字是否严格生效。

收尾：services.py stop 后重新 start --only embed；确认 embed 在跑（PID 43940）、qwen 没跑。未写 DB、未重筛历史、未改生产请求或服务配置。测试以 PowerShell 前台内联脚本运行，没有落地测试脚本。

下一步可在筛选调用显式接入已验证的 response_format 形式，保留其他调用默认行为，并增加请求序列化与失败不降级的合成测试；真实语义质量仍需另行评估。

## 2026-11-04 筛选请求接入结构约束

修改前快照：D:\ClaudecodeMem\备份\20261103-162148-筛选约束接入前、E:\Toolkit\claudecode\20261103-162149-筛选约束接入前（UTC），--keep 0。

修改文件：src/memlib/llm.py、src/screen.py、tests/test_screen.py、tests/test_json_diagnostics.py。

实现：chat_json_reply 与 _chat_response 增加默认 None 的 schema 参数；仅显式传入时发送 response_format={type:json_object,schema:...}。screen 定义 CARD_SCHEMA，约束 topic、summary、why、classification 为必需字符串，分类为四项枚举，不允许额外字段；仅 screen.run 发出此约束。chat、chat_json 与 gen_triggers 默认调用不启用约束。服务拒绝请求时异常按原调用链上报，不自动去掉约束重发。

验证：json_diagnostics 通过，新增请求体有／无约束序列化与网络失败仅调用一次测试；screen 54/54，hardening 21/21。screen 桩接受 schema 参数，并检查传入值。测试均未调用真实服务或真实库。此前本地实测为三字段 schema，本次四字段生产 schema 未做真实调用；JSON schema 不替代事实审查，parse_reply 仍保留原有缺字段兼容，因此不声称客户端能识别所有不遵守 schema 的服务。

未执行历史重筛、24 轮恢复、模型重启、阈值或配置修改。回滚需确认并保存当前文件后，从本节快照逐文件恢复上述四个文件，不恢复 DB、memory、settings。后续修改叠加时不得直接覆盖。

## 2026-11-04 授权后测试结果

用户明确同意运行临时库和合成测试。本节取代上文的未运行状态；历史记录保留。

| 脚本 | 结果 |
|---|---|
| tests/test_json_diagnostics.py | 通过；合法路径与容错兼容、非法转义、截断、错误类型及诊断不含响应正文的断言通过 |
| tests/test_hook_logging.py | 初次失败：新测试把 route_ranks 的序列化字符串误当字典；核对 retrieve.Result.ranks_of 后仅修改测试预期为 JSON 字符串，再运行通过 |
| tests/test_screen.py | 54/54 通过，包含新增会话边界与失败隔离用例 |
| tests/test_hardening.py | 21/21 通过 |
| tests/test_injection_limit.py | 22/22 通过 |
| tests/test_step3.py | 未运行；其中包含真实语料目录扫描，超出本次纯合成和临时库测试范围 |

test_screen.py 第 272 行既有测试字符串发出 invalid escape sequence 警告，未导致失败；未顺手修改。三份计数脚本共 97/97 通过，两个新脚本各自断言通过，不合并编造断言总数。

验证限度：没有启动模型服务，没有执行真实 hook、真实数据库写入或历史重筛；未验证生产端到端效果。会话切批和日志选择的离线回归已通过，格式诊断通过不代表历史 24 轮根因已确认或已恢复。未修改生产代码来迎合失败测试。


