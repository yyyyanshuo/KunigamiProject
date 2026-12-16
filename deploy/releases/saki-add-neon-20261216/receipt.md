# CHG-20261216-001 发布回执

- 批次：`saki-add-neon-20261216`
- 变更：[CHG-20261216-001](../../../docs/changes/CHG-20261216-001-add-gemini-4-neon.md)
- 上线完成时间（Asia/Shanghai）：2026-12-16T11:18:39+08:00
- 站点：https://hellosaki.com
- 状态：已发布、已验收
- 发布包 SHA-256：`4ca27e81ed2388eb563c609ee4f430bb8326f2fd8cae76e25ad8145f4c8ec309`
- 生产备份：`/var/backups/sakiglobal/saki-add-neon-20261216`
- 远程包：`/home/ubuntu/saki-releases/saki-add-neon-20261216`
- 清单与前后哈希：[manifest.json](manifest.json)（7 个文件，其中 6 个更新、1 个新增）

## 发布前与安装后核验

- 发布前检查（[preflight.txt](preflight.txt)）：`deploy/check-release.py` 通过；核心回归 246 passed、32 subtests passed，`SecurityBoundaryTests` 2 tests OK，本地发布包与线上基线哈希一致。
- 三语使用指南离线测试：`test_saki_guide.py` 通过（Ran 1 test in 20.488s, OK）；前端配置测试脚本 `node --check tests/test_api_settings_frontend.cjs` 语法校验通过。
- 安装后复核（[verification.txt](verification.txt)）：
  - `deploy/check-release.py --installed` 通过（246 passed, 32 subtests passed，2 tests OK，7 个线上文件哈希与 `manifest.json` 的 `after` 一致）。
  - `sakiglobal.service`、`sakiglobal-task.service`、`sakiglobal-agent.service` 均为 `active`。
  - 备份目录 `/var/backups/sakiglobal/saki-add-neon-20261216` 内 6 个原文件哈希与 `before` 一致。
  - 线上只读 Python 导入 `core.model_catalog.MODEL_CATALOG["gemini"]` 验证已包含 `gemini-4-neon`（`group` 为 `Pro · 能力优先`），并保留 `gemini-4-carbon` 与 `gemini-4-hydrogen`、不含 `gemini-4-argon`；`static/locales/ui.json` JSON 校验通过且含 `"Gemini 4 Neon"`。
  - 公网 `https://hellosaki.com/guide` 按 `zh-CN`、`en`、`ja` 切换验证均返回 HTTP 200、`Content-Language` 匹配、`id="models"` 存在、包含 `gemini-4-neon` / `gemini-4-carbon` / `gemini-4-hydrogen`、且页面不含 `argon`。

## 回滚与边界

- 未触发回滚。如需回退：确认无并发写入或短暂停止写入后，核对线上文件 `after` 哈希，从 `/var/backups/sakiglobal/saki-add-neon-20261216` 按原权限与属主恢复 6 个既有文件、删除新增的 `docs/changes/CHG-20261216-001-add-gemini-4-neon.md`，重启 `sakiglobal.service` 与 `sakiglobal-task.service` 并复核 `before` 哈希及三项服务状态。
- 边界：对 `static/locales/ui.json`、`templates/guide/{zh-CN,ja,en}.html` 与 `CHANGELOG.md` 均基于线上基线打补丁，保留线上原有行尾格式及既有独有内容。未执行登录态浏览器端到端脚本与真实模型 API 计费请求；未修改任何用户的已保存配置或任务默认值。
