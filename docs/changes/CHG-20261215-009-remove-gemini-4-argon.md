# CHG-20261215-009：下线 Gemini 4 Argon 模型选项

- 日期：2026-12-15（Asia/Shanghai）
- 状态：已发布、已验收
- 需求来源与范围：2026-12-15 用户反馈 Argon 已自动转至 Carbon，要求下掉模型列表中的 `gemini-4-argon`，同步更新指南并上线、推送。
- 关联：[CHG-20261118-001](CHG-20261118-001-gemini-model-refresh.md)、[MODEL_SETTINGS_ZH.md](../../MODEL_SETTINGS_ZH.md)、[发布回执](../../deploy/releases/saki-remove-argon-20261215/receipt.md)

## 为什么改

`gemini-4-argon` 自 2026-12-15 起已自动转至 `gemini-4-carbon`，继续在模型选择列表中保留 `gemini-4-argon` 会误导新配置或重新选型的用户。

## 改了什么

| 场景或条件 | 修改前 | 修改后 |
|---|---|---|
| 模型推荐目录（`core/model_catalog.py`） | Gemini 列表包含 `gemini-4-carbon`、`gemini-4-argon`（Pro · 能力优先）和 `gemini-4-hydrogen`（Flash · 均衡） | 移除 `gemini-4-argon`，保留 `gemini-4-carbon` 与 `gemini-4-hydrogen` |
| 多语言 UI 词条（`static/locales/ui.json`） | 包含 `"Gemini 4 Argon"` 词条 | 移除 `"Gemini 4 Argon"` 词条 |
| 三语使用指南 `#models` 章节 | 说明中列出了 `gemini-4-carbon` 与 `gemini-4-argon` | 三语均改为仅列出 `gemini-4-carbon`（`Pro`）与 `gemini-4-hydrogen`（`Flash`） |
| 文档与测试 | `MODEL_SETTINGS_ZH.md` 与测试断言包含 `gemini-4-argon` | 更新说明与测试，校验 `gemini-4-argon` 不在推荐目录、指南和默认下拉项中 |

本次不批量改写已保存的用户配置文件。用户仍可通过自定义模型 ID 或既有保存记录继续使用原有模型字符串。

## 影响与兼容

- 页面与配置：个人主页「线路与模型设置」的 Gemini 推荐下拉列表不再出现 `gemini-4-argon`；`core/model_settings.py` 的 `normalize_config()` 会保留用户历史已保存的 `gemini-4-argon`（并自动纳入其个人 `model_options`），不会因目录移除而报错或覆盖用户旧选择。
- 权限、存储、提示词、API 协议与数据结构：无变更，无需数据迁移或另立 ADR。

## 验收与结果

| 验收条件 | 验证方法或命令 | 实际结果与证据 |
|---|---|---|
| 模型目录、旧配置兼容与离线核心回归 | `.venv/bin/python scripts/check_core.py` | 通过（246 passed, 32 subtests passed；`SecurityBoundaryTests` 2 tests OK；含 `test_saki_model_settings.py` 对移除 `gemini-4-argon` 与保留既有已保存配置的校验） |
| 三语使用指南渲染与 `#models` 内容核对 | `.venv/bin/python -m unittest discover -s tests -p test_saki_guide.py -v` | 通过（Ran 1 test in 7.361s, OK；zh-CN / en / ja 均含 `gemini-4-carbon`、`gemini-4-hydrogen` 且不含 `gemini-4-argon`） |
| 仓库中 `argon` 残留排查 | `rg -i "argon"` 检查源码、模板、词典 | 通过（仅余注释、移除断言测试及历史/本次变更记录） |
| 前端配置脚本语法校验 | `node --check tests/test_api_settings_frontend.cjs` | 通过（exit code 0） |
| 线上发布包与基线校验 | `.venv/bin/python deploy/check-release.py` | 通过（246 passed, 32 subtests passed；2 tests OK；7 个文件与线上基线哈希一致） |
| 线上文件、服务与三语公网指南核验 | `check-release.py --installed`、`systemctl is-active`、`https://hellosaki.com/guide` 三语核对 | 通过（7 个安装后文件哈希一致；三项服务均为 `active`；线上目录不含 `gemini-4-argon`；公网 zh-CN / en / ja `/guide` 均 200、含 `#models` 且不含 `argon`） |

注明：本次在离线模拟环境验证，未执行浏览器端到端 `test_api_settings_frontend.cjs`（当前未启动独立测试服），亦未进行真实 Gemini 计费 API 调用。

## 使用文档与更新日志

- 中文指南：[templates/guide/zh-CN.html](../../templates/guide/zh-CN.html#L92)（`#models`）
- 日文指南：[templates/guide/ja.html](../../templates/guide/ja.html#L92)（`#models`）
- 英文指南：[templates/guide/en.html](../../templates/guide/en.html#L92)（`#models`）
- `CHANGELOG.md`：已新增 `2026-12-15 · 下线 Gemini 4 Argon 模型选项` 条目

## 发布

- 是否涉及上线及当前授权范围：已获用户授权并已完成上线与验收（包内随附的变更记录快照保留安装前状态，最终状态以本文件与发布回执为准）。
- 发布批次、时间（Asia/Shanghai）、文件清单与回执：批次 `saki-remove-argon-20261215`，于 `2026-12-15T21:37:32+08:00` 完成安装；7 个文件见 [manifest.json](../../deploy/releases/saki-remove-argon-20261215/manifest.json)，回执见 [receipt.md](../../deploy/releases/saki-remove-argon-20261215/receipt.md)。
- 备份、回滚方式与实际执行结果：原文件备份于 `/var/backups/sakiglobal/saki-remove-argon-20261215`（6 个原文件哈希核对通过）；未触发回滚。回退时按 `manifest.json` 从备份恢复原文件并删除新增变更文档，重启 `sakiglobal.service` 与 `sakiglobal-task.service`。
- 线上功能、服务与三语指南验收结果：`deploy/check-release.py --installed` 通过；`sakiglobal.service`、`sakiglobal-task.service`、`sakiglobal-agent.service` 均为 `active`；公网 `https://hellosaki.com/guide` 三语页面及线上 `MODEL_CATALOG` / `ui.json` 校验均通过（详见 [verification.txt](../../deploy/releases/saki-remove-argon-20261215/verification.txt)）。
