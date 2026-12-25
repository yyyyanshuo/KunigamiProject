# CHG-20261225-010：统一线路 API Base URL 规范化、实时请求地址预览与拉取模型列表

- 日期：2026-12-25（Asia/Shanghai）
- 状态：已发布、已验收（批次 `saki-route-url-models-20261225`，验收后在仓库补记状态）
- 需求来源与范围：用户要求排查线路 API Base URL 是否需要包含 `/v1` 及路径拼接问题，并核查 `3761120772@qq.com` 案例；随后批准一起实现 URL 规范化统一收口、前端地址预览、「获取模型列表」按钮，以及移除自填写线路的“推荐”误导标记，并仅在本地完成验收和展示前端效果。
- 关联：[线路与模型设置说明](../../MODEL_SETTINGS_ZH.md)、[协作规范](../../CONTRIBUTING.md)

## 为什么改

1. 自填写线路在 `openai_chat`、`openai_responses`、`anthropic` 协议下不补 `/v1`，仅填裸域名时会遗漏 `/v1`；粘贴完整终端地址会重复拼接路径；`validate_base_url()` 未做首尾空白剥离与路径重复斜杠折叠，且与 `core/public_https.py` 校验存在细微不一致。
2. `Gemini` 协议下 `build_request()` 先判 `endswith(('/v1beta', '/v1'))` 再 `rstrip('/')`，且前端占位符固定为 `https://api.example.com/v1`，误导用户在 `oa.api2d.net` 等同时兼容多协议的中转上填入 `/v1` 而跳过 `/v1beta` 触发 403/404。
3. 官方与遗留调用路径存在 4 处分散拼接（`model_provider.py` 的对话/生图、`ai_client.py`、`forum.py`），缺少统一解析入口。
4. 自填写线路沿用 Gemini 官方推荐标记（如 `gemini-3.8-flash · 推荐`），容易导致中转站用户误选不支持的模型触发 403；同时缺少在线拉取可用模型列表的入口。

## 改了什么

| 场景或条件 | 修改前 | 修改后 |
|---|---|---|
| `validate_base_url()` 与迁移镜像 `valid_base_url()` | 未 `.strip()`、未折叠路径中重复 `/`、未拦截空用户名 `https://@host` / `\\` / 控制字符 / netloc `%` / `port == 0` | 统一清洗首尾空白、折叠重复 `/`、去尾 `/`；安全校验与 `core/public_https.py` 对齐，保留 Unicode/IDN 域名 |
| 自填写裸域名（如 `https://example.com`） | OpenAI/Claude 遗漏 `/v1`；Gemini 补 `/v1beta` | OpenAI/Claude 自动补 `/v1`（含对话、生图、模型列表）；Gemini 自动补 `/v1beta` |
| 自填写带 `/v1` 或自定义前缀（如 `/api/v3`、`/v1beta/openai`、`/proxy`） | 直接拼后缀 | 保留原前缀并直接拼后缀，不强插 `/v1`；折叠多余斜杠 |
| 自填写粘贴完整终端地址（如 `.../v1/chat/completions` 或 `https://api.perplexity.ai/chat/completions`） | 重复拼接 | 直通不重复拼接；生图/拉取模型剥离终端后缀后沿用前缀，不强插 `/v1` |
| Gemini 协议 `/v1/`、`/v1beta/`、`/v1alpha/`、`/v1beta/models/` | `build_request()` 直接调用时可能重复版本段；前端占位符固定 `/v1` 且无提示 | 统一由 `resolve_endpoint_url()` 先清洗再按完整路径段识别；前端动态切换 placeholder、实时提示 `/v1` 跳过 `/v1beta` 的风险 |
| 官方线路（`deepseek`、`gemini`、`openai`、`anthropic`、`xai`） | 分散在多处硬编码拼接 | 全部收口到 `resolve_endpoint_url()`，官方地址与现有行为完全保持一致（如 DeepSeek 仍为 `https://api.deepseek.com/chat/completions`） |
| 遗留路径 `ai_client.call_gemini` / `call_openrouter`、`forum.stream_gemini_chunks` / `stream_openrouter_chunks` | 各自字符串拼接（尾斜杠易出 `//`、模型名未转义） | 全部复用 `resolve_endpoint_url()` 并对 Gemini `key` 做 `quote` |
| 前端地址预览与安全确认弹窗 | 只展示用户输入原文，不监听协议切换 | 监听 URL `input` 与协议 `change`，实时展示解析后的「实际请求地址」；确认弹窗展示解析后地址（保留原前缀子串） |
| 获取模型列表（`POST /api/system_config/models`） | 无 | 新增登录 + 同源请求头校验接口与前端按钮，支持草稿 Key（仅内存使用、不落盘不写日志）和已保存 Key；`custom` 强制走 `public_https` 防 SSRF；Gemini 支持 `nextPageToken` 分页（最多 5 页，上限 500 个）；失败不计入熔断且不阻断手动填写和保存；本地离线模式返回确定性 mock |
| 自填写线路推荐标记 | 沿用 Gemini 官方 `· 推荐` 与「恢复推荐值」按钮 | 自填写线路不再显示 `· 推荐` 和「恢复推荐值」，避免误选上游不支持的模型 |

边界与不包含项：
- 不在保存时自动向 `custom.base_url` 写入 `/v1`，避免切换协议污染。
- 不做运行时 404 自动回退重试，避免掩盖 `model_not_found`。
- 不修改现有用户的 `api_settings.json` 与加密凭证。
- 熔断弹窗归属提示优化（如 `summary` 失败时仍显示 `chat` 模型名）不在本次范围内。

## 影响与兼容

- 修改模块：`core/model_settings.py`、`services/migration_engine.py`、`services/model_provider.py`、`services/ai_client.py`、`blueprints/forum.py`、`app.py`、`templates/model_settings.html`、`static/model-settings.js`、`static/model-settings.css`、`static/locales/ui.json`。
- 新增接口：`POST /api/system_config/models`（需登录与 `X-Requested-With: XMLHttpRequest`），路由总数由 270 增至 271。
- 存储与迁移：无数据库或文件 schema 变更，无需迁移现有用户配置。
- 权限与安全：官方线路不可被请求体篡改 host/protocol；自定义线路走 `validate_base_url()` 与 `public_https.open_response()`，响应大小与条数受限，不回显密钥或上游错误原文。

## 验收与结果

| 验收条件 | 验证方法或命令 | 实际结果与证据 |
|---|---|---|
| URL 校验、解析矩阵、生图与遗留路径、模型列表接口、路由注册与公网边界 | WSL 隔离临时数据目录运行 `scripts/check_core.py`（含 `test_saki_model_settings.py`、`test_routes.py`、`test_public_https.py` 及 `SecurityBoundaryTests`） | 通过：306 passed, 37 subtests passed（25.08s）；`SecurityBoundaryTests` 2 tests OK（15.192s） |
| 凭证加密存储与迁移安全 | WSL 隔离临时数据目录运行 `tests/test_credential_security.py` | 通过：7 passed（1.12s） |
| 三语使用文档渲染、锚点与模型 ID 一致性 | WSL 无预加载 `core.runtime` 下运行 `python -m unittest discover -s tests -p test_saki_guide.py -v` | 通过：1 test OK（8.221s，`test_locales_public_navigation_and_password_recovery`） |
| 前端实时预览、协议切换、Gemini `/v1` 警告、获取模型列表、三语零中文泄漏、窄屏布局 | 隔离本地服务 + Playwright 运行 `tests/test_api_settings_frontend.cjs`（测试账号初始 `active_route='gemini'`） | 通过：3 locales × 5 routes 全项断言 PASS（含动态预览、协议切换、Gemini `/v1` 警告、无 `· 推荐`/`.model-reset`、拉取模型与取消丢弃） |
| 前端视觉预览与保存确认弹窗 | 隔离本地服务 + Playwright 运行 `preview_ui.cjs` 并逐张检查 PNG | 通过：`saveApiConfig` 确认弹窗包含 `https://synthetic-relay.invalid/v1/chat/completions`；`preview-mobile-custom-bare.png`、`preview-mobile-gemini-v1-warning.png`、`preview-desktop-custom-prefix.png` 均无重叠、无溢出、提示清晰 |

测试限制与无关既有失败说明：
- 本地验证使用离线模拟模式（`SAKI_LOCAL_TEST=true`）与合成账号，不发起真实外部模型调用。
- `tests/saki_privacy_browser.cjs` 在既有 `/api/square/upload` 用例上返回 HTTP 400（fixture 名称 `'Synthetic privacy trial'` 超出既有 10 全角字符限制）；`tests/test_environment_configuration.py::test_template_covers_runtime_and_dynamic_names` 存在既有 `.env.example` 缺项（`MIGRATION_*`、`ANNUAL_REPORT_*`、`SAKI_HOST`、`SAKI_AGENT_API_URL`）。两者均与本次改动无关，按 [协作规范](../../CONTRIBUTING.md) 未做修改。

## 使用文档与更新日志

- 中文指南：[templates/guide/zh-CN.html](../../templates/guide/zh-CN.html#models)（`#models`）
- 日文指南：[templates/guide/ja.html](../../templates/guide/ja.html#models)（`#models`）
- 英文指南：[templates/guide/en.html](../../templates/guide/en.html#models)（`#models`）
- `CHANGELOG.md`：`2026-12-25 - saki-route-url-models-20261225` 已链接本记录

## 发布

- 是否涉及上线及当前授权范围：是；用户明确要求上线并推送 GitHub。生产发布本批 15 个文件（后端、前端、多语言、三语指南、更新日志与变更记录），测试与本地脚本不上传生产。
- 发布批次、时间（Asia/Shanghai）、文件清单与回执：`saki-route-url-models-20261225`，完成时间 **2026-12-25 23:10:24**（Asia/Shanghai），文件摘要与完整验收证据见 [receipt.md](../../deploy/releases/saki-route-url-models-20261225/receipt.md)。
- 备份、回滚方式与实际执行结果：安装前备份至 `/var/backups/sakiglobal/saki-route-url-models-20261225`，采用同目录原子替换，失败自动恢复备份并删除本批新增文件后重启服务；本次未触发回滚。
- 线上功能、服务与三语指南验收结果：`deploy/check-release.py`（发布前与 `--installed`）均通过，4 项服务均为 `active`，生产机隔离探针 `PROBE_OK`，29 个既有账号配置与 21 份加密凭证 `0 changed`；公网 `/login` 200、未登录 `POST /api/system_config/models` 401、`model-settings.js` 新逻辑及中/日/英 `/guide#models` 新说明均验证通过。
