# CHG-20261130-004：花期消息发送失败时保留输入框内容

- 日期：2026-11-30（Asia/Shanghai）
- 状态：已发布、已验收
- 需求来源与范围：用户明确要求为花期（`templates/chat.html` 网页端）修改消息发送失败处理并按照 `sakiglobal-deploy` 上线到 `https://hellosaki.com`、验收后提交推送 GitHub；不包含口袋版（`mini_tools/saki_pocket`）。
- 关联：`templates/chat.html`、`static/locales/ui.json`、`templates/guide/{zh-CN,ja,en}.html`、`CHANGELOG.md`、[发布回执](../../deploy/releases/saki-chat-send-failure-keep-input-20261130/receipt.md)

## 为什么改

此前花期聊天页的 `sendMessage()` 在确认消息落库前就先清空了 `#messageInput`、重置了输入框高度，并清除了待随消息保存的未修改翻译原文关联（`pendingUserTransSource`）；Agent `[STOP]` 和 `agentIsWaiting` 回复分支也在请求发出前直接清空输入框。一旦第一阶段落库失败（网络异常、返回 5xx/非 JSON、缺少 `user_id`、`returnToLatestMessages()` 失败）、前置表情抽取失败或 Agent 停止/回复请求失败，用户原本打好的文字就会丢失，只能重写。

## 改了什么

| 场景或条件 | 修改前 | 修改后 |
|---|---|---|
| 普通文本、含 `[表情]名` 或已翻译草稿第一阶段保存失败（单聊/群聊） | 发送前已清空 `#messageInput` 和 `pendingUserTransSource`，失败只显示 `[消息发送失败，请稍后重试]` | 推迟到 `POST /.../messages` 落库成功回调（`onPersist`）后再清空；失败时保留 `#messageInput` 内容、高度和未修改译文的原文关联，解锁发送按钮。若输入框仍是本次发送草稿，提示 `[消息发送失败，内容已保留在输入框，请稍后重试]` |
| 单聊保存未确认后直接重发 | 每次发送都会生成新的 `request_id` 并重新抽取随机表情 | 非 4xx 的单聊落库失败会缓存 `{draft, message, requestId}`；未改字直接重发时复用同一 `request_id` 与上次已抽取结果，利用后端 `delivery.receipts` 幂等去重且避免触发 HTTP 409。编辑输入、重新翻译、收到 4xx 错误或发送成功后均清除缓存 |
| 请求在途期间用户修改了输入框 | 返回后可能误清或覆盖 | 发送成功或失败均对比 `draftBeforeSend`，不会清空或覆盖用户在请求期间新编辑的内容；输入框已被修改时失败提示改为 `[消息发送失败，请稍后重试]` |
| 第二阶段角色回复生成失败（消息已落库） | 已落库消息保留在聊天记录，错误气泡提供“重试” | 保持不变：第一阶段落库成功后已清空输入框并清除译文关联，回复失败不会把已发送消息放回输入框，避免重复发送 |
| Agent `[STOP]` 与 `agentIsWaiting` 分支 | 请求前先清空输入框；`agentIsWaiting` 异常时强制写回 `trim()` 后的文本（可能破坏换行或覆盖后写内容，且 `web_action` 失败时也会写回） | `[STOP]` 仅在 `/api/agent/stop` 返回 `ok` 后清空；`agentIsWaiting` 仅在 `/api/agent/reply` 返回 `ok` 后清空，失败时保留原输入而不强行回写，若 `reply` 已落库而后续 `web_action` 失败也不恢复已保存内容 |
| 从语音输入切回文字输入（`setVoiceInputMode(false)`） | 未重新计算输入框高度 | 切回文字模式时调用 `autoResizeTextarea` 同步输入框高度 |

说明与边界：
- 3 参数调用 `sendChatContent(message, source, onPersist)`（用于图片编辑器 `SakiImageComposer` 和转账弹窗 `SakiTransferComposer`）默认行为保持不变，落库失败继续向上抛错交由弹窗自身保留内容并提示，并在 `clearDraft` 时顺带清理旧失败缓存。
- 本次不包含 `mini_tools/saki_pocket`（口袋版已有发送未确认保留输入与 `request_id` 机制）和广场试聊 `templates/square/trial_chat.html`（其现有实现已在确认 `response.ok` 后才清空输入框）。

## 影响与兼容

- 涉及文件：`templates/chat.html`、`static/locales/ui.json`、`templates/guide/zh-CN.html`、`templates/guide/ja.html`、`templates/guide/en.html`、`tests/test_chat_send_failure_input.cjs`、`tests/test_chat_poll_rendering.cjs`。
- 接口、提示词、数据库与迁移：不改动后端接口、提示词或 SQLite 结构；继续复用 `blueprints/chat.py` 现有 `POST /api/<char_id>/messages` 的 `request_id` 幂等机制。
- ADR 说明：本次属于 `templates/chat.html` 前端发送状态与清空时机的局部修复，复用既有后端幂等协议且无跨模块新约定或迁移代价，无需单独新建 ADR。

## 验收与结果

| 验收条件 | 验证方法或命令 | 实际结果与证据 |
|---|---|---|
| 单聊/群聊落库失败保留输入、高度、译文原文，重发幂等与在途编辑保护、二阶段失败不回填、Agent 分支及 3 参数弹窗兼容 | `node tests/test_chat_send_failure_input.cjs` | 通过：`PASS: send failure preserves input/height/translation source across single/group, retries safely with request_id, protects in-flight edits, keeps Phase 2 cleared, handles agent STOP/reply and 3-arg composers` |
| 聊天气泡分段、内联脚本语法与 `test_chat_poll_rendering.cjs` / `image_composer_browser.cjs` 切片边界 | `node tests/test_chat_bubble_splitting.cjs` 与 `vm.Script` 切片校验 | 通过：气泡分段用例与切片脚本均无语法/边界错误 |
| 全模板内联脚本编译与三语运行时 | `node tests/saki_ui_runtime.cjs` | 通过：`PASS 111 inline scripts compile; three-language runtime and regional crisis notices; interpolation preserves raw user content` |
| 其他无 Playwright 依赖前端脚本（Web Agent、图片配文、货币格式、系统提示注音） | `node --test tests/web_agent_frontend.cjs`、`node tests/image_composer.cjs`、`node tests/transfer_currency_format.cjs`、`node tests/test_system_prompt_furigana.cjs` | 全部通过（`web_agent_frontend.cjs` 3/3 通过，其余均退出码 0） |
| `ui.json` 合法性与三语 `/guide` 21 节结构/锚点/品牌词/新文案一致性 | 隔离 Python 解析校验脚本 | 通过：`PASS: ui.json valid; 3 guides have 21 parity sections, unique IDs, valid anchors, no legacy brand, updated #chat failure copy` |
| 三语 `/guide` 实际渲染、路由与公开导航回归（WSL 隔离） | `wsl --cd /mnt/d/program/KunigamiChat/SakiGlobal -- .venv/bin/python -m unittest discover -s tests -p test_saki_guide.py -v` | 通过：`Ran 1 test in 14.599s · OK` |
| Python 核心回归与安全边界测试（WSL 隔离） | `wsl --cd /mnt/d/program/KunigamiChat/SakiGlobal -- .venv/bin/python scripts/check_core.py` | 通过：`232 passed, 32 subtests passed in 19.63s`；`SecurityBoundaryTests`：`Ran 2 tests in 11.998s · OK` |
| 聊天发送/轮询并发与失败保留浏览器回归 | `KUNIGAMI_PLAYWRIGHT_MODULE=... node tests/test_chat_poll_rendering.cjs` | 通过：`PASS: private/group send-poll races, first message in empty chat, single bubble, real-ID translation/reload, duplicate-submit guard and failure paths` |
| 图片编辑器与转账/扩展面板浏览器回归 | `KUNIGAMI_PLAYWRIGHT_MODULE=... node tests/image_composer_browser.cjs` 与 `node tests/attachment_composers_browser.cjs` | 全部通过（覆盖单/群聊图片发送、翻译、失败重试与转账附言/取消/失败保留） |

说明与未验证范围：
- 上述三项 Playwright 浏览器回归通过环境变量 `KUNIGAMI_PLAYWRIGHT_MODULE=D:\program\KunigamiChat\KunigamiProject\node_modules\playwright` 复用本机已有的 Playwright 与本地缓存 Chromium（未在仓库额外安装依赖），均为合成接口夹具，未使用真实模型或线上服务，也未启动完整 `saki_local.py` 服务做人工实机点按或运行 `agent-test`。

## 使用文档与更新日志

- 中文指南：[templates/guide/zh-CN.html#chat](../../templates/guide/zh-CN.html#chat)
- 日文指南：[templates/guide/ja.html#chat](../../templates/guide/ja.html#chat)
- 英文指南：[templates/guide/en.html#chat](../../templates/guide/en.html#chat)
- `CHANGELOG.md`：`[Unreleased] - 未发布`

## 发布

- 是否涉及上线及当前授权范围：用户已明确授权按 `sakiglobal-deploy` 发布上线并提交推送 GitHub。
- 发布批次、时间（Asia/Shanghai）、文件清单与回执：批次 `saki-chat-send-failure-keep-input-20261130`，北京时间 `2026-11-30 16:24:17～16:24:33` 完成安装与服务就绪，`16:25:56` 完成公网独立核验；共纳入 7 个文件（`templates/chat.html`、`static/locales/ui.json`、`templates/guide/zh-CN.html`、`templates/guide/ja.html`、`templates/guide/en.html`、`CHANGELOG.md`、`docs/changes/CHG-20261130-004-chat-send-failure-keep-input.md`），详见 [发布回执](../../deploy/releases/saki-chat-send-failure-keep-input-20261130/receipt.md) 与 [发布清单](../../deploy/releases/saki-chat-send-failure-keep-input-20261130/manifest.json)。
- 备份、回滚方式与实际执行结果：备份位于服务器 `/var/backups/sakiglobal/saki-chat-send-failure-keep-input-20261130`；安装脚本内建异常自动恢复备份并删除新增文件、重启 `sakiglobal.service` 的回滚路径，本次安装退出码 0，未触发回滚。
- 线上功能、服务与三语指南验收结果：预检（`check-release.py`）及安装后（`check-release.py --installed`）均通过 232 项核心测试、32 项子测试、2 项安全边界测试与 7 文件 SHA-256 校验；线上 `probe.py` 隔离账号验证聊天页模板、三语提示与 `request_id` 幂等重放/冲突拦截通过（`PROBE_OK`）；`sakiglobal.service`、`sakiglobal-task.service`、`sakiglobal-agent.service` 均为 `active`（`RELEASE_OK`）；公网无登录请求验证 `https://hellosaki.com/login`、`https://hellosaki.com/static/locales/ui.json`（SHA-256 `905d3ef1001d5c07947deae6628cf6f0688837b6dc4b1b4908ef49b1d2c68b98`）及 `zh-CN` / `ja` / `en` 三语 `/guide#chat` 均返回 HTTP 200 且内容匹配。
