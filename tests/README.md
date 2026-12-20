# tests/ 里这些东西是干什么的

## 2026-11-04 当前分类修正

本节优先于历史数量与退出码说明。

- 离线回归：test_screen、test_hardening、test_injection_limit、test_hook_logging、test_json_diagnostics、test_dedup_guard、test_redaction、test_services、test_trigger_failure_log。使用临时库或mock，不连接真实模型。
- test_retrieval_baseline 需 embed，只读正式索引；退出0通过、1质量回归、2环境无效。
- probe_new_topics 为版本化定向诊断，只读正式索引，使用本地embed，不是盲测；结果差不自动改标签或阈值。
- probe_screen_live 需已启动qwen和embed；真实模型、合成对话、临时库，不执行自动排水。
- probe_dedup_semantics 使用本地embed，仍有两组同义重复漏判，退出1是已知未解决目标。
- test_step3 包含真实语料目录只读扫描，不属于纯合成回归；不要因为以test开头就批量执行所有脚本。

**先看这一页再动手。** 这里的文件分三类，用途完全不同，但命名上看不出来 ——
`test_` 开头的**不一定**是回归测试，历史原因，别被前缀骗了。

判据：**回归测试会 assert 并以退出码表态；实验与分析脚本只打印结论，永远退出 0。**

---

## A. 回归测试（改代码后必跑，共 5 个，**不需要任何服务**）

```powershell
python tests\test_step3.py       # 78 项：schema/迁移/索引/检索/渲染/触发词
python tests\test_always.py      # 34 项：always 档 → MEMORY.md 的边界
python tests\test_hardening.py   # 21 项：H1–H4（ngram 拉丁碎片、会话去重、路名次、empty/malformed）
python tests\test_transcript.py  # 27 项：jsonl → 纯文本轮次
python tests\test_screen.py      # 36 项：turns → 候选卡（含去重）
python tests\test_tier.py        # 35 项：档位升降级（用种子数据造"最近用过/很久没用"）
```

合计 **231 项**。全部用临时库/临时语料，**不碰 `data/mem.db`，不碰真实 memory 目录**。

> `test_tier.py` 必须用**种子数据**造 `injection_log` —— 真库里的注入日志是空的
> （hook 还没上电），不造的话这套规则要等几个月才第一次被执行。
> 时间一律相对今天算，不写死日期，否则过几个月测试自己就失效了。

> `test_screen.py` 里 `import llm` 只是为了拿 `JsonReply`，实际走的是 `StubClient` ——
> **不需要 llama-server**。

## B. 实验与探针（跑一次看结论，不 assert）

这些是"验一个假设"，不是"防一个回归"。**结论要写进 `docs/`，脚本留着可复现。**

| 脚本 | 要什么 | 它回答什么问题 |
|---|---|---|
| `probe_injection_live.py` | **起真实 claude 会话** | **上电验收**：注入到没到、模型读不读得到（`--global` 验全局配置） |
| `probe_repo_split.py` | 无 | **把记忆拆到两个语料根会改变什么**（临时目录模拟，不碰真实配置） |
| `test_cache_experiment.py` | **起真实 claude 会话** | 尾部附加的注入，到底动没动前缀缓存？（结论：不动，见 08 §10.1-T1） |
| `probe_hook_payload.py` | **起真实 claude 会话** | hook 的 stdin 里到底有哪些字段？（`session_id` 就是这么确认的） |
| `test_embed_compare.py` | 嵌入服务 | 两条嵌入路线（llama.cpp / onnxruntime）的向量等价吗？（不等价，见 08 §5-D7） |
| `test_embed_variants.py` | 嵌入服务 | "嵌什么文本"对召回的影响（文件名 + description 胜出，见 08 §5-D6） |
| `test_embed_calibrate.py` | 嵌入服务 | 向量阈值定在哪 |
| `test_embed_routeA.py` | 嵌入服务 | 路线 A 的单查询延迟与批量表现 |
| `probe_qwen_thinking.py` | 模型服务 | Qwen 的 thinking 开关对输出的影响（结论：必须关，见 §5-D9） |
| `test_tfidf.py` | 无 | TF-IDF 兜底的可分离性与性能（见 §5-D9） |
| `test_trigger_quality.py` | 无 | 自动生成的触发词，在真实口语查询下的命中率 |
| `probe_trigger_fanout.py` | 无 | 触发词撞车率：一个候选词会命中多少个文件？ |
| `probe_determinism.py` | 模型服务 | 同一输入多次跑，输出是否逐字节相同 |

**起真实 claude 会话的那两个会花云端 token**，跑之前想清楚。它们用 `--settings` 临时挂载，
不动全局配置。

## C. 数据分析脚本（离线，读 DB 和日志，无外部依赖）

**2026-09-15 那轮「跨批去重阈值校准」的完整链条**（结论见 08 §17-D31）。
留着是因为**下次语料变了、要重校时，照着跑一遍就行**，不用重写：

| 顺序 | 脚本 | 做什么 |
|---|---|---|
| 1 | `analyze_dedup.py` | 从 `logs/screen.log` 抠出分数分布（判重 vs 差一点） |
| 2 | `analyze_dedup_signals.py` | 把 topic / full 两条信号**分开**看 —— 合并会掩盖问题 |
| 3 | `analyze_dedup_pairs.py` | 按 DB 精确重算每一对，列出"误判嫌疑犯" |
| 4 | `analyze_dedup_fix.py` | 试「改成与」和「去通用词」两种修法，看哪种挡得住误判 |
| 5 | `analyze_dedup_grid.py` | 阈值网格扫描，找不误伤也不放过的那组 |
| 6 | `analyze_rededup_sample.py` | 重算后抽样，看新的指向关系像不像"同一件事" |
| 7 | `analyze_dedup_vectors.py` | **收尾复核**：用稠密向量重测同一批标注样本（要嵌入服务） |

**第 7 步推翻了自己前 6 步的结论**，值得记住：

前 5 步是拿 **8 个人工样本**做的网格扫描，得出「与」规则"全对"。
第 7 步扩到 **12 个样本 + 稠密向量**一测，发现两条 2-gram 信号**根本分不开**：

| 判据 | 真重复最低 | 无关最高 | |
|---|---|---|---|
| 向量余弦 | 0.700 | 0.662 | ✅ 分得开 |
| `topic` 重叠 | 0.167 | 0.800 | ❌ **反的**（误判比重叠还高） |
| `full` Jaccard | 0.067 | 0.100 | ❌ 重叠 |

**这正是 08 §5-D6 记过的坑：小样本会给出方向相反的结论。** 在那份文档里它是教训，
在这里它又发生了一次 —— 所以这条链的第 7 步不是可选的收尾，是**必须做的复核**。

配套的**落盘脚本**在 `src/rededup.py`（重算全库 `duplicate_of`），不在这里 ——
它会改库，不该跟只读分析混在一起。

**它同时是换判据的撤回界面**（08 §19）：

```powershell
python src\rededup.py --compare              # 两种判据各跑一遍看分歧 —— 提交前先看这个
python src\rededup.py --method ngram         # 不改配置跑一次旧的判据
python src\rededup.py                        # 按 config.toml 的判据重算（幂等，可反复跑）
```

`--compare` 比备份更有用：**备份是事后补救，它是事前判断**。

---

## 约定

1. **新增实验就新增脚本，别把结论只留在对话里。** 被推翻的结论也要留 ——
   `docs/08-interface-plan.md` 的偏差记录里，每条都保留原文 + 推翻它的证据。
2. **临时脚本不外置。** 分析类的东西宁可多留一个文件，也别塞进 `%TEMP%` ——
   下一个人（或下一个会话）根本找不到。
3. **回归测试不许依赖服务。** 一旦依赖，它就变成"有时能跑"的东西，等于没有。
   要模型就上桩（见 `test_screen.py` 的 `StubClient`）。
4. 跑完的临时库自己清理（`data/_*.db`）。**别在 `tests/` 里留产物。**
