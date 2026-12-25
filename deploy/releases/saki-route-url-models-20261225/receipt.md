# 线路地址规范化与模型列表获取发布回执

北京时间 **2026-12-25 23:10:24**，批次 `saki-route-url-models-20261225` 完成上线验收，对应 [CHG-20261225-010](../../../docs/changes/CHG-20261225-010-route-base-url-and-model-list.md)。[清单与摘要](manifest.json) 覆盖 15 个生产文件：后端（`core/model_settings.py`、`services/migration_engine.py`、`services/model_provider.py`、`services/ai_client.py`、`blueprints/forum.py`、`app.py`）、前端与多语言（`templates/model_settings.html`、`static/model-settings.js`、`static/model-settings.css`、`static/locales/ui.json`）、三语使用指南（`templates/guide/zh-CN.html`、`en.html`、`ja.html`）、`CHANGELOG.md` 和本次变更记录。测试与本地脚本不上传生产。

- 发布前检查（`deploy/check-release.py`，记录见 [check.log](check.log)）：**306 项核心回归、37 项子测试通过（22.97s）**，**2 项安全边界测试通过（11.924s）**，15 个文件的生产基线 SHA-256 全部匹配。
- 本地隔离探针（`probe.py`，记录见 [local-probe.log](local-probe.log)）：`PROBE_OK url-resolver, validators, models-api, profile-ui, 5 legacy routes`。
- 归档校验与上传：`release.tgz` 本地与远端 SHA-256 一致（`098d415325c5f854d652fa3100a68d14d40bb776c1a4d037b6e370642ee7858c`）；解包后 `install.py`、`probe.py`、`manifest.json` 的 `sha256sum -c SHA256SUMS` 全部 `OK`。
- 备份与回滚：安装前再次核对基线并将旧文件及 `manifest.json` 备份至 `/var/backups/sakiglobal/saki-route-url-models-20261225`（目录权限 `0700`），逐字节核验一致。安装采用同目录临时文件原子替换（`fsync` + `os.replace`）并保留属主和权限；失败时自动恢复备份并删除新增文件后重启服务。本次**未触发回滚**。
- 服务与生产数据核验（记录见 [install.log](install.log)）：重启 `sakiglobal.service`、`sakiglobal-task.service`、`sakiglobal-migration.service`，重启后连同 `sakiglobal-agent.service` 共 4 项服务均为 `active`。生产机隔离合成账号探针通过（`PROBE_OK`）；29 个既有账号目录的 29 份 `api_settings.json` 与 21 份 `credentials.json` 前后摘要 **`0 changed`**，未导出或修改真实用户数据。
- 安装后哈希复核：`deploy/check-release.py --installed` 通过（306 项核心回归、37 项子测试、2 项安全边界测试与 15 个生产文件安装后 SHA-256 全部匹配）。
- 公网独立 HTTPS 验收（不依赖安装器自身请求）：`GET /login` 返回 `200`；未登录 `POST /api/system_config/models` 返回 `401`；`GET /static/model-settings.js` 返回 `200` 且包含 `resolveEndpointPreview` 与 `fetchRouteModels`；中、日、英 `Accept-Language` 请求 `/guide` 均返回 `200`，`Content-Language`、`lang` 属性、`#models` 章节及新增 `/v1` 补全、Gemini `/v1` 跳过 `/v1beta`、获取模型列表三项说明全部匹配。
- 验收后在仓库将 `CHG-20261225-010` 状态补记为“已发布、已验收”。
