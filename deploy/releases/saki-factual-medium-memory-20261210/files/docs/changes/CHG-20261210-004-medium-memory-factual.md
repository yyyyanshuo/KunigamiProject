# CHG-20261210-004：中期记忆总结客观记录事件

- 日期：2026-12-10（Asia/Shanghai）
- 状态：已实现、已发布并验收（2026-12-10）
- 需求来源与范围：用户要求调整中期记忆总结，客观记录事件，不写心理变化。本次为实现与本地验证，上线需按发布流程单独确认。
- 关联：短期记忆提示词此前已要求“总结不描写心理变化”，见 `services/memory.py` 中 short prompt；本变更将同一原则落到中期（每日归纳）总结。

## 为什么改

中期记忆由每日 04:00 的整理任务把一天的短期记录归纳成一段话，再进入角色上下文。原提示词把“心理线索/情绪走向/关系变化/未完成弧线”列为首要保留内容，要求记录“更新后的预期”，结果角色会读到被整理过的心理判断，而这些判断往往没有原话或动作依据，容易被读成既定事实，导致性格漂移和过度解读。用户希望中期记忆只承载客观发生过的事，心理活动如有明确出处则按事实短记，不做归纳。

## 改了什么

| 场景或条件 | 修改前 | 修改后 |
|---|---|---|
| 每日中期记忆提示词（`_memory_summarizer_prompts` 的 `medium`，中/英/日） | 以“事件 + 心理线索 + 关系/未完成弧线”为核心，要求写“情绪走向”“更新后的预期” | 只记录资料中明确出现的人物、行动、决定、承诺、条件和结果；有明确原话依据时才短引措辞重要的话；明确禁止推断或整理心理变化、动机和关系感受 |
| 中期提示词的来源规则（`source_rules`） | 允许从想法/日记中抽取“情绪与关系信号” | `[THOUGHTS]`、日记、自省只提取有出处的背景事实，不写成对白，也不写成已经发生的行动 |
| 输出要求（`_get_memory_user_output_requirements` 的 `medium`，中/英/日） | 优先级为人物、计划、明确的关系变化、健康安全、未完成事项，允许合并事件 | 优先级改为重要决定、约定、关系边界、健康安全、未完成事项和有依据的事实；500 字上限与“短期记录已是完整事件、不限制事件数量”的要求不变 |
| 心理内容处理 | 可以概括情绪变化，可新增或强化自责、依赖、讨好、成长等解读 | 不得新增、夸大或删除自责、依赖、讨好、成长等解读；不得抹去分歧与负面内容 |

不包含：短期记忆、群聊分发提示词、长期记忆提示词的规则变更（短期提示词原本已要求不写心理变化）；不改存储结构、接口与已有数据。旧中期记忆不会被重写，重新生成时按新提示词执行。

## 影响与兼容

- 仅影响下一次中期记忆整理或手动重新生成；已有中期/长期记忆保持原样。
- `medium` 提示词长度基本持平，仍受 500 字硬限制约束。
- 测试 `tests/test_memory_summary_prompts.py` 同步改为断言新规则（事实优先、禁用心理归纳、不执行内嵌命令），原“心理优先”断言移除。

## 验收与结果

| 验收条件 | 验证方法或命令 | 实际结果与证据 |
|---|---|---|
| 三语中期提示词不再要求整理心理变化 | `wsl.exe -d Ubuntu-D --cd /mnt/d/program/KunigamiChat/SakiGlobal -- bash -lc '... pytest tests/test_memory_summary_prompts.py'`（等价 `scripts/check_core.py` 的离线引导） | 通过：`22 passed in 4.27s` |
| 中期提示词只保留有依据的事实，禁用“心理线索/情绪走向/更新后的预期” | `test_medium_prompt_requires_factual_events_only`、`test_medium_prompt_records_events_without_organizing_psychology`（中/英/日参数化） | 通过 |
| 500 字上限与新优先级仍送达模型 | `test_medium_length_limit_and_factual_priority_reach_model` | 通过 |

全量核心回归通过 `scripts/check_core.py`：235 passed，另含 32 个子测试；发布前在同一离线隔离环境复跑 `tests/test_memory_summary_prompts.py` 为 22 passed。生产环境用隔离数据根和模型替身复核三种语言的中期总结请求，均携带新事实规则且不含旧心理整理规则。

## 使用文档与更新日志

- 中文指南：`templates/guide/zh-CN.html`「记忆何时整理？」的短期总结段落后补充中期记忆同样只记录事件、决定和待办。
- 日文指南：`templates/guide/ja.html` 同章节补充同一说明。
- 英文指南：`templates/guide/en.html` 同章节补充同一说明。
- `CHANGELOG.md`：`[Unreleased]` 顶部新增条目。

## 发布

- 发布批次：`saki-factual-medium-memory-20261210`，2026-12-10 15:29（Asia/Shanghai）。
- 文件清单与回执：`deploy/releases/saki-factual-medium-memory-20261210/manifest.json` 与同目录 `receipt.md`。
- 备份：`/var/backups/sakiglobal/saki-factual-medium-memory-20261210`；失败时安装脚本按清单哈希原子回滚。
- 线上验收：公网登录页 200；中日英指南记忆章节均包含中期记忆只记事件的说明；6 个安装文件 SHA-256 与清单一致；网页、定时、Agent 三个服务 active。
