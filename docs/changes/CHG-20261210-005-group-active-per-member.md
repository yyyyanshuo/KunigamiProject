# CHG-20261210-005：群聊主动消息按成员计时并增加两档频率

- 日期：2026-12-10（Asia/Shanghai）
- 状态：已实现、已发布（2026-12-10）
- 需求来源与范围：用户要求群聊主动消息按“每位成员距自己上次在群里发言的时间”判断，触发该成员开启话题，并为群聊增加频率设置；频率交互参照角色 memory 页面的两档模式。实现、定向测试、核心回归、浏览器验证和线上发布均已完成。
- 关联：接续 Kimi 已完成的同题改动；未新建 ADR。相关测试为 `tests/test_group_active_messaging.py`、`tests/test_heartbeat_databases.py`、`tests/test_voice_call_active_messaging.py`。

## 为什么改

原逻辑用“群里最后一条角色消息”作为全群统一基准，再由后台随机挑选一位成员发起主动消息。只要任何一位成员刚说过话，所有成员的沉默计时都会被重置，无法表达“某位成员自己很久没开口”，也无法让状态最久未发言的成员发起话题。同时群聊没有独立频率，无法按群调整主动消息的密度。初版频率控件紧贴在“主动消息”开关下方，用户反馈过于拥挤，因此改为独立折叠行：折叠时保持固定行高，展开后才显示可操作控件。

2026-12-10 上线后追加修正：手机端频率行曾被脚本同步为“主动消息”行的高度，在 390px 视口变成 87.6px，与设计意图不符；标题前也缺少与其它设置行一致的 emoji。现改为频率行保持自身固定高度，不再读取或跟随主动消息行；标题前增加 ⏱️。同时补齐保存成功后立即刷新折叠摘要，避免摘要滞后到下次刷新。

## 改了什么

| 场景或条件 | 修改前 | 修改后 |
|---|---|---|
| 群聊主动消息触发基准 | 全群最后一条角色消息；最近通话结束时间也会重置计时 | 分别查询每位角色成员本人在该群最后一条消息；其他成员发言不重置该成员计时 |
| 发起人 | 条件满足后随机选一位成员 | 对每位成员独立判断，由通过判断的成员发起；同一群同一轮只随机选一位，避免连续开多个话题 |
| 概率 | `min(1, 0.005 × 全群沉默分钟数)` | `min(1, 0.005 × 本人沉默分钟数 × active_frequency)`；仍要求本人沉默至少 10 分钟 |
| 从未发言的成员 | 全群无角色发言时跳过 | 该成员无发言记录时按已沉默 30 天处理，正常参与概率判断；频率为 0 时仍不触发 |
| 频率设置 | 无 | 群聊记忆页新增独立“主动消息频率”折叠行；折叠时保持自身固定高度（桌面与移动端均约 70px，不跟随“主动消息”行），标题带 ⏱️，只显示当前倍率；展开后才显示 0～1（步长 0.01）/ 1～20（步长 0.1）两档控件，默认 1；0 等同不再触发 |
| 保存后摘要 | 折叠摘要停留在上一次成功值，刷新后才更新 | 保存成功后立即刷新折叠摘要 |
| 开关与频率 | 无频率可保留 | 关闭主动消息保留频率值，重新开启继续使用；切换档位时越界值自动收敛并保存 |
| 指定发起人 | `trigger_group_active_chat` 第一轮随机选首位发言人 | 接受 `initiator_id`，首轮强制由该成员先说；后续接话与多轮机制不变 |
| 主动消息提示词 | “群里很久没人说话” | “你有一阵子没在群里发言了”，三语同步；只用于整次主动消息的第一条 |

频率只影响成员主动开启话题，不影响用户发消息后的正常回复、主动话题后的自然接话，也不影响单聊“情绪指数”。旧群没有 `active_frequency` 时按 1 处理，无需迁移历史数据。从未在群内发过言的成员按 30 天未发言处理，不会因为缺少历史记录被跳过；空群仍不会触发。`update_meta` 只接受有限数值且范围为 0～20，布尔值、字符串、NaN、越界值返回 400 且不覆盖原配置。新建群的两个入口显式写入默认值 1。

不包含：群成员增删、单聊主动消息规则、通话保护、冻结与熔断逻辑；这些路径保持原状。群聊沉默时间也不再被最近一次通话结束时间重置。

## 影响与兼容

- 页面：`templates/group_memory.html` 增加独立折叠频率行、两档切换、滑杆和数值输入；折叠时隐藏控件并显示当前倍率，展开后才可调节；`static/locales/ui.json` 增加中、日、英文案。
- 接口：`blueprints/group.py` 的群配置增加 `active_frequency` 并校验；`app.py` 的 `trigger_group_active_chat()` 增加必填关键字参数 `initiator_id`，由群聊调度器传入指定成员。
- 调度：`memory_jobs.py` 增加按成员查询最后发言时间的 helper，并把群级判断改为成员级判断。
- 存储：不新增表、不改 `messages` 结构；直接按 `messages.role = 角色 ID` 查询。旧群配置缺字段时回退 1。
- 提示词：群聊主动消息开场白改为“你有一阵子没在群里发言了”，中、日、英一致；不改变其他群聊提示词。
- 兼容：群聊调度器始终传入 `initiator_id`，其他单聊主动消息和通话路径不调用该函数；相关测试保持通过。

## 验收与结果

| 验收条件 | 验证方法或命令 | 实际结果与证据 |
|---|---|---|
| 成员独立计时，其他成员发言不影响目标成员 | `tests/test_group_active_messaging.py` 中的成员级调度用例 | 通过 |
| 目标成员最近发言不足 10 分钟时跳过 | 同上 | 通过 |
| 最终写入的首条消息属于指定成员 | `test_group_active_generation_starts_with_selected_member` | 通过 |
| 多位成员同时满足时每群每轮最多触发一次 | 调度用例断言只调用一次并只选一位 | 通过 |
| 频率影响概率，默认及旧配置按 1 处理 | 概率与配置回退用例 | 通过 |
| 从未发言成员按长期沉默处理 | 空历史成员、频率 0、空群用例 | 通过：空历史成员按 30 天沉默参与判断并触发；频率 0 不触发；空群不触发 |
| 非法频率不落库，数据库异常被隔离 | `blueprints/group.py` API 用例、坏库/空群用例 | 通过 |
| 回归单聊主动消息、通话保护、熔断和新建群默认关闭 | 定向三文件与 `scripts/check_core.py` | 通过：定向 33 passed；核心 235 passed + 32 subtests |
| 页面初始折叠、固定行高、展开后才可调节 | 隔离数据根 + Chromium 实际测量行高与控件可见性 | 通过：768 视口主动消息/频率/置顶三行均 70px；390 视口主动消息 87.6px，频率与置顶均 70px，频率行不再跟随主动消息行；标题含 ⏱️；折叠时 `aria-expanded=false`、面板隐藏、滑杆不可见；展开后滑杆和数值输入可见 |
| 页面保存、刷新回显、摘要同步、两档切换与值收敛 | 同上 | 通过：5.5 保存后折叠摘要立即更新为 5.5，刷新仍为 5.5 并恢复折叠；0～1 档收敛为 1；1～20 档设 12.5 后显示“已保存” |
| 三语指南实际渲染与锚点 | 本地服务访问 `/guide`，检查 `#groups`、`#character-state` | 通过：三种语言均显示成员独立计时、两档频率和检查非定时发送 |
| 折叠摘要三语显示 | 切换账号语言后检查群页频率行 | 通过：zh-CN“⏱️ 主动消息频率 / 当前 5.5× · 展开后调节”、en“⏱️ Proactive message frequency / Current 5.5× · Expand to adjust”、ja“⏱️ 自発的メッセージの頻度 / 現在 5.5× · 展開して調整” |

定向与核心测试在 WSL Ubuntu-D 中使用 `/tmp/saki-grp-*` 隔离数据根和合成账号，未调用真实模型或真实用户数据。最终浏览器验证使用 Windows 本地隔离数据根 `.local-data/shot-group-ui`、端口 5099 和合成群；截图见 `artifacts/group-active-frequency-collapsed.png`、`artifacts/group-active-frequency-expanded.png`、`artifacts/group-active-frequency-mobile-collapsed.png`，测量结果见 `artifacts/group-active-frequency-ui-check.json`。`agent-test` 的 12 项单元测试在本机用外部 Playwright 模块运行通过；线上发布检查与结果见下节。

## 使用文档与更新日志

- 中文指南：`templates/guide/zh-CN.html`「7. 配置群聊并聊天」的 `#groups` 第 4 步、notice 后的“群聊主动消息”段落，以及 `#character-state` 的「情绪指数」说明。
- 日文指南：`templates/guide/ja.html` 的 `#groups` 与 `#character-state` 同章节。
- 英文指南：`templates/guide/en.html` 的 `#groups` 与 `#character-state` 同章节。
- `CHANGELOG.md`：`[Unreleased]` 顶部新增条目。
- 本次追加的固定行高、⏱️ 与摘要即时刷新不改变操作步骤，三语指南无需改文案；“点击一行展开设置”的既有说明仍准确。

## 发布

- 是否涉及上线及当前授权范围：涉及；用户已授权上线并推送至 GitHub。
- 发布批次：`saki-group-active-members-20261210`，共 10 个安装文件；安装前后摘要见 `deploy/releases/saki-group-active-members-20261210/manifest.json`，回执见同目录 `receipt.md`。
- 预检：`deploy/check-release.py` 第二次运行 `235 passed + 32 subtests`，并输出 `PASS: offline core regression, payload and production hashes (10 files)`。第一次运行有 1 项 `test_qq_music_shares.py` 因 401 登录失败，该用例单独运行通过，判定为顺序相关的既有 flake，与本改动无关。
- 备份：`/var/backups/sakiglobal/saki-group-active-members-20261210`，保存安装前 9 个既有文件及清单；本次新增的变更记录已标记为安装前不存在。
- 安装：第一次安装单元在 18:01 于生产探针失败，原因是探针用 `ast.literal_eval` 读取 `GROUP_NEVER_SPOKEN_MINUTES = 24 * 60 * 30` 时无法处理 `BinOp`；安装脚本按清单自动回滚，线上 9 个文件恢复为安装前哈希。修正探针支持常量算术后，第二次安装单元于 18:04 输出 `PASS group member timing, never-spoken fallback, collapsible frequency UI and three guides` 和 `RELEASE_OK`。
- 安装后复核：`app.py` 35aba13…、`blueprints/group.py` a131bd2…、`memory_jobs.py` e534731…、`templates/group_memory.html` c47174a…、`static/locales/ui.json` d732642…、三份指南 72c21ab…/78bdc0e…/80373b2…、`CHANGELOG.md` 05bab3e…，均与清单 `after` 一致；`sakiglobal.service`、`sakiglobal-task.service`、`sakiglobal-agent.service` 均为 `active`。
- 线上验收：登录页 HTTP 200；生产探针通过成员独立计时、从未发言回退、折叠频率 UI、接口校验和三语指南检查；公网 `/guide` 以 `zh-CN`、`ja`、`en` 请求时，`#groups` 均包含折叠频率说明，页面 `lang` 正确。
- 回滚方式：用备份目录覆盖 `/var/www/sakiglobal/` 对应文件并删除本次新增的 `docs/changes/CHG-20261210-005-group-active-per-member.md`，然后重启 `sakiglobal.service` 与 `sakiglobal-task.service`。
- 追加发布（2026-12-10 18:25）：批次 `saki-group-frequency-row-20261210`，仅安装 `templates/group_memory.html`；安装前 SHA-256 `c47174a…`，安装后 `9bc8b0cd…`。预检与安装后复核均为 `PASS: offline core regression, payload and production hashes (1 files)`；生产探针输出 `PASS group frequency row fixed height, emoji and immediate summary refresh`。浏览器复测：768 视口三行均 70px；390 视口主动消息 87.6px、频率与置顶 70px；5.5 保存后摘要即时更新并在刷新后保持。回执见 `deploy/releases/saki-group-frequency-row-20261210/receipt.md`。
