# CHG-20261216-001：新增 Gemini 4 Neon 模型选项

- 日期：2026-12-16（Asia/Shanghai）
- 状态：已发布、已验收
- 需求来源与范围：2026-12-16 用户请求新增 Gemini 4 Neon，经对比官方定位与价格后确认放入 `Pro · 能力优先` 档并直接上线、推送。
- 关联：[CHG-20261215-009](../changes/CHG-20261215-009-remove-gemini-4-argon.md)、[MODEL_SETTINGS_ZH.md](../../MODEL_SETTINGS_ZH.md)、[发布回执](../../deploy/releases/saki-add-neon-20261216/receipt.md)

## 为什么改

Google Gemini API 提供稳定版模型 `gemini-4-neon`（Gemini 4 Neon），定位为具备前沿能力且端到端完成较快的多模态模型（标准定价输入 \$3.00 / 输出 \$15.00 每百万 token，高于 `gemini-4-hydrogen` 的 \$1.50 / \$7.50，无免费额度，默认思考级别为 `high`）。在下线 `gemini-4-argon` 后，将其归入 `Pro · 能力优先` 档可补充比 `gemini-4-carbon` 更快、成本略低的 Pro 选择，同时避免放在 `Flash · 均衡` 导致高频任务误选。

## 改了什么

| 场景或条件 | 修改前 | 修改后 |
|---|---|---|
| 模型推荐目录（`core/model_catalog.py`） | Gemini 列表的 `Pro · 能力优先` 仅含 `gemini-3.1-pro-preview` 与 `gemini-4-carbon` | 新增 `gemini-4-neon`（显示名 `Gemini 4 Neon`，`group` 为 `Pro · 能力优先`，能力 `["text", "vision"]`） |
| 多语言 UI 词条（`static/locales/ui.json`） | 无 `"Gemini 4 Neon"` 词条 | 新增 `"Gemini 4 Neon"` 三语词条 |
| 三语使用指南 `#models` 章节 | Pro 分类仅说明 `gemini-4-carbon` | 三语均更新为说明 `gemini-4-carbon` 与 `gemini-4-neon` 归入 Pro |
| 文档与测试 | `MODEL_SETTINGS_ZH.md` 与测试未涵盖 `gemini-4-neon` | 同步更新文档与单元测试 / 指南渲染 / 前端配置校验用例 |

本次不改变任何任务的默认推荐值（聊天与通话仍默认 `gemini-3.8-flash`，记忆仍默认 `gemini-3-flash-preview`，生图仍默认 `gemini-nano-banana-2.1`），也不改写已保存的用户配置。

## 影响与兼容

- 页面与配置：个人主页「线路与模型设置」的 Gemini 下拉列表在 `Pro · 能力优先` 分组下新增 `Gemini 4 Neon`（`gemini-4-neon`）；所有已保存的用户模型选择与自定义 ID 保持不变。
- 权限、存储、提示词、API 协议与数据结构：无变更，沿用既有 Gemini 官方协议，无需数据迁移或另立 ADR。

## 验收与结果

| 验收条件 | 验证方法或命令 | 实际结果与证据 |
|---|---|---|
| 模型目录、词条与离线核心回归 | `.venv/bin/python scripts/check_core.py` | 通过（246 passed, 32 subtests passed；`SecurityBoundaryTests` 2 tests OK；含 `test_saki_model_settings.py` 对 `gemini-4-neon` 分组与选项校验） |
| 三语使用指南渲染与 `#models` 内容核对 | `.venv/bin/python -m unittest discover -s tests -p test_saki_guide.py -v` | 通过（Ran 1 test in 20.488s, OK；zh-CN / en / ja 均含 `gemini-4-neon` 与 `gemini-4-carbon`） |
| 前端配置脚本语法校验 | `node --check tests/test_api_settings_frontend.cjs` | 通过（exit code 0） |
| 线上发布包与基线校验 | `.venv/bin/python deploy/check-release.py` | 通过（246 passed, 32 subtests passed；2 tests OK；7 个文件与线上基线哈希一致） |
| 线上文件、服务与三语公网指南核验 | `check-release.py --installed`、`systemctl is-active`、`https://hellosaki.com/guide` 三语核对 | 通过（7 个安装后文件哈希一致；三项服务均为 `active`；线上目录含 `gemini-4-neon`（`Pro · 能力优先`）；公网 zh-CN / en / ja `/guide` 均 200、含 `#models` 与 `gemini-4-neon`） |

注明：本次在离线模拟环境验证，未启动独立测试服运行浏览器端到端 `test_api_settings_frontend.cjs`，亦未进行真实 Gemini 计费 API 调用。

## 使用文档与更新日志

- 中文指南：[templates/guide/zh-CN.html](../../templates/guide/zh-CN.html#L92)（`#models`）
- 日文指南：[templates/guide/ja.html](../../templates/guide/ja.html#L92)（`#models`）
- 英文指南：[templates/guide/en.html](../../templates/guide/en.html#L92)（`#models`）
- `CHANGELOG.md`：已新增 `2026-12-16 · 新增 Gemini 4 Neon 模型选项` 条目

## 发布

- 是否涉及上线及当前授权范围：已获用户授权并已完成上线与验收（包内随附的变更记录快照保留安装前状态，最终状态以本文件与发布回执为准）。
- 发布批次、时间（Asia/Shanghai）、文件清单与回执：批次 `saki-add-neon-20261216`，于 `2026-12-16T11:18:39+08:00` 完成安装；7 个文件见 [manifest.json](../../deploy/releases/saki-add-neon-20261216/manifest.json)，回执见 [receipt.md](../../deploy/releases/saki-add-neon-20261216/receipt.md)。
- 备份、回滚方式与实际执行结果：原文件备份于 `/var/backups/sakiglobal/saki-add-neon-20261216`（6 个原文件哈希核对通过）；未触发回滚。回退时按 `manifest.json` 从备份恢复原文件并删除新增变更文档，重启 `sakiglobal.service` 与 `sakiglobal-task.service`。
- 线上功能、服务与三语指南验收结果：`deploy/check-release.py --installed` 通过；`sakiglobal.service`、`sakiglobal-task.service`、`sakiglobal-agent.service` 均为 `active`；公网 `https://hellosaki.com/guide` 三语页面及线上 `MODEL_CATALOG` / `ui.json` 校验均通过（详见 [verification.txt](../../deploy/releases/saki-add-neon-20261216/verification.txt)）。
