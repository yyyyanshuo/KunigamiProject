# 个人主页双入口发布回执

北京时间 2026-12-25 16:15:20，`saki-profile-guides-20261225` 完成 [CHG-20261225-009](../../../docs/changes/CHG-20261225-009-profile-guides.md)。[清单与摘要](manifest.json) 覆盖 6 个文件：个人主页模板、中、日、英指南、更新日志和本次变更记录。本地预览适配不属于生产发布包。

- 发布前运行 `deploy/check-release.py`：261 项核心回归、37 项子测试和 2 项安全边界通过；6 个文件的生产基线哈希全部匹配。
- 本地隔离探针通过：普通合成账号显示 `/onboarding` 与 `/guide` 两个入口，合法管理员模拟会话只显示 `/guide`，两个目标路由均返回 200。
- 上传后 `install.py`、`probe.py` 和 `manifest.json` 的服务器端 SHA-256 核对通过。安装前再次核对生产基线，旧文件及清单备份至 `/var/backups/sakiglobal/saki-profile-guides-20261225`，备份哈希一致。
- 采用同目录临时文件原子替换，保留属主和权限。仅重启 `sakiglobal.service`；网页、任务、Agent 和迁移服务均为 active。未触发回滚。
- 安装后 6 个文件哈希全部匹配。生产源码的临时隔离账号验收通过，没有使用真实用户资料或真实模型调用。
- 公网登录页返回 200。安装器及随后独立请求均以中、日、英 `Accept-Language` 验证 `/guide`：语言响应头、页面语言、`onboarding` 锚点和本次并排入口说明全部匹配，不只检查 HTTP 200。
